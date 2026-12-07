def Color(r, g, b, w=0):
    return (w << 24) | (r << 16) | (g << 8) | b


class Adafruit_NeoPixel:
    def __init__(self, num, pin, freq_hz, dma, invert, brightness, channel):
        self._pixels = [0] * num
        self._brightness = brightness

    def begin(self):
        pass

    def show(self):
        pass

    def numPixels(self):
        return len(self._pixels)

    def setPixelColor(self, i, color):
        self._check_index(i)
        self._pixels[i] = color

    def getPixelColor(self, i):
        self._check_index(i)
        return self._pixels[i]

    def setBrightness(self, v):
        self._brightness = v

    def getBrightness(self):
        return self._brightness

    def _check_index(self, i):
        # A plain list would silently accept negative indices.
        if not 0 <= i < len(self._pixels):
            raise IndexError(f"pixel index {i} out of range")
