import json
from pathlib import Path

import jinja2
import pytest
import yaml

from api.ranges import validate_range
from service.ha_mapping import command_call, discovery_payload

BLUEPRINT = Path(__file__).resolve().parents[2] / "homeassistant/blueprints/script/set_led_range.yaml"
STATE = {"on": True, "brightness": 128, "rgb_color": None, "effect": None, "params": {}}


class Loader(yaml.SafeLoader):
    pass


Loader.add_constructor("!input", lambda loader, node: loader.construct_scalar(node))


@pytest.fixture(scope="module")
def blueprint():
    return yaml.load(BLUEPRINT.read_text(encoding="utf-8"), Loader)


def render(template, strip_id, **fields):
    environment = jinja2.Environment()
    environment.filters["to_json"] = json.dumps
    environment.filters["bool"] = bool
    # Home Assistant returns the identifiers of a device as a set of (domain, id).
    environment.globals["device_attr"] = lambda device, name: {("mqtt", f"ledctl_{strip_id}")}
    return environment.from_string(template).render(base_topic="ledctl", strip="device", **fields)


def test_has_the_fields_of_the_form(blueprint):
    assert blueprint["blueprint"]["domain"] == "script"
    assert list(blueprint["fields"]) == ["strip", "first", "last", "color", "clear"]


def test_lists_the_strips_of_this_project(blueprint):
    [chosen] = blueprint["fields"]["strip"]["selector"]["device"]["filter"]
    device = discovery_payload({"id": "x-0", "name": "", "state": STATE}, "ledctl", "1")["device"]
    assert chosen == {"integration": "mqtt", "manufacturer": device["manufacturer"]}


@pytest.mark.parametrize("fields", [
    {"first": 11, "last": 20, "color": [255, 0, 0], "clear": True},
    {"first": 1.0, "last": 1.0, "color": [0, 0, 0]},
])
def test_publishes_a_command_that_the_server_accepts(blueprint, fields):
    [step] = blueprint["sequence"]
    assert step["action"] == "mqtt.publish"
    assert render(step["data"]["topic"], "10000000abcd-0", **fields) == "ledctl/10000000abcd-0/set"

    method, (command,) = command_call(json.loads(render(step["data"]["payload"], "x", **fields)), STATE)

    assert method == "set_range"
    assert validate_range(command) == {
        "first": int(fields["first"]), "last": int(fields["last"]), "color": fields["color"],
        "clear": fields.get("clear", False),
    }
