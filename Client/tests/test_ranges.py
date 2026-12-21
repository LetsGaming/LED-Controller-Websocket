import pytest
from rpi_ws281x import Color

from led import state_store
from led.catalogue import CatalogueError
from led.ranges import paint

RED, GREEN, BLACK = [255, 0, 0], [0, 255, 0], [0, 0, 0]


@pytest.fixture
def controller(make_controller):
    return make_controller()


def shown(controller):
    controller.animation_thread.join(timeout=5)
    return [controller.strip.getPixelColor(i) for i in range(controller.strip.numPixels())]


def command(first, last, color=RED, **extra):
    return {"first": first, "last": last, "color": color} | extra


@pytest.mark.parametrize("before,painted,expected", [
    ([], (3, 5, RED), [[3, 5, 255, 0, 0]]),
    ([[1, 10, 255, 0, 0]], (4, 6, GREEN), [[1, 3, 255, 0, 0], [4, 6, 0, 255, 0], [7, 10, 255, 0, 0]]),
    ([[1, 3, 255, 0, 0], [7, 9, 255, 0, 0]], (4, 6, RED), [[1, 9, 255, 0, 0]]),
    ([[1, 10, 255, 0, 0]], (1, 5, BLACK), [[6, 10, 255, 0, 0]]),
    ([[4, 6, 0, 255, 0]], (1, 10, RED), [[1, 10, 255, 0, 0]]),
])
def test_paint(before, painted, expected):
    assert paint(before, *painted) == expected


def test_set_range_turns_on_and_draws_only_that_range(controller):
    controller.set_range(command(2, 3))
    assert (controller.state()["on"], controller.state()["effect"]) == (True, "ranges")
    assert shown(controller)[:4] == [0, Color(255, 0, 0), Color(255, 0, 0), 0]


def test_ranges_add_up_and_clear_starts_over(controller):
    controller.set_range(command(1, 1))
    controller.set_range(command(3, 3, GREEN))
    assert shown(controller)[:3] == [Color(255, 0, 0), 0, Color(0, 255, 0)]
    controller.set_range(command(2, 2, GREEN, clear=True))
    assert shown(controller)[:3] == [0, Color(0, 255, 0), 0]


def test_ranges_come_back_after_another_effect(controller):
    controller.set_range(command(1, 2))
    controller.start_effect("custom_color", {"red": 1, "green": 2, "blue": 3})
    controller.start_effect("ranges", None)
    assert shown(controller)[:3] == [Color(255, 0, 0), Color(255, 0, 0), 0]


def test_ranges_survive_a_restart(make_controller):
    make_controller().set_range(command(5, 5))
    assert shown(make_controller())[4] == Color(255, 0, 0)


def test_repainting_shows_no_dark_frame(controller, monkeypatch):
    controller.set_range(command(1, 1))
    shown(controller)
    frames = []
    monkeypatch.setattr(controller.strip, "show", lambda: frames.append(controller.strip.getPixelColor(0)))
    controller.set_range(command(2, 2, GREEN))
    shown(controller)
    assert frames and all(frames)


def test_white_is_limited(controller):
    controller.set_range(command(1, 1, [255, 255, 255]))
    assert shown(controller)[0] == Color(161, 161, 161)


@pytest.mark.parametrize("bad", [
    None, {}, command(0, 2), command(3, 2), command(1, 31), command(True, 2), command(1.0, 2),
    command(1, 2, [1, 2]), command(1, 2, [1, 2, 256]), command(1, 2, "red"), command(1, 2, clear="yes"),
    command(1, 2, extra=1),
])
def test_bad_command_changes_nothing(controller, bad):
    controller.start_effect("custom_color", {"red": 1, "green": 2, "blue": 3})
    with pytest.raises(CatalogueError):
        controller.set_range(bad)
    assert controller.state()["effect"] is None
    assert controller.snapshot()["ranges"] == []


def test_a_long_strip_holds_a_range_for_every_second_led(strip_config, make_controller):
    strip_config["LED_COUNT"] = 300
    controller = make_controller()
    controller.set_range(command(1, 300))
    for index in range(150):
        controller.set_range(command(2 * index + 2, 2 * index + 2, BLACK))
    assert len(controller.snapshot()["ranges"]) == 150
    assert len(make_controller().snapshot()["ranges"]) == 150


@pytest.mark.parametrize("broken", [
    "x", [1], [[1, 2, 3]], [[0, 2, 1, 1, 1]], [[3, 2, 1, 1, 1]], [[1, 2, 1, 1, 256]], [[1, 2, 1, 1, True]],
    [[1, 1, 1, 1, 1]] * 2, [[4, 5, 1, 1, 1], [1, 2, 1, 1, 1]],
])
def test_broken_saved_ranges_keep_the_rest(broken, make_controller, state_path):
    state_store.save(state_path, {"version": 2, "on": False, "brightness": 90, "effect": None, "args": {},
                                  "last_event_at": None, "memory": {}, "ranges": broken})
    snapshot = make_controller().snapshot()
    assert (snapshot["brightness"], snapshot["ranges"]) == (90, [])
