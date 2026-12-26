# Power draw

A full white LED on my strip draws about 0.16 W at the wall (roughly 25 to 35 mA at 5 V), and that is why the Pi can feed about 30 of them.

## What I measured

16 WS2812B LEDs powered by a Pi Zero 2 W, measured at the wall with a smart plug (so the losses of the supply are included). Full brightness, white limit off. These are the watts the LEDs add on top of the Pi with all LEDs dark, which was about 1.2 W.

| What the strip shows | 16 LEDs add |
|---|---|
| White, 100 % | 2.6 W |
| Sparkle, white | 2.6 W |
| Yellow, cyan or magenta | 2.4 W |
| Breathing, white (average) | 1.8 W |
| Color Wipe, white (average) | 1.4 W |
| Red, green or blue | 1.3 W |
| Rainbow Cycle | 1.3 W |
| Theater Chase, white | 1.3 W |
| Blink, white (average) | 1.3 W |
| Fade from red to blue | 1.2 W |
| Scanner, red | 0.1 W |

The plug only measures in steps of about 1.2 W, so I added a constant load and averaged each level over about 3 minutes. Read the values as ±0.5 W.

Strips differ. Others measured about 30 to 55 mA per LED at full white, and 60 mA is the usual worst case. You can't tell from a product page which one you get.

## How many LEDs the Pi can power

All of the current goes through the Pi (USB connector, board and wire). Raspberry Pi publishes no limit for the 5 V pins, so I use about 1 A to be careful.

| LEDs at full white | Strip like mine (30 mA) | Worst case (60 mA) |
|---|---|---|
| 16 | 0.5 A | 1.0 A |
| 30 | 0.9 A | 1.8 A |
| 60 | 1.8 A | 3.6 A |

The Zero 2 W needs 0.35 to 0.6 A of the same supply for itself. So about 30 LEDs work with a normal strip, 60 don't fit a 2 A supply, and a hungry strip should stay at 16.

## The estimate in the app

The [power sensor](home-assistant.md#power-and-energy) counts 1.1 W for the Pi, 0.005 W per dark LED and 0.18 W per LED at full white (a bit above what I measured, within the error). If your setup is different, [calibrate it](configuration.md#power).

## Sources

- [WS2812B-V5 datasheet](https://www.world-semi.com/web/userfiles/productfile/WS2812B_V5WDatasheet_V6.1_EN.pdf)
- [PJRC: how much current do WS2812 LEDs really use](https://www.pjrc.com/how-much-current-do-ws2812-neopixel-leds-really-use/)
- [QuinLED power measurements](https://quinled.info/2020/03/12/digital-led-power-usage/)
- [Raspberry Pi documentation](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)
