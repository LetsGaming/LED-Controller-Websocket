import threading
import time

import pytest

import utils.utils
from rpi_ws281x import Adafruit_NeoPixel
from led.animations.customAnimations import Strobe, Theater_Chase
from led.animations.specialAnimations import Blink, Breathing_Effect, ScannerEffect, YoyoTheater
from led.catalogue import EFFECTS, validate_args
from led.controller import EFFECT_CLASSES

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


@pytest.fixture(autouse=True)
def no_previous_flash(monkeypatch):
    monkeypatch.setattr(utils.utils, "last_flash", {"strobe": float("-inf"), "blink": float("-inf")})


STRIP_ARGUMENTS = ("LED_COUNT", "LED_PIN", "LED_FREQ_HZ", "LED_DMA", "LED_INVERT", "LED_BRIGHTNESS", "LED_CHANNEL")


def build(name, strip, args):
    return EFFECT_CLASSES[name](strip, **args)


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
    animation = Breathing_Effect(strip, 200, 100, 0, 100)
    frames = run_briefly(monkeypatch, animation, shows=100)
    first_pixels = [frame[0] for frame in frames]
    assert utils.utils.Color(200, 100, 0) == max(first_pixels)
    assert 0 in first_pixels


def test_scanner_tail_stops_on_request(strip, monkeypatch):
    animation = ScannerEffect(strip, 10, 10, 10, 50, 50)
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


def test_yoyo_sleeps_in_short_slices(strip, monkeypatch):
    animation = YoyoTheater(strip, 1, 2, 3, 1)
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 3:
            animation.stopAnimation = True

    monkeypatch.setattr(time, "sleep", sleep)
    animation.start()
    assert len(sleeps) == 3 and max(sleeps) <= 0.1


def record_strobe(monkeypatch, animation, cycles=1):
    events = []

    def show():
        pixels = {animation.strip.getPixelColor(i) for i in range(animation.strip.numPixels())}
        assert len(pixels) == 1
        events.append(("show", pixels.pop()))
        if sum(1 for kind, value in events if kind == "show") > cycles * 6:
            animation.stopAnimation = True
            events.pop()

    monkeypatch.setattr(animation.strip, "show", show)
    monkeypatch.setattr(time, "sleep", lambda seconds: animation.stopAnimation or events.append(("sleep", seconds)))
    animation.start()
    return events


def test_strobe_flashes_three_times_per_second(strip, monkeypatch):
    events = record_strobe(monkeypatch, Strobe(strip, 10, 20, 30, 100))
    color = utils.utils.Color(10, 20, 30)
    assert [value for kind, value in events if kind == "show"] == [color, 0] * 3
    sleeps = [value for kind, value in events if kind == "sleep"]
    assert sleeps[:6] == [0.04, 0.08] * 3
    assert max(sleeps[6:]) <= 0.1
    assert sum(sleeps) == pytest.approx(1.0)


def test_strobe_limits_white(strip, monkeypatch):
    strip.setBrightness(200)
    events = record_strobe(monkeypatch, Strobe(utils.utils.WhiteLimit(strip), 255, 255, 255, 100))
    assert events[0] == ("show", utils.utils.Color(161, 161, 161))


def test_restarted_strobe_waits_for_the_rest_of_the_second(strip, monkeypatch):
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    record_strobe(monkeypatch, Strobe(strip, 1, 2, 3, 100))
    monkeypatch.setattr(time, "monotonic", lambda: 100.25)
    events = record_strobe(monkeypatch, Strobe(strip, 1, 2, 3, 100))
    first_flash = next(i for i, (kind, _) in enumerate(events) if kind == "show")
    assert sum(value for _, value in events[:first_flash]) == pytest.approx(0.75)


def test_strobe_counts_the_second_from_the_first_lit_frame(strip, monkeypatch):
    clock = [100.0]
    animation = Strobe(strip, 1, 2, 3, 100)

    def show():
        clock[0] += 0.01
        animation.stopAnimation = True

    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    monkeypatch.setattr(strip, "show", show)
    animation.start()
    assert utils.utils.last_flash["strobe"] == pytest.approx(100.01)


@pytest.mark.parametrize("delay", [0.02, 0.5])
def test_strobe_stops_quickly(strip, delay):
    animation = Strobe(strip, 1, 2, 3, 100)
    thread = threading.Thread(target=animation.start, daemon=True)
    thread.start()
    time.sleep(delay)
    animation.stopAnimation = True
    thread.join(0.2)
    assert not thread.is_alive()


def test_failure_is_logged(strip, monkeypatch, caplog):
    def broken(index, color):
        raise RuntimeError("boom")

    monkeypatch.setattr(strip, "setPixelColor", broken)
    run_briefly(monkeypatch, Theater_Chase(strip, 1, 2, 3, 50))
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
    frames = run_briefly(monkeypatch, build(name, utils.utils.WhiteLimit(strip), validate_args(name, args)), shows=100)
    assert max(frame[0] for frame in frames) == utils.utils.Color(161, 161, 161)
    assert strip.getBrightness() == 200


