from __future__ import annotations

import time
from collections.abc import Iterable, Iterator
from typing import Any, Protocol

from confluent_kafka import (
    Consumer,
    ConsumerGroupTopicPartitions,
    KafkaError,
    KafkaException,
    Message,
    Producer,
    TopicPartition,
)
from confluent_kafka.admin import AdminClient
from django.conf import settings

from apps.clusters.models import Cluster
from apps.clusters.records import Delivery, KafkaRecord, OutboundRecord, TopicScan
from apps.common.encryption import decrypt_secret
from apps.common.exceptions import DomainError

ScanRanges = dict[int, tuple[int, int | None]]

_METADATA_TIMEOUT_SEC = 8
_POLL_TIMEOUT_SEC = 0.5
_POLL_BATCH = 500
_DELIVERY_TIMEOUT_MS = 30_000
_FLUSH_TIMEOUT_SEC = 35


class KafkaGateway(Protocol):
    def ping(self, cluster: Cluster) -> dict[str, Any]: ...
    def list_topics(self, cluster: Cluster) -> list[str]: ...
    def partition_count(self, cluster: Cluster, topic: str) -> int: ...
    def end_offsets(self, cluster: Cluster, topic: str) -> dict[int, int]: ...
    def scan(
        self,
        cluster: Cluster,
        topic: str,
        max_messages: int,
        timeout_sec: float,
        ranges: ScanRanges | None = None,
    ) -> TopicScan: ...
    def read_offset(self, cluster: Cluster, topic: str, partition: int, offset: int) -> KafkaRecord: ...
    def read_offsets(
        self, cluster: Cluster, topic: str, coords: Iterable[tuple[int, int]]
    ) -> dict[tuple[int, int], KafkaRecord]: ...
    def produce_many(
        self, cluster: Cluster, records: list[OutboundRecord], rate_per_sec: float
    ) -> list[Delivery]: ...
    def committed_offsets(
        self, cluster: Cluster, topic: str, partitions: set[int], groups: set[str]
    ) -> dict[str, dict[int, int]]: ...


class OffsetReader:
    def read_offset(self, cluster: Cluster, topic: str, partition: int, offset: int) -> KafkaRecord:
        coord = (partition, offset)
        return self.read_offsets(cluster, topic, [coord])[coord]

    def read_offsets(
        self, cluster: Cluster, topic: str, coords: Iterable[tuple[int, int]]
    ) -> dict[tuple[int, int], KafkaRecord]:
        wanted = set(coords)
        if not wanted:
            return {}
        ranges: ScanRanges = {}
        for partition, offset in wanted:
            start, end = ranges.get(partition, (offset, offset + 1))
            ranges[partition] = (min(start, offset), max(end, offset + 1))
        span = sum(end - start for start, end in ranges.values())
        scan = self.scan(cluster, topic, span, settings.DLQ_CONSOLE_SCAN_TIMEOUT_SEC, ranges)
        found = {
            (record.partition, record.offset): record
            for record in scan.records
            if (record.partition, record.offset) in wanted
        }
        if len(found) == len(wanted):
            return found
        if not scan.is_complete:
            raise DomainError("Kafka read timed out", status_code=504, code="kafka_read_timeout")
        raise DomainError("Message offset was not found", status_code=404, code="offset_not_found")


def build_client_config(cluster: Cluster) -> dict[str, Any]:
    config: dict[str, Any] = {
        "bootstrap.servers": cluster.bootstrap_servers,
        "security.protocol": cluster.security_protocol.lower(),
        "socket.timeout.ms": 8000,
        "api.version.request.timeout.ms": 8000,
    }
    if cluster.security_protocol in {Cluster.SecurityProtocol.SASL_PLAINTEXT, Cluster.SecurityProtocol.SASL_SSL}:
        if not cluster.sasl_mechanism:
            raise DomainError("SASL mechanism is required for this security protocol")
        config["sasl.mechanism"] = cluster.sasl_mechanism
        config["sasl.username"] = decrypt_secret(cluster.username_encrypted)
        config["sasl.password"] = decrypt_secret(cluster.password_encrypted)
    ca_pem = decrypt_secret(cluster.ssl_ca_encrypted)
    if ca_pem:
        config["ssl.ca.pem"] = ca_pem
    return config


