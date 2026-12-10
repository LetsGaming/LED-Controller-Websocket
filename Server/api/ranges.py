"""Validates a range command. The strip client checks it against its number of LEDs."""
from api.catalogue import CHANNEL_MAX, CatalogueError

MAX_LEDS = 10_000


def _is_int(value: object, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def validate_range(command: object) -> dict:
    if not isinstance(command, dict) or not {"first", "last", "color"} <= command.keys() <= {
        "first", "last", "color", "clear"
    }:
        raise CatalogueError("A range needs first, last and color, and takes clear")
    first, last, color, clear = command["first"], command["last"], command["color"], command.get("clear", False)
    if not (_is_int(first, 1, MAX_LEDS) and _is_int(last, first, MAX_LEDS)):
        raise CatalogueError(f"first and last must be LEDs from 1 to {MAX_LEDS}, in this order")
    if not (isinstance(color, list) and len(color) == 3 and all(_is_int(part, 0, CHANNEL_MAX) for part in color)):
        raise CatalogueError("color must be a list of 3 channels from 0 to 255")
    if type(clear) is not bool:
        raise CatalogueError("clear must be true or false")
    return {"first": first, "last": last, "color": color, "clear": clear}
