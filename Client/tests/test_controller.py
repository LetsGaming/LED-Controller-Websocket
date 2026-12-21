import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from led.catalogue import EFFECTS, CatalogueError, validate_args
from led.controller import EFFECT_CLASSES, LEDController
from led.state_store import load
from utils.utils import Color

ROOT = Path(__file__).resolve().parents[2]
OFF_MESSAGE = "The LED-Strip is turned OFF!"


@pytest.fixture
def controller(make_controller):
    return make_controller()


def write(path, data):
    with open(path, "w", encoding="utf-8") as file:
        file.write(data if isinstance(data, str) else json.dumps(data))


def pixels(controller):
    controller.animation_thread.join(timeout=5)
    return [controller.strip.getPixelColor(i) for i in range(controller.strip.numPixels())]


def test_effect_classes_cover_the_catalogue():
    assert EFFECT_CLASSES.keys() == EFFECTS.keys()


@pytest.mark.parametrize("content", ["{trunc", "[]", "null", '{"version": 2, "brightness": "x"}'])
def test_bad_file_is_discarded(content, make_controller, state_path):
    write(state_path, content)
    assert make_controller().snapshot()["effect"] is None
    assert not os.path.exists(state_path) or load(state_path) is not None


@pytest.mark.parametrize("effect,args", [
    ("blink", {"speed": "x"}),
    ("blink", {"extra": 1}),
    ("nope", {}),
])
def test_saved_effect_with_bad_arguments_is_dropped(effect, args, make_controller, state_path):
    write(state_path, {"type": "special", "animation_name": effect, "args": args, "brightness": 90})
    state = make_controller().snapshot()
    assert (state["effect"], state["brightness"]) == ("custom_color", 90)
    assert state["args"] == validate_args("custom_color", None)
    assert load(state_path) == state


def test_failed_effect_is_not_saved(controller):
    controller.set_power(True)
    controller.start_effect("custom_color", {"red": 1, "green": 2, "blue": 3})
    with pytest.raises(CatalogueError):
        controller.start_effect("blink", {"speed": "x"})
    assert load(controller.state_path)["effect"] == "custom_color"
    assert pixels(controller)[0] == Color(1, 2, 3)


def test_start_effect_saves_complete_arguments(controller):
    controller.set_power(True)
    controller.start_effect("blink", None)
    assert load(controller.state_path)["args"] == {"red": 255, "green": 147, "blue": 41, "speed": 50}


def test_effect_arguments_are_remembered(controller, make_controller):
    controller.start_effect("blink", {"red": 1, "speed": 5})
    controller.start_effect("white", None)
    controller.start_effect("blink", {"green": 2})
    # "white" in between picked white.
    assert controller.snapshot()["args"] == {"red": 255, "green": 2, "blue": 255, "speed": 5}
    controller.start_effect("white", None)
    restarted = make_controller()
    restarted.start_effect("blink", None)
    assert restarted.snapshot()["args"]["speed"] == 5


def test_invalid_remembered_arguments_are_dropped(make_controller, state_path):
    write(state_path, {"version": 2, "on": False, "brightness": 90, "effect": None, "args": {},
                       "last_event_at": None, "memory": {"blink": {"speed": 999}}})
    controller = make_controller()
    controller.start_effect("blink", None)
    assert controller.snapshot()["args"] == validate_args("blink", None)


def test_one_invalid_remembered_value_keeps_the_others(make_controller, state_path):
    write(state_path, {"version": 2, "on": False, "brightness": 90, "effect": None, "args": {},
                       "last_event_at": None, "memory": {"blink": {"red": 1, "speed": 999, "extra": 2}}})
    controller = make_controller()
    controller.start_effect("blink", None)
    assert controller.snapshot()["args"] == validate_args("blink", {"red": 1})


def test_saved_arguments_without_memory_are_remembered(make_controller, state_path):
    args = {"red": 1, "green": 2, "blue": 3, "speed": 7}
    write(state_path, {"version": 2, "on": False, "brightness": 90, "effect": "blink", "args": args,
                       "last_event_at": None})
    controller = make_controller()
    controller.start_effect("rainbow_cycle", None)
    controller.start_effect("blink", None)
    assert controller.snapshot()["args"] == args


def test_effect_with_brightness(controller):
    controller.start_effect("custom_color", {"red": 1}, 40)
    assert (controller.get_online_state(), controller.get_brightness()) == (True, 40)


