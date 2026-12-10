# Power draw of a WS2812B strip

How much the LEDs really draw, and how that leads to the limit of about 30 LEDs on the Raspberry Pi in the [wiring guide](wiring.md#how-many-leds-can-the-pi-power).

## Measurement

16 WS2812B LEDs powered by a Pi Zero 2 W, measured at the wall with a smart plug, so the losses of the power supply are included. The values are what the LEDs add on top of the Pi with all LEDs off, at full brightness and without the white limit.

| What the strip shows | Added by 16 LEDs |
|---|---|
| White, 100 % | 2.6 W |
| Sparkle, white | 2.6 W |
| Yellow, cyan or magenta | 2.4 W |
| Breathing, white (average) | 1.8 W |
| Red, green or blue | 1.3 W |
| Rainbow Cycle | 1.3 W |
| Theater Chase, white | 1.3 W |
| Color Wipe, white (average) | 1.4 W |
| Blink, white (average) | 1.3 W |
| Fade from red to blue | 1.2 W |
| Scanner, red | 0.1 W |

The Pi with all 16 LEDs off drew about 1.2 W.

The plug measures in steps of about 1.2 W, so we added a constant load and averaged each level over about 3 minutes. Treat the values as accurate to about ±0.5 W.

## What it means for each LED

Full white is about 0.16 W for each LED at the wall, or roughly 25 to 35 mA at 5 V.

Strips differ. Measurements by others range from about 30 to 55 mA for each LED at full white, and 60 mA is the usual worst-case figure. You cannot tell from a product page which kind you get.

## How many LEDs the Pi can power

All the current of the LEDs runs through the Pi: its USB connector, its circuit board and the wire to the strip. Raspberry Pi publishes no limit for the 5 V pins. We use about 1 A as a cautious limit.

| LEDs at full white | A strip like ours (about 30 mA) | Worst case (60 mA) |
|---|---|---|
| 16 | 0.5 A | 1.0 A |
| 30 | 0.9 A | 1.8 A |
| 60 | 1.8 A | 3.6 A |

The Pi needs 0.35 to 0.6 A of the same supply for itself (Zero 2 W). That is why about 30 LEDs works with a typical strip, 60 does not fit a 2 A supply, and a hungry strip should stay at 16.

## Your own strip

The [power sensor](home-assistant.md#power-and-energy) uses the figures from this page. If yours differ, [calibrate it](../Client/readme.md#power).

## Sources

- Datasheet: [WS2812B-V5](https://www.world-semi.com/web/userfiles/productfile/WS2812B_V5WDatasheet_V6.1_EN.pdf)
- [PJRC: how much current do WS2812 LEDs really use](https://www.pjrc.com/how-much-current-do-ws2812-neopixel-leds-really-use/)
- [QuinLED power measurements](https://quinled.info/2020/03/12/digital-led-power-usage/)
- [Raspberry Pi documentation: power supplies](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)
