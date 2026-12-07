import time

import pytest

import utils.utils
from led.animations.customAnimations import (
    Color_Chase,
    Color_Wipe,
    Custom_Rainbow_Cycle,
    Strobe,
    Theater_Chase,
)
from led.animations.specialAnimations import (
    Blink,
    Breathing_Effect,
    Color_Ripple,
    Fade,
    ScannerEffect,
    Sparkle,
    YoyoTheater,
)
from led.animations.standardAnimations import (
    Rainbow_Bounce,
    Rainbow_Comet,
    Rainbow_Cycle,
    Random_Bounce,
    Theater_Chase_Rainbow,
)
from led.animations.staticAnimations import CustomFill, FillColor, SetWhite
from led.catalogue import EFFECTS, validate_args

CLASSES = {
    "white": SetWhite,
    "custom_color": FillColor,
    "custom_fill": CustomFill,
    "rainbow_cycle": Rainbow_Cycle,
    "rainbow_comet": Rainbow_Comet,
    "theater_chase_rainbow": Theater_Chase_Rainbow,
    "rainbow_bounce": Rainbow_Bounce,
    "random_bounce": Random_Bounce,
    "color_wipe": Color_Wipe,
    "theater_chase": Theater_Chase,
    "strobe": Strobe,
    "color_chase": Color_Chase,
    "custom_rainbow_cycle": Custom_Rainbow_Cycle,
    "blink": Blink,
    "fade": Fade,
    "sparkle": Sparkle,
    "scanner_effect": ScannerEffect,
    "yoyo_theater": YoyoTheater,
    "breathing_effect": Breathing_Effect,
    "color_ripple": Color_Ripple,
}


@pytest.fixture
def strip_config(strip_config):
    # 30 pixels is a multiple of 3, which hides the theater chase overflow.
    return strip_config | {"LED_COUNT": 31}


@pytest.fixture(autouse=True)
def checked_channels(monkeypatch):
    class CheckedRGBW(utils.utils.RGBW):
        def __new__(cls, r, g=None, b=None, w=None):
            if g is not None:
                assert all(type(c) is int and 0 <= c <= 255 for c in (r, g, b)), (r, g, b)
            return super().__new__(cls, r, g, b, w)

    monkeypatch.setattr(utils.utils, "RGBW", CheckedRGBW)


def build(name, strip, args):
    return CLASSES[name](strip, **args)


def run_briefly(monkeypatch, animation, shows=5):
    frames = []

    def show():
        frames.append([animation.strip.getPixelColor(i) for i in range(animation.strip.numPixels())])
        if len(frames) >= shows:
            animation.stopAnimation = True

    monkeypatch.setattr(animation.strip, "show", show)
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    animation.start()
    return frames


def assert_no_errors(caplog, capsys):
    assert not [r for r in caplog.records if r.levelname == "ERROR"]
    assert "Something went wrong" not in capsys.readouterr().out


def test_classes_cover_the_catalogue():
    assert CLASSES.keys() == EFFECTS.keys()


@pytest.mark.parametrize("name", sorted(EFFECTS))
def test_effect_keeps_brightness_and_range(name, strip, monkeypatch, caplog, capsys):
    strip.setBrightness(200)
    run_briefly(monkeypatch, build(name, strip, validate_args(name, {})), shows=500)
    assert strip.getBrightness() == 200
    assert_no_errors(caplog, capsys)


@pytest.mark.parametrize("bound", ["min", "max"])
@pytest.mark.parametrize("count", [1, 8, 60])
@pytest.mark.parametrize("name", sorted(EFFECTS))
def test_effect_survives_parameter_bounds(name, count, bound, monkeypatch, caplog, capsys):
    from rpi_ws281x import Adafruit_NeoPixel

    strip = Adafruit_NeoPixel(count, 18, 800000, 10, False, 200, 0)
    args = {param.name: getattr(param, bound) for param in EFFECTS[name].params}
    run_briefly(monkeypatch, build(name, strip, validate_args(name, args)), shows=200)
    assert strip.getBrightness() == 200
    assert_no_errors(caplog, capsys)


def test_breathing_scales_the_color_from_dark_to_target(strip, monkeypatch):
    animation = Breathing_Effect(strip, 200, 100, 0, 1)
    frames = run_briefly(monkeypatch, animation, shows=100)
    first_pixels = [frame[0] for frame in frames]
    assert utils.utils.Color(200, 100, 0) == max(first_pixels)
    assert 0 in first_pixels


def test_scanner_tail_stops_on_request(strip, monkeypatch):
    animation = ScannerEffect(strip, 10, 10, 10, 1, 50)
    writes = []
    original = strip.setPixelColor

    def set_pixel_color(index, color):
        writes.append(color)
        if color:
            animation.stopAnimation = True
        original(index, color)

    monkeypatch.setattr(strip, "setPixelColor", set_pixel_color)
    run_briefly(monkeypatch, animation)
    assert len([color for color in writes if color]) == 1


def test_failure_is_logged(strip, monkeypatch, caplog):
    def broken(index, color):
        raise RuntimeError("boom")

    monkeypatch.setattr(strip, "setPixelColor", broken)
    run_briefly(monkeypatch, Theater_Chase(strip, 1, 2, 3))
    record = next(r for r in caplog.records if r.levelname == "ERROR")
    assert record.getMessage() == "Animation theater_chase failed"
    assert record.exc_info


@pytest.mark.parametrize("index", [-1, 31, 1000])
def test_set_pixel_ignores_out_of_range(strip, index):
    utils.utils.set_pixel(strip, index, 5)
    assert not any(strip.getPixelColor(i) for i in range(strip.numPixels()))


@pytest.mark.parametrize("value,expected", [(-3.5, 0), (0, 0), (12.9, 12), (255, 255), (382.5, 255)])
def test_clamp_channel(value, expected):
    assert utils.utils.clamp_channel(value) == expected


@pytest.mark.parametrize("brightness,rgb,expected", [
    (200, (255, 255, 255), (161, 161, 161)),
    (127, (255, 255, 255), (255, 255, 255)),
    (200, (255, 255, 224), (255, 255, 224)),
    (255, (225, 225, 225), (112, 112, 112)),
])
def test_limit_white(strip, brightness, rgb, expected):
    strip.setBrightness(brightness)
    assert utils.utils.limit_white(strip, *rgb) == expected


@pytest.mark.parametrize("name,args", [
    ("white", {}),
    ("custom_color", {"red": 255, "green": 255, "blue": 255}),
    ("blink", {"red": 255, "green": 255, "blue": 255}),
    ("fade", {name: 255 for name in ("from_red", "from_green", "from_blue", "to_red", "to_green", "to_blue")}),
    ("breathing_effect", {"red": 255, "green": 255, "blue": 255}),
])
def test_white_is_limited_by_color_not_brightness(name, args, strip, monkeypatch):
    strip.setBrightness(200)
    frames = run_briefly(monkeypatch, build(name, strip, validate_args(name, args)), shows=100)
    assert max(frame[0] for frame in frames) == utils.utils.Color(161, 161, 161)
    assert strip.getBrightness() == 200
