"""Estimates the power draw of the strip from the values that are sent to it."""
import time

from utils.logger import LOGGER

# Measured at the wall with a smart plug: 16 WS2812B LEDs on a Pi Zero 2 W. BASE_WATTS is the Pi and
# the losses of its supply. The dark LED is the datasheet figure, too small to measure.
BASE_WATTS = 1.1
DARK_LED_WATTS = 0.005
FULL_LED_WATTS = 0.18
# The load of the White effect at brightness 255 when the white limit holds it at 127 per channel.
LIMITED_WHITE_LOAD = 127 / 255
MAX_WATTS = 10_000


class PowerModel:
    def __init__(self, led_count: int, calibration: object = None, white_load: float = LIMITED_WHITE_LOAD):
        self._idle = BASE_WATTS + led_count * DARK_LED_WATTS
        self._per_load = led_count * FULL_LED_WATTS
        if calibration is None:
            return
        readings = calibration if isinstance(calibration, dict) else {}
        idle, white = readings.get("idle_watts"), readings.get("white_watts")
        if not (_is_watts(idle) and _is_watts(white) and idle < white):
            LOGGER.error("Ignoring the power settings: they need idle_watts below white_watts, both in watts")
            return
        self._idle = idle
        self._per_load = (white - idle) / white_load

    def watts(self, load: float) -> float:
        return self._idle + self._per_load * load


def _is_watts(value: object) -> bool:
    # The range check also rejects NaN, infinity and integers too large for a float.
    return type(value) in (int, float) and 0 <= value <= MAX_WATTS


def load_of(strip) -> float:
    """The share of the maximum that the strip draws now, from 0 to 1."""
    count = strip.numPixels()
    total = 0
    for i in range(count):
        color = strip.getPixelColor(i)
        total += ((color >> 16) & 0xFF) + ((color >> 8) & 0xFF) + (color & 0xFF)
    return total * strip.getBrightness() / 255 / (count * 3 * 255)


class PowerMeter:
    def __init__(self, strip, model: PowerModel, energy_wh: float, clock=time.monotonic):
        self._strip = strip
        self._model = model
        self._clock = clock
        self.energy_wh = energy_wh
        self._sampled_at = clock()
        self._window_wh = 0.0
        self._window_seconds = 0.0

    def sample(self) -> None:
        now = self._clock()
        seconds, self._sampled_at = now - self._sampled_at, now
        energy = self._model.watts(load_of(self._strip)) * seconds / 3600
        self.energy_wh += energy
        self._window_wh += energy
        self._window_seconds += seconds

    def report(self) -> dict:
        if self._window_seconds > 0:
            watts = self._window_wh * 3600 / self._window_seconds
        else:
            watts = self._model.watts(load_of(self._strip))
        self._window_wh = self._window_seconds = 0.0
        return {"watts": round(watts, 1), "energy_wh": round(self.energy_wh, 2)}