@pytest.mark.parametrize("value", [-1, 256, "1", True])
def test_effect_with_bad_brightness_changes_nothing(controller, value):
    controller.start_effect("white", None, 50)
    with pytest.raises(CatalogueError):
        controller.start_effect("blink", None, value)
    assert (controller.snapshot()["effect"], controller.get_brightness()) == ("white", 50)


def test_snapshot_is_a_copy(controller):
    controller.set_power(True)
    controller.start_effect("custom_rainbow_cycle", None)
    controller.snapshot()["args"]["colors"][0][0] = 7
    assert controller.snapshot()["args"]["colors"][0][0] == 255


def test_effect_turns_strip_on(controller):
    controller.start_effect("custom_color", {"red": 1, "green": 2, "blue": 3})
    assert controller.snapshot()["on"] is True
    assert load(controller.state_path)["on"] is True
    assert set(pixels(controller)) == {Color(1, 2, 3)}


def test_brightness_turns_strip_on(controller):
    controller.start_effect("custom_color", {"red": 1, "green": 2, "blue": 3})
    controller.set_power(False)
    controller.set_brightness(10)
    state = load(controller.state_path)
    assert (state["on"], state["brightness"], state["effect"]) == (True, 10, "custom_color")
    assert controller.strip.getBrightness() == 10
    assert set(pixels(controller)) == {Color(1, 2, 3)}


def test_brightness_on_a_fresh_strip_shows_default_colour(controller):
    controller.set_brightness(10)
    assert controller.state()["rgb_color"] == [255, 147, 41]
    assert any(pixels(controller))


def test_power_on_without_effect_shows_default_colour(controller):
    controller.set_power(True)
    state = controller.state()
    assert (state["on"], state["rgb_color"], state["effect"]) == (True, [255, 147, 41], None)
    assert load(controller.state_path)["effect"] == "custom_color"
    assert any(pixels(controller))


def test_power_on_a_lit_strip_without_effect_shows_default_colour(make_controller, state_path):
    write(state_path, {"version": 2, "on": True, "brightness": 90, "effect": None, "args": {}, "last_event_at": None})
    controller = make_controller()
    controller.set_power(True)
    assert controller.snapshot()["effect"] == "custom_color"


@pytest.mark.parametrize("command", [
    lambda controller: controller.set_power(True),
    lambda controller: controller.set_brightness(10),
    lambda controller: controller.start_effect("white", None),
    lambda controller: controller.start_effect("white", None, 10),
])
def test_failed_turn_on_leaves_the_strip_off(controller, monkeypatch, command):
    def fail(thread):
        raise RuntimeError("can't start new thread")

    before = controller.snapshot()
    with monkeypatch.context() as patch:
        patch.setattr(threading.Thread, "start", fail)
        with pytest.raises(RuntimeError):
            command(controller)
    assert controller.snapshot() == before
    assert controller.strip.getBrightness() == before["brightness"]


@pytest.mark.parametrize("effect,rgb,reported", [
    ("white", [255, 255, 255], None),
    ("custom_color", [255, 147, 41], None),
    ("blink", [255, 147, 41], "blink"),
    ("fade", [255, 147, 41], "fade"),
    ("rainbow_cycle", None, "rainbow_cycle"),
    ("custom_rainbow_cycle", None, "custom_rainbow_cycle"),
])
def test_wire_state(controller, effect, rgb, reported):
    controller.start_effect(effect, None)
    state = controller.state()
    assert state.pop("power").keys() == {"watts", "energy_wh"}
    assert state == {
        "on": True,
        "brightness": 200,
        "rgb_color": rgb,
        "effect": reported,
        "params": validate_args(effect, None),
    }


def test_wire_state_of_a_fresh_strip(controller):
    state = controller.state()
    del state["power"]
    assert state == {"on": False, "brightness": 200, "rgb_color": None, "effect": None, "params": {}}


@pytest.mark.parametrize("value", ["100", 1.5, True, None, -1, 256])
def test_set_brightness_rejects(controller, value):
    controller.set_power(True)
    with pytest.raises(CatalogueError):
        controller.set_brightness(value)
    assert controller.get_brightness() == 200


@pytest.mark.parametrize("value", [1, "true", None])
def test_set_power_rejects_non_bool(controller, value):
    with pytest.raises(CatalogueError):
        controller.set_power(value)


