import time

import pytest
from django.test import override_settings

from tests.conftest import SPRING_HEADERS


@pytest.mark.django_db
@override_settings(DLQ_CONSOLE_REPLAY_RATE_PER_SEC=5)
def test_batch_replay_is_throttled(auth_client, kafka, cluster, dlq_topic):
    kafka.seed(
        "orders.DLT",
        [
            {"payload": "{}", "headers": SPRING_HEADERS, "offset": 0},
            {"payload": "{}", "headers": SPRING_HEADERS, "offset": 1},
            {"payload": "{}", "headers": SPRING_HEADERS, "offset": 2},
        ],
    )
    started = time.monotonic()
    response = auth_client.post(
        "/api/replay/execute/",
        {
            "cluster_id": cluster.id,
            "topic": "orders.DLT",
            "items": [
                {"partition": 0, "offset": 0},
                {"partition": 0, "offset": 1},
                {"partition": 0, "offset": 2},
            ],
        },
        format="json",
    )
    elapsed = time.monotonic() - started
    assert response.status_code == 200
    assert elapsed >= 0.35
