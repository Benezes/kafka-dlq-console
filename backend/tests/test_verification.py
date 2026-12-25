import uuid

import pytest

from apps.audit.models import AuditEvent
from tests.helpers import post, replay_body, spring_headers

pytestmark = pytest.mark.django_db


def _seed(kafka, count=3, group="billing"):
    kafka.partitions["orders"] = 1
    kafka.seed(
        "orders.DLT",
        [{"key": f"k{n}", "payload": "{}", "headers": spring_headers(offset=n, group=group)} for n in range(count)],
    )


def _verify(client, batch_id):
    return post(client, f"replay/batches/{batch_id}/verify/", {}).json()


def test_canary_sends_only_the_first_allowed_message(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    post(auth_client, "replay/execute/", replay_body(cluster, [0]))
    result = post(auth_client, "replay/execute/", replay_body(cluster, [0, 1, 2], canary=True)).json()
    assert (result["canary"], result["replayed"], result["skipped"]) == (True, 1, 0)
    assert result["items"][0]["offset"] == 1
    rest = post(auth_client, "replay/execute/", replay_body(cluster, [1, 2])).json()
    assert (rest["replayed"], rest["skipped"]) == (1, 1)
    batches = auth_client.get("/api/replay/batches/", {"cluster_id": cluster.id, "topic": "orders.DLT"}).json()
    assert [batch["canary"] for batch in batches] == [False, True, False]


def test_verify_reports_processed_pending_and_returned(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    batch = post(auth_client, "replay/execute/", replay_body(cluster, [0, 1, 2])).json()["batch_id"]
    kafka.append("orders.DLT", 0, "k1", "{}", (*spring_headers(offset=1), ("x-dlq-replayed-from", b"orders.DLT:0:1")))
    kafka.commits = {"billing": {("orders", 0): 2}, "unrelated": {("orders", 0): 0}}
    result = _verify(auth_client, batch)
    assert (result["replayed"], result["processed"], result["pending"], result["returned"]) == (3, 1, 1, 1)
    assert result["returned_items"] == [{"partition": 0, "offset": 3}]
    assert result["consumer_groups"] == ["billing"]
    assert AuditEvent.objects.get(action="replay.verify").detail["returned"] == 1


def test_verify_falls_back_to_original_coordinates(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    result = post(auth_client, "replay/execute/", replay_body(cluster, [2])).json()
    kafka.append("orders.DLT", 0, "k2", "{}", tuple(spring_headers(offset=result["items"][0]["target_offset"])))
    assert _verify(auth_client, result["batch_id"])["returned"] == 1


def test_verify_ignores_records_that_predate_the_batch(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka)
    kafka.append("orders.DLT", 0, "k0", "{}", (*spring_headers(offset=50), ("x-dlq-replayed-from", b"orders.DLT:0:0")))
    batch = post(auth_client, "replay/execute/", replay_body(cluster, [0])).json()["batch_id"]
    assert _verify(auth_client, batch)["returned"] == 0


def test_verify_reports_unknown_without_group_progress(auth_client, kafka, cluster, dlq_topic):
    _seed(kafka, group="")
    batch = post(auth_client, "replay/execute/", replay_body(cluster, [0, 1])).json()["batch_id"]
    result = _verify(auth_client, batch)
    assert (result["processed"], result["unknown"]) == (0, 2)


def test_verify_requires_auth_and_a_known_batch(api_client, auth_client, db):
    path = f"/api/replay/batches/{uuid.uuid4()}/verify/"
    assert auth_client.post(path).status_code == 404
    api_client.logout()
    assert api_client.post(path).status_code in {401, 403}
