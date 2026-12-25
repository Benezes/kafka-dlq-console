#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import sys
import time
from typing import Any

import httpx
from confluent_kafka import Consumer, Producer
from confluent_kafka.admin import AdminClient, NewTopic

BASE = os.environ.get("QA_BASE_URL", "http://127.0.0.1:8000")
BOOTSTRAP = os.environ.get("QA_BOOTSTRAP", "127.0.0.1:9092")
USERNAME = os.environ.get("DLQ_CONSOLE_ADMIN_USERNAME", "admin")
PASSWORD = os.environ.get("DLQ_CONSOLE_ADMIN_PASSWORD", "AdminPassw0rd!")
DLT = "orders.DLT"
TARGET = "orders"


def wait_http() -> None:
    for _ in range(60):
        try:
            response = httpx.get(f"{BASE}/api/health/", timeout=2)
            if response.status_code == 200:
                return
        except httpx.HTTPError:
            time.sleep(1)
    raise SystemExit("API did not become healthy")


def ensure_topics() -> None:
    admin = AdminClient({"bootstrap.servers": BOOTSTRAP})
    existing = admin.list_topics(timeout=10).topics
    pending = []
    for name in (DLT, TARGET):
        if name not in existing:
            pending.append(NewTopic(name, num_partitions=1, replication_factor=1))
    if pending:
        futures = admin.create_topics(pending)
        for future in futures.values():
            future.result()


def produce_failures() -> None:
    producer = Producer({"bootstrap.servers": BOOTSTRAP})
    samples = [
        (
            b"order-1",
            b"{bad-json",
            [
                ("kafka_dlt-exception-fqcn", b"com.fasterxml.jackson.core.JsonParseException"),
                ("kafka_dlt-exception-message", b"Unexpected character"),
                ("kafka_dlt-original-topic", b"orders"),
                ("kafka_dlt-original-partition", b"0"),
                ("kafka_dlt-original-offset", b"11"),
            ],
        ),
        (
            b"order-2",
            b"{also-bad",
            [
                ("kafka_dlt-exception-fqcn", b"com.fasterxml.jackson.core.JsonParseException"),
                ("kafka_dlt-exception-message", b"Unexpected character"),
                ("kafka_dlt-original-topic", b"orders"),
                ("kafka_dlt-original-partition", b"0"),
                ("kafka_dlt-original-offset", b"12"),
            ],
        ),
        (
            b"order-3",
            b"null",
            [
                ("kafka_dlt-exception-fqcn", b"java.lang.NullPointerException"),
                ("kafka_dlt-exception-message", b"payload was null"),
                ("kafka_dlt-original-topic", b"orders"),
                ("kafka_dlt-original-partition", b"0"),
                ("kafka_dlt-original-offset", b"13"),
            ],
        ),
    ]
    for key, value, headers in samples:
        producer.produce(DLT, key=key, value=value, headers=headers)
    producer.flush(10)


def consume_target(expected: int) -> list[dict[str, Any]]:
    consumer = Consumer(
        {
            "bootstrap.servers": BOOTSTRAP,
            "group.id": f"qa-verify-{int(time.time())}",
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
        }
    )
    consumer.subscribe([TARGET])
    found: list[dict[str, Any]] = []
    deadline = time.time() + 20
    while time.time() < deadline and len(found) < expected:
        msg = consumer.poll(0.5)
        if msg is None or msg.error():
            continue
        headers = {name: (value.decode("utf-8") if value else "") for name, value in (msg.headers() or [])}
        found.append(
            {
                "key": msg.key().decode("utf-8") if msg.key() else None,
                "payload": msg.value().decode("utf-8") if msg.value() else "",
                "headers": headers,
            }
        )
    consumer.close()
    return found


class Client:
    def __init__(self) -> None:
        self.http = httpx.Client(base_url=BASE, timeout=30, follow_redirects=True)

    def csrf(self) -> str:
        self.http.get("/api/csrf/")
        return self.http.cookies.get("csrftoken", "")

    def login(self) -> None:
        token = self.csrf()
        response = self.http.post(
            "/api/auth/login/",
            json={"username": USERNAME, "password": PASSWORD},
            headers={"X-CSRFToken": token},
        )
        response.raise_for_status()

    def request(self, method: str, path: str, **kwargs):
        headers = kwargs.pop("headers", {})
        if method.upper() != "GET":
            headers["X-CSRFToken"] = self.http.cookies.get("csrftoken", "")
        response = self.http.request(method, path, headers=headers, **kwargs)
        return response


