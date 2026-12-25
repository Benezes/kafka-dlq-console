from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from django.conf import settings

from apps.common.wire import RawHeaders

DLQ_HEADER_PATTERNS = (
    "kafka_dlt-*",
    "kafka_exception-*",
    "kafka_original-*",
    "__connect.errors.*",
    "retry_topic-*",
)
REPLAYED_FROM_HEADER = "x-dlq-replayed-from"


@dataclass(frozen=True, slots=True)
class HeaderPolicy:
    names: frozenset[str]
    prefixes: tuple[str, ...]

    @classmethod
    def build(cls, extra_patterns: Iterable[str], keep_dlq_headers: bool) -> HeaderPolicy:
        patterns = [*extra_patterns, *(() if keep_dlq_headers else DLQ_HEADER_PATTERNS)]
        return cls(
            names=frozenset(pattern.lower() for pattern in patterns if not pattern.endswith("*")),
            prefixes=tuple(pattern[:-1].lower() for pattern in patterns if pattern.endswith("*")),
        )

    def _strips(self, name: str) -> bool:
        lowered = name.lower()
        return lowered in self.names or lowered.startswith(self.prefixes)

    def apply(self, headers: RawHeaders) -> tuple[RawHeaders, list[str]]:
        tracing = {settings.DLQ_CONSOLE_RETRY_HEADER.lower(), REPLAYED_FROM_HEADER}
        carried = [header for header in headers if header[0].lower() not in tracing]
        removed = [name for name, _ in carried if self._strips(name)]
        kept = tuple(header for header in carried if not self._strips(header[0]))
        return kept, removed


def tracing_headers(source: str, retry_count: int) -> RawHeaders:
    return (
        (settings.DLQ_CONSOLE_RETRY_HEADER, str(retry_count).encode()),
        (REPLAYED_FROM_HEADER, source.encode()),
    )


def source_id(topic: str, partition: int, offset: int) -> str:
    return f"{topic}:{partition}:{offset}"