@pytest.mark.parametrize("percentage", [0, 50, 100])
def test_custom_fill_shows_once(strip, monkeypatch, percentage):
    shows = []
    monkeypatch.setattr(strip, "show", lambda: shows.append(1))
    build("custom_fill", strip, validate_args("custom_fill", {"percentage": percentage})).start()
    assert len(shows) == 1


def test_custom_fill_limits_white(strip):
    strip.setBrightness(254)
    args = {"red": 255, "green": 255, "blue": 255, "percentage": 100}
    build("custom_fill", utils.utils.WhiteLimit(strip), validate_args("custom_fill", args)).start()
    assert strip.getPixelColor(0) == utils.utils.Color(127, 127, 127)


MOVING = sorted(name for name, effect in EFFECTS.items() if any(p.name == "speed" for p in effect.params))


def sleeps_of(monkeypatch, name, strip, speed, shows=20):
    sleeps, frames = [], []
    animation = build(name, strip, validate_args(name, {"speed": speed}))

    def show():
        frames.append(1)
        if len(frames) >= shows:
            animation.stopAnimation = True

    monkeypatch.setattr(strip, "show", show)
    monkeypatch.setattr(time, "sleep", sleeps.append)
    animation.start()
    return sleeps


@pytest.mark.parametrize("name", MOVING)
def test_higher_speed_sleeps_less(name, strip, monkeypatch):
    slow = sum(sleeps_of(monkeypatch, name, strip, 1))
    utils.utils.last_flash.update(strobe=float("-inf"), blink=float("-inf"))
    assert sum(sleeps_of(monkeypatch, name, strip, 100)) < slow


@pytest.mark.parametrize("name", MOVING)
def test_no_long_sleep_at_lowest_speed(name, strip, monkeypatch):
    assert max(sleeps_of(monkeypatch, name, strip, 1)) <= 0.1


def test_blink_never_exceeds_three_flashes_per_second(strip, monkeypatch):
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    # Eleven shows are five whole on-off periods and one more flash.
    assert sum(sleeps_of(monkeypatch, "blink", strip, 100, shows=11)) >= 5 / 3 - 0.001


def wait_before_first_show(monkeypatch, strip, animation):
    # Checked after the run: the effects log and swallow an exception raised inside show().
    sleeps, waited = [], []

    def show():
        waited.append(sum(sleeps))
        animation.stopAnimation = True

    monkeypatch.setattr(strip, "show", show)
    monkeypatch.setattr(time, "sleep", sleeps.append)
    animation.start()
    return waited[0]


def test_restarted_blink_waits_before_it_flashes(strip, monkeypatch):
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    sleeps_of(monkeypatch, "blink", strip, 100, shows=1)
    animation = build("blink", strip, validate_args("blink", {"speed": 100}))
    assert wait_before_first_show(monkeypatch, strip, animation) >= 1 / 3 - 0.001


def test_blink_after_strobe_waits_for_the_rest_of_the_second(strip, monkeypatch):
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    record_strobe(monkeypatch, Strobe(strip, 1, 2, 3, 100))
    monkeypatch.setattr(time, "monotonic", lambda: 100.4)
    animation = build("blink", strip, validate_args("blink", {"speed": 100}))
    assert wait_before_first_show(monkeypatch, strip, animation) >= 0.6 - 0.001


def test_strobe_after_blink_waits_a_second(strip, monkeypatch):
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    sleeps_of(monkeypatch, "blink", strip, 100, shows=1)
    monkeypatch.setattr(time, "monotonic", lambda: 100.5)
    events = record_strobe(monkeypatch, Strobe(strip, 1, 2, 3, 100))
    first_flash = next(i for i, (kind, _) in enumerate(events) if kind == "show")
    assert sum(value for _, value in events[:first_flash]) == pytest.approx(0.5)


RED = {"red": 255, "green": 0, "blue": 0}


@pytest.fixture
def long_strip(strip_config):
    from rpi_ws281x import Adafruit_NeoPixel

    return Adafruit_NeoPixel(60, 18, 800000, 10, False, 200, 0)


def red_levels(monkeypatch, name, strip, shows):
    frame = run_briefly(monkeypatch, build(name, strip, validate_args(name, RED)), shows=shows)[shows - 1]
    return [(pixel >> 16) & 255 for pixel in frame]


def test_ripple_is_brightest_at_its_centre(long_strip, monkeypatch):
    levels = red_levels(monkeypatch, "color_ripple", long_strip, 31)
    assert levels[30] == 255 == max(levels)
    assert levels[0] == 0 == levels[59]


@pytest.mark.parametrize("count", [8, 16, 60, 300])
def test_yoyo_round_trip_takes_the_same_time_on_every_strip_length(count, strip_config, monkeypatch):
    config = strip_config | {"LED_COUNT": count}
    strip = Adafruit_NeoPixel(*(config[key] for key in STRIP_ARGUMENTS))
    strip.begin()
    # The run stops in the show after the last frame of the round trip, so that frame's pause counts.
    assert sum(sleeps_of(monkeypatch, "yoyo_theater", strip, 50, shows=2 * count - 1)) == pytest.approx(3.0)


