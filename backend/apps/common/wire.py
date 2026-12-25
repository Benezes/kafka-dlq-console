from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from django.conf import settings

from apps.common.exceptions import DomainError

RawHeaders = tuple[tuple[str, bytes | None], ...]

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_CONFLUENT_MAGIC = b"\x00"
_CONFLUENT_PREFIX_BYTES = 5
_BINARY_PREVIEW_BYTES = 512
_MAX_DECIMAL_DIGITS = 19
_MAX_HEADER_COUNT = 200
_MAX_HEADER_NAME_CHARS = 256

_INT_BYTES = 4
_LONG_BYTES = 8
SPRING_INTEGER_WIDTHS = {
    f"{prefix}original-{field}": width
    for prefix in ("kafka_dlt-", "kafka_")
    for field, width in (("partition", _INT_BYTES), ("offset", _LONG_BYTES), ("timestamp", _LONG_BYTES))
}


@dataclass(frozen=True, slots=True)
class PayloadFormat:
    kind: str
    schema_id: int | None = None

    @property
    def editable(self) -> bool:
        return self.kind == "text"

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "schema_id": self.schema_id}


def decode_text(raw: bytes) -> str | None:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return None if _CONTROL_RE.search(text) else text


def display_text(raw: bytes | None) -> str | None:
    if raw is None:
        return None
    text = decode_text(raw)
    return f"0x{raw.hex()}" if text is None else text


def decode_integer(raw: bytes, width: int = 0) -> int | None:
    if raw.isdigit():
        return int(raw) if len(raw) <= _MAX_DECIMAL_DIGITS else None
    if width and len(raw) == width:
        return int.from_bytes(raw, "big", signed=True)
    return None


def payload_format(value: bytes | None) -> PayloadFormat:
    if value is None:
        return PayloadFormat("text")
    if value[:1] == _CONFLUENT_MAGIC and len(value) >= _CONFLUENT_PREFIX_BYTES:
        return PayloadFormat("confluent", int.from_bytes(value[1:_CONFLUENT_PREFIX_BYTES], "big"))
    return PayloadFormat("binary" if decode_text(value) is None else "text")


def display_payload(value: bytes | None) -> str:
    if value is None:
        return ""
    if payload_format(value).editable:
        return value.decode("utf-8")
    suffix = "…" if len(value) > _BINARY_PREVIEW_BYTES else ""
    return value[:_BINARY_PREVIEW_BYTES].hex(" ") + suffix


def _encode_header(name: str, value: bytes | None) -> dict[str, Any]:
    if value is None:
        return {"name": name, "value": "", "encoding": "null"}
    text = decode_text(value)
    if text is None:
        return {"name": name, "value": value.hex(), "encoding": "hex"}
    return {"name": name, "value": text, "encoding": "text"}


def encode_headers(headers: RawHeaders) -> list[dict[str, Any]]:
    return [_encode_header(name, value) for name, value in headers]


def describe_headers(headers: RawHeaders) -> list[dict[str, Any]]:
    described = []
    for name, value in headers:
        width = SPRING_INTEGER_WIDTHS.get(name.lower(), 0)
        decoded = decode_integer(value, width) if value and width else None
        described.append({**_encode_header(name, value), "decoded": decoded})
    return described


def _decode_header_value(value: Any, encoding: Any) -> bytes | None:
    if encoding == "null":
        return None
    if not isinstance(value, str):
        raise DomainError("Header value must be a string")
    if encoding == "text":
        return value.encode("utf-8")
    if encoding != "hex":
        raise DomainError("Header encoding must be text, hex or null")
    try:
        return bytes.fromhex(value)
    except ValueError as exc:
        raise DomainError("Header hex value is invalid") from exc


def decode_headers(items: Any) -> RawHeaders:
    if not isinstance(items, list) or len(items) > _MAX_HEADER_COUNT:
        raise DomainError(f"Headers must be a list of at most {_MAX_HEADER_COUNT} entries")
    try:
        return _decode_header_items(items)
    except UnicodeEncodeError as exc:
        raise DomainError("Headers must be valid UTF-8 text") from exc


def _decode_header_items(items: list[Any]) -> RawHeaders:
    headers: list[tuple[str, bytes | None]] = []
    total = 0
    for item in items:
        name = item.get("name") if isinstance(item, dict) else None
        if not isinstance(name, str) or not name or len(name) > _MAX_HEADER_NAME_CHARS:
            raise DomainError("Invalid header name")
        value = _decode_header_value(item.get("value"), item.get("encoding"))
        total += len(name.encode("utf-8")) + len(value or b"")
        if total > settings.DLQ_CONSOLE_MAX_HEADER_BYTES:
            raise DomainError("Headers exceed maximum allowed size")
        headers.append((name, value))
    return tuple(headers)


class HeaderIndex:
    def __init__(self, headers: Iterable[tuple[str, bytes | None]]) -> None:
        self._first: dict[str, bytes] = {}
        self._last: dict[str, bytes] = {}
        for name, value in headers:
            if value:
                lowered = name.lower()
                self._first.setdefault(lowered, value)
                self._last[lowered] = value

    def text(self, *names: str) -> str:
        return self._decode(self._last, names)

    def origin_text(self, *names: str) -> str:
        return self._decode(self._first, names)

    def origin_integer(self, *names: str) -> int | None:
        for name in names:
            raw = self._first.get(name)
            if raw is not None:
                value = decode_integer(raw, SPRING_INTEGER_WIDTHS.get(name, 0))
                return value if value is None or value >= 0 else None
        return None

    @staticmethod
    def _decode(values: dict[str, bytes], names: tuple[str, ...]) -> str:
        raw = next((values[name] for name in names if name in values), b"")
        return raw.decode("utf-8", errors="replace")
