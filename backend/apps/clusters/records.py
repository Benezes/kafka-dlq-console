from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

from apps.common.wire import RawHeaders


@dataclass(frozen=True, slots=True)
class KafkaRecord:
    topic: str
    partition: int
    offset: int
    timestamp: int
    key: bytes | None
    value: bytes | None
    headers: RawHeaders = ()


@dataclass(frozen=True, slots=True)
class OutboundRecord:
    topic: str
    partition: int | None
    key: bytes | None
    value: bytes | None
    headers: RawHeaders


@dataclass(frozen=True, slots=True)
class Delivery:
    error: str = ""
    partition: int | None = None
    offset: int | None = None


@dataclass(slots=True)
class TopicScan:
    records: Iterator[KafkaRecord]
    lows: dict[int, int] = field(default_factory=dict)
    completed: set[int] = field(default_factory=set)

    @property
    def is_complete(self) -> bool:
        return self.completed.issuperset(self.lows)
