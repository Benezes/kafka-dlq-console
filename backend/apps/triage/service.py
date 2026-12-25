from __future__ import annotations

import json
from collections import defaultdict
from operator import itemgetter
from typing import Any

from django.conf import settings

from apps.clusters.factory import kafka_gateway_factory
from apps.clusters.models import Cluster, DlqTopic
from apps.clusters.records import TopicScan
from apps.clusters.repository import cluster_repository, dlq_topic_repository
from apps.common.exceptions import DomainError
from apps.common.validators import try_parse_json, validate_payload_size, validate_topic_name
from apps.common.wire import (
    decode_headers,
    describe_headers,
    display_payload,
    display_text,
    encode_headers,
    payload_format,
)
from apps.replay.repository import replay_repository
from apps.triage.grouping import identify_exception
from apps.triage.models import MessageRepair
from apps.triage.repository import repair_repository
from apps.triage.status import message_status, payload_kind

_by_position = itemgetter("partition", "offset")


def _cluster(cluster_id: int) -> Cluster:
    return cluster_repository.get(cluster_id)


def _require_active_topic(cluster: Cluster, topic: str) -> DlqTopic:
    topic = validate_topic_name(topic)
    record = dlq_topic_repository.get_registered(cluster, topic)
    if not record.is_active:
        raise DomainError("DLQ topic is not active", code="topic_inactive")
    return record


def format_payload(payload: str) -> dict[str, Any]:
    parsed = try_parse_json(payload)
    if parsed is not None:
        return {"kind": "json", "formatted": json.dumps(parsed, indent=2, ensure_ascii=False), "parsed": parsed}
    return {"kind": "text", "formatted": payload, "parsed": None}


def open_topic_scan(cluster: Cluster, topic: str) -> TopicScan:
    return kafka_gateway_factory.create().scan(
        cluster, topic, settings.DLQ_CONSOLE_MAX_SCAN_MESSAGES, settings.DLQ_CONSOLE_SCAN_TIMEOUT_SEC
    )


def _page_groups(
    ordered: list[dict[str, Any]],
    grouped: dict[str, list[dict[str, Any]]],
    start: int,
    size: int,
) -> list[dict[str, Any]]:
    page = []
    position = 0
    for group in ordered:
        first, last = max(start - position, 0), min(start + size - position, group["count"])
        if first < last:
            messages = sorted(grouped[group["group_key"]], key=_by_position)
            page.append({**group, "messages": messages[first:last]})
        position += group["count"]
        if position >= start + size:
            break
    return page


