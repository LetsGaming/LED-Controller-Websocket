"""Translates between strips and the Home Assistant MQTT JSON light. No I/O."""
import hashlib
import re

from api.catalogue import EFFECTS, CatalogueError

SOLID_EFFECT = "off"
SOLID_NAME = "custom_color"
# Home Assistant shows effects as one flat, unsearchable list, so a group prefix and this order are the only structure.
EFFECT_NAMES = {
    "color_chase": "Moving: Color Chase",
    "color_wipe": "Moving: Color Wipe",
    "random_bounce": "Moving: Random Bounce",
    "color_ripple": "Moving: Ripple",
    "scanner_effect": "Moving: Scanner",
    "theater_chase": "Moving: Theater Chase",
    "yoyo_theater": "Moving: Yoyo",
    "blink": "Pulsing: Blink",
    "breathing_effect": "Pulsing: Breathing",
    "fade": "Pulsing: Fade",
    "sparkle": "Pulsing: Sparkle",
    "strobe": "Pulsing: Strobe",
    "rainbow_bounce": "Rainbow: Bounce",
    "rainbow_comet": "Rainbow: Comet",
    "custom_rainbow_cycle": "Rainbow: Custom Colors",
    "rainbow_cycle": "Rainbow: Cycle",
    "theater_chase_rainbow": "Rainbow: Theater Chase",
    "custom_fill": "Static: Partial Fill",
}
HA_EFFECTS = {label: name for name, label in EFFECT_NAMES.items()}
# The channels that a single picked colour sets. Effects of other colour kinds cannot be recoloured.
COLOR_PARAMS = {"one": ("red", "green", "blue"), "two": ("from_red", "from_green", "from_blue")}
HA_CHANNELS = ("r", "g", "b")
SERVER_TOPIC_ID = "server"
UNSAFE_CHARACTER = re.compile(r"[^A-Za-z0-9_-]")


def topic_id(strip_id: str) -> str:
    cleaned = UNSAFE_CHARACTER.sub("_", strip_id)
    if cleaned == strip_id and strip_id != SERVER_TOPIC_ID:
        return strip_id
    # JSON allows lone surrogates in a strip ID, which strict UTF-8 cannot encode.
    digest = hashlib.sha1(strip_id.encode("utf-8", "surrogatepass")).hexdigest()
    return f"{cleaned}-{digest[:8]}"


def discovery_payload(strip: dict, base_topic: str, version: str) -> dict:
    safe_id = topic_id(strip["id"])
    unique_id = f"ledctl_{safe_id}"
    topic = f"{base_topic}/{safe_id}"
    light = {
        "platform": "light",
        "unique_id": unique_id,
        "default_entity_id": f"light.led_{safe_id.lower().replace('-', '_')}",
        "name": None,
        "schema": "json",
        "brightness": True,
        "supported_color_modes": ["rgb"],
        "effect": True,
        "effect_list": [SOLID_EFFECT, *HA_EFFECTS],
        "flash": False,
        "transition": False,
        "command_topic": f"{topic}/set",
        "state_topic": f"{topic}/state",
        "availability": [
            {"topic": f"{base_topic}/{SERVER_TOPIC_ID}/availability"},
            {"topic": f"{topic}/availability"},
        ],
        "availability_mode": "all",
    }
    return {
        "device": {"identifiers": [unique_id], "name": strip["name"] or strip["id"]},
        "origin": {"name": "LED Controller", "sw_version": version},
        "components": {"light": light},
    }


def state_payload(state: dict) -> dict:
    payload = {"state": "ON" if state["on"] else "OFF"}
    if state["brightness"] > 0:
        payload["brightness"] = state["brightness"]
    if state["rgb_color"] is not None:
        payload["color_mode"] = "rgb"
        payload["color"] = dict(zip(HA_CHANNELS, state["rgb_color"]))
    payload["effect"] = EFFECT_NAMES.get(state["effect"], SOLID_EFFECT)
    return payload


def command_call(command: object, state: dict) -> tuple[str, tuple]:
    """Returns the StripService method and its arguments after the strip ID."""
    if not isinstance(command, dict) or command.get("state") not in ("ON", "OFF"):
        raise CatalogueError("A command must be an object with state ON or OFF")
    if command["state"] == "OFF":
        return "set_power", (False,)
    if "effect" in command:
        return _start_effect(_effect_name(command["effect"]), command, state)
    if "color" in command:
        current = EFFECTS.get(state["effect"])
        recolorable = current is not None and current.color in COLOR_PARAMS
        return _start_effect(current.name if recolorable else SOLID_NAME, command, state)
    if "brightness" in command:
        return "set_brightness", (command["brightness"],)
    return "set_power", (True,)


def _effect_name(label: object) -> str:
    if label == SOLID_EFFECT:
        return SOLID_NAME
    if not isinstance(label, str) or label not in HA_EFFECTS:
        raise CatalogueError(f"Unknown effect: {label!r}")
    return HA_EFFECTS[label]


def _start_effect(effect: str, command: dict, state: dict) -> tuple[str, tuple]:
    rgb = _rgb(command["color"]) if "color" in command else state["rgb_color"]
    names = COLOR_PARAMS.get(EFFECTS[effect].color)
    params = dict(zip(names, rgb)) if names and rgb is not None else {}
    return "start_effect", (effect, params, command.get("brightness"))


def _rgb(color: object) -> list:
    if not isinstance(color, dict) or not all(channel in color for channel in HA_CHANNELS):
        raise CatalogueError("color must be an object with r, g and b")
    return [color[channel] for channel in HA_CHANNELS]
