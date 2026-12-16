"""A small, forgiving base for response objects.

Reading a response never fails because of its shape: by then the message has
been sent and charged. New properties stay reachable in ``raw``, new enum values
pass through as strings, and a missing property is ``None``.
"""

from __future__ import annotations

import re
import sys
import types
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, fields
from datetime import datetime
from typing import Any, TypeVar, Union, get_args, get_origin, get_type_hints

M = TypeVar("M", bound="Model")
Converter = Callable[[Any], Any]
Plan = tuple[tuple[str, str, Converter | None, Any], ...]

_PLANS: dict[type[Any], Plan] = {}

_FRACTION = re.compile(r"\.(\d+)")


@dataclass(frozen=True, slots=True, kw_only=True)
class Model:
    """Base of every response object. ``raw`` is the JSON it was read from."""

    raw: Mapping[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_dict(cls: type[M], data: Any) -> M:
        if not isinstance(data, dict):
            data = {}
        get = data.get
        values = {
            name: value if convert is None or value is None else convert(value)
            for name, key, convert, default in _PLANS.get(cls) or _plan(cls)
            for value in (get(key, default),)
        }
        return cls(raw=data, **values)


def parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    if sys.version_info >= (3, 11):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    # Python 3.10 reads neither "Z" nor fractions other than 3 or 6 digits.
    text = value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value
    if "." in text:
        text = _FRACTION.sub(lambda match: "." + match[1][:6].ljust(6, "0"), text, count=1)
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _plan(cls: type[Model]) -> Plan:
    """Work out once per class how each field is read."""
    hints = get_type_hints(cls)
    plan = _PLANS[cls] = tuple(
        (
            item.name,
            item.metadata.get("key", item.name),
            _converter(hints[item.name]),
            () if get_origin(hints[item.name]) is tuple else None,
        )
        for item in fields(cls)
        if item.name != "raw"
    )
    return plan


def _converter(hint: Any) -> Converter | None:
    origin = get_origin(hint)
    if origin in (Union, types.UnionType):
        inner = [arg for arg in get_args(hint) if arg is not type(None)]
        return _converter(inner[0]) if len(inner) == 1 else None
    if origin is tuple:
        convert = _converter(get_args(hint)[0])

        def many(value: Any) -> tuple[Any, ...]:
            if not isinstance(value, list):
                return ()
            return tuple(value) if convert is None else tuple(map(convert, value))

        return many
    if hint is datetime:
        return parse_datetime
    if isinstance(hint, type) and issubclass(hint, Model):
        return hint.from_dict
    return None
