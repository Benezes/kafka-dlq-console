from __future__ import annotations

import json
import re
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from apps.common.exceptions import DomainError

_MAX_OPERATIONS = 10
_MAX_PATH_CHARS = 256
_MAX_NUMBER_CHARS = 64
_PLAIN_NUMBER = re.compile(r"[+-]?\d+(?:\.\d+)?")
_DECIMAL_COMMA = re.compile(r"[+-]?(?:\d+,(?:\d{1,2}|\d{4,})|\d{4,},\d{3})")
_DOT_GROUPED = re.compile(r"[+-]?\d{1,3}(?:(?:\.\d{3})+,\d+|(?:\.\d{3}){2,})")
_AMBIGUOUS_COMMA = re.compile(r"[+-]?\d{1,3},\d{3}")
_COMMA_GROUPED = re.compile(r"[+-]?\d{1,3}(?:(?:,\d{3})+\.\d+|(?:,\d{3}){2,})")


class OperationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class NumberLiteral:
    text: str


@dataclass(frozen=True, slots=True)
class Operation:
    kind: str
    path: tuple[str, ...]
    value: Any = None

    @property
    def summary(self) -> str:
        return f"{self.kind} {'.'.join(self.path)}"


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    document = dict(pairs)
    if len(document) != len(pairs):
        raise OperationError("duplicate_keys")
    return document


def _reject_constant(_name: str) -> None:
    raise OperationError("invalid_json")


def parse_document(payload: str) -> dict[str, Any] | list[Any]:
    try:
        document = json.loads(
            payload,
            parse_float=NumberLiteral,
            parse_constant=_reject_constant,
            object_pairs_hook=_unique_object,
        )
    except OperationError:
        raise
    except (ValueError, RecursionError) as exc:
        raise OperationError("invalid_json") from exc
    if not isinstance(document, dict | list):
        raise OperationError("not_a_json_object")
    return document


def _render_items(items: list[str], brackets: str, indent: int, level: int) -> str:
    if not items:
        return brackets
    if not indent:
        return f"{brackets[0]}{','.join(items)}{brackets[1]}"
    pad = "\n" + " " * indent * (level + 1)
    return f"{brackets[0]}{pad}{f',{pad}'.join(items)}\n{' ' * indent * level}{brackets[1]}"


def _render(value: Any, indent: int, level: int) -> str:
    if isinstance(value, NumberLiteral):
        return value.text
    if isinstance(value, dict):
        separator = ": " if indent else ":"
        members = [
            f"{json.dumps(key, ensure_ascii=False)}{separator}{_render(item, indent, level + 1)}"
            for key, item in value.items()
        ]
        return _render_items(members, "{}", indent, level)
    if isinstance(value, list):
        return _render_items([_render(item, indent, level + 1) for item in value], "[]", indent, level)
    return json.dumps(value, ensure_ascii=False)


def render_document(document: Any, indent: int = 0) -> str:
    try:
        return _render(document, indent, 0)
    except RecursionError as exc:
        raise OperationError("invalid_json") from exc


def _to_number(value: Any) -> Any:
    if isinstance(value, NumberLiteral) or (isinstance(value, int) and not isinstance(value, bool)):
        return value
    text = value.strip() if isinstance(value, str) else ""
    if len(text) > _MAX_NUMBER_CHARS:
        raise OperationError("not_a_number")
    if _DECIMAL_COMMA.fullmatch(text):
        text = text.replace(",", ".")
    elif _DOT_GROUPED.fullmatch(text):
        text = text.replace(".", "").replace(",", ".")
    elif _COMMA_GROUPED.fullmatch(text):
        text = text.replace(",", "")
    elif _AMBIGUOUS_COMMA.fullmatch(text):
        raise OperationError("ambiguous_number")
    elif not _PLAIN_NUMBER.fullmatch(text):
        raise OperationError("not_a_number")
    normalized = format(Decimal(text), "f")
    if "." in normalized:
        normalized = normalized.rstrip("0").rstrip(".")
    return NumberLiteral(normalized) if "." in normalized else int(normalized)


