import pytest

from apps.audit.models import AuditEvent
from tests.conftest import SPRING_HEADER_LIST, SPRING_HEADERS


@pytest.mark.django_db
def test_audit_log_records_repair_without_payload(auth_client, kafka, cluster, dlq_topic):
    kafka.seed("orders.DLT", [{"payload": '{"secret":"pii"}', "headers": SPRING_HEADERS, "offset": 0}])
    auth_client.post(
        "/api/triage/repairs/",
        {
            "cluster_id": cluster.id,
            "topic": "orders.DLT",
            "partition": 0,
            "offset": 0,
            "repaired_payload": '{"secret":"fixed"}',
            "repaired_headers": SPRING_HEADER_LIST,
        },
        format="json",
    )
    events = auth_client.get("/api/audit/").json()
    repair_events = [event for event in events if event["action"] == "message.repair"]
    assert repair_events
    blob = str(repair_events)
    assert "pii" not in blob
    assert "fixed" not in blob
    stored = AuditEvent.objects.get(action="message.repair")
    assert stored.actor == "operator"
    assert stored.offset == 0
