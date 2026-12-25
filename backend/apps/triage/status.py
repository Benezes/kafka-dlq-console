from __future__ import annotations

_NULL_PAYLOADS = frozenset({b"", b"null"})


def payload_kind(value: bytes | None) -> str:
    if value is None:
        return "tombstone"
    return "null" if value.strip() in _NULL_PAYLOADS else "value"


def message_status(repaired_at, replayed_at) -> str:
    if repaired_at and replayed_at:
        if repaired_at > replayed_at:
            return "repaired_after_replay"
        return "replayed_after_repair"
    if repaired_at:
        return "repaired"
    if replayed_at:
        return "replayed"
    return "open"
