from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from typing import Any

from django.conf import settings

from apps.clusters.factory import kafka_gateway_factory
from apps.clusters.models import Cluster
from apps.clusters.records import KafkaRecord, OutboundRecord
from apps.common.exceptions import DomainError
from apps.common.validators import validate_topic_name
from apps.common.wire import HeaderIndex, RawHeaders, decode_headers, display_text, payload_format
from apps.licensing.service import remaining_replays_today
from apps.replay.header_policy import HeaderPolicy, source_id, tracing_headers
from apps.replay.newer_state import NOT_CHECKED, NewerState, RecordSource, find_newer_state
from apps.replay.repository import Coord, replay_repository
from apps.triage.grouping import ExceptionIdentity, identify_exception
from apps.triage.models import MessageRepair
from apps.triage.repository import repair_repository
from apps.triage.service import _cluster, _require_active_topic
from apps.triage.status import payload_kind

_MAX_REASON_CHARS = 500


@dataclass(frozen=True, slots=True)
class ReplayRequest:
    cluster_id: int
    topic: str
    coords: list[Coord]
    target_topic: str | None = None
    force: bool = False
    force_reason: str = ""
    keep_dlq_headers: bool = False
    canary: bool = False


@dataclass(slots=True)
class PlannedReplay:
    partition: int
    offset: int
    outbound: OutboundRecord
    routing_note: str
    headers_removed: list[str]
    retry_count: int
    consumer_group: str
    duplicate: bool
    repaired: bool
    newer: NewerState
    reason: str = ""

    @property
    def coord(self) -> Coord:
        return self.partition, self.offset

    @property
    def allowed(self) -> bool:
        return not self.reason

    @property
    def overrides_guard(self) -> bool:
        return self.allowed and (self.duplicate or self.newer.exists)

    def to_dict(self) -> dict[str, Any]:
        return {
            "partition": self.partition,
            "offset": self.offset,
            "target_topic": self.outbound.topic,
            "target_partition": self.outbound.partition,
            "routing_note": self.routing_note,
            "headers_removed": self.headers_removed,
            "key": display_text(self.outbound.key),
            "payload_format": payload_format(self.outbound.value).to_dict(),
            "retry_count": self.retry_count,
            "duplicate": self.duplicate,
            "newer_state": self.newer.status,
            "newer_state_detail": self.newer.detail,
            "newer_offset": self.newer.offset,
            "allowed": self.allowed,
            "reason": self.reason,
            "repaired": self.repaired,
        }


@dataclass(slots=True)
class ReplayPlan:
    cluster: Cluster
    items: list[PlannedReplay]
    remaining_today: int

    @property
    def allowed(self) -> list[PlannedReplay]:
        return [item for item in self.items if item.allowed]

    @property
    def blocked(self) -> list[PlannedReplay]:
        return [item for item in self.items if not item.allowed]


def _retry_count(headers: RawHeaders) -> int:
    raw = HeaderIndex(headers).text(settings.DLQ_CONSOLE_RETRY_HEADER.lower())
    return int(raw) if raw.isdecimal() and len(raw) <= 9 else 0


def _route(target: str, identity: ExceptionIdentity, partition_count: Callable[[str], int]) -> tuple[int | None, str]:
    if target != identity.original_topic:
        return None, "different_topic"
    if identity.original_partition is None:
        return None, "original_partition_unknown"
    count = partition_count(target)
    if count == 0:
        return None, "target_topic_missing"
    if identity.original_partition >= count:
        return None, "original_partition_missing"
    return identity.original_partition, ""


def _newer_source(outbound: OutboundRecord, identity: ExceptionIdentity) -> RecordSource | None:
    if outbound.key is None or outbound.partition is None or identity.original_offset is None:
        return None
    return outbound.topic, outbound.partition, identity.original_offset, outbound.key


def _block_reason(item: PlannedReplay, force: bool) -> str:
    if payload_kind(item.outbound.value) != "value":
        return "invalid_payload"
    if force:
        return ""
    if item.duplicate:
        return "already_replayed"
    return "newer_state_exists" if item.newer.exists else ""


class ReplayPlanner:
    def __init__(self, request: ReplayRequest) -> None:
        self._request = request
        self._cluster = _cluster(request.cluster_id)
        _require_active_topic(self._cluster, request.topic)
        if request.force and not request.force_reason.strip():
            raise DomainError("A confirmation reason is required to force replay")
        if len(request.force_reason) > _MAX_REASON_CHARS:
            raise DomainError(f"Force reason cannot exceed {_MAX_REASON_CHARS} characters")
        self._policy = HeaderPolicy.build(self._cluster.strip_headers, request.keep_dlq_headers)
        self._gateway = kafka_gateway_factory.create()
        self._partition_count = cache(lambda topic: self._gateway.partition_count(self._cluster, topic))

    def build(self) -> ReplayPlan:
        request = self._request
        originals = self._gateway.read_offsets(self._cluster, request.topic, request.coords)
        replayed = replay_repository.successful_coords(self._cluster, request.topic, request.coords)
        repairs = repair_repository.for_coords(self._cluster, request.topic, request.coords)
        sources: dict[Coord, RecordSource] = {}
        items = []
        for coord in request.coords:
            identity = identify_exception(originals[coord].headers)
            item = self._plan_item(originals[coord], identity, repairs.get(coord), coord in replayed)
            source = _newer_source(item.outbound, identity)
            if source is not None:
                sources[coord] = source
            items.append(item)
        states = find_newer_state(self._cluster, set(sources.values()))
        remaining = remaining_replays_today()
        self._apply_guards(items, {coord: states[source] for coord, source in sources.items()}, remaining)
        return ReplayPlan(self._cluster, items, remaining)

    def _apply_guards(self, items: list[PlannedReplay], states: dict[Coord, NewerState], remaining: int) -> None:
        allowed = 0
        for item in items:
            item.newer = states.get(item.coord, NOT_CHECKED)
            item.reason = _block_reason(item, self._request.force)
            if item.allowed and allowed >= remaining:
                item.reason = "daily_limit_exceeded"
            allowed += item.allowed

    def _plan_item(
        self, original: KafkaRecord, identity: ExceptionIdentity, repair: MessageRepair | None, duplicate: bool
    ) -> PlannedReplay:
        value, headers = original.value, original.headers
        if repair is not None and payload_format(original.value).editable:
            value, headers = repair.repaired_payload.encode("utf-8"), decode_headers(repair.repaired_headers)
        target = validate_topic_name(self._request.target_topic or identity.original_topic)
        partition, note = _route(target, identity, self._partition_count)
        kept, removed = self._policy.apply(headers)
        retry_count = _retry_count(headers) + 1
        source = source_id(self._request.topic, original.partition, original.offset)
        return PlannedReplay(
            partition=original.partition,
            offset=original.offset,
            outbound=OutboundRecord(
                topic=target,
                partition=partition,
                key=original.key,
                value=value,
                headers=kept + tracing_headers(source, retry_count),
            ),
            routing_note=note,
            headers_removed=removed,
            retry_count=retry_count,
            consumer_group=identity.consumer_group[:255],
            duplicate=duplicate,
            repaired=repair is not None,
            newer=NOT_CHECKED,
        )
