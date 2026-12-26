from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict

from api.catalogue import CHANNEL_MAX, EFFECTS, CatalogueError, validate_given
from api.ranges import validate_range
from api.schedule import validate_changes
from utils.logger import LOGGER
from websocket.strip_hub import StripError, StripHub, StripTimeout, UnknownStrip

ERROR_CODES = {UnknownStrip: "unknown_strip", StripTimeout: "strip_timeout", StripError: "strip_error"}

# Named so that the list() method does not shadow the builtin in annotations.
Dicts = list[dict]


def _power_args(on: object, field: str = "on") -> dict:
    if type(on) is not bool:
        raise CatalogueError(f"{field} must be a boolean")
    return {"on": on}


def _brightness_args(brightness: object) -> dict:
    # bool is a subclass of int, so isinstance() would accept it.
    if type(brightness) is not int or not 0 <= brightness <= CHANNEL_MAX:
        raise CatalogueError(f"brightness must be an integer from 0 to {CHANNEL_MAX}")
    return {"brightness": brightness}


def _effect_args(effect: str, params: dict | None, brightness: int | None = None) -> dict:
    # The strip fills in omitted params from its memory, so defaults must not be sent.
    args = {"effect": effect, "params": validate_given(effect, params)}
    return args if brightness is None else args | _brightness_args(brightness)


def error_message(error: Exception) -> str:
    return f"Unknown strip: {str(error)!r}" if isinstance(error, UnknownStrip) else str(error)


def _error(strip_id: str, error: Exception) -> dict:
    code = ERROR_CODES.get(type(error))
    if code is None:
        LOGGER.error("Command to strip %r failed", strip_id, exc_info=error)
        return {"code": "internal", "message": "Internal error"}
    message = error_message(error)
    LOGGER.warning("Command to strip %r failed: %r", strip_id, message)
    return {"code": code, "message": message}


class StripService:
    """The one command path to the strips. Arguments are validated before anything is sent."""

    def __init__(self, hub: StripHub):
        self._hub = hub

    def list(self) -> Dicts:
        return self._hub.strips()

    def refused(self) -> int:
        return self._hub.refused()

    def get(self, strip_id: str) -> dict:
        strip = self._hub.get(strip_id)
        if strip is None:
            raise UnknownStrip(strip_id)
        return strip

    def set_power(self, strip_id: str, on: bool) -> dict:
        return self._hub.send(strip_id, "set_power", _power_args(on))

    def set_brightness(self, strip_id: str, brightness: int) -> dict:
        return self._hub.send(strip_id, "set_brightness", _brightness_args(brightness))

    def start_effect(self, strip_id: str, effect: str, params: dict | None, brightness: int | None = None) -> dict:
        return self._hub.send(strip_id, "start_effect", _effect_args(effect, params, brightness))

    def set_schedule(self, strip_id: str, changes: dict) -> dict:
        return self._hub.send(strip_id, "set_schedule", validate_changes(changes))

    def set_range(self, strip_id: str, command: dict) -> dict:
        return self._hub.send(strip_id, "set_range", validate_range(command))

    def effects(self) -> Dicts:
        return [asdict(effect) for effect in EFFECTS.values()]

    def all_power(self, on: bool, field: str = "on") -> Dicts:
        return self._send_all("set_power", _power_args(on, field))

    def all_brightness(self, brightness: int) -> Dicts:
        return self._send_all("set_brightness", _brightness_args(brightness))

    def all_effect(self, effect: str, params: dict | None) -> Dicts:
        return self._send_all("start_effect", _effect_args(effect, params))

    def _send_all(self, command: str, args: dict) -> Dicts:
        strips = self._hub.strips()
        if not strips:
            return []
        # One worker per strip, so that the total time is one timeout, not one per strip.
        with ThreadPoolExecutor(max_workers=len(strips)) as pool:
            return [*pool.map(lambda strip: self._result(strip, command, args), strips)]

    def _result(self, strip: dict, command: str, args: dict) -> dict:
        error = None
        try:
            self._hub.send(strip["id"], command, args)
        except Exception as failure:
            error = _error(strip["id"], failure)
        return {"id": strip["id"], "name": strip["name"], "ok": error is None, "error": error}
