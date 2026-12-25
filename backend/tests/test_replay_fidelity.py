import pytest

from apps.replay.models import ReplayClaim, ReplayRecord
from tests.helpers import post, replay_body, spring_headers

AVRO = b"\x00\x00\x00\x00\x2a\x02\xfe\xff\x80payload"
KEY = b"\x00\x00\x00\x00\x07\xc3\x28"

pytestmark = pytest.mark.django_db


def _preview(client, cluster, offsets=(0,), **extra):
    response = post(client, "replay/preview/", replay_body(cluster, offsets, **extra))
    assert response.status_code == 200, response.json()
    return response.json()


def test_avro_key_value_and_headers_replay_byte_exact(auth_client, kafka, cluster, dlq_topic):
    extra = [("trace", b"a"), ("trace", b"b"), ("sig", b"\xff\x00"), ("nil", None)]
    kafka.partitions["orders"] = 4
    kafka.seed("orders.DLT", [{"key": KEY, "payload": AVRO, "headers": [*spring_headers(partition=2), *extra]}])
    response = post(auth_client, "replay/execute/", replay_body(cluster, [0]))
    assert response.status_code == 200
    sent = kafka.produced[0]
    assert (sent.key, sent.value, sent.partition) == (KEY, AVRO, 2)
    assert list(sent.headers) == [*extra, ("x-dlq-replay-count", b"1"), ("x-dlq-replayed-from", b"orders.DLT:0:0")]


def test_binary_payload_is_flagged_and_cannot_be_repaired(auth_client, kafka, cluster, dlq_topic):
    kafka.seed("orders.DLT", [{"key": KEY, "payload": AVRO, "headers": spring_headers()}])
    params = {"cluster_id": cluster.id, "topic": "orders.DLT", "partition": 0, "offset": 0}
    message = auth_client.get("/api/triage/messages/", params).json()
    assert message["payload_format"] == {"kind": "confluent", "schema_id": 42}
    assert message["editable"] is False
    assert message["payload"].startswith("00 00 00 00 2a")
    assert message["key"] == f"0x{KEY.hex()}"
    row = auth_client.get("/api/triage/scan/", params).json()["groups"][0]["messages"][0]
    assert row["payload_format"]["schema_id"] == 42
    body = {**params, "repaired_payload": "{}", "repaired_headers": message["headers"]}
    response = post(auth_client, "triage/repairs/", body)
    assert (response.status_code, response.json()["code"]) == (409, "binary_payload")


def test_repair_keeps_binary_and_duplicate_headers(auth_client, kafka, cluster, dlq_topic):
    extra = [("tag", b"1"), ("tag", b"2"), ("sig", b"\xff\x00")]
    kafka.partitions["orders"] = 1
    kafka.seed("orders.DLT", [{"payload": "{bad", "headers": [*spring_headers(), *extra]}])
    params = {"cluster_id": cluster.id, "topic": "orders.DLT", "partition": 0, "offset": 0}
    headers = auth_client.get("/api/triage/messages/", params).json()["working_headers"]
    body = {**params, "repaired_payload": '{"city":"São"}', "repaired_headers": headers}
    assert post(auth_client, "triage/repairs/", body).status_code == 200
    assert post(auth_client, "replay/execute/", replay_body(cluster, [0])).status_code == 200
    assert kafka.produced[0].value == '{"city":"São"}'.encode()
    assert list(kafka.produced[0].headers)[:3] == extra


@pytest.mark.parametrize(
    "partitions,target,expected",
    [
        (4, None, (3, "")),
        (2, None, (None, "original_partition_missing")),
        (4, "orders-v2", (None, "different_topic")),
        (0, None, (None, "target_topic_missing")),
    ],
)
def test_original_partition_routing(auth_client, kafka, cluster, dlq_topic, partitions, target, expected):
    kafka.partitions["orders"] = partitions
    kafka.seed("orders.DLT", [{"payload": "{}", "headers": spring_headers(partition=3)}])
    item = _preview(auth_client, cluster, target_topic=target)["items"][0]
    assert (item["target_partition"], item["routing_note"]) == expected


def test_stale_headers_are_stripped_unless_kept(auth_client, kafka, cluster, dlq_topic):
    cluster.strip_headers = ["traceparent", "mm2-*"]
    cluster.save()
    headers = [
        *spring_headers(),
        ("kafka_exception-message", b"x"),
        ("kafka_original-topic", b"orders"),
        ("__connect.errors.topic", b"orders"),
        ("retry_topic-attempts", b"\x00\x00\x00\x03"),
        ("TraceParent", b"00-abc"),
        ("mm2-offset", b"1"),
        ("tenant", b"acme"),
        ("x-dlq-replay-count", b"4"),
        ("x-dlq-replayed-from", b"orders.DLT:0:1"),
    ]
    kafka.partitions["orders"] = 1
    kafka.seed("orders.DLT", [{"payload": "{}", "headers": headers}])
    default = _preview(auth_client, cluster)["items"][0]
    assert len(default["headers_removed"]) == 12
    assert default["retry_count"] == 5
    kept = _preview(auth_client, cluster, keep_dlq_headers=True)["items"][0]
    assert kept["headers_removed"] == ["TraceParent", "mm2-offset"]
    post(auth_client, "replay/execute/", replay_body(cluster, [0]))
    assert list(kafka.produced[0].headers) == [
        ("tenant", b"acme"),
        ("x-dlq-replay-count", b"5"),
        ("x-dlq-replayed-from", b"orders.DLT:0:0"),
    ]


def test_cluster_strip_headers_are_validated(auth_client, cluster):
    path = f"/api/clusters/{cluster.id}/"
    saved = auth_client.patch(path, {"strip_headers": ["traceparent", "mm2-*"]}, format="json")
    assert saved.json()["strip_headers"] == ["traceparent", "mm2-*"]
    for invalid in ("traceparent", ["*"], ["a*b"], [1], ["a b"]):
        assert auth_client.patch(path, {"strip_headers": invalid}, format="json").status_code == 400


def test_broker_rejection_is_recorded_as_failed_and_releases_claim(auth_client, kafka, cluster, dlq_topic):
    kafka.partitions["orders"] = 1
    kafka.seed("orders.DLT", [{"payload": "{}", "headers": spring_headers(offset=n)} for n in range(2)])
    kafka.delivery_errors = {1: "MSG_SIZE_TOO_LARGE"}
    body = post(auth_client, "replay/execute/", replay_body(cluster, [0, 1])).json()
    assert (body["replayed"], body["failed"]) == (1, 1)
    assert ReplayRecord.objects.get(status="failed").error == "MSG_SIZE_TOO_LARGE"
    assert list(ReplayClaim.objects.values_list("offset", flat=True)) == [0]


@pytest.mark.parametrize("extra", [{"canary": "true"}, {"force": "false"}, {"items": [{"partition": 0}]}])
def test_malformed_replay_requests_are_rejected(auth_client, kafka, cluster, dlq_topic, extra):
    kafka.seed("orders.DLT", [{"payload": "{}", "headers": spring_headers()}])
    assert post(auth_client, "replay/execute/", {**replay_body(cluster, [0]), **extra}).status_code == 400
    assert kafka.produced == []


def test_duplicate_items_are_sent_once_even_when_forced(auth_client, kafka, cluster, dlq_topic):
    kafka.partitions["orders"] = 1
    kafka.seed("orders.DLT", [{"payload": "{}", "headers": spring_headers()}])
    body = replay_body(cluster, [0, 0], force=True, force_reason="retry")
    assert post(auth_client, "replay/execute/", body).json()["replayed"] == 1
