import copy
import random
import threading
import time
from datetime import datetime, timezone

from rpi_ws281x import Adafruit_NeoPixel, Color

from led import ranges, state_store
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
from led.animations.staticAnimations import CustomFill, FillColor, Ranges, SetWhite
from led.catalogue import EFFECTS, CatalogueError, validate_args
from led.power import LIMITED_WHITE_LOAD, PowerMeter, PowerModel
from led.schedule import from_config, validate_changes
from utils.logger import LOGGER
from utils.sunset_provider import SunsetProvider
from utils.utils import WhiteLimit, clamp_channel

MAX_BRIGHTNESS = 255
REPORT_SECONDS = 30
# The reading at the start is one sample, taken before the restored effect has drawn.
FIRST_REPORT_SECONDS = 2
# Rare, to spare the SD card. A power cut loses at most this much counted energy.
ENERGY_SAVE_SECONDS = 300
DEFAULT_EFFECT = "custom_color"
# The arguments that hold the picked colour, by the colour kind of an effect.
COLOR_KEYS = {"one": ("red", "green", "blue"), "two": ("from_red", "from_green", "from_blue")}
# Names that older state files still hold. Dropping them keeps the saved effect.
RETIRED_PARAMS = frozenset(
    {"blinking_speed", "scan_speed", "yoyo_speed", "breathing_duration", "ripple_speed", "fading_speed"}
)

