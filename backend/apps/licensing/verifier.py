from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from django.conf import settings

from apps.common.exceptions import DomainError


@dataclass(frozen=True)
class LicenseClaims:
    plan: str
    customer: str
    max_clusters: int
    max_active_dlq_topics: int
    max_replays_per_day: int
    expires_at: datetime | None
    issued_at: datetime | None


COMMUNITY_CLAIMS = LicenseClaims(
    plan="community",
    customer="",
    max_clusters=1,
    max_active_dlq_topics=1,
    max_replays_per_day=50,
    expires_at=None,
    issued_at=None,
)


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def load_public_key(path: Path | None = None) -> Ed25519PublicKey:
    key_path = path or settings.DLQ_CONSOLE_LICENSE_PUBLIC_KEY
    pem = Path(key_path).read_bytes()
    key = load_pem_public_key(pem)
    if not isinstance(key, Ed25519PublicKey):
        raise DomainError("License public key is invalid", status_code=500, code="license_key_invalid")
    return key


def canonical_payload(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")


def parse_license_key(raw_key: str, public_key: Ed25519PublicKey | None = None) -> LicenseClaims:
    token = (raw_key or "").strip()
    if token.count(".") != 1:
        raise DomainError("License key format is invalid", code="license_invalid")
    payload_b64, signature_b64 = token.split(".", 1)
    try:
        payload_bytes = _b64url_decode(payload_b64)
        signature = _b64url_decode(signature_b64)
        payload = json.loads(payload_bytes.decode("utf-8"))
    except (ValueError, json.JSONDecodeError) as exc:
        raise DomainError("License key format is invalid", code="license_invalid") from exc
    if canonical_payload(payload) != payload_bytes:
        raise DomainError("License payload is not canonical", code="license_invalid")
    key = public_key or load_public_key()
    try:
        key.verify(signature, payload_bytes)
    except InvalidSignature as exc:
        raise DomainError("License signature is invalid", code="license_invalid") from exc
    return claims_from_payload(payload)


def claims_from_payload(payload: dict[str, Any]) -> LicenseClaims:
    plan = str(payload.get("plan") or "").strip().lower()
    if plan not in {"team", "growth"}:
        raise DomainError("License plan is invalid", code="license_invalid")
    expires_at = _parse_dt(payload.get("expires_at"))
    if expires_at and expires_at < datetime.now(timezone.utc):
        raise DomainError("License has expired", code="license_expired")
    defaults = {
        "team": (5, 10, 2000),
        "growth": (25, 100, 20000),
    }
    max_clusters, max_topics, max_replays = defaults[plan]
    return LicenseClaims(
        plan=plan,
        customer=str(payload.get("customer") or ""),
        max_clusters=int(payload.get("max_clusters") or max_clusters),
        max_active_dlq_topics=int(payload.get("max_active_dlq_topics") or max_topics),
        max_replays_per_day=int(payload.get("max_replays_per_day") or max_replays),
        expires_at=expires_at,
        issued_at=_parse_dt(payload.get("issued_at")),
    )


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value).replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)
