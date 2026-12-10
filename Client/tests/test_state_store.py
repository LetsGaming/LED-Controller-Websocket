import json
import logging
import os

import pytest

from led import state_store

STATE = {
    "version": 2,
    "on": True,
    "brightness": 90,
    "effect": "blink",
    "args": {"red": 1},
    "last_event_at": None,
    "memory": {},
    "color": None,
    "energy_wh": 0.0,
    "schedule": None,
    "ranges": [],
}


@pytest.fixture
def path(tmp_path):
    return str(tmp_path / "state.json")


def write(path, content):
    with open(path, "w", encoding="utf-8") as file:
        file.write(content)


def test_missing_file_gives_none(path):
    assert state_store.load(path) is None


def test_round_trip_leaves_no_temp_file(path, tmp_path):
    state_store.save(path, STATE)
    assert state_store.load(path) == STATE
    assert os.listdir(tmp_path) == ["state.json"]


@pytest.mark.parametrize("content", [
    "", "{trunc", "[]", "null", "{}", "[" * 100000,
    '{"version": 2, "brightness": "x"}',
    json.dumps(STATE | {"version": 3}),
    json.dumps(STATE | {"on": 1}),
    json.dumps(STATE | {"brightness": True}),
    json.dumps(STATE | {"brightness": 256}),
    json.dumps(STATE | {"effect": []}),
    json.dumps(STATE | {"args": []}),
    json.dumps(STATE | {"last_event_at": 5}),
    '{"type": "special", "animation_name": 5}',
    '{"type": "special", "animation_name": "blink", "args": []}',
])
def test_invalid_file_is_removed(path, content):
    write(path, content)
    assert state_store.load(path) is None
    assert not os.path.exists(path)


def test_non_utf8_file_is_removed(path):
    with open(path, "wb") as file:
        file.write(b"\xff\xfe\x00")
    assert state_store.load(path) is None
    assert not os.path.exists(path)


def test_state_without_memory_loads_empty_memory(path):
    write(path, json.dumps({key: value for key, value in STATE.items() if key != "memory"}))
    assert state_store.load(path)["memory"] == {}


def test_bad_memory_is_dropped_and_state_kept(path):
    write(path, json.dumps(STATE | {"memory": []}))
    assert state_store.load(path) == STATE


def test_legacy_file_is_converted(path):
    write(path, json.dumps({"type": "standard", "animation_name": "rainbow_cycle", "brightness": 90}))
    assert state_store.load(path) == {
        "version": 2, "on": True, "brightness": 90,
        "effect": "rainbow_cycle", "args": {}, "last_event_at": None, "memory": {},
        "color": None,
        "energy_wh": 0.0,
        "schedule": None,
        "ranges": [],
    }


def test_legacy_null_args_are_converted(path):
    write(path, json.dumps({"type": "standard", "animation_name": "white", "args": None, "brightness": 90}))
    assert state_store.load(path)["args"] == {}


@pytest.mark.parametrize("brightness", ["The LED-Strip is turned OFF!", 999, True, None])
def test_legacy_unusable_brightness_is_none(path, brightness):
    write(path, json.dumps({"type": "start", "animation_name": "white", "args": {}, "brightness": brightness}))
    assert state_store.load(path)["brightness"] is None


def test_unreadable_path_gives_none(tmp_path, caplog):
    assert state_store.load(str(tmp_path)) is None
    assert [r for r in caplog.records if r.levelno == logging.ERROR]


@pytest.mark.parametrize("failing", ["replace", "fsync"])
def test_save_error_is_logged_and_keeps_the_old_file(path, tmp_path, monkeypatch, caplog, failing):
    state_store.save(path, STATE)

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(os, failing, fail)
    state_store.save(path, STATE | {"brightness": 1})
    assert state_store.load(path) == STATE
    assert os.listdir(tmp_path) == ["state.json"]
    assert [r for r in caplog.records if r.levelno == logging.ERROR]
