from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from apps.common.wire import HeaderIndex, RawHeaders

_SPRING_GROUP_HEADER = "kafka_dlt-original-consumer-group"


@dataclass(frozen=True)
class ExceptionIdentity:
    source: str
    exception_type: str
    cause: str
    message: str
    original_topic: str
    original_partition: int | None
    original_offset: int | None
    original_timestamp: int | None = None
    consumer_group: str = ""

    @property
    def group_key(self) -> str:
        cause = self.cause or self.message[:80]
        return f"{self.exception_type}|{cause}"


class GroupingStrategy(Protocol):
    def extract(self, headers: HeaderIndex) -> ExceptionIdentity | None: ...


@dataclass(frozen=True)
class SpringGrouping:
    source: str
    prefix: str

    def extract(self, headers: HeaderIndex) -> ExceptionIdentity | None:
        exception_type = headers.text(f"{self.prefix}exception-fqcn")
        if not exception_type:
            return None
        return ExceptionIdentity(
            source=self.source,
            exception_type=exception_type,
            cause=headers.text(f"{self.prefix}exception-cause-fqcn"),
            message=headers.text(f"{self.prefix}exception-message"),
            original_topic=headers.origin_text(f"{self.prefix}original-topic"),
            original_partition=headers.origin_integer(f"{self.prefix}original-partition"),
            original_offset=headers.origin_integer(f"{self.prefix}original-offset"),
            original_timestamp=headers.origin_integer(f"{self.prefix}original-timestamp"),
            consumer_group=headers.text(f"{self.prefix}original-consumer-group", _SPRING_GROUP_HEADER),
        )


class KafkaConnectGrouping:
    def extract(self, headers: HeaderIndex) -> ExceptionIdentity | None:
        exception_type = headers.text(
            "__connect.errors.exception.class.name",
            "connect.errors.exception.class.name",
        )
        if not exception_type:
            return None
        return ExceptionIdentity(
            source="kafka-connect",
            exception_type=exception_type,
            cause=headers.text("__connect.errors.class.name"),
            message=headers.text("__connect.errors.exception.message"),
            original_topic=headers.origin_text("__connect.errors.topic"),
            original_partition=headers.origin_integer("__connect.errors.partition"),
            original_offset=headers.origin_integer("__connect.errors.offset"),
        )


class GenericHeaderGrouping:
    TYPE_HEADERS = (
        "exception",
        "exception_class",
        "error_class",
        "x-exception",
        "x-error-class",
        "dlq-exception",
    )
    MESSAGE_HEADERS = (
        "exception_message",
        "error_message",
        "x-exception-message",
        "x-error-message",
        "error",
    )

    def extract(self, headers: HeaderIndex) -> ExceptionIdentity | None:
        exception_type = headers.text(*self.TYPE_HEADERS)
        message = headers.text(*self.MESSAGE_HEADERS)
        if not exception_type and not message:
            return None
        return ExceptionIdentity(
            source="generic",
            exception_type=exception_type or "GenericError",
            cause="",
            message=message,
            original_topic=headers.origin_text("original_topic", "x-original-topic"),
            original_partition=headers.origin_integer("original_partition", "x-original-partition"),
            original_offset=headers.origin_integer("original_offset", "x-original-offset"),
        )


FALLBACK_IDENTITY = ExceptionIdentity(
    source="fallback",
    exception_type="UnknownError",
    cause="",
    message="No exception headers found",
    original_topic="",
    original_partition=None,
    original_offset=None,
)

STRATEGIES: tuple[GroupingStrategy, ...] = (
    SpringGrouping(source="spring-kafka", prefix="kafka_dlt-"),
    SpringGrouping(source="spring-retryable-topic", prefix="kafka_"),
    KafkaConnectGrouping(),
    GenericHeaderGrouping(),
)


def identify_exception(headers: RawHeaders) -> ExceptionIdentity:
    index = HeaderIndex(headers)
    return next(
        (identity for strategy in STRATEGIES if (identity := strategy.extract(index)) is not None),
        FALLBACK_IDENTITY,
    )