EFFECT_CLASSES: dict[str, type] = {
    "white": SetWhite,
    "ranges": Ranges,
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

# These draw once, so a brightness change must redraw them to keep the white limit.
STATIC_EFFECTS = frozenset({"white", "custom_color", "custom_fill", "ranges"})


def _color_keys(name: object) -> tuple:
    effect = EFFECTS.get(name) if isinstance(name, str) else None
    return COLOR_KEYS.get(effect.color, ()) if effect else ()


def _check_brightness(value: object) -> None:
    if type(value) is not int or not 0 <= value <= MAX_BRIGHTNESS:
        raise CatalogueError(f"brightness must be an integer from 0 to {MAX_BRIGHTNESS}")


class LEDController():
    def __init__(self, strip_config, sunset_config, state_path: str, power_config=None):
        strip_config = {**strip_config, "LED_BRIGHTNESS": clamp_channel(strip_config["LED_BRIGHTNESS"])}
        self.strip_config = strip_config
        self.state_path = state_path
        self.on_change = None
        white_limit = strip_config.get("WHITE_LIMIT", True)
        if type(white_limit) is not bool:
            LOGGER.error("WHITE_LIMIT must be true or false, keeping the limit on")
        self._white_limit = white_limit is not False

        self.strip = Adafruit_NeoPixel(strip_config["LED_COUNT"], strip_config["LED_PIN"], strip_config["LED_FREQ_HZ"], strip_config["LED_DMA"], strip_config["LED_INVERT"], strip_config["LED_BRIGHTNESS"], strip_config["LED_CHANNEL"])
        self.strip.begin()

        self._lock = threading.RLock()
        self._on = False
        self._brightness = strip_config["LED_BRIGHTNESS"]
        self._effect = None
        self._args = {}
        self._memory = {}
        self._color = None
        self._ranges = []
        self._last_event_at = None
        # None until the first change, so that the config still applies.
        self._saved_schedule = None
        self._schedule = None
        self._provider = None
        self._animation = None
        self.animation_thread = None
        white_load = LIMITED_WHITE_LOAD if self._white_limit else 1.0
        model = PowerModel(strip_config["LED_COUNT"], power_config, white_load)
        self._meter = PowerMeter(self.strip, model, 0.0)
        self._closed = threading.Event()

        # Start with a startup animation and then clearing the strip
        self.run_startup_animation(self.strip_config["LED_BRIGHTNESS"])
        self._restore()
        self._power = self._meter.report()
        self._meter_thread = threading.Thread(target=self._run_meter, daemon=True)
        self._meter_thread.start()

        self.sunset_activation_thread = None
        # A disabled schedule runs too, so that it can be enabled later. It needs a time zone.
        if "time_zone" in sunset_config or not sunset_config.get("disable_provider", False):
            self._start_schedule(sunset_config)
        LOGGER.info("Started LED-Controller")

    def _start_schedule(self, sunset_config):
        try:
            provider = SunsetProvider(sunset_config, self.set_power, self.get_last_event_at, self.set_last_event_at)
            schedule = self._saved_schedule or from_config(sunset_config)
            provider.apply(schedule)
        except Exception:
            LOGGER.exception("Invalid schedule configuration, running without the schedule")
            return
        self._schedule, self._provider = schedule, provider
        self.sunset_activation_thread = threading.Thread(target=provider.run, daemon=True)
        self.sunset_activation_thread.start()

    def run_startup_animation(self, brightness):
        self.clear_strip()
        color = (0, 255, 0)
        start_time = time.time()
        duration_ms = 2250
        end_time = start_time + (duration_ms / 1000.0)
        fade_interval = 1.0 / max(brightness, 1)

        while time.time() < end_time:
            elapsed = time.time() - start_time
            brightness = min(1.0, elapsed / (duration_ms / 1000.0))

            for i in range(self.strip.numPixels()):
                self.strip.setPixelColor(i, Color(int(color[0] * brightness), int(color[1] * brightness), int(color[2] * brightness)))
            self.strip.show()
            time.sleep(fade_interval)

        self.clear_strip()

    def clear_strip(self):
        dark = Color(0, 0, 0)
        for i in range(self.strip.numPixels()):
            self.strip.setPixelColor(i, dark)
        self.strip.show()

    def start_effect(self, name: str, args: dict | None, brightness: int | None = None) -> None:
        if brightness is not None:
            _check_brightness(brightness)
        with self._lock:
            self._check_open()
            given = {} if args is None else args
            keys = _color_keys(name)
            if isinstance(given, dict):
                picked = dict(zip(keys, self._color)) if self._color else {}
                args = self._remembered(name) | picked | given
            else:
                args = given
            complete = validate_args(name, args)
            # A changed setting restarts the effect, which must not look like a new one.
            running = self._animation if self._on and name == self._effect else None
            self._stop_animation()
            previous = self._brightness
            if brightness is not None:
                self._apply_brightness(brightness)
            try:
                self._start_animation(name, complete, running)
            except Exception:
                self._apply_brightness(previous)
                raise
            self._effect, self._args = name, complete
            self._memory[name] = complete
            if name == "white":
                self._color = [MAX_BRIGHTNESS] * 3
            elif any(key in given for key in keys):
                self._color = [complete[key] for key in keys]
            self._on = True
            self._save()
        self._notify()

    def set_range(self, command: object) -> None:
        command = ranges.validate(command, self.strip_config["LED_COUNT"])
        with self._lock:
            self._check_open()
            before = [] if command["clear"] else self._ranges
            self._ranges = ranges.paint(before, command["first"], command["last"], command["color"])
            # A still picture is drawn over without clearing first, so the strip does not flash dark.
            if self._on and self._effect in STATIC_EFFECTS and self.animation_thread is not None:
                self.animation_thread.join()
            else:
                self._stop_animation()
            self._start_animation("ranges", {})
            self._effect, self._args = "ranges", {}
            self._on = True
            self._save()
        self._notify()

    def set_power(self, on: bool) -> None:
        if not isinstance(on, bool):
            raise CatalogueError("The power state must be true or false")
        with self._lock:
            self._check_open()
            if on == self._on and not (on and self._effect is None):
                return
            if on:
                self._turn_on()
            else:
                self._stop_animation()
                self._on = False
            self._save()
        self._notify()

    def set_brightness(self, value: int) -> None:
        _check_brightness(value)
        with self._lock:
            self._check_open()
            if self._on:
                self._change_brightness(value)
            else:
                previous = self._brightness
                self._apply_brightness(value)
                try:
                    self._turn_on()
                except Exception:
                    self._apply_brightness(previous)
                    raise
            self._save()
        self._notify()

    def close(self) -> None:
        """Saves the counted energy. The strip keeps showing its last frame."""
        self._closed.set()
        self._meter_thread.join()
        with self._lock:
            self._meter.sample()
            # An animation that draws while the process exits can crash the driver.
            if self._animation is not None:
                self._animation.stopAnimation = True
                self.animation_thread.join()
            self._save()

    def _run_meter(self):
        report_at = time.monotonic() + FIRST_REPORT_SECONDS
        failed = False
        save_at = time.monotonic() + ENERGY_SAVE_SECONDS
        # Random intervals, so that a blinking effect is not always sampled in the same phase.
        while not self._closed.wait(random.uniform(0.1, 0.3)):
            try:
                self._meter.sample()
                if time.monotonic() >= report_at:
                    report_at += REPORT_SECONDS
                    self._power = self._meter.report()
                    self._notify()
                if time.monotonic() >= save_at:
                    save_at += ENERGY_SAVE_SECONDS
                    with self._lock:
                        self._save()
                failed = False
            except Exception:
                # Once for each run of failures: this loop repeats several times per second.
                if not failed:
                    LOGGER.exception("The power meter failed")
                failed = True

    def set_schedule(self, changes: object) -> None:
        changes = validate_changes(changes)
        with self._lock:
            self._check_open()
            if self._provider is None:
                raise CatalogueError("This strip has no schedule: set a valid time_zone in its config")
            if changes.get("on_at_sunset") is True and not self._provider.can_find_sunset:
                raise CatalogueError("This strip may not look up its location: set static_location in its config")
            if self._schedule | changes == self._schedule:
                return
        # A switch that is due under the old settings comes first: the change marks it as done.
        # Outside the lock, because the switch notifies the listener.
        try:
            self._provider.tick(datetime.now(timezone.utc), lookup=False)
        except Exception:
            LOGGER.exception("The schedule failed")
        with self._lock:
            self._schedule = self._saved_schedule = self._schedule | changes
            # Marks all past times as done, so that a change never switches the strip at once.
            self._last_event_at = datetime.now(timezone.utc).isoformat()
            self._provider.apply(self._schedule)
            self._save()
        self._notify()

    def get_online_state(self) -> bool:
        with self._lock:
            return self._on

    def get_brightness(self) -> int:
        with self._lock:
            return self._brightness

    def get_last_event_at(self) -> str | None:
        with self._lock:
            return self._last_event_at

    def set_last_event_at(self, value: str) -> None:
        with self._lock:
            self._last_event_at = value
            self._save()
        self._notify()

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "version": state_store.VERSION,
                "on": self._on,
                "brightness": self._brightness,
                "effect": self._effect,
                "args": copy.deepcopy(self._args),
                "last_event_at": self._last_event_at,
                "memory": copy.deepcopy(self._memory),
                "color": None if self._color is None else list(self._color),
                "ranges": copy.deepcopy(self._ranges),
                "energy_wh": round(self._meter.energy_wh, 2),
                "schedule": copy.copy(self._saved_schedule),
            }

    def state(self) -> dict:
        snapshot = self.snapshot()
        effect, args = snapshot["effect"], snapshot["args"]
        color = None if effect is None else EFFECTS[effect].color
        rgb = None
        if effect == "white":
            rgb = [MAX_BRIGHTNESS] * 3
        elif color == "one":
            rgb = [args["red"], args["green"], args["blue"]]
        elif color == "two":
            rgb = [args["from_red"], args["from_green"], args["from_blue"]]
        state = {
            "on": snapshot["on"],
            "brightness": snapshot["brightness"],
            "rgb_color": rgb,
            # These two are plain colours, not effects, to the outside.
            "effect": None if effect in ("white", DEFAULT_EFFECT) else effect,
            "params": args,
            "power": dict(self._power),
        }
        if self._schedule is not None:
            state["schedule"] = dict(self._schedule)
        return state

    def _check_open(self):
        # A command can still arrive while the process exits.
        if self._closed.is_set():
            raise RuntimeError("The controller is closed")

    def _remembered(self, name: str) -> dict:
        saved = self._memory.get(name) if isinstance(name, str) else None
        if not isinstance(saved, dict):
            return {}
        valid = {}
        for key, value in saved.items():
            try:
                validate_args(name, {key: value})
            except CatalogueError:
                continue
            valid[key] = value
        return valid

    def _color_from_before(self) -> list | None:
        # A state file from before the colour was stored: the best match is what the strip last showed plain.
        if self._effect == "white":
            return [MAX_BRIGHTNESS] * 3
        plain = self._remembered(DEFAULT_EFFECT)
        keys = COLOR_KEYS["one"]
        return [plain[key] for key in keys] if all(key in plain for key in keys) else None

    def _turn_on(self):
        name, args = self._effect, self._args
        if name is None:
            name, args = DEFAULT_EFFECT, validate_args(DEFAULT_EFFECT, None)
        self._stop_animation()
        self._start_animation(name, args)
        self._effect, self._args = name, args
        self._on = True

    def _apply_brightness(self, value: int):
        self._brightness = value
        self.strip.setBrightness(value)

    def _change_brightness(self, value: int):
        redraw = self._effect in STATIC_EFFECTS and self.animation_thread is not None
        if redraw:
            self.animation_thread.join()
        self._apply_brightness(value)
        if redraw:
            # No clear and no show before this, so the strip does not flicker.
            self._start_animation(self._effect, self._args)
        else:
            self.strip.show()

    def _start_animation(self, name: str, args: dict, running=None):
        extra = {"ranges": copy.deepcopy(self._ranges)} if name == "ranges" else {}
        strip = WhiteLimit(self.strip) if self._white_limit else self.strip
        animation = EFFECT_CLASSES[name](strip, **args, **extra)
        if running is not None and hasattr(animation, "resume_from"):
            animation.resume_from(running)
        thread = threading.Thread(target=animation.start, daemon=True)
        thread.start()
        # Only a started thread can be joined.
        self._animation, self.animation_thread = animation, thread

    def _stop_animation(self):
        if self._animation is None:
            return
        self._animation.stopAnimation = True
        self.animation_thread.join()
        self._animation = None
        self.animation_thread = None
        self.clear_strip()

    def _restore(self):
        state = state_store.load(self.state_path)
        if state is None:
            return
        if state["brightness"] is not None:
            self._brightness = state["brightness"]
        self.strip.setBrightness(self._brightness)
        self._memory = state["memory"]
        self._color = state["color"]
        self._ranges = state["ranges"]
        self._meter.energy_wh = state["energy_wh"]
        self._saved_schedule = state["schedule"]
        if state["effect"] is not None:
            try:
                args = {key: value for key, value in state["args"].items() if key not in RETIRED_PARAMS}
                self._args = validate_args(state["effect"], args)
                self._effect = state["effect"]
                self._memory.setdefault(self._effect, self._args)
                keys = _color_keys(self._effect)
                if self._color is None and keys:
                    self._color = [self._args[key] for key in keys]
            except CatalogueError as error:
                LOGGER.error("Discarding the saved effect: %s", error)
        if self._color is None:
            self._color = self._color_from_before()
        self._last_event_at = state["last_event_at"]
        self._on = state["on"]
        if self._on:
            self._turn_on()
        self._save()

    def _save(self):
        state_store.save(self.state_path, self.snapshot())

    def _notify(self):
        # Called without the lock, so a listener may hand work to another thread that needs it.
        if self.on_change is None:
            return
        try:
            self.on_change()
        except Exception:
            LOGGER.exception("The state change listener failed")