@pytest.mark.parametrize("effect", [None, "nope"])
def test_restored_on_state_without_a_usable_effect_shows_default_colour(effect, make_controller, state_path):
    write(state_path, {"version": 2, "on": True, "brightness": 90, "effect": effect, "args": {}, "last_event_at": None})
    controller = make_controller()
    state = controller.state()
    assert (state["on"], state["rgb_color"], state["effect"]) == (True, [255, 147, 41], None)
    assert set(pixels(controller)) == {Color(255, 147, 41)}


@pytest.mark.parametrize("command", [
    lambda controller: controller.start_effect("white", None),
    lambda controller: controller.set_brightness(10),
])
def test_turning_on_starts_exactly_one_animation(controller, monkeypatch, command):
    controller.start_effect("rainbow_cycle", None)
    controller.set_power(False)
    started = []
    start = controller._start_animation
    monkeypatch.setattr(controller, "_start_animation", lambda name, *args: (started.append(name), start(name, *args)))
    command(controller)
    assert len(started) == 1


@pytest.mark.parametrize("configured,expected", [(999, 255), (-5, 0)])
def test_configured_brightness_is_clamped(configured, expected, strip_config, state_path):
    strip_config["LED_BRIGHTNESS"] = configured
    controller = LEDController(strip_config, {"disable_provider": True}, state_path)
    assert controller.get_brightness() == expected
    assert controller.strip.getBrightness() == expected


def test_set_power_twice_succeeds(controller):
    changes = []
    controller.on_change = lambda: changes.append(controller.snapshot()["on"])
    controller.set_power(True)
    controller.set_power(True)
    controller.set_power(False)
    controller.set_power(False)
    assert changes == [True, False]


def test_on_change_follows_each_change(controller):
    changes = []
    controller.set_power(True)
    controller.on_change = lambda: changes.append(1)
    controller.set_brightness(5)
    controller.start_effect("white", None)
    assert len(changes) == 2


def test_on_change_runs_outside_the_lock(controller):
    seen = []

    def on_change():
        reader = threading.Thread(target=lambda: seen.append(controller.snapshot()["on"]))
        reader.start()
        reader.join(timeout=2)

    controller.on_change = on_change
    controller.set_power(True)
    assert seen == [True]


def test_failing_on_change_does_not_fail_the_command(controller):
    def broken():
        raise RuntimeError("boom")

    controller.on_change = broken
    controller.set_power(True)
    assert controller.get_online_state() is True


def test_power_off_clears_and_power_on_resumes(controller):
    controller.set_power(True)
    controller.start_effect("custom_color", {"red": 1, "green": 2, "blue": 3})
    controller.set_power(False)
    assert not any(controller.strip.getPixelColor(i) for i in range(30))
    controller.set_power(True)
    assert set(pixels(controller)) == {Color(1, 2, 3)}


def test_restart_restores_off_state(make_controller):
    first = make_controller()
    first.set_power(True)
    first.set_brightness(90)
    first.set_power(False)
    second = make_controller()
    assert second.snapshot()["on"] is False and second.snapshot()["brightness"] == 90
    assert second.strip.getBrightness() == 90


def test_restored_off_strip_holds_the_effect(make_controller):
    first = make_controller()
    first.set_power(True)
    first.start_effect("custom_color", {"red": 1, "green": 2, "blue": 3})
    first.set_power(False)
    second = make_controller()
    assert second.animation_thread is None
    second.set_power(True)
    assert set(pixels(second)) == {Color(1, 2, 3)}


@pytest.mark.parametrize("legacy_type,name,args", [
    ("start", "custom_color", {"red": 1, "green": 2, "blue": 3}),
    ("standard", "rainbow_cycle", None),
    ("custom", "color_wipe", {"red": 1, "green": 2, "blue": 3}),
    ("special", "blink", {"red": 1, "green": 2, "blue": 3, "speed": 2}),
])
def test_legacy_file_is_restored(legacy_type, name, args, make_controller, state_path):
    legacy = {"type": legacy_type, "animation_name": name, "brightness": 90}
    if args is not None:
        legacy["args"] = args
    write(state_path, legacy)
    controller = make_controller()
    state = controller.snapshot()
    assert (state["on"], state["effect"], state["args"], state["brightness"]) == (True, name, validate_args(name, args), 90)
    assert controller.animation_thread is not None
    assert load(state_path) == state


def test_legacy_offline_brightness_string_uses_config_default(make_controller, state_path):
    write(state_path, {"type": "standard", "animation_name": "rainbow_cycle", "brightness": OFF_MESSAGE})
    assert make_controller().snapshot()["brightness"] == 200


