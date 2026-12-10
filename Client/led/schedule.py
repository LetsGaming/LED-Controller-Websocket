"""The settings of the schedule that the web GUI and Home Assistant can change."""
import re
from datetime import datetime

from led.catalogue import CatalogueError
from utils.logger import LOGGER

TIME_FORMATS = ("%H:%M", "%H%M", "%I:%M %p")
SUNSET = "sunset"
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


def parse_time(value: str | None):
    if not value:
        return None
    for time_format in TIME_FORMATS:
        try:
            return datetime.strptime(value, time_format).time()
        except (TypeError, ValueError):
            continue
    LOGGER.error("Invalid time format: %s", value)
    return None


def from_config(config: dict) -> dict:
    on_time = config.get("turn_on_time")
    at_sunset = isinstance(on_time, str) and on_time.lower() == SUNSET
    return {
        "enabled": not config.get("disable_provider", False),
        "on_at_sunset": at_sunset,
        "on_time": "" if at_sunset else _clock(on_time),
        "sunset_offset": 0,
        "off_time": _clock(config.get("turn_off_time")),
    }


def _clock(value: str | None) -> str:
    moment = parse_time(value)
    return "" if moment is None else moment.strftime("%H:%M")
