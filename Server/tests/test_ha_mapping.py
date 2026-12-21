import re

import pytest

from api.catalogue import EFFECTS, CatalogueError
from service.ha_mapping import HA_EFFECTS, command_call, discovery_payload, params_payload, state_payload, topic_id

SOLID = {"on": True, "brightness": 128, "rgb_color": [1, 2, 3], "effect": None, "params": {}}
BLINK = SOLID | {"effect": "blink"}
RAINBOW = SOLID | {"effect": "rainbow_cycle", "rgb_color": None}
RED = {"red": 255, "green": 0, "blue": 0}
HA_RED = {"r": 255, "g": 0, "b": 0}


@pytest.mark.parametrize("command,state,expected", [
    ({"state": "OFF", "brightness": 5}, BLINK, ("set_power", (False,))),
    ({"state": "ON"}, SOLID, ("set_power", (True,))),
    ({"state": "ON", "brightness": 9}, SOLID, ("set_brightness", (9,))),
    ({"state": "ON", "effect": "Pulsing: Blink"}, SOLID,
     ("start_effect", ("blink", {"red": 1, "green": 2, "blue": 3}, None))),
    ({"state": "ON", "effect": "Rainbow: Cycle", "color": HA_RED}, SOLID,
     ("start_effect", ("rainbow_cycle", {}, None))),
    ({"state": "ON", "effect": "off", "brightness": 9}, BLINK,
     ("start_effect", ("custom_color", {"red": 1, "green": 2, "blue": 3}, 9))),
    ({"state": "ON", "color": HA_RED}, BLINK, ("start_effect", ("blink", RED, None))),
    ({"state": "ON", "color": HA_RED}, BLINK | {"on": False}, ("start_effect", ("blink", RED, None))),
    ({"state": "ON", "color": HA_RED}, RAINBOW, ("start_effect", ("custom_color", RED, None))),
    ({"state": "ON", "color": HA_RED}, SOLID | {"effect": "fade"},
     ("start_effect", ("fade", {"from_red": 255, "from_green": 0, "from_blue": 0}, None))),
])
def test_command_call(command, state, expected):
    assert command_call(command, state) == expected


@pytest.mark.parametrize("command", [
    None, [], {}, {"state": "maybe"}, {"state": "ON", "effect": "nope"},
    {"state": "ON", "color": {"r": 1}}, {"state": "ON", "color": "red"},
])
def test_bad_command(command):
    with pytest.raises(CatalogueError):
        command_call(command, SOLID)


def test_state_payload():
    assert state_payload(SOLID) == {"state": "ON", "brightness": 128, "color_mode": "rgb",
                                    "color": {"r": 1, "g": 2, "b": 3}, "effect": "off"}
    assert state_payload(RAINBOW | {"on": False, "brightness": 0}) == {
        "state": "OFF", "effect": "Rainbow: Cycle"}
    assert state_payload(SOLID | {"effect": "from_a_newer_client"})["effect"] == "off"


def test_topic_id():
    assert topic_id("10000000abcd-0") == "10000000abcd-0"
    for raw in ("a b", "a+b", "a#b", "server", "ü"):
        assert re.fullmatch(r"[A-Za-z0-9_-]+", topic_id(raw)) and topic_id(raw) != raw
    assert topic_id("a b") != topic_id("a+b")


def test_discovery_payload():
    payload = discovery_payload({"id": "x-0", "name": "", "state": SOLID}, "ledctl", "1.2.3")
    assert payload["device"] == {"identifiers": ["ledctl_x-0"], "name": "x-0", "manufacturer": "LED Controller"}
    assert payload["origin"]["name"]
    light = payload["components"]["light"]
    effects = light.pop("effect_list")
    assert light == {
        "platform": "light",
        "unique_id": "ledctl_x-0",
        "default_entity_id": "light.led_x_0",
        "name": None,
        "schema": "json",
        "brightness": True,
        "supported_color_modes": ["rgb"],
        "effect": True,
        "flash": False,
        "transition": False,
        "command_topic": "ledctl/x-0/set",
        "state_topic": "ledctl/x-0/state",
        "availability": [{"topic": "ledctl/server/availability"}, {"topic": "ledctl/x-0/availability"}],
        "availability_mode": "all",
    }
    assert effects[0] == "off"
    assert len(effects) == len(EFFECTS) - 1
    assert effects[1:] == sorted(effects[1:])
    assert set(HA_EFFECTS.values()) == set(EFFECTS) - {"white", "custom_color"}
    assert not {"White", "Custom Color"} & set(effects)


def test_default_entity_id_uses_only_entity_id_characters():
    payload = discovery_payload({"id": "A b-0", "name": "", "state": SOLID}, "ledctl", "dev")
    assert re.fullmatch(r"light\.led_a_b_0_[0-9a-f]{8}", payload["components"]["light"]["default_entity_id"])


SCANNER = SOLID | {"effect": "scanner_effect",
                   "params": {"red": 1, "green": 2, "blue": 3, "tail_length": 8, "speed": 50}}


def test_slider_command_restarts_the_running_effect():
    assert command_call({"state": "ON", "param": {"speed": 80}}, SCANNER) == (
        "start_effect", ("scanner_effect", {"speed": 80}, None))


@pytest.mark.parametrize("param,state", [
    ({"percentage": 5}, SCANNER),
    ({"speed": 5}, SOLID),
    ({"red": 5}, SCANNER),
    ({}, SCANNER),
    ({"speed": 1, "tail_length": 1}, SCANNER),
    (5, SCANNER),
])
def test_bad_slider_command(param, state):
    with pytest.raises(CatalogueError):
        command_call({"state": "ON", "param": param}, state)