def scan_topic(cluster_id: int, topic: str, page: int = 1, page_size: int | None = None) -> dict[str, Any]:
    cluster = _cluster(cluster_id)
    _require_active_topic(cluster, topic)
    size = page_size or settings.DLQ_CONSOLE_SCAN_PAGE_SIZE
    groups: dict[str, dict[str, Any]] = {}
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in open_topic_scan(cluster, topic).records:
        identity = identify_exception(record.headers)
        group = groups.setdefault(
            identity.group_key,
            {
                "group_key": identity.group_key,
                "source": identity.source,
                "exception_type": identity.exception_type,
                "cause": identity.cause,
                "message": identity.message,
                "count": 0,
            },
        )
        group["count"] += 1
        grouped[identity.group_key].append(
            {
                "partition": record.partition,
                "offset": record.offset,
                "timestamp": record.timestamp,
                "key": display_text(record.key),
                "original_topic": identity.original_topic,
                "original_partition": identity.original_partition,
                "original_offset": identity.original_offset,
                "payload_kind": payload_kind(record.value),
                "payload_format": payload_format(record.value).to_dict(),
            }
        )
    ordered = sorted(groups.values(), key=lambda item: (-item["count"], item["exception_type"]))
    message_count = sum(group["count"] for group in ordered)
    page_count = max((message_count + size - 1) // size, 1)
    current = min(max(page, 1), page_count)
    page_groups = _page_groups(ordered, grouped, (current - 1) * size, size)
    replayed_at = replay_repository.latest_success_at(cluster, topic)
    repaired_at = repair_repository.updated_at(cluster, topic)
    for group in page_groups:
        for item in group["messages"]:
            coord = _by_position(item)
            item["replayed"] = coord in replayed_at
            item["repaired"] = coord in repaired_at
            item["status"] = message_status(repaired_at.get(coord), replayed_at.get(coord))
    return {
        "cluster_id": cluster.id,
        "topic": topic,
        "message_count": message_count,
        "group_count": len(ordered),
        "page": current,
        "page_size": size,
        "page_count": page_count,
        "groups": page_groups,
    }


def inspect_message(cluster_id: int, topic: str, partition: int, offset: int) -> dict[str, Any]:
    cluster = _cluster(cluster_id)
    _require_active_topic(cluster, topic)
    coord = (partition, offset)
    original = kafka_gateway_factory.create().read_offset(cluster, topic, partition, offset)
    identity = identify_exception(original.headers)
    repair = repair_repository.for_coords(cluster, topic, [coord]).get(coord)
    replayed_at = replay_repository.latest_success_at(cluster, topic).get(coord)
    value_format = payload_format(original.value)
    payload = display_payload(original.value)
    headers = describe_headers(original.headers)
    working_payload = repair.repaired_payload if repair else payload
    return {
        "cluster_id": cluster.id,
        "topic": topic,
        "partition": partition,
        "offset": offset,
        "timestamp": original.timestamp,
        "key": display_text(original.key),
        "headers": headers,
        "payload": payload,
        "payload_format": value_format.to_dict(),
        "payload_bytes": len(original.value or b""),
        "editable": value_format.editable,
        "formatted": format_payload(payload),
        "exception": {
            "source": identity.source,
            "exception_type": identity.exception_type,
            "cause": identity.cause,
            "message": identity.message,
            "original_topic": identity.original_topic,
            "original_partition": identity.original_partition,
            "original_offset": identity.original_offset,
            "original_timestamp": identity.original_timestamp,
        },
        "repair": None
        if repair is None
        else {
            "repaired_payload": repair.repaired_payload,
            "repaired_headers": repair.repaired_headers,
            "formatted": format_payload(repair.repaired_payload),
            "actor": repair.actor,
            "updated_at": repair.updated_at.isoformat(),
        },
        "working_payload": working_payload,
        "working_headers": describe_headers(decode_headers(repair.repaired_headers)) if repair else headers,
        "replayed": replayed_at is not None,
        "repaired": repair is not None,
        "status": message_status(repair.updated_at if repair else None, replayed_at),
        "payload_kind": payload_kind(original.value),
        "working_payload_kind": payload_kind(working_payload.encode("utf-8")),
        "tombstone": original.value is None,
    }


def save_repair(
    *,
    actor: str,
    cluster_id: int,
    topic: str,
    partition: int,
    offset: int,
    repaired_payload: str,
    repaired_headers: Any,
) -> MessageRepair:
    cluster = _cluster(cluster_id)
    _require_active_topic(cluster, topic)
    original = kafka_gateway_factory.create().read_offset(cluster, topic, partition, offset)
    if not payload_format(original.value).editable:
        raise DomainError("Binary payloads can only be replayed as-is", status_code=409, code="binary_payload")
    payload = validate_payload_size(repaired_payload)
    headers = decode_headers(repaired_headers)
    repair, _created = MessageRepair.objects.update_or_create(
        cluster=cluster,
        dlq_topic=topic,
        partition=partition,
        offset=offset,
        defaults={
            "original_payload": display_payload(original.value),
            "original_headers": encode_headers(original.headers),
            "repaired_payload": payload,
            "repaired_headers": encode_headers(headers),
            "actor": actor,
        },
    )
    return repair
