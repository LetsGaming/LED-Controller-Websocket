import json
import time
from dataclasses import asdict

import pytest

from api.catalogue import EFFECTS, CatalogueError
from service.strip_service import StripService
from websocket.strip_hub import StripError, StripTimeout, UnknownStrip

STATE = {"on": True, "brightness": 128, "rgb_color": None, "effect": None, "params": {}}


class FakeHub:
    def __init__(self, ids=("a", "b", "c")):
        self.ids = list(ids)
        self.sent = []
        self.failures = {}
        self.delay = 0

    def strips(self):
        return [self._strip(strip_id) for strip_id in self.ids]

    def get(self, strip_id):
        return self._strip(strip_id) if strip_id in self.ids else None

    def send(self, strip_id, command, args):
        self.sent.append((strip_id, command, args))
        time.sleep(self.delay)
        if strip_id in self.failures:
            raise self.failures[strip_id]
        if strip_id not in self.ids:
            raise UnknownStrip(strip_id)
        return self._strip(strip_id)

    def _strip(self, strip_id):
        return {"id": strip_id, "name": f"Strip {strip_id}", "state": dict(STATE)}


@pytest.fixture
def hub():
    return FakeHub()


@pytest.fixture
def service(hub):
    return StripService(hub)


def test_list_and_get_return_strips(service, hub):
    assert service.list() == hub.strips()
    assert service.get("b") == hub.get("b")


def test_get_unknown_strip(service):
    with pytest.raises(UnknownStrip):
        service.get("x")


def test_commands_send_and_return_the_strip(service, hub):
    assert service.set_power("a", False) == hub.get("a")
    assert service.set_brightness("b", 0) == hub.get("b")
    assert hub.sent == [("a", "set_power", {"on": False}), ("b", "set_brightness", {"brightness": 0})]


@pytest.mark.parametrize("value", ["true", 1, None])
def test_power_requires_bool(service, hub, value):
    with pytest.raises(CatalogueError):
        service.set_power("a", value)
    assert hub.sent == []


@pytest.mark.parametrize("value", [-1, 256, "10", True, None])
def test_brightness_range(service, hub, value):
    with pytest.raises(CatalogueError):
        service.set_brightness("a", value)
    assert hub.sent == []


def test_effect_sends_only_given_params(service, hub):
    service.start_effect("a", "blink", {"red": 1})
    service.start_effect("a", "blink", None, 0)
    assert hub.sent == [
        ("a", "start_effect", {"effect": "blink", "params": {"red": 1}}),
        ("a", "start_effect", {"effect": "blink", "params": {}, "brightness": 0}),
    ]


@pytest.mark.parametrize("value", [256, -1, True, "1"])
def test_effect_brightness_range(service, hub, value):
    with pytest.raises(CatalogueError):
        service.start_effect("a", "blink", None, value)
    assert hub.sent == []


def test_effects_describes_the_catalogue(service):
    effects = service.effects()

    assert effects == [asdict(effect) for effect in EFFECTS.values()]
    json.dumps(effects)


def test_all_uses_strip_ids(service, hub):
    results = service.all_power(True)

    assert sorted(strip_id for strip_id, _, _ in hub.sent) == ["a", "b", "c"]
    assert results == [
        {"id": strip_id, "name": f"Strip {strip_id}", "ok": True, "error": None} for strip_id in "abc"
    ]


def test_all_reports_each_failure(hub):
    hub.ids = ["a", "b", "c", "d", "e"]
    hub.failures = {
        "b": StripTimeout("No reply"),
        "c": StripError("hardware", "LED write failed"),
        "d": UnknownStrip("d"),
        "e": RuntimeError("secret detail"),
    }

    results = StripService(hub).all_brightness(10)

    assert [(result["id"], result["ok"]) for result in results] == [
        ("a", True), ("b", False), ("c", False), ("d", False), ("e", False)
    ]
    assert [result["error"] for result in results[1:]] == [
        {"code": "strip_timeout", "message": "No reply"},
        {"code": "strip_error", "message": "hardware: LED write failed"},
        {"code": "unknown_strip", "message": "Unknown strip: 'd'"},
        {"code": "internal", "message": "Internal error"},
    ]


def test_all_runs_in_parallel(service, hub):
    hub.delay = 0.3
    started = time.monotonic()

    service.all_effect("white", None)

    assert time.monotonic() - started < 0.6
    assert len(hub.sent) == 3


@pytest.mark.parametrize("call", [
    lambda service: service.all_power("on"),
    lambda service: service.all_brightness(256),
    lambda service: service.all_effect("blink", {"blinking_speed": 0}),
    lambda service: service.all_effect("nope", {}),
])
def test_all_validates_before_sending(service, hub, call):
    with pytest.raises(CatalogueError):
        call(service)
    assert hub.sent == []


def test_all_with_no_strips_returns_empty():
    assert StripService(FakeHub(ids=())).all_power(True) == []


@pytest.mark.parametrize("failure", [
    UnknownStrip("x\nforged"),
    StripTimeout("No reply\nforged"),
    StripError("hardware", "failed\nforged"),
])
def test_strip_text_cannot_add_a_log_line(hub, caplog, failure):
    hub.ids = ["x\nforged"]
    hub.failures = {"x\nforged": failure}

    StripService(hub).all_power(True)

    [record] = caplog.records
    assert "\n" not in record.getMessage()