def test_yoyo_never_lights_a_pixel_more_than_three_times_per_second(strip_config, monkeypatch):
    strip = Adafruit_NeoPixel(*(strip_config[key] for key in STRIP_ARGUMENTS))
    strip.begin()
    frames = 2 * strip_config["LED_COUNT"] - 2
    assert sum(sleeps_of(monkeypatch, "yoyo_theater", strip, 100, shows=frames)) >= 1 / 3 - 0.001


def test_yoyo_fades_behind_the_head(long_strip, monkeypatch):
    levels = red_levels(monkeypatch, "yoyo_theater", long_strip, 41)
    assert levels[40] == 255
    assert levels[:41] == sorted(levels[:41])
    assert not any(levels[41:])


def test_scanner_tail_does_not_wrap(long_strip, monkeypatch):
    levels = red_levels(monkeypatch, "scanner_effect", long_strip, 1)
    assert [i for i, level in enumerate(levels) if level] == [0]


def test_fade_reaches_both_colours(strip, monkeypatch):
    args = validate_args("fade", {"from_red": 200, "from_green": 0, "from_blue": 0,
                                  "to_red": 0, "to_green": 0, "to_blue": 100, "steps": 4})
    first = [frame[0] for frame in run_briefly(monkeypatch, build("fade", strip, args), shows=10)]
    assert first[0] == first[9] == utils.utils.Color(200, 0, 0)
    assert first[4] == first[5] == utils.utils.Color(0, 0, 100)


@pytest.mark.parametrize("count", [2, 3, 8])
def test_custom_wheel_has_no_seam(count):
    colors = [[255 if channel == index % 3 else 0 for channel in range(3)] for index in range(count)]
    wheel = [utils.utils.custom_wheel(position, colors) for position in range(256)]

    def channels(color):
        return (color >> 16) & 255, (color >> 8) & 255, color & 255

    largest = max(abs(a - b) for i in range(256) for a, b in zip(channels(wheel[i]), channels(wheel[i - 1])))
    # One position is count / 256 of a whole transition between two colours.
    assert largest <= 255 * count // 256 + 2
    assert channels(wheel[0]) == tuple(colors[0])


@pytest.mark.parametrize("name", ["theater_chase", "theater_chase_rainbow"])
def test_theater_chase_is_never_faster_than_its_normal_pace(name, strip, monkeypatch):
    assert max(sleeps_of(monkeypatch, name, strip, 100)) == pytest.approx(0.05)


def most_flashes_per_second(monkeypatch, name, count):
    from rpi_ws281x import Adafruit_NeoPixel

    strip = Adafruit_NeoPixel(count, 18, 800000, 10, False, 200, 0)
    animation = build(name, strip, validate_args(name, {"speed": 100}))
    clock, lit = [0.0], [False] * count
    onsets = [[] for _ in range(count)]

    def sleep(seconds):
        clock[0] += seconds
        if clock[0] > 5:
            animation.stopAnimation = True

    def show():
        for i in range(count):
            now = bool(strip.getPixelColor(i))
            if now and not lit[i]:
                onsets[i].append(clock[0])
            lit[i] = now

    monkeypatch.setattr(strip, "show", show)
    monkeypatch.setattr(time, "sleep", sleep)
    animation.start()
    return max(sum(start <= t < start + 0.999 for t in times) for times in onsets for start in times)


@pytest.mark.parametrize("count", [2, 8, 30])
@pytest.mark.parametrize("name", [
    "sparkle", "color_ripple", "scanner_effect", "color_wipe", "color_chase", "rainbow_comet", "random_bounce",
])
def test_no_pixel_flashes_more_than_three_times_per_second(name, count, monkeypatch):
    assert most_flashes_per_second(monkeypatch, name, count) <= 3


WHITE_ARGS = {"red": 255, "green": 255, "blue": 255}
FULL_WHITE_ARGS = {
    "one": WHITE_ARGS,
    "two": {f"{end}_{key}": 255 for end in ("from", "to") for key in WHITE_ARGS},
    "list": {"colors": [[255, 255, 255], [255, 255, 255]]},
    "none": {},
}


def brightest_channel(frames):
    return max(max((p >> 16) & 255, (p >> 8) & 255, p & 255) for frame in frames for p in frame)


WHITE_CAPABLE = sorted(name for name, effect in EFFECTS.items() if effect.color != "none" or name == "white")


@pytest.mark.parametrize("name", WHITE_CAPABLE)
def test_every_effect_obeys_the_white_limit(name, strip, monkeypatch):
    strip.setBrightness(255)
    args = validate_args(name, FULL_WHITE_ARGS[EFFECTS[name].color])
    animation = build(name, utils.utils.WhiteLimit(strip), args)
    frames = run_briefly(monkeypatch, animation, shows=100)
    # Sparkle varies each pixel by up to half above the colour.
    assert brightest_channel(frames) <= (191 if name == "sparkle" else 127)


def test_dimmer_whites_are_limited_by_the_same_factor(strip):
    strip.setBrightness(255)
    levels = [utils.utils.limit_white(strip, v, v, v)[0] for v in (64, 128, 200, 225, 255)]
    assert levels == sorted(levels) and levels[-1] == 127
