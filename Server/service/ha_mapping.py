"""Translates between strips and the Home Assistant MQTT JSON light. No I/O."""
import hashlib
import re

from api.catalogue import EFFECTS, CatalogueError
from api.schedule import MAX_OFFSET_MINUTES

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
    "ranges": "Static: Ranges",
}
HA_EFFECTS = {label: name for name, label in EFFECT_NAMES.items()}
# The channels that a single picked colour sets. Effects of other colour kinds cannot be recoloured.
COLOR_PARAMS = {"one": ("red", "green", "blue"), "two": ("from_red", "from_green", "from_blue")}
HA_CHANNELS = ("r", "g", "b")
# The effect parameters that HA shows as sliders: name, minimum and maximum.
SLIDERS = {
    "speed": ("Speed", 1, 100),
    "tail_length": ("Tail length", 1, 50),
    "sparkle_count": ("Sparkles", 1, 100),
    "percentage": ("Fill", 0, 100),
}
SLIDER_UNITS = {"percentage": "%"}
# Name, device class, unit, state class and value of the sensors for the power readings.
POWER_SENSORS = {
    "power": ("Power", "power", "W", "measurement", "{{ value_json.watts }}"),
    "energy": ("Energy", "energy", "kWh", "total_increasing", "{{ (value_json.energy_wh / 1000) | round(3) }}"),
}
SERVER_TOPIC_ID = "server"
TIME_PATTERN = "^(([01][0-9]|2[0-3]):[0-5][0-9])?$"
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
    sliders = {param: _slider(param, unique_id, topic, light["availability"]) for param in SLIDERS}
    sensors = {key: _power_sensor(key, unique_id, topic, light["availability"]) for key in POWER_SENSORS}
    schedule = _schedule_controls(unique_id, topic, light["availability"])
    # A component with only its platform removes the entity that an earlier, newer client of this strip added.
    if "power" not in strip["state"]:
        sensors = {key: {"platform": sensor["platform"]} for key, sensor in sensors.items()}
    if "schedule" not in strip["state"]:
        schedule = {key: {"platform": control["platform"]} for key, control in schedule.items()}
    return {
        # The blueprint lists the strips by this manufacturer.
        "device": {"identifiers": [unique_id], "name": strip["name"] or strip["id"], "manufacturer": "LED Controller"},
        "origin": {"name": "LED Controller", "sw_version": version},
        "components": {"light": light, **sliders, **sensors, **schedule},
    }


def _slider(param: str, unique_id: str, topic: str, availability: list) -> dict:
    label, minimum, maximum = SLIDERS[param]
    params_topic = f"{topic}/params"
    # Unavailable while the running effect does not have the parameter.
    used = f"{{{{ 'online' if value_json.{param} is defined else 'offline' }}}}"
    slider = {
        "platform": "number",
        "unique_id": f"{unique_id}_{param}",
        "name": label,
        "min": minimum,
        "max": maximum,
        "step": 1,
        "mode": "slider",
        "command_topic": f"{topic}/set",
        "command_template": f'{{"state": "ON", "param": {{"{param}": {{{{ value }}}}}}}}',
        "state_topic": params_topic,
        "value_template": f"{{{{ value_json.{param} | default('None') }}}}",
        "availability": [*availability, {"topic": params_topic, "value_template": used}],
        "availability_mode": "all",
    }
    if param in SLIDER_UNITS:
        slider["unit_of_measurement"] = SLIDER_UNITS[param]
    return slider


def _power_sensor(key: str, unique_id: str, topic: str, availability: list) -> dict:
    name, device_class, unit, state_class, value = POWER_SENSORS[key]
    return {
        "platform": "sensor",
        "unique_id": f"{unique_id}_{key}",
        "name": name,
        "device_class": device_class,
        "unit_of_measurement": unit,
        "state_class": state_class,
        "state_topic": f"{topic}/power",
        "value_template": value,
        "availability": availability,
        "availability_mode": "all",
    }


def _schedule_command(setting: str, value: str) -> str:
    # The state field is what makes it a command. It does not switch the strip.
    return f'{{"state": "ON", "schedule": {{"{setting}": {value}}}}}'


def _schedule_switch(name: str, setting: str) -> dict:
    return {
        "platform": "switch",
        "name": name,
        "payload_on": _schedule_command(setting, "true"),
        "payload_off": _schedule_command(setting, "false"),
        "value_template": f"{{{{ 'ON' if value_json.{setting} else 'OFF' }}}}",
        "state_on": "ON",
        "state_off": "OFF",
    }


def _schedule_time(name: str, setting: str) -> dict:
    return {
        "platform": "text",
        "name": name,
        "min": 0,
        "max": 5,
        "pattern": TIME_PATTERN,
        "command_template": _schedule_command(setting, "{{ value | to_json }}"),
        "value_template": f"{{{{ value_json.{setting} }}}}",
    }


def _schedule_controls(unique_id: str, topic: str, availability: list) -> dict:
    controls = {
        "schedule_enabled": _schedule_switch("Schedule", "enabled"),
        "schedule_sunset": _schedule_switch("Turn on at sunset", "on_at_sunset"),
        "schedule_on_time": _schedule_time("Turn on time", "on_time"),
        "schedule_offset": {
            "platform": "number",
            "name": "Sunset offset",
            "min": -MAX_OFFSET_MINUTES,
            "max": MAX_OFFSET_MINUTES,
            "step": 1,
            "mode": "box",
            "unit_of_measurement": "min",
            "command_template": _schedule_command("sunset_offset", "{{ value | int }}"),
            "value_template": "{{ value_json.sunset_offset }}",
        },
        "schedule_off_time": _schedule_time("Turn off time", "off_time"),
    }
    shared = {
        "entity_category": "config",
        "state_topic": f"{topic}/schedule",
        "command_topic": f"{topic}/set",
        "availability": availability,
        "availability_mode": "all",
    }
    return {key: {"unique_id": f"{unique_id}_{key}", **control, **shared} for key, control in controls.items()}


def params_payload(state: dict) -> dict:
    return {name: state["params"][name] for name in SLIDERS if name in state["params"]}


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
    if "range" in command:
        return "set_range", (command["range"],)
    if "schedule" in command:
        return "set_schedule", (command["schedule"],)
    if "param" in command:
        return _change_param(command["param"], state)
    if "effect" in command:
        return _start_effect(_effect_name(command["effect"]), command, state)
    if "color" in command:
        current = EFFECTS.get(state["effect"])
        recolorable = current is not None and current.color in COLOR_PARAMS
        return _start_effect(current.name if recolorable else SOLID_NAME, command, state)
    if "brightness" in command:
        return "set_brightness", (command["brightness"],)
    return "set_power", (True,)


def _change_param(param: object, state: dict) -> tuple[str, tuple]:
    if not isinstance(param, dict) or len(param) != 1:
        raise CatalogueError("param must be an object with one entry")
    [(name, value)] = param.items()
    # A parameter of the running effect, so that a late slider command cannot change another effect.
    if name not in SLIDERS or name not in state["params"]:
        raise CatalogueError(f"The running effect has no setting {name!r}")
    return "start_effect", (state["effect"], {name: value}, None)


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