def main() -> None:
    wait_http()
    ensure_topics()
    produce_failures()
    client = Client()
    client.login()

    clusters = client.request("GET", "/api/clusters/")
    clusters.raise_for_status()
    if clusters.json():
        cluster_id = clusters.json()[0]["id"]
    else:
        created = client.request(
            "POST",
            "/api/clusters/",
            json={
                "name": "qa-redpanda",
                "bootstrap_servers": BOOTSTRAP,
                "security_protocol": "PLAINTEXT",
            },
        )
        created.raise_for_status()
        cluster_id = created.json()["id"]
        assert "password" not in created.json()

    ping = client.request("POST", f"/api/clusters/{cluster_id}/test/")
    ping.raise_for_status()

    topics = client.request("GET", f"/api/clusters/{cluster_id}/dlq-topics/")
    topics.raise_for_status()
    if not any(item["name"] == DLT for item in topics.json()):
        added = client.request(
            "POST",
            f"/api/clusters/{cluster_id}/dlq-topics/",
            json={"name": DLT, "is_active": True},
        )
        added.raise_for_status()

    scan = client.request("GET", f"/api/triage/scan/?cluster_id={cluster_id}&topic={DLT}")
    scan.raise_for_status()
    body = scan.json()
    assert body["message_count"] >= 3, body
    types = {group["exception_type"] for group in body["groups"]}
    assert "com.fasterxml.jackson.core.JsonParseException" in types
    assert "java.lang.NullPointerException" in types

    inspect = client.request(
        "GET",
        f"/api/triage/messages/?cluster_id={cluster_id}&topic={DLT}&partition=0&offset=0",
    )
    inspect.raise_for_status()
    original = inspect.json()
    assert original["payload"] == "{bad-json"

    repair = client.request(
        "POST",
        "/api/triage/repairs/",
        json={
            "cluster_id": cluster_id,
            "topic": DLT,
            "partition": 0,
            "offset": 0,
            "repaired_payload": '{"orderId":"order-1","status":"repaired"}',
            "repaired_headers": original["headers"],
        },
    )
    repair.raise_for_status()
    again = client.request(
        "GET",
        f"/api/triage/messages/?cluster_id={cluster_id}&topic={DLT}&partition=0&offset=0",
    ).json()
    assert again["payload"] == "{bad-json"
    assert again["working_payload"] == '{"orderId":"order-1","status":"repaired"}'

    preview = client.request(
        "POST",
        "/api/replay/preview/",
        json={
            "cluster_id": cluster_id,
            "topic": DLT,
            "target_topic": TARGET,
            "items": [{"partition": 0, "offset": 0}, {"partition": 0, "offset": 1}],
        },
    )
    preview.raise_for_status()
    assert preview.json()["dry_run"] is True
    assert preview.json()["allowed"] == 2

    execute = client.request(
        "POST",
        "/api/replay/execute/",
        json={
            "cluster_id": cluster_id,
            "topic": DLT,
            "target_topic": TARGET,
            "items": [{"partition": 0, "offset": 0}, {"partition": 0, "offset": 1}],
        },
    )
    execute.raise_for_status()
    assert execute.json()["replayed"] == 2

    arrived = consume_target(2)
    assert len(arrived) >= 2, arrived
    repaired = next(item for item in arrived if item["payload"].startswith('{"orderId"'))
    assert repaired["headers"]["x-dlq-replay-count"] == "1"

    blocked = client.request(
        "POST",
        "/api/replay/execute/",
        json={
            "cluster_id": cluster_id,
            "topic": DLT,
            "target_topic": TARGET,
            "items": [{"partition": 0, "offset": 0}],
        },
    )
    assert blocked.status_code == 409, blocked.text

    audit = client.request("GET", "/api/audit/")
    audit.raise_for_status()
    actions = {event["action"] for event in audit.json()}
    assert "triage.scan" in actions
    assert "message.repair" in actions
    assert "replay.dry_run" in actions
    assert "replay.execute" in actions

    license_status = client.request("GET", "/api/license/")
    license_status.raise_for_status()
    assert license_status.json()["plan"] == "community"
    assert license_status.json()["max_replays_per_day"] == 50

    print(json.dumps({"ok": True, "replayed": execute.json(), "arrived": len(arrived)}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"QA failed: {exc}", file=sys.stderr)
        raise
