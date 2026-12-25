from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

from apps.clusters.kafka_client import OffsetReader, ScanRanges
from apps.clusters.models import Cluster
from apps.clusters.records import Delivery, KafkaRecord, OutboundRecord, TopicScan
from apps.common.exceptions import DomainError


def as_bytes(value: str | bytes | None) -> bytes | None:
    return value.encode("utf-8") if isinstance(value, str) else value


def raw_headers(headers: dict[str, Any] | list[tuple[str, Any]]) -> tuple[tuple[str, bytes | None], ...]:
    pairs = headers.items() if isinstance(headers, dict) else headers
    return tuple((name, as_bytes(value)) for name, value in pairs)


class FakeKafkaGateway(OffsetReader):
    def __init__(self) -> None:
        self.topics: dict[str, list[KafkaRecord]] = {}
        self.partitions: dict[str, int] = {}
        self.lows: dict[tuple[str, int], int] = {}
        self.produced: list[OutboundRecord] = []
        self.commits: dict[str, dict[tuple[str, int], int]] = {}
        self.delivery_errors: dict[int, str] = {}
        self.fail_ping = False

    def seed(self, topic: str, messages: list[dict[str, Any]]) -> None:
        self.topics[topic] = [
            KafkaRecord(
                topic=topic,
                partition=message.get("partition", 0),
                offset=message.get("offset", index),
                timestamp=message.get("timestamp", 1_700_000_000_000),
                key=as_bytes(message.get("key")),
                value=as_bytes(message.get("payload")),
                headers=raw_headers(message.get("headers") or {}),
            )
            for index, message in enumerate(messages)
        ]

    def append(self, topic: str, partition: int, key, value, headers) -> int:
        bucket = self.topics.setdefault(topic, [])
        offset = self._high(topic, partition)
        bucket.append(KafkaRecord(topic, partition, offset, 1_700_000_000_001, as_bytes(key), as_bytes(value), headers))
        return offset

    def _high(self, topic: str, partition: int) -> int:
        offsets = (record.offset for record in self.topics.get(topic, []) if record.partition == partition)
        return max(offsets, default=-1) + 1

    def ping(self, cluster: Cluster) -> dict[str, Any]:
        if self.fail_ping:
            raise RuntimeError("broker down")
        return {"broker_count": 1, "topic_count": len(self.topics)}

    def list_topics(self, cluster: Cluster) -> list[str]:
        return sorted(self.topics)

    def partition_count(self, cluster: Cluster, topic: str) -> int:
        seeded = max((record.partition for record in self.topics.get(topic, [])), default=-1) + 1
        return self.partitions.get(topic, seeded)

    def end_offsets(self, cluster: Cluster, topic: str) -> dict[int, int]:
        return {
            partition: self._high(topic, partition) for partition in range(self.partition_count(cluster, topic))
        }

    def scan(
        self,
        cluster: Cluster,
        topic: str,
        max_messages: int,
        timeout_sec: float,
        ranges: ScanRanges | None = None,
    ) -> TopicScan:
        count = self.partition_count(cluster, topic)
        if not count:
            raise DomainError("Topic was not found on the cluster", status_code=404, code="topic_not_found")
        spans = {partition: (0, None) for partition in range(count)} if ranges is None else ranges
        completed: set[int] = set()
        matching = [
            record
            for record in self.topics.get(topic, [])
            if record.partition in spans
            and spans[record.partition][0] <= record.offset
            and (spans[record.partition][1] is None or record.offset < spans[record.partition][1])
        ]

        def stream() -> Iterator[KafkaRecord]:
            yield from matching[:max_messages]
            if len(matching) <= max_messages:
                completed.update(spans)

        lows = {partition: self.lows.get((topic, partition), 0) for partition in spans}
        return TopicScan(stream(), lows, completed)

    def produce_many(self, cluster: Cluster, records: list[OutboundRecord], rate_per_sec: float) -> list[Delivery]:
        deliveries = []
        for index, record in enumerate(records):
            if index:
                time.sleep(1.0 / max(rate_per_sec, 0.1))
            if index in self.delivery_errors:
                deliveries.append(Delivery(error=self.delivery_errors[index]))
                continue
            partition = record.partition or 0
            self.produced.append(record)
            offset = self.append(record.topic, partition, record.key, record.value, record.headers)
            deliveries.append(Delivery(partition=partition, offset=offset))
        return deliveries

    def committed_offsets(
        self, cluster: Cluster, topic: str, partitions: set[int], groups: set[str]
    ) -> dict[str, dict[int, int]]:
        committed = {}
        for name, positions in self.commits.items():
            offsets = {part: offset for (item, part), offset in positions.items() if item == topic and part in partitions}
            if offsets and (not groups or name in groups):
                committed[name] = offsets
        return committed
