from utils.logger import LOGGER
from utils.utils import *

class SetWhite(Animation):
    """Set all pixels to white."""
    def __init__(self, strip):
        super().__init__(self._set_white)
        self.strip = strip

    def _set_white(self):
        try:
            white = Color(*limit_white(self.strip, 255, 255, 255))
            self.animationStarted = True
            for i in range(self.strip.numPixels()):
                self.strip.setPixelColor(i, white)
            self.strip.show()
        except Exception:
            LOGGER.exception("Animation white failed")
            return False

class FillColor(Animation):
    """Fills all pixels in a specific color"""
    def __init__(self, strip, red, green, blue):
        super().__init__(self._fill_color)
        self.strip = strip
        self.red = red
        self.green = green
        self.blue = blue

    def _fill_color(self):
        try:
            if validate_rgb_values(self.red, self.green, self.blue):
                color = Color(*limit_white(self.strip, self.red, self.green, self.blue))
                for i in range(self.strip.numPixels()):
                    self.strip.setPixelColor(i, color)
                self.strip.show()
                return True
            else:
                return False
        except Exception:
                LOGGER.exception("Animation custom_color failed")
                return False

class CustomFill(Animation):
    """Fills a certain amount of the pixels with a given color"""
    def __init__(self, strip, red, green, blue, percentage):
        super().__init__(self._custom_fill)
        self.strip = strip
        self.red = red
        self.green = green
        self.blue = blue
        self.percentage = percentage

    def _custom_fill(self):
        try:
            if validate_rgb_values(self.red, self.green, self.blue):
                color = Color(*limit_white(self.strip, self.red, self.green, self.blue))
                # Calculate the number of pixels to fill based on the percentage
                num_pixels = int(self.strip.numPixels() * (int(self.percentage) / 100.0))

                self.animationStarted = True
                # Fill the strip with the specified color
                for i in range(num_pixels):
                    set_pixel(self.strip, i, color)

                # Turn off remaining pixels
                for i in range(num_pixels, self.strip.numPixels()):
                    set_pixel(self.strip, i, Color(0, 0, 0))
                self.strip.show()
                return True
            else:
                return False

        except Exception:
            LOGGER.exception("Animation custom_fill failed")
            return False

class Ranges(Animation):
    """Shows each range in its own color, and the rest dark."""
    def __init__(self, strip, ranges=()):
        super().__init__(self._ranges)
        self.strip = strip
        self.ranges = ranges

    def _ranges(self):
        try:
            frame = [0] * self.strip.numPixels()
            for first, last, red, green, blue in self.ranges:
                color = Color(*limit_white(self.strip, red, green, blue))
                # A shorter strip than the one that was painted cuts the range off.
                for i in range(first - 1, min(last, len(frame))):
                    frame[i] = color
            for i, color in enumerate(frame):
                self.strip.setPixelColor(i, color)
            self.strip.show()
        except Exception:
            LOGGER.exception("Animation ranges failed")
            return False