def test_params_payload():
    assert params_payload(SCANNER) == {"speed": 50, "tail_length": 8}
    assert params_payload(SOLID) == {}


def test_discovery_has_the_sliders():
    components = discovery_payload({"id": "x-0", "name": "", "state": SOLID}, "ledctl", "1")["components"]
    assert list(components)[:5] == ["light", "speed", "tail_length", "sparkle_count", "percentage"]
    assert components["speed"] == {
        "platform": "number",
        "unique_id": "ledctl_x-0_speed",
        "name": "Speed",
        "min": 1,
        "max": 100,
        "step": 1,
        "mode": "slider",
        "command_topic": "ledctl/x-0/set",
        "command_template": '{"state": "ON", "param": {"speed": {{ value }}}}',
        "state_topic": "ledctl/x-0/params",
        "value_template": "{{ value_json.speed | default('None') }}",
        "availability": [
            {"topic": "ledctl/server/availability"},
            {"topic": "ledctl/x-0/availability"},
            {"topic": "ledctl/x-0/params",
             "value_template": "{{ 'online' if value_json.speed is defined else 'offline' }}"},
        ],
        "availability_mode": "all",
    }
    assert components["percentage"]["unit_of_measurement"] == "%"


def test_every_slider_range_matches_the_catalogue():
    components = discovery_payload({"id": "x-0", "name": "", "state": SOLID}, "ledctl", "1")["components"]
    for effect in EFFECTS.values():
        for param in effect.params:
            if param.name in components:
                assert (components[param.name]["min"], components[param.name]["max"]) == (param.min, param.max)


POWERED = SOLID | {"power": {"watts": 12.5, "energy_wh": 1500.0}}


def test_discovery_has_power_sensors_only_for_a_strip_that_reports_them():
    # Only the platform: Home Assistant then removes what an older message of this strip added.
    without = discovery_payload({"id": "x-0", "name": "", "state": SOLID}, "ledctl", "1")["components"]
    assert (without["power"], without["energy"]) == ({"platform": "sensor"}, {"platform": "sensor"})

    components = discovery_payload({"id": "x-0", "name": "", "state": POWERED}, "ledctl", "1")["components"]
    availability = components["light"]["availability"]
    assert components["power"] == {
        "platform": "sensor",
        "unique_id": "ledctl_x-0_power",
        "name": "Power",
        "device_class": "power",
        "unit_of_measurement": "W",
        "state_class": "measurement",
        "state_topic": "ledctl/x-0/power",
        "value_template": "{{ value_json.watts }}",
        "availability": availability,
        "availability_mode": "all",
    }
    assert components["energy"] == {
        "platform": "sensor",
        "unique_id": "ledctl_x-0_energy",
        "name": "Energy",
        "device_class": "energy",
        "unit_of_measurement": "kWh",
        "state_class": "total_increasing",
        "state_topic": "ledctl/x-0/power",
        "value_template": "{{ (value_json.energy_wh / 1000) | round(3) }}",
        "availability": availability,
        "availability_mode": "all",
    }


SCHEDULE = {"enabled": True, "on_at_sunset": False, "on_time": "18:00", "sunset_offset": 0, "off_time": ""}


def test_discovery_has_schedule_controls_only_for_a_strip_with_a_schedule():
    keys = ["schedule_enabled", "schedule_sunset", "schedule_on_time", "schedule_offset", "schedule_off_time"]
    without = discovery_payload({"id": "x-0", "name": "", "state": SOLID}, "ledctl", "1")["components"]
    assert [without[key] for key in keys] == [
        {"platform": platform} for platform in ("switch", "switch", "text", "number", "text")
    ]

    state = SOLID | {"schedule": SCHEDULE}
    components = discovery_payload({"id": "x-0", "name": "", "state": state}, "ledctl", "1")["components"]
    assert [components[key]["platform"] for key in keys] == ["switch", "switch", "text", "number", "text"]
    assert [components[key]["name"] for key in keys] == [
        "Schedule", "Turn on at sunset", "Turn on time", "Sunset offset", "Turn off time"]
    for key in keys:
        entity = components[key]
        assert entity["unique_id"] == f"ledctl_x-0_{key}"
        assert (entity["state_topic"], entity["command_topic"]) == ("ledctl/x-0/schedule", "ledctl/x-0/set")
        assert entity["entity_category"] == "config"
        assert entity["availability"] == components["light"]["availability"]
    assert components["schedule_enabled"]["payload_off"] == '{"state": "ON", "schedule": {"enabled": false}}'
    assert components["schedule_on_time"]["command_template"] == (
        '{"state": "ON", "schedule": {"on_time": {{ value | to_json }}}}')
    assert (components["schedule_offset"]["min"], components["schedule_offset"]["max"]) == (-120, 120)
    pattern = components["schedule_off_time"]["pattern"]
    assert re.fullmatch(pattern, "") and re.fullmatch(pattern, "23:59") and not re.fullmatch(pattern, "24:00")


def test_schedule_command():
    changes = {"on_time": ""}
    assert command_call({"state": "ON", "schedule": changes}, SOLID) == ("set_schedule", (changes,))


def test_range_command():
    painted = {"first": 1, "last": 5, "color": [255, 0, 0]}
    assert command_call({"state": "ON", "range": painted}, SOLID) == ("set_range", (painted,))
