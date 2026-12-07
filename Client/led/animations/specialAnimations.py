import time
import random
from utils.logger import LOGGER
from utils.utils import *

def fill_color(strip, red, green, blue):
    """Fills all pixels in a specific color"""
    try:
        if validate_rgb_values(red, green, blue):
            color = Color(*limit_white(strip, red, green, blue))
            for i in range(strip.numPixels()):
                strip.setPixelColor(i, color)
            strip.show()
            return True
        else:
            return False
    except Exception:
            LOGGER.exception("Animation fill_color failed")
            return False

class Blink(Animation):
    """Blink all LEDs on and off."""
    def __init__(self, strip, red, green, blue, blinking_speed):
        super().__init__(self._blink)
        self.strip = strip
        self.red = red
        self.green = green
        self.blue = blue
        self.blinking_speed = int(blinking_speed)

    def _blink(self):
        try:
            if validate_rgb_values(self.red, self.green, self.blue):
                self.animationStarted = True
                while not self.stopAnimation:
                    if self.stopAnimation:
                        break
                    fill_color(self.strip, self.red, self.green, self.blue)
                    time.sleep(1 / self.blinking_speed)
                    fill_color(self.strip, 0, 0, 0)
                    time.sleep(1 / self.blinking_speed)
                    if self.stopAnimation:
                        break
            else:
                return False
        except Exception:
            LOGGER.exception("Animation blink failed")
            return False


class Fade(Animation):
    """Fade the LEDs from one color to another."""
    def __init__(self, strip, from_red, from_green, from_blue, to_red, to_green, to_blue, steps, fading_speed):
        super().__init__(self._fade)
        self.strip = strip
        self.from_red = from_red
        self.from_green = from_green
        self.from_blue = from_blue
        self.to_red = to_red
        self.to_green = to_green
        self.to_blue = to_blue
        self.fading_speed = int(fading_speed)
        self.steps = int(steps)
        self.direction = 1  # 1 for forward, -1 for backward

    def _fade(self):
        try:
            if validate_rgb_values(self.from_red, self.from_green, self.from_blue) and validate_rgb_values(
                    self.to_red, self.to_green, self.to_blue):
                self.animationStarted = True
                while not self.stopAnimation:
                    for step in range(self.steps):
                        if self.stopAnimation:
                            break
                        red = int(self.from_red + (self.to_red - self.from_red) * (step / self.steps))
                        green = int(self.from_green + (self.to_green - self.from_green) * (step / self.steps))
                        blue = int(self.from_blue + (self.to_blue - self.from_blue) * (step / self.steps))
                        fill_color(self.strip, red, green, blue)
                        time.sleep(0.08)
                        if self.stopAnimation:
                            break
                    self.direction *= -1  # Reverse the direction
                    self.from_red, self.to_red = self.to_red, self.from_red
                    self.from_green, self.to_green = self.to_green, self.from_green
                    self.from_blue, self.to_blue = self.to_blue, self.from_blue
                    time.sleep(1 / self.fading_speed)
            else:
                return False
        except Exception:
            LOGGER.exception("Animation fade failed")
            return False

class Sparkle(Animation):
    """Create a sparkling effect on the LEDs."""
    def __init__(self, strip, red, green, blue, sparkle_count):
        super().__init__(self._sparkle)
        self.strip = strip
        self.red = red
        self.green = green
        self.blue = blue
        self.sparkle_count = int(sparkle_count)

    def _sparkle(self):
        try:
            if validate_rgb_values(self.red, self.green, self.blue):
                num_pixels = self.strip.numPixels()
                self.animationStarted = True
                while not self.stopAnimation:
                    for i in range(num_pixels):
                        if self.stopAnimation:
                            break
                        self.strip.setPixelColor(i, 0)
                    self.strip.show()
                    for _ in range(self.sparkle_count):
                        if self.stopAnimation:
                            break
                        pixel_index = random.randrange(num_pixels)
                        brightness = random.uniform(0.5, 1.5)
                        darkened_color = clamped_color(self.red * brightness, self.green * brightness, self.blue * brightness)
                        set_pixel(self.strip, pixel_index, darkened_color)
                    self.strip.show()
                    time.sleep(.8)
            else:
                return False
        except Exception:
            LOGGER.exception("Animation sparkle failed")
            return False