def _to_integer(value: Any) -> int:
    number = _to_number(value)
    if isinstance(number, NumberLiteral):
        number = _to_number(number.text)
    if isinstance(number, NumberLiteral):
        raise OperationError("not_an_integer")
    return number


def _to_string(value: Any) -> str:
    if value is None or isinstance(value, dict | list):
        raise OperationError("not_a_scalar")
    return value if isinstance(value, str) else render_document(value)


def _to_boolean(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = value.strip().lower() if isinstance(value, str) else ""
    if text not in {"true", "false"}:
        raise OperationError("not_a_boolean")
    return text == "true"


def _require_string(value: Any) -> str:
    if not isinstance(value, str):
        raise OperationError("not_a_string")
    return value


CASTS: dict[str, Callable[[Any], Any]] = {
    "number": _to_number,
    "integer": _to_integer,
    "string": _to_string,
    "boolean": _to_boolean,
    "uppercase": lambda value: _require_string(value).upper(),
    "lowercase": lambda value: _require_string(value).lower(),
}


def _child_key(container: Any, segment: str) -> str | int | None:
    if isinstance(container, dict):
        return segment if segment in container else None
    if isinstance(container, list) and segment.isdecimal() and int(segment) < len(container):
        return int(segment)
    return None


def _parent(document: Any, path: tuple[str, ...]) -> Any:
    container = document
    for segment in path[:-1]:
        key = _child_key(container, segment)
        if key is None:
            return None
        container = container[key]
    return container


def _set(parent: Any, leaf: str, value: Any) -> None:
    key = leaf if isinstance(parent, dict) else _child_key(parent, leaf)
    if key is None:
        raise OperationError("path_not_found")
    parent[key] = deepcopy(value)


def _remove(parent: Any, leaf: str, _value: Any) -> None:
    key = _child_key(parent, leaf)
    if key is not None:
        del parent[key]


def _cast(parent: Any, leaf: str, value: str) -> None:
    key = _child_key(parent, leaf)
    if key is not None:
        parent[key] = CASTS[value](parent[key])


def _rename(parent: Any, leaf: str, value: str) -> None:
    if not isinstance(parent, dict) or leaf not in parent or leaf == value:
        return
    if value in parent:
        raise OperationError("target_field_exists")
    members = [(value if key == leaf else key, item) for key, item in parent.items()]
    parent.clear()
    parent.update(members)


HANDLERS: dict[str, Callable[[Any, str, Any], None]] = {
    "set": _set,
    "rename": _rename,
    "remove": _remove,
    "cast": _cast,
}


def apply_operations(document: Any, operations: tuple[Operation, ...]) -> None:
    for operation in operations:
        HANDLERS[operation.kind](_parent(document, operation.path), operation.path[-1], operation.value)


def _parse_operation(raw: Any) -> Operation:
    if not isinstance(raw, dict) or raw.get("op") not in HANDLERS:
        raise DomainError(f"Operation must be one of: {', '.join(HANDLERS)}")
    path = raw.get("path")
    if not isinstance(path, str) or not path or len(path) > _MAX_PATH_CHARS or "" in path.split("."):
        raise DomainError("Operation path must be a dotted field path")
    kind, value = raw["op"], raw.get("value")
    if kind == "set" and "value" not in raw:
        raise DomainError("Set requires a value")
    if kind == "cast" and (not isinstance(value, str) or value not in CASTS):
        raise DomainError(f"Cast must be one of: {', '.join(CASTS)}")
    if kind == "rename" and (not isinstance(value, str) or not value or len(value) > _MAX_PATH_CHARS):
        raise DomainError("Rename requires a new field name")
    return Operation(kind, tuple(path.split(".")), None if kind == "remove" else value)


def parse_operations(raw: Any) -> tuple[Operation, ...]:
    if not isinstance(raw, list) or not 1 <= len(raw) <= _MAX_OPERATIONS:
        raise DomainError(f"Provide between 1 and {_MAX_OPERATIONS} operations")
    return tuple(_parse_operation(item) for item in raw)
