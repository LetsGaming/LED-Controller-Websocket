"""Validates schedule settings the same way as the strip client does."""
import re

from api.catalogue import CatalogueError

MAX_OFFSET_MINUTES = 120
CLOCK = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")


def _is_flag(value: object) -> bool:
    return type(value) is bool


def _is_clock(value: object) -> bool:
    # An empty time means never.
    return value == "" or isinstance(value, str) and CLOCK.fullmatch(value) is not None


def _is_offset(value: object) -> bool:
    return type(value) is int and -MAX_OFFSET_MINUTES <= value <= MAX_OFFSET_MINUTES


FIELDS = {
    "enabled": _is_flag,
    "on_at_sunset": _is_flag,
    "on_time": _is_clock,
    "sunset_offset": _is_offset,
    "off_time": _is_clock,
}


def validate_changes(changes: object) -> dict:
    if not isinstance(changes, dict) or not changes:
        raise CatalogueError("The schedule changes must be an object with at least one setting")
    for name, value in changes.items():
        if name not in FIELDS:
            raise CatalogueError(f"Unknown schedule setting: {name!r}")
        if not FIELDS[name](value):
            raise CatalogueError(f"Invalid value for the schedule setting {name}")
    return dict(changes)


def is_complete(settings: object) -> bool:
    return (
        isinstance(settings, dict)
        and settings.keys() == FIELDS.keys()
        and all(check(settings[name]) for name, check in FIELDS.items())
    )
