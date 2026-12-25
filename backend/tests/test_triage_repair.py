import pytest

from apps.triage.models import MessageRepair
from tests.conftest import SPRING_HEADER_LIST, SPRING_HEADERS


@pytest.mark.django_db
def test_scan_groups_messages_by_exception(auth_client, kafka, cluster, dlq_topic):
    kafka.seed(
        "orders.DLT",
        [
            {"payload": "{bad", "headers": SPRING_HEADERS, "offset": 0},
            {
                "payload": "{bad2",
                "headers": {
                    **SPRING_HEADERS,
                    "kafka_dlt-original-offset": "13",
                },
                "offset": 1,
            },
            {
                "payload": "oops",
                "headers": {
                    "kafka_dlt-exception-fqcn": "java.lang.NullPointerException",
                    "kafka_dlt-exception-message": "npe",
                    "kafka_dlt-original-topic": "orders",
                },
                "offset": 2,
            },
        ],
    )
    response = auth_client.get("/api/triage/scan/", {"cluster_id": cluster.id, "topic": "orders.DLT"})
    assert response.status_code == 200
    body = response.json()
    assert body["message_count"] == 3
    assert len(body["groups"]) == 2
    assert body["groups"][0]["count"] == 2


@pytest.mark.django_db
def test_repair_preserves_original_payload(auth_client, kafka, cluster, dlq_topic):
    kafka.seed("orders.DLT", [{"payload": "{bad", "headers": SPRING_HEADERS, "key": "k1", "offset": 0}])
    inspect = auth_client.get(
        "/api/triage/messages/",
        {"cluster_id": cluster.id, "topic": "orders.DLT", "partition": 0, "offset": 0},
    )
    assert inspect.status_code == 200
    assert inspect.json()["payload"] == "{bad"
    repair = auth_client.post(
        "/api/triage/repairs/",
        {
            "cluster_id": cluster.id,
            "topic": "orders.DLT",
            "partition": 0,
            "offset": 0,
            "repaired_payload": '{"id":1}',
            "repaired_headers": SPRING_HEADER_LIST,
        },
        format="json",
    )
    assert repair.status_code == 200
    stored = MessageRepair.objects.get()
    assert stored.original_payload == "{bad"
    assert stored.repaired_payload == '{"id":1}'
    again = auth_client.get(
        "/api/triage/messages/",
        {"cluster_id": cluster.id, "topic": "orders.DLT", "partition": 0, "offset": 0},
    ).json()
    assert again["payload"] == "{bad"
    assert again["working_payload"] == '{"id":1}'
    assert kafka.topics["orders.DLT"][0].value == b"{bad"
