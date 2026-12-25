from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass

from django.conf import settings

from apps.clusters.factory import kafka_gateway_factory
from apps.clusters.models import Cluster
from apps.common.exceptions import DomainError

RecordSource = tuple[str, int, int, bytes]


@dataclass(frozen=True, slots=True)
class NewerState:
    status: str
    offset: int | None = None
    detail: str = ""

    @property
    def exists(self) -> bool:
        return self.status == "newer"


NOT_CHECKED = NewerState("not_checked")


class _TopicLookup:
    def __init__(self, sources: list[RecordSource]) -> None:
        self._sources = sources
        self._keys = {(partition, key) for _, partition, _, key in sources}
        self._newest: dict[tuple[int, bytes], int] = {}
        self._lows: dict[int, int] = {}
        self._completed: set[int] = set()
        self._failed = False

    def run(self, cluster: Cluster, topic: str, max_messages: int, timeout_sec: float) -> int:
        starts: dict[int, int] = {}
        for _, partition, offset, _ in self._sources:
            starts[partition] = min(starts.get(partition, offset), offset)
        ranges = {partition: (offset + 1, None) for partition, offset in starts.items()}
        scanned = 0
        try:
            scan = kafka_gateway_factory.create().scan(cluster, topic, max_messages, timeout_sec, ranges)
        except DomainError:
            self._failed = True
            return scanned
        for record in scan.records:
            scanned += 1
            identity = (record.partition, record.key)
            if identity in self._keys:
                self._newest[identity] = max(record.offset, self._newest.get(identity, -1))
        self._lows, self._completed = scan.lows, scan.completed
        return scanned

    def resolve(self, source: RecordSource) -> NewerState:
        _, partition, offset, key = source
        newest = self._newest.get((partition, key), -1)
        if newest > offset:
            return NewerState("newer", offset=newest)
        if self._failed:
            return NewerState("unknown", detail="source_unavailable")
        if self._lows[partition] > offset:
            return NewerState("unknown", detail="retention_passed")
        if partition not in self._completed:
            return NewerState("unknown", detail="scan_limit_reached")
        return NewerState("clear")


def find_newer_state(cluster: Cluster, sources: set[RecordSource]) -> dict[RecordSource, NewerState]:
    by_topic: dict[str, list[RecordSource]] = defaultdict(list)
    for source in sources:
        by_topic[source[0]].append(source)
    deadline = time.monotonic() + settings.DLQ_CONSOLE_NEWER_STATE_TIMEOUT_SEC
    budget = settings.DLQ_CONSOLE_NEWER_STATE_MAX_MESSAGES
    states: dict[RecordSource, NewerState] = {}
    for topic, topic_sources in by_topic.items():
        lookup = _TopicLookup(topic_sources)
        budget -= lookup.run(cluster, topic, budget, max(deadline - time.monotonic(), 0))
        states.update((source, lookup.resolve(source)) for source in topic_sources)
    return states