def test_last_event_at_survives_a_restart(make_controller, state_path):
    stored = {"version": 2, "on": False, "brightness": 5, "effect": None, "args": {}, "last_event_at": "x"}
    write(state_path, stored)
    make_controller().set_power(True)
    assert load(state_path)["last_event_at"] == "x"


def test_failed_thread_start_does_not_block_power_off(controller, monkeypatch):
    def fail(thread):
        raise RuntimeError("can't start new thread")

    controller.set_power(True)
    with monkeypatch.context() as patch:
        patch.setattr(threading.Thread, "start", fail)
        with pytest.raises(RuntimeError):
            controller.start_effect("rainbow_cycle", None)
    assert controller.animation_thread is None
    controller.set_power(False)
    assert controller.get_online_state() is False


def test_save_error_does_not_fail_the_command(controller, monkeypatch):
    def fail(*args):
        raise OSError("read-only")

    monkeypatch.setattr(os, "replace", fail)
    controller.set_power(True)
    controller.set_brightness(10)
    controller.start_effect("white", None)
    assert controller.snapshot()["effect"] == "white"


@pytest.mark.parametrize("name,args", [
    ("white", None),
    ("custom_color", {"red": 255, "green": 255, "blue": 255}),
    ("custom_fill", {"red": 1, "green": 2, "blue": 3, "percentage": 100}),
])
def test_static_effect_is_redrawn_after_brightness_change(controller, name, args):
    controller.set_power(True)
    controller.set_brightness(100)
    controller.start_effect(name, args)
    before = pixels(controller)
    for i in range(30):
        controller.strip.setPixelColor(i, 0)
    controller.set_brightness(200)
    after = pixels(controller)
    expected = before[0] if name == "custom_fill" else Color(161, 161, 161)
    assert set(after) == {expected}
    controller.set_brightness(100)
    assert pixels(controller) == before


