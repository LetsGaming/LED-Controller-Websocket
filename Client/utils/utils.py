import time

from utils.logger import LOGGER

def validate_rgb_values(red, green, blue):
    try:
        red = int(red)
        green = int(green)
        blue = int(blue)
        if is_within_range(red, 0, 255) and is_within_range(green, 0, 255) and is_within_range(blue, 0, 255):
            return True
        else: return False
    except ValueError:
        return False   
     
def is_within_range(value, range_start, range_end):
    """Checks if a given value is within a specified range."""
    return range_start <= value <= range_end

def set_pixel(strip, index: int, color: int) -> None:
    if 0 <= index < strip.numPixels():
        strip.setPixelColor(index, color)

def speed_factor(speed: int) -> float:
    """How much faster than at speed 50: a quarter at 1, four times at 100."""
    return 4 ** ((speed - 50) / 50)

def slowdown(speed: int) -> float:
    """For capped effects: 1 at speed 100, 4 at speed 1."""
    return 4 ** ((100 - speed) / 99)

def flash_safe(delay: float, frames_between_flashes: int) -> float:
    """Photosensitivity limit: no pixel lights up more than 3 times per second."""
    return max(delay, 1 / (3 * max(frames_between_flashes, 1)))

# When each full-strip flasher last lit up. Shared, so that a restart or a switch between them adds no flash.
last_flash = {"strobe": float("-inf"), "blink": float("-inf")}

def mark_flash(effect: str) -> None:
    last_flash[effect] = time.monotonic()

def flash_wait(gaps: dict[str, float]) -> float:
    """Seconds until the last flash of each effect is at least its gap ago."""
    return max(last_flash[effect] + gap for effect, gap in gaps.items()) - time.monotonic()

def clamp_channel(value: float) -> int:
    return max(0, min(255, int(value)))

def clamped_color(red: float, green: float, blue: float) -> int:
    return Color(clamp_channel(red), clamp_channel(green), clamp_channel(blue))

def limit_white(strip, red: int, green: int, blue: int) -> tuple[int, int, int]:
    """Dim near-white so that its power draw does not exceed that of brightness 127.

    Near-white goes by the ratio of the channels, so that all shades of one colour are dimmed alike
    and a fading tail never gets brighter than its head.
    """
    brightness = strip.getBrightness()
    if brightness <= 127 or min(red, green, blue) * 255 < 225 * max(red, green, blue):
        return red, green, blue
    factor = 127 / brightness
    return clamp_channel(red * factor), clamp_channel(green * factor), clamp_channel(blue * factor)

class WhiteLimit:
    """A strip that applies the white limit to every pixel, so that no effect can miss it."""
    def __init__(self, strip):
        self._strip = strip

    def setPixelColor(self, index: int, color: int) -> None:
        red, green, blue = (color >> 16) & 0xff, (color >> 8) & 0xff, color & 0xff
        self._strip.setPixelColor(index, Color(*limit_white(self._strip, red, green, blue)))

    def __getattr__(self, name):
        return getattr(self._strip, name)

def wheel(pos):
    """Generate rainbow colors across 0-255 positions."""
    if pos < 85:
        return clamped_color(pos * 3, 255 - pos * 3, 0)
    elif pos < 170:
        pos -= 85
        return clamped_color(255 - pos * 3, 0, pos * 3)
    else:
        pos -= 170
        return clamped_color(0, pos * 3, 255 - pos * 3)

def custom_wheel(pos, colors):
    """Blend through the colors over the positions 0-255, and from the last back to the first."""
    segment, remainder = divmod(pos * len(colors), 256)
    start, end = colors[segment], colors[(segment + 1) % len(colors)]
    return clamped_color(*(a + (b - a) * remainder / 256 for a, b in zip(start, end)))

def fade_wheel(wheel_value):
    """Apply fading effect to the rainbow color."""
    brightness = 0.8  # Adjust the fade factor as needed
    color = wheel(wheel_value)
    return clamped_color(
        color.r * brightness,
        color.g * brightness,
        color.b * brightness
    )
        
class Animation():
    def __init__(self, animation_func):
        self._animation_func = animation_func
        # start() must not reset this: a stop request can arrive before the thread runs.
        self.stopAnimation = False
        self.animationStarted = False

    def start(self):
        self._animation_func()

    def sleep(self, seconds):
        # In slices, so that a stop request never waits for a slow effect.
        while seconds > 0 and not self.stopAnimation:
            time.sleep(min(seconds, 0.1))
            seconds -= 0.1

"""
    Same as in rpi_ws281x.Color and rpi_ws281x.RGBW
    This was copied and pasted to decrease needed imports
    I take no credit for these Functions!
"""
class RGBW(int):
    def __new__(self, r, g=None, b=None, w=None):
        if (g, b, w) == (None, None, None):
            return int.__new__(self, r)
        else:
            if w is None:
                w = 0
            return int.__new__(self, (w << 24) | (r << 16) | (g << 8) | b)

    @property
    def r(self):
        return (self >> 16) & 0xff

    @property
    def g(self):
        return (self >> 8) & 0xff

    @property
    def b(self):
        return (self) & 0xff

    @property
    def w(self):
        return (self >> 24) & 0xff


def Color(red, green, blue, white=0):
    """Convert the provided red, green, blue color to a 24-bit color value.
    Each color component should be a value 0-255 where 0 is the lowest intensity
    and 255 is the highest intensity.
    """
    return RGBW(red, green, blue, white)