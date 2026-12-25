from __future__ import annotations

import json
import re
from typing import Any

from django.conf import settings

from apps.common.exceptions import DomainError

TOPIC_RE = re.compile(r"^[a-zA-Z0-9._-]{1,249}$")
HEADER_PATTERN_RE = re.compile(r"[^\s,*]{1,255}\*?")
MAX_HEADER_PATTERNS = 50
MAX_PARTITION = 2**31
MAX_OFFSET = 2**63
HOST_RE = re.compile(r"^[a-zA-Z0-9._:-]+$")


def validate_topic_name(name: str) -> str:
    value = (name or "").strip()
    if not TOPIC_RE.match(value):
        raise DomainError("Invalid topic name")
    return value


def validate_bootstrap_servers(value: str) -> str:
    servers = [part.strip() for part in (value or "").split(",") if part.strip()]
    if not servers:
        raise DomainError("At least one bootstrap server is required")
    for server in servers:
        if ":" not in server:
            raise DomainError("Bootstrap servers must include host:port")
        host, port = server.rsplit(":", 1)
        if not HOST_RE.match(host) or not port.isdigit() or not (1 <= int(port) <= 65535):
            raise DomainError("Invalid bootstrap server")
    return ",".join(servers)


def validate_payload_size(payload: str) -> str:
    encoded = payload.encode("utf-8")
    if len(encoded) > settings.DLQ_CONSOLE_MAX_PAYLOAD_BYTES:
        raise DomainError("Payload exceeds maximum allowed size")
    return payload


def validate_header_patterns(patterns: Any) -> list[str]:
    if not isinstance(patterns, list) or len(patterns) > MAX_HEADER_PATTERNS:
        raise DomainError(f"strip_headers must be a list of at most {MAX_HEADER_PATTERNS} entries")
    if not all(isinstance(pattern, str) and HEADER_PATTERN_RE.fullmatch(pattern) for pattern in patterns):
        raise DomainError("Header patterns must be a header name, optionally ending with *")
    return list(dict.fromkeys(patterns))


def _is_index(value: Any, limit: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < limit


def validate_coords(items: Any, limit: int) -> list[tuple[int, int]]:
    if not isinstance(items, list) or not items:
        raise DomainError("items must be a non-empty list")
    if len(items) > limit:
        raise DomainError(f"Batch size cannot exceed {limit}")
    coords: dict[tuple[int, int], None] = {}
    for item in items:
        partition, offset = (item.get("partition"), item.get("offset")) if isinstance(item, dict) else (None, None)
        if not _is_index(partition, MAX_PARTITION) or not _is_index(offset, MAX_OFFSET):
            raise DomainError("Each item requires an integer partition and offset")
        coords[(partition, offset)] = None
    return list(coords)


def validate_flag(data: Any, name: str) -> bool:
    value = data.get(name, False)
    if not isinstance(value, bool):
        raise DomainError(f"{name} must be a boolean")
    return value


def try_parse_json(payload: str) -> Any | None:
    try:
        return json.loads(payload)
    except (TypeError, ValueError):
        return None
