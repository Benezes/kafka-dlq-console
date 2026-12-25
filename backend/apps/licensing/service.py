from __future__ import annotations

from django.conf import settings

from apps.common.exceptions import DomainError
from apps.licensing.models import LicenseRecord
from apps.licensing.verifier import COMMUNITY_CLAIMS, LicenseClaims, parse_license_key
from apps.replay.repository import replay_repository


def current_claims() -> LicenseClaims:
    env_key = (settings.DLQ_CONSOLE_LICENSE_KEY or "").strip()
    if env_key:
        return parse_license_key(env_key)
    record = LicenseRecord.objects.filter(is_active=True).first()
    if record:
        return parse_license_key(record.raw_key)
    return COMMUNITY_CLAIMS


def install_license(raw_key: str) -> LicenseClaims:
    claims = parse_license_key(raw_key)
    LicenseRecord.objects.filter(is_active=True).update(is_active=False)
    LicenseRecord.objects.create(
        raw_key=raw_key.strip(),
        plan=claims.plan,
        customer=claims.customer,
        expires_at=claims.expires_at,
        is_active=True,
    )
    return claims


def license_status() -> dict:
    claims = current_claims()
    used = replay_repository.success_count_today()
    return {
        "plan": claims.plan,
        "customer": claims.customer,
        "max_clusters": claims.max_clusters,
        "max_active_dlq_topics": claims.max_active_dlq_topics,
        "max_replays_per_day": claims.max_replays_per_day,
        "replays_used_today": used,
        "expires_at": claims.expires_at.isoformat() if claims.expires_at else None,
    }


def enforce_cluster_limit(current_count: int) -> None:
    claims = current_claims()
    if current_count >= claims.max_clusters:
        raise DomainError(
            f"License allows at most {claims.max_clusters} cluster(s)",
            status_code=403,
            code="license_limit",
        )


def enforce_topic_limit(current_active: int) -> None:
    claims = current_claims()
    if current_active >= claims.max_active_dlq_topics:
        raise DomainError(
            f"License allows at most {claims.max_active_dlq_topics} active DLQ topic(s)",
            status_code=403,
            code="license_limit",
        )


def remaining_replays_today() -> int:
    claims = current_claims()
    used = replay_repository.success_count_today()
    return max(claims.max_replays_per_day - used, 0)


def enforce_replay_limit(additional: int) -> None:
    claims = current_claims()
    used = replay_repository.success_count_today()
    if used + additional > claims.max_replays_per_day:
        raise DomainError(
            f"Daily replay limit reached ({claims.max_replays_per_day})",
            status_code=403,
            code="license_limit",
        )