class ScannerEffect(Animation):
    """Create a scanner animation with a tail."""
    def __init__(self, strip, red, green, blue, scan_speed, tail_length):
        super().__init__(self._scanner_effect)
        self.strip = strip
        self.red = red
        self.green = green
        self.blue = blue
        self.scan_speed = int(scan_speed)
        self.tail_length = int(tail_length)

    def _scanner_effect(self):
        try:
            if validate_rgb_values(self.red, self.green, self.blue):
                num_pixels = self.strip.numPixels()
                tail_length = min(self.tail_length, num_pixels - 1)
                self.animationStarted = True

                while not self.stopAnimation:
                    for i in range(num_pixels):
                        if self.stopAnimation:
                            break

                        # Turn off all pixels
                        for j in range(num_pixels):
                            self.strip.setPixelColor(j, 0)

                        # Set the current pixel color
                        self.strip.setPixelColor(i, Color(self.red, self.green, self.blue))

                        # Set tail colors
                        for k in range(1, tail_length + 1):
                            if self.stopAnimation:
                                break
                            tail_index = (i - k) % num_pixels
                            tail_brightness = int(255 * (tail_length - k) / tail_length)
                            set_pixel(self.strip, tail_index, clamped_color(
                                self.red * tail_brightness / 255,
                                self.green * tail_brightness / 255,
                                self.blue * tail_brightness / 255
                            ))

                        self.strip.show()
                        time.sleep(1 / self.scan_speed)

                    for i in range(num_pixels - 2, 0, -1):
                        if self.stopAnimation:
                            break

                        # Turn off all pixels
                        for j in range(num_pixels):
                            self.strip.setPixelColor(j, 0)

                        # Set the current pixel color
                        self.strip.setPixelColor(i, Color(self.red, self.green, self.blue))

                        # Set tail colors
                        for k in range(1, tail_length + 1):
                            if self.stopAnimation:
                                break
                            tail_index = (i + k) % num_pixels
                            tail_brightness = int(255 * (tail_length - k) / tail_length)
                            set_pixel(self.strip, tail_index, clamped_color(
                                self.red * tail_brightness / 255,
                                self.green * tail_brightness / 255,
                                self.blue * tail_brightness / 255
                            ))

                        self.strip.show()
                        time.sleep(1 / self.scan_speed)
            else:
                print("Couldn't validate colors")
                return False
        except Exception:
            LOGGER.exception("Animation scanner_effect failed")
            return False