class _RangeReader:
    def __init__(self, consumer: Consumer, topic: str, spans: dict[int, tuple[int, int]], completed: set[int]) -> None:
        self._consumer = consumer
        self._topic = topic
        self._spans = spans
        self._completed = completed
        self._pending = {partition for partition, (start, end) in spans.items() if start < end}
        completed.update(spans.keys() - self._pending)

    def stream(self, max_messages: int, timeout_sec: float) -> Iterator[KafkaRecord]:
        deadline = time.monotonic() + timeout_sec
        remaining = max_messages
        try:
            self._consumer.assign(
                [TopicPartition(self._topic, partition, self._spans[partition][0]) for partition in self._pending]
            )
            while self._pending and remaining > 0 and time.monotonic() < deadline:
                for message in self._consumer.consume(min(remaining, _POLL_BATCH), _POLL_TIMEOUT_SEC):
                    record = self._accept(message)
                    if record is not None:
                        remaining -= 1
                        yield record
        finally:
            self._consumer.close()

    def _accept(self, message: Message) -> KafkaRecord | None:
        partition = message.partition()
        if partition not in self._pending:
            return None
        error = message.error()
        if error is not None:
            if error.code() == KafkaError._PARTITION_EOF:
                self._finish(partition)
            return None
        end = self._spans[partition][1]
        if message.offset() + 1 >= end:
            self._finish(partition)
        return to_record(message) if message.offset() < end else None

    def _finish(self, partition: int) -> None:
        self._pending.discard(partition)
        self._completed.add(partition)
        self._consumer.pause([TopicPartition(self._topic, partition)])


