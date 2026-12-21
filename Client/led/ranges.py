"""Parts of the strip with their own colors. A range is [first, last, red, green, blue], counted from 1."""
from led.catalogue import CHANNEL_MAX, CatalogueError


def _is_int(value: object, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def _is_color(value: object) -> bool:
    return isinstance(value, list) and len(value) == 3 and all(_is_int(part, 0, CHANNEL_MAX) for part in value)


def validate(command: object, led_count: int) -> dict:
    if not isinstance(command, dict) or not {"first", "last", "color"} <= command.keys() <= {
        "first", "last", "color", "clear"
    }:
        raise CatalogueError("A range needs first, last and color, and takes clear")
    first, last, clear = command["first"], command["last"], command.get("clear", False)
    if not (_is_int(first, 1, led_count) and _is_int(last, first, led_count)):
        raise CatalogueError(f"first and last must be LEDs from 1 to {led_count}, in this order")
    if not _is_color(command["color"]):
        raise CatalogueError("color must be a list of 3 channels from 0 to 255")
    if type(clear) is not bool:
        raise CatalogueError("clear must be true or false")
    return {"first": first, "last": last, "color": command["color"], "clear": clear}


def paint(ranges: list, first: int, last: int, color: list) -> list:
    """Return the ranges with first to last in the color. Black leaves them dark."""
    pieces = []
    for start, end, *rgb in ranges:
        if start < first:
            pieces.append([start, min(end, first - 1), *rgb])
        if end > last:
            pieces.append([max(start, last + 1), end, *rgb])
    if any(color):
        pieces.append([first, last, *color])
    merged = []
    for piece in sorted(pieces):
        if merged and merged[-1][1] + 1 == piece[0] and merged[-1][2:] == piece[2:]:
            merged[-1] = [merged[-1][0], piece[1], *piece[2:]]
        else:
            merged.append(piece)
    return merged


def is_valid(ranges: object) -> bool:
    return (
        isinstance(ranges, list)
        and all(
            isinstance(item, list)
            and len(item) == 5
            and type(item[0]) is int
            and item[0] >= 1
            and type(item[1]) is int
            and item[1] >= item[0]
            and _is_color(item[2:])
            for item in ranges
        )
        # In order and apart, as paint() leaves them. Their number then cannot exceed the LEDs.
        and all(before[1] < after[0] for before, after in zip(ranges, ranges[1:]))
    )
