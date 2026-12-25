from __future__ import annotations

import struct


def spring_headers(topic="orders", partition=0, offset=12, prefix="kafka_dlt-", group="", exception="java.lang.IllegalStateException"):
    headers = [
        (f"{prefix}original-topic", topic.encode()),
        (f"{prefix}original-partition", struct.pack(">i", partition)),
        (f"{prefix}original-offset", struct.pack(">q", offset)),
        (f"{prefix}original-timestamp", struct.pack(">q", 1_700_000_000_123)),
        (f"{prefix}exception-fqcn", exception.encode()),
        (f"{prefix}exception-message", b"boom"),
    ]
    if group:
        headers.append((f"{prefix}original-consumer-group", group.encode()))
    return headers


def replay_body(cluster, offsets, **extra):
    return {
        "cluster_id": cluster.id,
        "topic": "orders.DLT",
        "items": [{"partition": 0, "offset": offset} for offset in offsets],
        **extra,
    }


def post(client, path, body):
    return client.post(f"/api/{path}", body, format="json")
