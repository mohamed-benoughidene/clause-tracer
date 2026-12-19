"""The events of serve mode: the same events, with no money field.

Input:   one engine event.
Output:  one message dict for the protocol.
Effects: none.
"""

import dataclasses
from decimal import Decimal

from clause_tracer.cli.events import EVENT_NAMES, Event

MONEY_KEYS: frozenset[str] = frozenset({"cost_usd", "known_usd", "unpriced_calls"})


def serve_event(event: Event) -> dict[str, object]:
    """One event as a protocol message; the money fields are never copied."""

    data: dict[str, object] = {"type": "event", "event": EVENT_NAMES[type(event)]}
    for field in dataclasses.fields(event):
        if field.name in MONEY_KEYS:
            continue
        value = getattr(event, field.name)
        data[field.name] = str(value) if isinstance(value, Decimal) else value
    return data


def has_money_key(value: object) -> bool:
    """True when a dict or list, at any depth, holds one of the money keys."""

    if isinstance(value, dict):
        return any(key in MONEY_KEYS or has_money_key(item) for key, item in value.items())
    if isinstance(value, list):
        return any(has_money_key(item) for item in value)
    return False
