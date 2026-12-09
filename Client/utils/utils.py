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

def clamp_channel(value: float) -> int:
    return max(0, min(255, int(value)))

def clamped_color(red: float, green: float, blue: float) -> int:
    return Color(clamp_channel(red), clamp_channel(green), clamp_channel(blue))

def limit_white(strip, red: int, green: int, blue: int) -> tuple[int, int, int]:
    """Dim near-white so that its power draw does not exceed that of brightness 127."""
    brightness = strip.getBrightness()
    if min(red, green, blue) < 225 or brightness <= 127:
        return red, green, blue
    factor = 127 / brightness
    return clamp_channel(red * factor), clamp_channel(green * factor), clamp_channel(blue * factor)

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
    """Generate custom colors across 0-255 positions."""
    num_colors = len(colors)
    color_segment = 255 // (num_colors - 1)
    segment = min(pos // color_segment, num_colors - 2)
    remainder = pos % color_segment
    color_start = colors[segment]
    color_end = colors[segment + 1]
    r = color_start[0] + (color_end[0] - color_start[0]) * remainder // color_segment
    g = color_start[1] + (color_end[1] - color_start[1]) * remainder // color_segment
    b = color_start[2] + (color_end[2] - color_start[2]) * remainder // color_segment
    return clamped_color(r, g, b)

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