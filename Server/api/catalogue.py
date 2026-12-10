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
SPEED = Param("speed", 1, 100, 50, "Speed")
# For effects that flash: their normal pace is the fastest, so speed can only slow them down.
CAPPED_SPEED = Param("speed", 1, 100, 100, "Speed")

EFFECTS: dict[str, Effect] = {
    effect.name: effect
    for effect in (
        Effect("white", "White", "none"),
        Effect("ranges", "Ranges", "none"),
        Effect("rainbow_cycle", "Rainbow Cycle", "none", (SPEED,)),
        Effect("rainbow_comet", "Rainbow Comet", "none", (SPEED,)),
        Effect("theater_chase_rainbow", "Theater Chase Rainbow", "none", (CAPPED_SPEED,)),
        Effect("rainbow_bounce", "Rainbow Bounce", "none", (SPEED,)),
        Effect("random_bounce", "Random Bounce", "none", (SPEED,)),
        Effect("custom_color", "Custom Color", "one"),
        Effect("custom_fill", "Custom Fill", "one", (Param("percentage", 0, 100, 50, "Filled part (%)"),)),
        Effect("color_wipe", "Color Wipe", "one", (SPEED,)),
        Effect("theater_chase", "Theater Chase", "one", (CAPPED_SPEED,)),
        Effect("strobe", "Strobe", "one", (CAPPED_SPEED,)),
        Effect("color_chase", "Color Chase", "one", (SPEED,)),
        Effect("blink", "Blink", "one", (SPEED,)),
        Effect("sparkle", "Sparkle", "one", (Param("sparkle_count", 1, 100, 20, "Sparkles"), SPEED)),
        Effect("scanner_effect", "Scanner Effect", "one", (
            Param("tail_length", 1, 50, 8, "Tail length"),
            SPEED,
        )),
        Effect("yoyo_theater", "Yoyo Theater", "one", (SPEED,)),
        Effect("breathing_effect", "Breathing Effect", "one", (SPEED,)),
        Effect("color_ripple", "Color Ripple", "one", (SPEED,)),
        Effect("fade", "Fade", "two", (
            Param("steps", 2, 200, 50, "Steps"),
            SPEED,
        )),
        Effect("custom_rainbow_cycle", "Custom Rainbow Cycle", "list", (SPEED,)),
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
