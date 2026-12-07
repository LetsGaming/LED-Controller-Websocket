import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "Client"), str(ROOT / "tests" / "fakes")]

from rpi_ws281x import Adafruit_NeoPixel  # noqa: E402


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
