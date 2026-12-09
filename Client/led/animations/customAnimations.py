import random
import time
from utils.logger import LOGGER
from utils.utils import *

class Color_Wipe(Animation):
    """Wipe color across display a pixel at a time."""
    def __init__(self, strip, red, green, blue, speed):
        self.delay = flash_safe(0.05 / speed_factor(speed), 2 * strip.numPixels())
        super().__init__(self._color_wipe)
        self.strip = strip
        self.red = red
        self.green = green
        self.blue = blue

    def _color_wipe(self):
        try:
            if validate_rgb_values(self.red, self.green, self.blue):
                color = Color(self.red, self.green, self.blue)
                self.animationStarted = True
                while not self.stopAnimation:
                    for i in range(self.strip.numPixels()):
                        if self.stopAnimation:
                            break
                        self.strip.setPixelColor(i, color)  # Set pixel color to the specified color
                        self.strip.show()  # Update the LED strip with the new color
                        self.sleep(self.delay)
                    for i in range(self.strip.numPixels()):
                        if self.stopAnimation:
                            break
                        self.strip.setPixelColor(i, 0)  # Set pixel color to black (turn off the pixel)
                        self.strip.show()  # Update the LED strip
                        self.sleep(self.delay)
            else:
                return False
        except Exception:
            LOGGER.exception("Animation color_wipe failed")
            return False

class Theater_Chase(Animation):
    """Movie theater light style chaser animation."""
    def __init__(self, strip, red, green, blue, speed):
        self.delay = 0.05 * slowdown(speed)
        super().__init__(self._theater_chase)
        self.strip = strip
        self.red = red
        self.green = green
        self.blue = blue

    def _theater_chase(self): 
        try:
            if validate_rgb_values(self.red, self.green, self.blue):
                color = Color(self.red, self.green, self.blue)
                self.animationStarted = True
                while not self.stopAnimation:
                    for j in range(10):
                        if self.stopAnimation:
                            break
                        for q in range(3):
                            if self.stopAnimation:
                                break
                            for i in range(0, self.strip.numPixels(), 3):
                                if self.stopAnimation:
                                    break
                                set_pixel(self.strip, i + q, color)  # Set color to the pixel
                            self.strip.show()  # Update the LED strip
                            self.sleep(self.delay)
                            if self.stopAnimation:
                                break
                            for i in range(0, self.strip.numPixels(), 3):
                                if self.stopAnimation:
                                    break
                                set_pixel(self.strip, i + q, 0)  # Set pixel color to black (turn off the pixel)
            else:
                return False
        except Exception:
            LOGGER.exception("Animation theater_chase failed")
            return False

class Strobe(Animation):
    """Three short flashes, then dark for the rest of the second."""
    FLASHES = 3
    ON_SECONDS = 0.04
    OFF_SECONDS = 0.08
    # Photosensitivity limit: never more than 3 flashes per second.
    CYCLE_SECONDS = 1.0
    # Shared by all instances: a new command restarts the effect and must not add flashes.
    _last_cycle = float("-inf")

    def __init__(self, strip, red, green, blue, speed):
        super().__init__(self._strobe)
        self.cycle_seconds = self.CYCLE_SECONDS * slowdown(speed)
        self.strip = strip
        self.red = red
        self.green = green
        self.blue = blue

    def _fill(self, color):
        for i in range(self.strip.numPixels()):
            self.strip.setPixelColor(i, color)
        self.strip.show()

    def _strobe(self):
        try:
            if validate_rgb_values(self.red, self.green, self.blue):
                pause = self.cycle_seconds - self.FLASHES * (self.ON_SECONDS + self.OFF_SECONDS)
                self.animationStarted = True
                self.sleep(Strobe._last_cycle + self.CYCLE_SECONDS - time.monotonic())
                while not self.stopAnimation:
                    color = Color(*limit_white(self.strip, self.red, self.green, self.blue))
                    for flash in range(self.FLASHES):
                        if self.stopAnimation:
                            break
                        self._fill(color)
                        if flash == 0:
                            Strobe._last_cycle = time.monotonic()
                        time.sleep(self.ON_SECONDS)
                        self._fill(0)
                        time.sleep(self.OFF_SECONDS)
                    self.sleep(pause)
            else:
                return False
        except Exception:
            LOGGER.exception("Animation strobe failed")
            return False

class Color_Chase(Animation):
    """Create a animation that chases down the strip."""
    def __init__(self, strip, red, green, blue, speed):
        super().__init__(self._color_chase)
        self.strip = strip
        self.red = red
        self.green = green
        self.blue = blue

        self.delay = flash_safe(0.05 / speed_factor(speed), strip.numPixels())

    def _color_chase(self):
        try:
            if validate_rgb_values(self.red, self.green, self.blue):
                color = Color(self.red, self.green, self.blue)
                num_pixels = self.strip.numPixels()
                tail_length = int((num_pixels * 5) / 100) 
                self.animationStarted = True
                while not self.stopAnimation:
                    if self.stopAnimation:
                        break
                    pixel_list = [-1] * num_pixels

                    # Randomly determine the starting position for the tail
                    start_position = random.randint(0, num_pixels - tail_length - 1)
                    for i in range(start_position, start_position + tail_length):
                        if self.stopAnimation:
                            break
                        pixel_list[i] = i - start_position

                    for i in range(num_pixels):
                        if self.stopAnimation:
                            break
                        # Shift the pixel list
                        for j in range(num_pixels - 1, 0, -1):
                            if self.stopAnimation:
                                break
                            pixel_list[j] = pixel_list[j - 1]

                        # Add the current pixel to the list
                        pixel_list[0] = i

                        # Display the tail
                        for j in range(tail_length):
                            if self.stopAnimation:
                                break
                            if pixel_list[j] >= 0:
                                set_pixel(self.strip, pixel_list[j], color)

                        # Turn on the current pixel
                        self.strip.setPixelColor(i, color)
                        self.strip.show()

                        # Turn off the last pixel
                        if i >= tail_length :
                            set_pixel(self.strip, i - tail_length, 0)
                            self.strip.show()

                        self.sleep(self.delay)
                        if self.stopAnimation:
                            break
                    # Turn off the remaining tail
                    for i in range(tail_length):
                        if self.stopAnimation:
                            break
                        if pixel_list[i] >= 0:
                            set_pixel(self.strip, pixel_list[i], 0)
                    self.strip.show()
            else:
                return False
        except Exception:
            LOGGER.exception("Animation color_chase failed")
            return False
        
class Custom_Rainbow_Cycle(Animation):
    """Draw custom color cycle that uniformly distributes itself across all pixels."""
    def __init__(self, strip, colors, speed):
        super().__init__(self._custom_rainbow_cycle)
        self.delay = 0.02 / speed_factor(speed)
        self.strip = strip
        self.colors = colors

    def _custom_rainbow_cycle(self):
        try:
            self.animationStarted = True
            num_colors = len(self.colors)
            while not self.stopAnimation:
                for j in range(256 * 5):
                    if self.stopAnimation:
                        break
                    for i in range(self.strip.numPixels()):
                        if self.stopAnimation:
                            break
                        self.strip.setPixelColor(i, custom_wheel((int(i * 256 / self.strip.numPixels()) + j) & 255, self.colors))
                    self.strip.show()
                    self.sleep(self.delay)
        except Exception:
            LOGGER.exception("Animation custom_rainbow_cycle failed")
            return False