import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "Client"), str(ROOT / "tests" / "fakes")]

from rpi_ws281x import Adafruit_NeoPixel  # noqa: E402

from led.controller import LEDController  # noqa: E402


@pytest.fixture
def strip_config():
    return {
        "LED_COUNT": 30,
        "LED_PIN": 18,
        "LED_FREQ_HZ": 800000,
        "LED_DMA": 10,
        "LED_BRIGHTNESS": 200,
        "LED_INVERT": False,
        "LED_CHANNEL": 0,
    }


@pytest.fixture
def strip(strip_config):
    strip = Adafruit_NeoPixel(
        strip_config["LED_COUNT"],
        strip_config["LED_PIN"],
        strip_config["LED_FREQ_HZ"],
        strip_config["LED_DMA"],
        strip_config["LED_INVERT"],
        strip_config["LED_BRIGHTNESS"],
        strip_config["LED_CHANNEL"],
    )
    strip.begin()
    return strip


@pytest.fixture
def state_path(tmp_path):
    return str(tmp_path / "saved_animation.json")


@pytest.fixture
def make_controller(strip_config, state_path, monkeypatch):
    monkeypatch.setattr(LEDController, "run_startup_animation", lambda self, brightness: None)
    controllers = []

    def make(sunset_config=None):
        controller = LEDController(strip_config, sunset_config or {"disable_provider": True}, state_path)
        controllers.append(controller)
        return controller

    yield make
    for controller in controllers:
        controller.on_change = None
        if not controller._closed.is_set():
            controller.set_power(False)
        controller.close()
