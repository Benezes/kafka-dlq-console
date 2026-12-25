from __future__ import annotations

from typing import Any
from uuid import UUID

from django.conf import settings

from apps.clusters.factory import kafka_gateway_factory
from apps.common.wire import HeaderIndex
from apps.replay.header_policy import REPLAYED_FROM_HEADER, source_id
from apps.replay.models import ReplayBatch, ReplayRecord
from apps.replay.repository import replay_repository
from apps.triage.grouping import identify_exception

GroupOffsets = dict[str, dict[int, int]]


def _find_returned(batch: ReplayBatch, records: list[ReplayRecord]) -> tuple[dict[int, dict[str, int]], bool]:
    by_source = {source_id(batch.dlq_topic, row.partition, row.offset): row.pk for row in records}
    by_target = {(row.target_topic, row.target_partition, row.target_offset): row.pk for row in records}
    gateway = kafka_gateway_factory.create()
    ranges = {
        partition: (batch.dlq_end_offsets.get(str(partition), 0), None)
        for partition in range(gateway.partition_count(batch.cluster, batch.dlq_topic))
    }
    scan = gateway.scan(
        batch.cluster,
        batch.dlq_topic,
        settings.DLQ_CONSOLE_MAX_SCAN_MESSAGES,
        settings.DLQ_CONSOLE_SCAN_TIMEOUT_SEC,
        ranges,
    )
    returned: dict[int, dict[str, int]] = {}
    for message in scan.records:
        match = by_source.get(HeaderIndex(message.headers).text(REPLAYED_FROM_HEADER))
        if match is None:
            identity = identify_exception(message.headers)
            match = by_target.get((identity.original_topic, identity.original_partition, identity.original_offset))
        if match is not None:
            returned.setdefault(match, {"partition": message.partition, "offset": message.offset})
    return returned, scan.is_complete


def _committed_by_topic(batch: ReplayBatch, records: list[ReplayRecord]) -> dict[str, GroupOffsets]:
    gateway = kafka_gateway_factory.create()
    by_topic: dict[str, list[ReplayRecord]] = {}
    for row in records:
        by_topic.setdefault(row.target_topic, []).append(row)
    committed = {}
    for topic, rows in by_topic.items():
        groups = {row.consumer_group for row in rows}
        committed[topic] = gateway.committed_offsets(
            batch.cluster,
            topic,
            {row.target_partition for row in rows},
            set() if "" in groups else groups,
        )
    return committed


def _is_processed(row: ReplayRecord, groups: GroupOffsets) -> bool | None:
    relevant = {row.consumer_group: groups[row.consumer_group]} if row.consumer_group in groups else groups
    positions = [offsets[row.target_partition] for offsets in relevant.values() if row.target_partition in offsets]
    if not positions:
        return None
    return min(positions) > row.target_offset


def verify_batch(batch_id: UUID) -> dict[str, Any]:
    batch = replay_repository.get_batch(batch_id)
    records = replay_repository.batch_successes(batch)
    returned, scan_complete = _find_returned(batch, records)
    committed = _committed_by_topic(batch, records)
    states = [_is_processed(row, committed[row.target_topic]) for row in records if row.pk not in returned]
    return {
        "batch_id": str(batch.id),
        "cluster_id": batch.cluster_id,
        "dlq_topic": batch.dlq_topic,
        "replayed": len(records),
        "processed": states.count(True),
        "pending": states.count(False),
        "unknown": states.count(None),
        "returned": len(returned),
        "returned_items": list(returned.values()),
        "consumer_groups": sorted({name for groups in committed.values() for name in groups}),
        "scan_complete": scan_complete,
    }
