from __future__ import annotations

from typing import Any

from apps.audit.models import AuditEvent

_BLOCKED_KEYS = {"password", "secret", "sasl_password", "payload", "value", "repaired_payload"}


def _sanitize(detail: dict[str, Any] | None) -> dict[str, Any]:
    if not detail:
        return {}
    clean: dict[str, Any] = {}
    for key, value in detail.items():
        lowered = key.lower()
        if lowered in _BLOCKED_KEYS or "password" in lowered or "secret" in lowered:
            continue
        if isinstance(value, str) and len(value) > 500:
            clean[key] = value[:500] + "…"
        else:
            clean[key] = value
    return clean


def record_event(
    *,
    actor: str,
    action: str,
    status: str,
    cluster_id: int | None = None,
    dlq_topic: str = "",
    partition: int | None = None,
    offset: int | None = None,
    target_topic: str = "",
    detail: dict[str, Any] | None = None,
) -> AuditEvent:
    return AuditEvent.objects.create(
        actor=actor,
        action=action,
        status=status,
        cluster_id=cluster_id,
        dlq_topic=dlq_topic,
        partition=partition,
        offset=offset,
        target_topic=target_topic,
        detail=_sanitize(detail),
    )
