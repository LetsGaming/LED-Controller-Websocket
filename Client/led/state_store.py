import json
import os

from led import ranges
from led.schedule import is_complete
from utils.logger import LOGGER

VERSION = 2
MAX_BRIGHTNESS = 255
# The server closes the connection of a strip that reports more.
MAX_ENERGY_WH = 10**12


def load(path: str) -> dict | None:
    """Return the stored state. A legacy file with an unusable brightness gives None for it."""
    try:
        with open(path, "rb") as file:
            content = file.read()
    except FileNotFoundError:
        return None
    except OSError:
        LOGGER.exception("Could not read the saved state")
        return None

    try:
        return _parse(json.loads(content))
    except (ValueError, RecursionError):
        LOGGER.error("Discarding the invalid saved state in %s", path)
        _remove(path)
        return None


def save(path: str, state: dict) -> None:
    temp_path = f"{path}.tmp"
    try:
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(state, file, indent=4)
            file.flush()
            # Without this a power cut can leave an empty file behind the rename.
            os.fsync(file.fileno())
        os.replace(temp_path, path)
    except OSError:
        LOGGER.exception("Could not save the state")
        _remove(temp_path)


def _remove(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError:
        LOGGER.exception("Could not remove %s", path)


def _parse(data: object) -> dict:
    if not isinstance(data, dict):
        raise ValueError("The state must be an object")
    legacy = "version" not in data
    if legacy:
        data = _from_legacy(data)

    state = {key: data.get(key) for key in ("version", "on", "brightness", "effect", "args", "last_event_at")}
    if not (
        state["version"] == VERSION
        and isinstance(state["on"], bool)
        and (_is_brightness(state["brightness"]) or state["brightness"] is None and legacy)
        and isinstance(state["effect"], (str, type(None)))
        and isinstance(state["args"], dict)
        and isinstance(state["last_event_at"], (str, type(None)))
    ):
        raise ValueError("The state has a wrong field")
    memory = data.get("memory")
    state["memory"] = memory if isinstance(memory, dict) else {}
    color = data.get("color")
    state["color"] = color if _is_color(color) else None
    energy = data.get("energy_wh")
    state["energy_wh"] = energy if _is_energy(energy) else 0.0
    schedule = data.get("schedule")
    state["schedule"] = schedule if is_complete(schedule) else None
    painted = data.get("ranges")
    state["ranges"] = painted if ranges.is_valid(painted) else []
    return state


def _from_legacy(data: dict) -> dict:
    if "type" not in data or not isinstance(data.get("animation_name"), str):
        raise ValueError("Not a saved state")
    brightness = data.get("brightness")
    return {
        "version": VERSION,
        "on": True,
        # The old client saved its "turned OFF" message here for commands sent while off.
        "brightness": brightness if _is_brightness(brightness) else None,
        "effect": data["animation_name"],
        "args": {} if data.get("args") is None else data["args"],
        "last_event_at": None,
    }


def _is_energy(value: object) -> bool:
    # The range check also rejects NaN, infinity and integers too large for a float.
    return type(value) in (int, float) and 0 <= value <= MAX_ENERGY_WH


def _is_color(value: object) -> bool:
    # A channel has the same range as the brightness.
    return isinstance(value, list) and len(value) == 3 and all(map(_is_brightness, value))


def _is_brightness(value: object) -> bool:
    return type(value) is int and 0 <= value <= MAX_BRIGHTNESS
