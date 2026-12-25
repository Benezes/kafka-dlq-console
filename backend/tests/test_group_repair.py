import pytest
from django.test import override_settings

from apps.audit.models import AuditEvent
from apps.common.exceptions import DomainError
from apps.triage.json_ops import OperationError, apply_operations, parse_document, parse_operations, render_document
from apps.triage.models import MessageRepair
from tests.helpers import post, spring_headers

GROUP = "java.lang.IllegalStateException|boom"
CAST_AMOUNT = [{"op": "cast", "path": "amount", "value": "number"}]


def _run(payload, *operations):
    document = parse_document(payload)
    apply_operations(document, parse_operations(list(operations)))
    return render_document(document)


@pytest.mark.parametrize(
    "text,expected",
    [("49,90", "49.9"), ("1.234,56", "1234.56"), ("1,234.56", "1234.56"), ("1,234,567", "1234567"), ("-7", "-7"), ("49.90", "49.9")],
)
def test_cast_localized_numbers(text, expected):
    assert _run(f'{{"amount":"{text}"}}', *CAST_AMOUNT) == f'{{"amount":{expected}}}'


@pytest.mark.parametrize("text,reason", [("1,234", "ambiguous_number"), ("abc", "not_a_number"), ("1e999999", "not_a_number"), ("9" * 65, "not_a_number")])
def test_unsafe_number_casts_are_rejected(text, reason):
    with pytest.raises(OperationError, match=reason):
        _run(f'{{"amount":"{text}"}}', *CAST_AMOUNT)


@pytest.mark.parametrize(
    "operation,expected",
    [
        ({"op": "set", "path": "a.b", "value": None}, '{"a":{"b":null,"c":"pending"},"l":[1,2]}'),
        ({"op": "set", "path": "new", "value": "x"}, '{"a":{"b":1,"c":"pending"},"l":[1,2],"new":"x"}'),
        ({"op": "rename", "path": "a.b", "value": "z"}, '{"a":{"z":1,"c":"pending"},"l":[1,2]}'),
        ({"op": "remove", "path": "l.0"}, '{"a":{"b":1,"c":"pending"},"l":[2]}'),
        ({"op": "remove", "path": "missing.x"}, '{"a":{"b":1,"c":"pending"},"l":[1,2]}'),
        ({"op": "cast", "path": "a.c", "value": "uppercase"}, '{"a":{"b":1,"c":"PENDING"},"l":[1,2]}'),
        ({"op": "cast", "path": "a.b", "value": "string"}, '{"a":{"b":"1","c":"pending"},"l":[1,2]}'),
    ],
)
def test_operations(operation, expected):
    assert _run('{"a": {"b": 1, "c": "pending"}, "l": [1, 2]}', operation) == expected


def test_untouched_values_keep_their_exact_representation():
    payload = '{"big":12345678901234567890.123400,"exp":1E+2,"id":98765432109876543210,"x":"1"}'
    assert _run(payload, {"op": "cast", "path": "x", "value": "integer"}) == payload.replace('"x":"1"', '"x":1')


@pytest.mark.parametrize("payload,reason", [("{bad", "invalid_json"), ('{"a":1,"a":2}', "duplicate_keys"), ('{"a":NaN}', "invalid_json"), ("3", "not_a_json_object"), ("[" * 100_000, "invalid_json")])
def test_unsafe_documents_are_rejected(payload, reason):
    with pytest.raises(OperationError, match=reason):
        parse_document(payload)


def test_rename_never_overwrites_an_existing_field():
    with pytest.raises(OperationError, match="target_field_exists"):
        _run('{"a":1,"b":2}', {"op": "rename", "path": "a", "value": "b"})


@pytest.mark.parametrize(
    "raw",
    [[], [{"op": "eval", "path": "a"}], [{"op": "set", "path": "a"}], [{"op": "cast", "path": "a", "value": "exec"}], [{"op": "remove", "path": "a..b"}], CAST_AMOUNT * 11],
)
def test_invalid_operations_are_rejected(raw):
    with pytest.raises(DomainError):
        parse_operations(raw)


def _seed(kafka):
    payloads = ['{"amount":"49,90"}', '{"amount":10.5}', '{"amount":"n/a"}', "{bad", b"\x00\x00\x00\x00\x01x", None, '{"amount":"5"}']
    messages = [{"payload": payload, "headers": spring_headers(offset=n)} for n, payload in enumerate(payloads)]
    other = {"payload": '{"amount":"1"}', "headers": spring_headers(exception="java.lang.Other")}
    kafka.partitions["orders"] = 1
    kafka.seed("orders.DLT", [*messages, other])


def _body(cluster, **extra):
    return {"cluster_id": cluster.id, "topic": "orders.DLT", "group_key": GROUP, "operations": CAST_AMOUNT, **extra}


@pytest.mark.django_db
def test_preview_counts_and_saves_only_affected_records(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    preview = post(auth_client, "triage/groups/preview/", _body(cluster)).json()
    assert (preview["group_count"], preview["affected"], preview["valid"], preview["invalid"]) == (7, 2, 3, 4)
    assert {row["reason"]: row["count"] for row in preview["invalid_reasons"]} == {
        "not_a_number": 1,
        "invalid_json": 1,
        "binary_payload": 1,
        "tombstone": 1,
    }
    assert preview["items"] == [{"partition": 0, "offset": 0}, {"partition": 0, "offset": 6}]
    assert preview["samples"][0]["after"] == '{\n  "amount": 49.9\n}'
    assert MessageRepair.objects.count() == 0
    saved = post(auth_client, "triage/groups/repair/", _body(cluster, items=preview["items"])).json()
    assert saved == {"repaired": 2, "unchanged": 0, "invalid": 0}
    repair = MessageRepair.objects.get(offset=0)
    assert (repair.original_payload, repair.repaired_payload) == ('{"amount":"49,90"}', '{"amount":49.9}')
    assert kafka.topics["orders.DLT"][0].value == b'{"amount":"49,90"}'
    detail = AuditEvent.objects.get(action="group.repair").detail
    assert (detail["repaired"], detail["operations"]) == (2, ["cast amount"])


@pytest.mark.django_db
def test_group_repair_builds_on_the_existing_working_copy(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    items = [{"partition": 0, "offset": 0}]
    post(auth_client, "triage/groups/repair/", _body(cluster, items=items))
    rename = [{"op": "rename", "path": "amount", "value": "total"}]
    post(auth_client, "triage/groups/repair/", _body(cluster, items=items, operations=rename))
    repair = MessageRepair.objects.get()
    assert (repair.original_payload, repair.repaired_payload) == ('{"amount":"49,90"}', '{"total":49.9}')
    post(auth_client, "replay/execute/", {"cluster_id": cluster.id, "topic": "orders.DLT", "items": items})
    assert kafka.produced[0].value == b'{"total":49.9}'


@pytest.mark.django_db
@override_settings(DLQ_CONSOLE_MAX_GROUP_REPAIR=2)
def test_group_repair_is_capped(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    preview = post(auth_client, "triage/groups/preview/", _body(cluster)).json()
    assert (preview["group_count"], preview["examined"]) == (7, 2)
    items = [{"partition": 0, "offset": offset} for offset in range(3)]
    assert post(auth_client, "triage/groups/repair/", _body(cluster, items=items)).status_code == 400