def test_concurrent_power_and_effect_leave_one_thread(controller):
    baseline = threading.active_count()
    errors = []

    def power():
        for i in range(50):
            controller.set_power(i % 2 == 0)
        controller.set_power(True)

    def effect():
        for _ in range(50):
            try:
                controller.start_effect("rainbow_cycle", None)
            except Exception as error:
                errors.append(error)

    threads = [threading.Thread(target=power), threading.Thread(target=effect)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert not any(thread.is_alive() for thread in threads)
    assert not errors
    assert threading.active_count() <= baseline + 1
    controller.set_power(False)
    assert threading.active_count() == baseline


def test_stop_before_the_thread_runs_is_not_lost(strip):
    animation = EFFECT_CLASSES["rainbow_cycle"](strip, speed=50)
    animation.stopAnimation = True
    thread = threading.Thread(target=animation.start, daemon=True)
    thread.start()
    thread.join(timeout=2)
    assert not thread.is_alive()


def test_yoyo_theater_stops_quickly_on_a_short_strip(strip_config, make_controller):
    strip_config["LED_COUNT"] = 8
    controller = make_controller()
    controller.set_power(True)
    controller.start_effect("yoyo_theater", {"speed": 1})
    time.sleep(0.2)
    thread = controller.animation_thread
    started = time.monotonic()
    controller.set_power(False)
    assert time.monotonic() - started < 1
    assert not thread.is_alive()


def test_fatal_error_exits_with_code_1(tmp_path):
    client = tmp_path / "Client"
    shutil.copytree(ROOT / "Client", client, ignore=shutil.ignore_patterns("config.json", "logs", "__pycache__"))
    env = {**os.environ, "PYTHONPATH": str(ROOT / "tests" / "fakes")}
    result = subprocess.run([sys.executable, "main.py"], cwd=client, env=env, capture_output=True, timeout=30)
    assert result.returncode == 1


def test_picked_colour_follows_the_effect(controller):
    controller.start_effect("blink", {"red": 0, "green": 255, "blue": 0})
    controller.start_effect("custom_color", {"red": 255, "green": 0, "blue": 0})
    controller.start_effect("rainbow_cycle", None)
    controller.start_effect("blink", None)
    assert controller.state()["rgb_color"] == [255, 0, 0]
    controller.start_effect("fade", None)
    assert controller.state()["rgb_color"] == [255, 0, 0]


def test_a_picked_fade_colour_follows_the_effect(controller):
    controller.start_effect("fade", {"from_red": 4, "from_green": 5, "from_blue": 6})
    controller.start_effect("blink", None)
    assert controller.state()["rgb_color"] == [4, 5, 6]


def test_picked_colour_survives_a_restart(controller, make_controller):
    controller.start_effect("custom_color", {"red": 1, "green": 2, "blue": 3})
    controller.start_effect("rainbow_cycle", None)
    restarted = make_controller()
    restarted.start_effect("blink", None)
    assert restarted.state()["rgb_color"] == [1, 2, 3]


def test_a_setting_change_does_not_bring_back_an_old_colour(controller):
    controller.start_effect("blink", {"red": 1, "green": 2, "blue": 3})
    controller.start_effect("custom_color", {"red": 9, "green": 9, "blue": 9})
    controller.start_effect("blink", {"speed": 70})
    assert controller.state()["rgb_color"] == [9, 9, 9]


def test_retired_speed_keeps_effect_and_colour(make_controller, state_path):
    write(state_path, {"version": 2, "on": False, "brightness": 90, "effect": "blink",
                       "args": {"red": 1, "green": 2, "blue": 3, "blinking_speed": 7}, "last_event_at": None})
    snapshot = make_controller().snapshot()
    assert (snapshot["effect"], snapshot["color"]) == ("blink", [1, 2, 3])
    assert snapshot["args"]["speed"] == 50


@pytest.mark.parametrize("color", ["red", [1, 2], [1, 2, 999], [True, 0, 0]])
def test_bad_saved_colour_keeps_the_rest(color, make_controller, state_path):
    write(state_path, {"version": 2, "on": False, "brightness": 90, "effect": None, "args": {},
                       "last_event_at": None, "color": color})
    snapshot = make_controller().snapshot()
    assert (snapshot["brightness"], snapshot["color"]) == (90, None)


@pytest.mark.parametrize("setting,expected", [
    ({}, Color(127, 127, 127)),
    ({"WHITE_LIMIT": True}, Color(127, 127, 127)),
    ({"WHITE_LIMIT": "no"}, Color(127, 127, 127)),
    ({"WHITE_LIMIT": False}, Color(255, 255, 255)),
])
def test_white_limit_is_a_setting(setting, expected, strip_config, make_controller):
    strip_config.update(setting)
    controller = make_controller()
    controller.start_effect("white", None, 255)
    assert pixels(controller)[0] == expected


def test_white_limit_follows_a_brightness_change(controller):
    controller.start_effect("white", None, 100)
    assert pixels(controller)[0] == Color(255, 255, 255)
    controller.set_brightness(255)
    assert pixels(controller)[0] == Color(127, 127, 127)


def test_white_from_before_an_update_is_the_remembered_colour(make_controller, state_path):
    write(state_path, {"version": 2, "on": False, "brightness": 90, "effect": "white", "args": {},
                       "last_event_at": None})
    controller = make_controller()
    controller.start_effect("blink", None)
    assert controller.state()["rgb_color"] == [255, 255, 255]


def test_plain_colour_from_before_an_update_is_the_remembered_colour(make_controller, state_path):
    write(state_path, {"version": 2, "on": False, "brightness": 90, "effect": "rainbow_cycle", "args": {},
                       "last_event_at": None, "memory": {"custom_color": {"red": 1, "green": 2, "blue": 3}}})
    controller = make_controller()
    controller.start_effect("blink", None)
    assert controller.state()["rgb_color"] == [1, 2, 3]


def test_random_bounce_keeps_its_colour_when_a_setting_changes(controller):
    controller.start_effect("random_bounce", None)
    first = controller._animation
    controller.start_effect("random_bounce", {"speed": 80})
    assert controller._animation is not first
    assert controller._animation.color == first.color


def test_random_bounce_picks_a_new_colour_when_selected_again(controller, monkeypatch):
    values = iter(range(1, 100))
    monkeypatch.setattr("random.randint", lambda low, high: next(values))
    controller.start_effect("random_bounce", None)
    first = controller._animation.color
    controller.start_effect("rainbow_cycle", None)
    controller.start_effect("random_bounce", None)
    assert controller._animation.color != first


@pytest.mark.parametrize("command", [
    lambda c: c.start_effect("rainbow_cycle", None),
    lambda c: c.set_power(True),
    lambda c: c.set_brightness(10),
    lambda c: c.set_range({"first": 1, "last": 2, "color": [1, 2, 3]}),
])
def test_no_command_draws_after_close(controller, command):
    controller.close()
    with pytest.raises(RuntimeError):
        command(controller)
    assert controller.animation_thread is None
    assert controller.snapshot()["on"] is False
