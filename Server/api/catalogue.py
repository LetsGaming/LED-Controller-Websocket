from dataclasses import dataclass


@dataclass(frozen=True)
class Param:
    name: str
    min: int
    max: int
    default: int
    label: str


@dataclass(frozen=True)
class Effect:
    name: str
    label: str
    color: str
    params: tuple[Param, ...] = ()


class CatalogueError(ValueError):
    pass


COLOR_DEFAULTS = {
    "none": {},
    "one": {"red": 255, "green": 147, "blue": 41},
    "two": {"from_red": 255, "from_green": 147, "from_blue": 41, "to_red": 0, "to_green": 0, "to_blue": 255},
    "list": {"colors": ((255, 0, 0), (0, 255, 0), (0, 0, 255))},
}
CHANNEL_MAX = 255
MIN_COLORS = 2
MAX_COLORS = 8

EFFECTS: dict[str, Effect] = {
    effect.name: effect
    for effect in (
        Effect("white", "White", "none"),
        Effect("rainbow_cycle", "Rainbow Cycle", "none"),
        Effect("rainbow_comet", "Rainbow Comet", "none"),
        Effect("theater_chase_rainbow", "Theater Chase Rainbow", "none"),
        Effect("rainbow_bounce", "Rainbow Bounce", "none"),
        Effect("random_bounce", "Random Bounce", "none"),
        Effect("custom_color", "Custom Color", "one"),
        Effect("custom_fill", "Custom Fill", "one", (Param("percentage", 0, 100, 50, "Filled part (%)"),)),
        Effect("color_wipe", "Color Wipe", "one"),
        Effect("theater_chase", "Theater Chase", "one"),
        Effect("strobe", "Strobe", "one"),
        Effect("color_chase", "Color Chase", "one"),
        Effect("blink", "Blink", "one", (Param("blinking_speed", 1, 20, 2, "Speed"),)),
        Effect("sparkle", "Sparkle", "one", (Param("sparkle_count", 1, 100, 20, "Sparkles"),)),
        Effect("scanner_effect", "Scanner Effect", "one", (
            Param("scan_speed", 1, 200, 50, "Speed"),
            Param("tail_length", 1, 50, 8, "Tail length"),
        )),
        Effect("yoyo_theater", "Yoyo Theater", "one", (Param("yoyo_speed", 1, 5000, 1000, "Cycle length"),)),
        Effect("breathing_effect", "Breathing Effect", "one", (
            Param("breathing_duration", 1, 30, 4, "Seconds per half breath"),
        )),
        Effect("color_ripple", "Color Ripple", "one", (Param("ripple_speed", 1, 100, 30, "Speed"),)),
        Effect("fade", "Fade", "two", (
            Param("steps", 2, 200, 50, "Steps"),
            Param("fading_speed", 1, 20, 2, "Speed"),
        )),
        Effect("custom_rainbow_cycle", "Custom Rainbow Cycle", "list"),
    )
}


def validate_args(effect: str, args: dict | None) -> dict:
    if not isinstance(effect, str) or effect not in EFFECTS:
        raise CatalogueError(f"Unknown effect: {effect!r}")
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise CatalogueError("Arguments must be an object")

    entry = EFFECTS[effect]
    defaults = COLOR_DEFAULTS[entry.color] | {param.name: param.default for param in entry.params}
    unknown = [name for name in args if name not in defaults]
    if unknown:
        raise CatalogueError(f"Unknown argument for {effect}: {unknown[0]!r}")

    ranges = {param.name: (param.min, param.max) for param in entry.params}
    complete = {}
    for name, value in (defaults | args).items():
        if name == "colors":
            complete[name] = _validate_colors(value)
        else:
            complete[name] = _validate_int(name, value, *ranges.get(name, (0, CHANNEL_MAX)))
    return complete


def validate_given(effect: str, args: dict | None) -> dict:
    complete = validate_args(effect, args)
    return {name: complete[name] for name in args or {}}


def _validate_int(name: str, value: object, minimum: int, maximum: int) -> int:
    # bool is a subclass of int, so isinstance() would accept it.
    if type(value) is not int or not minimum <= value <= maximum:
        raise CatalogueError(f"{name} must be an integer from {minimum} to {maximum}")
    return value


def _validate_colors(colors: object) -> list[list[int]]:
    if not isinstance(colors, (list, tuple)) or not MIN_COLORS <= len(colors) <= MAX_COLORS:
        raise CatalogueError(f"colors must be a list of {MIN_COLORS} to {MAX_COLORS} colors")
    if not all(isinstance(color, (list, tuple)) and len(color) == 3 for color in colors):
        raise CatalogueError("Each color must be a list of 3 channels")
    return [[_validate_int("color channel", channel, 0, CHANNEL_MAX) for channel in color] for color in colors]
