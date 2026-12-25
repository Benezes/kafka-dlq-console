from __future__ import annotations

import heapq
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.utils import timezone

from apps.clusters.factory import kafka_gateway_factory
from apps.clusters.models import Cluster
from apps.clusters.records import KafkaRecord
from apps.common.exceptions import DomainError
from apps.common.wire import display_payload, encode_headers, payload_format
from apps.triage.grouping import identify_exception
from apps.triage.json_ops import Operation, OperationError, apply_operations, parse_document, render_document
from apps.triage.models import MessageRepair
from apps.triage.repository import Coord, repair_repository
from apps.triage.service import _cluster, _require_active_topic, open_topic_scan

_SAMPLE_COUNT = 3


@dataclass(frozen=True, slots=True)
class RepairOutcome:
    record: KafkaRecord
    repair: MessageRepair | None
    before: str = ""
    after: str = ""
    reason: str = ""

    @property
    def coord(self) -> dict[str, int]:
        return {"partition": self.record.partition, "offset": self.record.offset}

    @property
    def is_affected(self) -> bool:
        return not self.reason and self.before != self.after


def _transform(record: KafkaRecord, repair: MessageRepair | None, operations: tuple[Operation, ...]) -> tuple[str, str]:
    if repair is None and record.value is None:
        raise OperationError("tombstone")
    if not payload_format(record.value).editable:
        raise OperationError("binary_payload")
    document = parse_document(repair.repaired_payload if repair else display_payload(record.value))
    before = render_document(document)
    apply_operations(document, operations)
    after = render_document(document)
    if len(after.encode("utf-8")) > settings.DLQ_CONSOLE_MAX_PAYLOAD_BYTES:
        raise OperationError("payload_too_large")
    return before, after


def _evaluate(
    cluster: Cluster, topic: str, records: list[KafkaRecord], operations: tuple[Operation, ...]
) -> Iterator[RepairOutcome]:
    repairs = repair_repository.for_coords(cluster, topic, [(row.partition, row.offset) for row in records])
    for record in records:
        repair = repairs.get((record.partition, record.offset))
        try:
            before, after = _transform(record, repair, operations)
        except UnicodeEncodeError:
            yield RepairOutcome(record, repair, reason="invalid_json")
        except OperationError as exc:
            yield RepairOutcome(record, repair, reason=str(exc))
        else:
            yield RepairOutcome(record, repair, before, after)


def _group_records(cluster: Cluster, topic: str, group_key: str) -> tuple[list[KafkaRecord], int]:
    total = 0

    def members() -> Iterator[KafkaRecord]:
        nonlocal total
        for record in open_topic_scan(cluster, topic).records:
            if identify_exception(record.headers).group_key == group_key:
                total += 1
                yield record

    records = heapq.nsmallest(
        settings.DLQ_CONSOLE_MAX_GROUP_REPAIR, members(), key=lambda row: (row.partition, row.offset)
    )
    return records, total


def preview_group_repair(
    cluster_id: int, topic: str, group_key: str, operations: tuple[Operation, ...]
) -> dict[str, Any]:
    cluster = _cluster(cluster_id)
    _require_active_topic(cluster, topic)
    records, total = _group_records(cluster, topic, group_key)
    if not records:
        raise DomainError("Exception group was not found", status_code=404, code="group_not_found")
    outcomes = list(_evaluate(cluster, topic, records, operations))
    affected = [outcome for outcome in outcomes if outcome.is_affected]
    reasons = Counter(outcome.reason for outcome in outcomes if outcome.reason)
    invalid = sum(reasons.values())
    return {
        "group_count": total,
        "examined": len(records),
        "affected": len(affected),
        "valid": len(records) - invalid,
        "invalid": invalid,
        "invalid_reasons": [{"reason": reason, "count": count} for reason, count in reasons.most_common()],
        "items": [outcome.coord for outcome in affected],
        "samples": [
            {
                **outcome.coord,
                "before": render_document(parse_document(outcome.before), indent=2),
                "after": render_document(parse_document(outcome.after), indent=2),
            }
            for outcome in affected[:_SAMPLE_COUNT]
        ],
    }


def _to_repair(cluster: Cluster, topic: str, actor: str, outcome: RepairOutcome) -> MessageRepair:
    original_headers = encode_headers(outcome.record.headers)
    return MessageRepair(
        cluster=cluster,
        dlq_topic=topic,
        partition=outcome.record.partition,
        offset=outcome.record.offset,
        original_payload=display_payload(outcome.record.value),
        original_headers=original_headers,
        repaired_payload=outcome.after,
        repaired_headers=outcome.repair.repaired_headers if outcome.repair else original_headers,
        actor=actor,
        updated_at=timezone.now(),
    )


def apply_group_repair(
    actor: str, cluster_id: int, topic: str, coords: list[Coord], operations: tuple[Operation, ...]
) -> dict[str, int]:
    cluster = _cluster(cluster_id)
    _require_active_topic(cluster, topic)
    records = kafka_gateway_factory.create().read_offsets(cluster, topic, coords)
    outcomes = list(_evaluate(cluster, topic, [records[coord] for coord in coords], operations))
    repairs = [_to_repair(cluster, topic, actor, outcome) for outcome in outcomes if outcome.is_affected]
    repair_repository.save_all(repairs)
    return {
        "repaired": len(repairs),
        "unchanged": sum(1 for outcome in outcomes if not outcome.reason and not outcome.is_affected),
        "invalid": sum(1 for outcome in outcomes if outcome.reason),
    }