class ConfluentKafkaGateway(OffsetReader):
    def ping(self, cluster: Cluster) -> dict[str, Any]:
        metadata = AdminClient(build_client_config(cluster)).list_topics(timeout=_METADATA_TIMEOUT_SEC)
        return {"broker_count": len(metadata.brokers), "topic_count": len(metadata.topics)}

    def list_topics(self, cluster: Cluster) -> list[str]:
        metadata = AdminClient(build_client_config(cluster)).list_topics(timeout=_METADATA_TIMEOUT_SEC)
        return sorted(name for name in metadata.topics if not name.startswith("__"))

    def partition_count(self, cluster: Cluster, topic: str) -> int:
        consumer = self._consumer(cluster)
        try:
            return len(self._partitions(consumer, topic))
        finally:
            consumer.close()

    def end_offsets(self, cluster: Cluster, topic: str) -> dict[int, int]:
        consumer = self._consumer(cluster)
        try:
            return {
                partition: self._watermarks(consumer, topic, partition)[1]
                for partition in self._partitions(consumer, topic)
            }
        finally:
            consumer.close()

    def scan(
        self,
        cluster: Cluster,
        topic: str,
        max_messages: int,
        timeout_sec: float,
        ranges: ScanRanges | None = None,
    ) -> TopicScan:
        consumer = self._consumer(cluster)
        try:
            available = self._partitions(consumer, topic)
            if not available:
                raise DomainError("Topic was not found on the cluster", status_code=404, code="topic_not_found")
            requested = {partition: (0, None) for partition in available} if ranges is None else ranges
            lows: dict[int, int] = {}
            spans: dict[int, tuple[int, int]] = {}
            for partition, (start, end) in requested.items():
                if partition not in available:
                    raise DomainError("Partition was not found", status_code=404, code="partition_not_found")
                low, high = self._watermarks(consumer, topic, partition)
                lows[partition] = low
                spans[partition] = (max(start, low), high if end is None else min(end, high))
        except Exception:
            consumer.close()
            raise
        completed: set[int] = set()
        reader = _RangeReader(consumer, topic, spans, completed)
        return TopicScan(reader.stream(max_messages, timeout_sec), lows, completed)

    def produce_many(self, cluster: Cluster, records: list[OutboundRecord], rate_per_sec: float) -> list[Delivery]:
        producer = Producer(
            {
                **build_client_config(cluster),
                "partitioner": "murmur2_random",
                "message.timeout.ms": _DELIVERY_TIMEOUT_MS,
            }
        )
        interval = 1.0 / max(rate_per_sec, 0.1)
        deliveries = [Delivery(error="FlushTimeout")] * len(records)

        def report(index: int):
            def on_delivery(error: KafkaError | None, message: Message) -> None:
                deliveries[index] = (
                    Delivery(error=error.name())
                    if error is not None
                    else Delivery(partition=message.partition(), offset=message.offset())
                )

            return on_delivery

        for index, record in enumerate(records):
            if index:
                time.sleep(interval)
            routing = {} if record.partition is None else {"partition": record.partition}
            try:
                producer.produce(
                    topic=record.topic,
                    key=record.key,
                    value=record.value,
                    headers=list(record.headers),
                    on_delivery=report(index),
                    **routing,
                )
            except (KafkaException, BufferError) as exc:
                deliveries[index] = Delivery(error=type(exc).__name__)
            producer.poll(0)
        producer.flush(_FLUSH_TIMEOUT_SEC)
        return deliveries

    def committed_offsets(
        self, cluster: Cluster, topic: str, partitions: set[int], groups: set[str]
    ) -> dict[str, dict[int, int]]:
        admin = AdminClient(build_client_config(cluster))
        try:
            names = groups or {
                group.group_id
                for group in admin.list_consumer_groups(request_timeout=_METADATA_TIMEOUT_SEC).result().valid
            }
        except KafkaException:
            return {}
        targets = [TopicPartition(topic, partition) for partition in partitions]
        futures = {
            name: admin.list_consumer_group_offsets(
                [ConsumerGroupTopicPartitions(name, targets)], request_timeout=_METADATA_TIMEOUT_SEC
            )[name]
            for name in sorted(names)[: settings.DLQ_CONSOLE_MAX_CONSUMER_GROUPS]
        }
        committed: dict[str, dict[int, int]] = {}
        for name, future in futures.items():
            try:
                positions = future.result().topic_partitions
            except KafkaException:
                continue
            offsets = {item.partition: item.offset for item in positions if item.offset >= 0}
            if offsets:
                committed[name] = offsets
        return committed

    @staticmethod
    def _partitions(consumer: Consumer, topic: str) -> set[int]:
        try:
            metadata = consumer.list_topics(topic, timeout=_METADATA_TIMEOUT_SEC).topics.get(topic)
        except KafkaException as exc:
            raise _unavailable() from exc
        return set() if metadata is None or metadata.error is not None else set(metadata.partitions)

    @staticmethod
    def _watermarks(consumer: Consumer, topic: str, partition: int) -> tuple[int, int]:
        try:
            return consumer.get_watermark_offsets(TopicPartition(topic, partition), timeout=_METADATA_TIMEOUT_SEC)
        except KafkaException as exc:
            raise _unavailable() from exc

    @staticmethod
    def _consumer(cluster: Cluster) -> Consumer:
        return Consumer(
            {
                **build_client_config(cluster),
                "group.id": "dlq-console-readonly",
                "enable.auto.commit": False,
                "enable.auto.offset.store": False,
                "enable.partition.eof": True,
                "auto.offset.reset": "earliest",
                "isolation.level": "read_committed",
            }
        )


def _unavailable() -> DomainError:
    return DomainError("Unable to read from the Kafka cluster", status_code=502, code="kafka_unavailable")


def to_record(message: Message) -> KafkaRecord:
    return KafkaRecord(
        topic=message.topic(),
        partition=message.partition(),
        offset=message.offset(),
        timestamp=message.timestamp()[1],
        key=message.key(),
        value=message.value(),
        headers=tuple(message.headers() or ()),
    )


_gateway: KafkaGateway | None = None


def get_gateway() -> KafkaGateway:
    global _gateway
    if _gateway is None:
        _gateway = ConfluentKafkaGateway()
    return _gateway


def set_gateway(gateway: KafkaGateway | None) -> None:
    global _gateway
    _gateway = gateway
