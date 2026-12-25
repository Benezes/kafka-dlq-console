from __future__ import annotations

from typing import Any

from django.conf import settings

from apps.clusters.factory import kafka_gateway_factory
from apps.clusters.records import Delivery
from apps.common.exceptions import DomainError
from apps.licensing.service import enforce_replay_limit
from apps.replay.models import ReplayBatch, ReplayRecord
from apps.replay.planner import PlannedReplay, ReplayPlan, ReplayPlanner, ReplayRequest
from apps.replay.repository import Coord, replay_repository


def preview_replay(request: ReplayRequest) -> dict[str, Any]:
    plan = ReplayPlanner(request).build()
    return {
        "dry_run": True,
        "blocked": len(plan.blocked),
        "allowed": len(plan.allowed),
        "remaining_today": plan.remaining_today,
        "items": [item.to_dict() for item in plan.items],
    }


def _blocked_error(message: str, code: str, items: list[PlannedReplay]) -> DomainError:
    return DomainError(
        message,
        status_code=409,
        code=code,
        details={
            "items": [
                {
                    "partition": item.partition,
                    "offset": item.offset,
                    "reason": item.reason,
                    "newer_offset": item.newer.offset,
                }
                for item in items
            ]
        },
    )


def _select_items(plan: ReplayPlan, canary: bool) -> list[PlannedReplay]:
    allowed = plan.allowed
    if allowed:
        return allowed[:1] if canary else allowed
    if all(item.reason == "daily_limit_exceeded" for item in plan.items):
        enforce_replay_limit(1)
    raise _blocked_error("No selected messages can be replayed.", "replay_blocked", plan.items)


def _own_claim(plan: ReplayPlan, request: ReplayRequest, item: PlannedReplay) -> bool:
    claim = (plan.cluster, request.topic, item.partition, item.offset)
    if replay_repository.try_claim(*claim):
        return True
    return request.force and not item.duplicate and replay_repository.reclaim_abandoned(*claim)


def _claim(plan: ReplayPlan, request: ReplayRequest, items: list[PlannedReplay]) -> tuple[list[PlannedReplay], set[Coord]]:
    selected = []
    owned = set()
    for item in items:
        if _own_claim(plan, request, item):
            owned.add(item.coord)
        elif not item.duplicate:
            item.reason = "already_replayed"
            continue
        selected.append(item)
    return selected, owned


def _outcome(item: PlannedReplay, status: str, delivery: Delivery) -> dict[str, Any]:
    return {
        "partition": item.partition,
        "offset": item.offset,
        "target_topic": item.outbound.topic,
        "target_partition": delivery.partition,
        "target_offset": delivery.offset,
        "status": status,
        "retry_count": item.retry_count,
        "headers_removed": len(item.headers_removed),
        "newer_offset": item.newer.offset,
        "error": delivery.error,
    }


def _record_delivery(
    batch: ReplayBatch, request: ReplayRequest, item: PlannedReplay, delivery: Delivery, owned: bool
) -> dict[str, Any]:
    status = ReplayRecord.Status.FAILED if delivery.error else ReplayRecord.Status.SUCCESS
    if delivery.error and owned:
        replay_repository.release_claim(batch.cluster, request.topic, item.partition, item.offset)
    replay_repository.record(
        cluster=batch.cluster,
        batch=batch,
        dlq_topic=request.topic,
        partition=item.partition,
        offset=item.offset,
        target_topic=item.outbound.topic,
        target_partition=delivery.partition,
        target_offset=delivery.offset,
        consumer_group=item.consumer_group,
        actor=batch.actor,
        status=status,
        forced=item.overrides_guard,
        force_reason=request.force_reason if item.overrides_guard else "",
        retry_count=item.retry_count,
        error=delivery.error,
        dry_run=False,
    )
    return _outcome(item, status, delivery)


def execute_replay(actor: str, request: ReplayRequest) -> dict[str, Any]:
    plan = ReplayPlanner(request).build()
    items = _select_items(plan, request.canary)
    enforce_replay_limit(len(items))
    gateway = kafka_gateway_factory.create()
    end_offsets = gateway.end_offsets(plan.cluster, request.topic)
    selected, owned = _claim(plan, request, items)
    if not selected:
        raise _blocked_error(
            "All selected messages were already replayed. Provide force=true and a reason to override.",
            "duplicate_replay",
            plan.blocked,
        )
    batch = replay_repository.create_batch(
        cluster=plan.cluster,
        dlq_topic=request.topic,
        actor=actor,
        is_canary=request.canary,
        dlq_end_offsets={str(partition): offset for partition, offset in end_offsets.items()},
    )
    deliveries = gateway.produce_many(
        plan.cluster,
        [item.outbound for item in selected],
        settings.DLQ_CONSOLE_REPLAY_RATE_PER_SEC,
    )
    results = [
        _record_delivery(batch, request, item, delivery, item.coord in owned)
        for item, delivery in zip(selected, deliveries, strict=True)
    ]
    considered = items if request.canary else plan.items
    skipped = [
        _outcome(item, ReplayRecord.Status.SKIPPED, Delivery(error=item.reason))
        for item in considered
        if not item.allowed
    ]
    failed = sum(1 for row in results if row["status"] == ReplayRecord.Status.FAILED)
    return {
        "dry_run": False,
        "batch_id": str(batch.id),
        "canary": request.canary,
        "replayed": len(results) - failed,
        "failed": failed,
        "skipped": len(skipped),
        "items": results + skipped,
    }