class YoyoTheater(Animation):
    """Create a animation that goes down the strip with a yoyo and theater style"""
    def __init__(self, strip, red, green, blue, yoyo_speed):
        super().__init__(self._yoyo_theater)
        self.strip = strip
        self.red = red
        self.green = green
        self.blue = blue
        self.yoyo_speed = int(yoyo_speed)
        self.tail_length = 8

    def _sleep(self, seconds):
        while seconds > 0 and not self.stopAnimation:
            time.sleep(min(seconds, 0.1))
            seconds -= 0.1

    def _yoyo_theater(self):
        try:
            if validate_rgb_values(self.red, self.green, self.blue):
                num_pixels = self.strip.numPixels()
                scan_range = num_pixels * 2 - 2
                self.animationStarted = True

                while not self.stopAnimation:
                    for i in range(scan_range):
                        if self.stopAnimation:
                            break
                        for j in range(num_pixels):
                            self.strip.setPixelColor(j, 0)

                        if i < num_pixels:
                            pixel_index = i
                        else:
                            pixel_index = scan_range - i

                        brightness = 255 - int((pixel_index / num_pixels) * (self.tail_length + 1) * 255 / num_pixels)
                        color = clamped_color(self.red * (brightness / 255), self.green * (brightness / 255), self.blue * (brightness / 255))

                        for j in range(self.tail_length):
                            tail_pixel_index = pixel_index - j - 1
                            if tail_pixel_index >= 0:
                                tail_brightness = int((self.tail_length - j) * brightness / (self.tail_length + 1))
                                tail_color = clamped_color(self.red * (tail_brightness / 255), self.green * (tail_brightness / 255), self.blue * (tail_brightness / 255))
                                set_pixel(self.strip, tail_pixel_index, tail_color)

                        tail_end_index = pixel_index - self.tail_length - 1
                        if tail_end_index >= 0:
                            for j in range(tail_end_index, -1, -1):
                                tail_brightness = int((j + 1) * brightness / (self.tail_length + 2))
                                tail_color = clamped_color(self.red * (tail_brightness / 255), self.green * (tail_brightness / 255), self.blue * (tail_brightness / 255))
                                set_pixel(self.strip, j, tail_color)

                        set_pixel(self.strip, pixel_index, color)
                        self.strip.show()

                        self._sleep(self.yoyo_speed / (scan_range * num_pixels))

                    set_pixel(self.strip, num_pixels - 1, 0)
                    self.strip.show()

            else:
                print("Couldn't Validate Colors")
                return False
        except Exception:
            LOGGER.exception("Animation yoyo_theater failed")
            return False

class Breathing_Effect(Animation):
    def __init__(self, strip, red, green, blue, breathing_duration):
        super().__init__(self._breathing_effect)
        self.strip = strip
        self.red = red
        self.green = green
        self.blue = blue
        self.breathing_duration = int(breathing_duration)

    def _breathing_effect(self):
        """Create a breathing effect by gradually scaling the color."""
        try:
            if validate_rgb_values(self.red, self.green, self.blue):
                steps = 50
                self.animationStarted = True
                while not self.stopAnimation:
                    for step in [*range(1, steps + 1), *range(steps - 1, -1, -1)]:
                        if self.stopAnimation:
                            break
                        target = limit_white(self.strip, self.red, self.green, self.blue)
                        color = clamped_color(*(channel * step / steps for channel in target))
                        for i in range(self.strip.numPixels()):
                            self.strip.setPixelColor(i, color)
                        self.strip.show()
                        time.sleep(self.breathing_duration / steps)
            else:
                print("Couldn't Validate Colors")
                return False
        except Exception:
            LOGGER.exception("Animation breathing_effect failed")
            return False

class Color_Ripple(Animation):
    """Create a ripple effect with a changing color."""
    def __init__(self, strip, red, green, blue, ripple_speed):
        super().__init__(self._color_ripple)
        self.strip = strip
        self.ripple_speed = int(ripple_speed)
        self.start_color = Color(red, green, blue)

    def _color_ripple(self):
        try:
            num_pixels = self.strip.numPixels()
            self.animationStarted = True

            while not self.stopAnimation:
                for center in range(num_pixels):
                    if self.stopAnimation:
                        break
                    for i in range(num_pixels):
                        if self.stopAnimation:
                            break
                        distance = abs(center - i)
                        brightness = int(255 * (1 - distance / num_pixels))
                        color = clamped_color(
                            self.start_color.r * (1 - brightness / 255),
                            self.start_color.g * (1 - brightness / 255),
                            self.start_color.b * (1 - brightness / 255)
                        )
                        self.strip.setPixelColor(i, color)

                    self.strip.show()
                    time.sleep(1 / self.ripple_speed)

                for i in range(num_pixels):
                    if self.stopAnimation:
                        break
                    self.strip.setPixelColor(i, Color(0, 0, 0, 0))

                self.strip.show()
                time.sleep(1 / self.ripple_speed)

            for i in range(num_pixels):
                if self.stopAnimation:
                    break
                self.strip.setPixelColor(i, Color(0, 0, 0, 0))

            self.strip.show()

        except Exception:
            LOGGER.exception("Animation color_ripple failed")
            return False
