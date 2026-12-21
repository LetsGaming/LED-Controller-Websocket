import logging
import threading
import time

import pytest
from rpi_ws281x import Adafruit_NeoPixel, Color

from led import state_store
from led.power import PowerMeter, PowerModel, load_of

WHITE_LOAD = 127 / 255


@pytest.fixture
def controller(make_controller):
    return make_controller()


def make_strip(count=4, brightness=255):
    return Adafruit_NeoPixel(count, 18, 800000, 10, False, brightness, 0)


def fill(strip, color):
    for i in range(strip.numPixels()):
        strip.setPixelColor(i, color)


def test_default_model_uses_the_measured_figures():
    model = PowerModel(16)
    assert model.watts(0) == pytest.approx(1.18)
    # 16 LEDs at full white added about 2.6 to 2.9 W at the wall.
    assert model.watts(1) == pytest.approx(4.06)


def test_calibration_without_the_white_limit_reads_white_as_full_load():
    model = PowerModel(300, {"idle_watts": 2, "white_watts": 42}, white_load=1.0)
    assert model.watts(1) == pytest.approx(42)


def test_calibration_matches_both_readings():
    model = PowerModel(300, {"idle_watts": 2, "white_watts": 22})
    assert model.watts(0) == pytest.approx(2)
    assert model.watts(WHITE_LOAD) == pytest.approx(22)


@pytest.mark.parametrize("calibration", [
    "x",
    {"idle_watts": 2},
    {"idle_watts": "2", "white_watts": 22},
    {"idle_watts": True, "white_watts": 22},
    {"idle_watts": 30, "white_watts": 22},
    {"idle_watts": -1, "white_watts": 22},
    {"idle_watts": 2, "white_watts": float("inf")},
    {"idle_watts": 2, "white_watts": 10**400},
])
def test_bad_calibration_falls_back_to_the_defaults(calibration, caplog):
    assert PowerModel(300, calibration).watts(1) == pytest.approx(56.6)
    assert [r for r in caplog.records if r.levelno == logging.ERROR]


@pytest.mark.parametrize("color,brightness,expected", [
    (Color(255, 255, 255), 255, 1.0),
    (Color(255, 0, 0), 255, 1 / 3),
    (Color(255, 255, 255), 51, 0.2),
    (0, 255, 0.0),
])
def test_load_of(color, brightness, expected):
    strip = make_strip(brightness=brightness)
    fill(strip, color)
    assert load_of(strip) == pytest.approx(expected)


def test_meter_integrates_and_averages():
    clock = [100.0]
    strip = make_strip(300)
    meter = PowerMeter(strip, PowerModel(300), 10.0, clock=lambda: clock[0])
    clock[0] += 1800
    meter.sample()
    fill(strip, Color(255, 255, 255))
    clock[0] += 1800
    meter.sample()
    # Half an hour at 2.6 W and half an hour at 56.6 W.
    assert meter.report() == {"watts": 29.6, "energy_wh": 39.6}


def test_report_without_a_new_sample_keeps_the_present_draw():
    meter = PowerMeter(make_strip(300), PowerModel(300), 0.0, clock=lambda: 5.0)
    assert meter.report() == {"watts": 2.6, "energy_wh": 0.0}


def test_controller_reports_power(controller):
    assert set(controller.state()["power"]) == {"watts", "energy_wh"}


def test_energy_survives_a_restart(make_controller, state_path):
    first = make_controller()
    first._meter.energy_wh = 123.4
    first.close()
    assert state_store.load(state_path)["energy_wh"] == pytest.approx(123.4, abs=0.1)
    assert make_controller().state()["power"]["energy_wh"] == pytest.approx(123.4, abs=0.1)


def test_close_ends_the_animation(controller):
    controller.start_effect("rainbow_cycle", None)
    thread = controller.animation_thread
    controller.close()
    assert not thread.is_alive()
    assert controller.snapshot()["on"] is True


@pytest.mark.parametrize("energy", [-1, "5", True, None, float("nan"), float("inf"), 1e13, 10**400])
def test_broken_saved_energy_keeps_the_rest(energy, make_controller, state_path):
    state_store.save(state_path, {"version": 2, "on": False, "brightness": 90, "effect": None, "args": {},
                                  "last_event_at": None, "memory": {}, "energy_wh": energy})
    snapshot = make_controller().snapshot()
    assert snapshot["brightness"] == 90
    assert snapshot["energy_wh"] == pytest.approx(0, abs=0.1)


def test_meter_keeps_running_after_a_failure(controller, monkeypatch, caplog):
    calls = []
    sample = controller._meter.sample

    def failing_twice():
        calls.append(1)
        if len(calls) <= 2:
            raise RuntimeError("boom")
        sample()

    monkeypatch.setattr(controller._meter, "sample", failing_twice)
    deadline = time.monotonic() + 5
    while len(calls) < 4 and time.monotonic() < deadline:
        time.sleep(0.05)
    assert len(calls) >= 4 and controller._meter_thread.is_alive()
    assert caplog.text.count("The power meter failed") == 1


def test_first_reading_is_an_average_soon_after_the_start(make_controller, monkeypatch):
    monkeypatch.setattr("led.controller.FIRST_REPORT_SECONDS", 0.0)
    controller = make_controller()
    reported = threading.Event()
    controller.on_change = reported.set
    assert reported.wait(timeout=5)
