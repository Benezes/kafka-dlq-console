import pytest

from apps.audit.models import AuditEvent
from apps.replay.models import ReplayRecord
from tests.conftest import SPRING_HEADERS


def _seed(kafka):
    kafka.seed(
        "orders.DLT",
        [
            {"payload": '{"id":1}', "headers": SPRING_HEADERS, "key": "a", "offset": 0},
            {"payload": '{"id":2}', "headers": SPRING_HEADERS, "key": "b", "offset": 1},
        ],
    )


@pytest.mark.django_db
def test_dry_run_does_not_produce(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    response = auth_client.post(
        "/api/replay/preview/",
        {
            "cluster_id": cluster.id,
            "topic": "orders.DLT",
            "items": [{"partition": 0, "offset": 0}],
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["dry_run"] is True
    assert kafka.produced == []
    assert ReplayRecord.objects.count() == 0


@pytest.mark.django_db
def test_tracked_replay_increments_retry_header(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    response = auth_client.post(
        "/api/replay/execute/",
        {
            "cluster_id": cluster.id,
            "topic": "orders.DLT",
            "target_topic": "orders",
            "items": [{"partition": 0, "offset": 0}, {"partition": 0, "offset": 1}],
        },
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["replayed"] == 2
    assert len(kafka.produced) == 2
    assert kafka.produced[0].topic == "orders"
    assert ("x-dlq-replay-count", b"1") in kafka.produced[0].headers
    assert ReplayRecord.objects.filter(status="success").count() == 2
    assert AuditEvent.objects.filter(action="replay.execute", status="success").count() == 2


@pytest.mark.django_db
def test_dedup_blocks_second_replay_unless_forced(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    first = auth_client.post(
        "/api/replay/execute/",
        {"cluster_id": cluster.id, "topic": "orders.DLT", "items": [{"partition": 0, "offset": 0}]},
        format="json",
    )
    assert first.status_code == 200
    blocked = auth_client.post(
        "/api/replay/execute/",
        {"cluster_id": cluster.id, "topic": "orders.DLT", "items": [{"partition": 0, "offset": 0}]},
        format="json",
    )
    assert blocked.status_code == 409
    forced = auth_client.post(
        "/api/replay/execute/",
        {
            "cluster_id": cluster.id,
            "topic": "orders.DLT",
            "items": [{"partition": 0, "offset": 0}],
            "force": True,
            "force_reason": "consumer bugfix confirmed",
        },
        format="json",
    )
    assert forced.status_code == 200
    assert ReplayRecord.objects.filter(forced=True).count() == 1
    assert ("x-dlq-replay-count", b"1") in kafka.produced[-1].headers


@pytest.mark.django_db
def test_force_requires_reason(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    response = auth_client.post(
        "/api/replay/preview/",
        {
            "cluster_id": cluster.id,
            "topic": "orders.DLT",
            "items": [{"partition": 0, "offset": 0}],
            "force": True,
            "force_reason": "",
        },
        format="json",
    )
    assert response.status_code == 400
