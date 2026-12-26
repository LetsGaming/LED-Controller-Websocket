# Wiring

A short strip needs three wires and nothing else.

| Your strip | Setup |
|---|---|
| 5 V, up to about 30 LEDs | [A: powered by the Pi](#setup-a-powered-by-the-pi) |
| 5 V, more than that | [B: its own power supply](#setup-b-own-power-supply) |
| 12 V (WS2815) | [C: 12 V supply](#setup-c-12-v-strips-ws2815) |

Supported are WS2812B, WS2813, SK6812 RGB and WS2815. **RGBW strips don't work** (the colors come out shifted). Setup A is the one I have tested on real hardware, the parts and numbers for B and C come from datasheets and Raspberry Pi documentation.

## Pin layout

The Zero W, Zero 2 W, 3 and 4 share the same 40-pin header. Pin 1 has the square solder pad, at the end near the SD card slot. A Zero without "H" in its name has no pins soldered on.

```text
                    pin  pin
            3.3 V    1 ●  ● 2     5 V          ◄── strip power (Setup A only)
           GPIO 2    3 ●  ● 4     5 V          ◄── strip power (Setup A only)
           GPIO 3    5 ●  ● 6     GND          ◄── strip ground
           GPIO 4    7 ●  ● 8     GPIO 14
              GND    9 ●  ● 10    GPIO 15
          GPIO 17   11 ●  ● 12    GPIO 18      ◄── strip data
          GPIO 27   13 ●  ● 14    GND
          GPIO 22   15 ●  ● 16    GPIO 23
            3.3 V   17 ●  ● 18    GPIO 24
          GPIO 10   19 ●  ● 20    GND
           GPIO 9   21 ●  ● 22    GPIO 25
          GPIO 11   23 ●  ● 24    GPIO 8
              GND   25 ●  ● 26    GPIO 7
           GPIO 0   27 ●  ● 28    GPIO 1
           GPIO 5   29 ●  ● 30    GND
           GPIO 6   31 ●  ● 32    GPIO 12
          GPIO 13   33 ●  ● 34    GND
          GPIO 19   35 ●  ● 36    GPIO 16
          GPIO 26   37 ●  ● 38    GPIO 20
              GND   39 ●  ● 40    GPIO 21
```

Connect to the end marked **DIN** or **DI** (the arrows point away from the Pi). Go by the printed labels, not by wire colors.

## Setup A: powered by the Pi

```text
  Raspberry Pi                       LED strip
  pin 2   (5 V)      ───────────────  5V
  pin 6   (GND)      ───────────────  GND
  pin 12  (GPIO 18)  ───────────────  DIN
```

Keep the data wire short (about 20 cm) and use the official power supply of your Pi.

### How many LEDs can the Pi power?

Up to about 30. Stay at 16, or use Setup B, if the Pi restarts when the strip gets bright, or if you use a Zero W with its 1.2 A supply ([numbers](power.md)).

## Setup B: own power supply

The strip gets its own 5 V supply, the Pi keeps its USB supply, and they share **only the ground**.

```text
  DATA      Pi pin 12 (GPIO 18) ──► level shifter ──► resistor 300-500 Ω ──► strip DIN

  GROUND    Pi pin 6 (GND) ───────┐
            supply minus (−) ─────┼──► strip GND
            level shifter GND ────┘

  POWER     supply plus (+) ──────┬──► strip 5V
                                  └──► level shifter VCC

  CAPACITOR 1000 µF between strip 5V and GND, right at the strip
```

**Never connect the 5 V of the strip supply to a 5 V pin of the Pi**, and wire everything with the power off.

### How big must the power supply be?

| LEDs | At least |
|---|---|
| 60 | 5 V, 5 A |
| 150 | 5 V, 10 A |
| 300 | 5 V, 20 A |

Otherwise count 60 mA per LED.

### The extra parts

**Level shifter.** The Pi sends data at 3.3 V, many strips want more than 3.5 V. On a very short strip it often works without one (test with a rainbow for a few minutes). Add it if you see flicker, random colors or a wrong first LED, and right away for SK6812, WS2815, long data wires or anything you can't open again. Use a 74AHCT125 or 74HCT245 (the "T" matters, plain 74HC is not reliable):

| 74AHCT125 pin | Connect to |
|---|---|
| 14 (VCC) | 5 V |
| 7 (GND) | ground |
| 1 (output enable) | ground |
| 2 (input) | Pi pin 12 |
| 3 (output) | resistor, then DIN |

**Resistor.** 300 to 500 ohm in the data wire close to the strip, against voltage spikes on the first LED. Skip it in Setup A.

**Capacitor.** 500 to 1000 µF between 5 V and GND at the strip (the stripe is minus). It takes the surge when the supply switches on. Skip it in Setup A.

### Long strips: power injection

Voltage drops along the strip, so the far end turns yellow or dim. Connect 5 V and GND at a second point.

| Strip | One connection is enough up to | Then |
|---|---|---|
| 30 LEDs/m, 5 V | 3 to 5 m | connect both ends |
| 60 LEDs/m, 5 V | 2 m | both ends, at 5 m also the middle |
| 144 LEDs/m, 5 V | 1 m | every meter |
| 60 LEDs/m, 12 V | 5 m | both ends |

These are guidelines. Test with full white: if one end looks warmer or darker, add a connection there. Use at least 0.5 mm² (20 AWG) wire up to 1 m and 1.5 mm² (16 AWG) for longer runs or more current. Above about 100 W put a fuse in each plus wire close to the supply. Don't open the mains side of a supply unless you are qualified to.

## Setup C: 12 V strips (WS2815)

Like Setup B, but:

- a 12 V supply (60 LEDs at least 2 A, 150 LEDs 3 A, 300 LEDs 6 A)
- the capacitor rated for 25 V or more
- the level shifter still runs on 5 V (Pi pin 2)
- **BI** of the first pixel goes to ground
- keep 12 V away from every pin of the Pi, it destroys the Pi at once

## Another data pin

GPIO 18 is the default, change it with the installer's `--pin`. Some pins need a different [`LED_CHANNEL`](configuration.md#strip):

| GPIO | Pin | `LED_CHANNEL` | Note |
|---|---|---|---|
| 18 | 12 | 0 | default |
| 12 | 32 | 0 | |
| 13 | 33 | 1 | |
| 19 | 35 | 1 | |
| 21 | 40 | 0 | no I2S sound card at the same time |
| 10 | 19 | 0 | uses SPI, which must be enabled and needs extra boot settings |

Other pins don't work. The headphone output uses the same hardware as GPIO 12, 13, 18 and 19, which is why the installer turns the onboard audio off.

## Common mistakes

| What you see | Likely cause |
|---|---|
| Nothing lights up | connected to DOUT, no common ground, or the strip supply is off |
| Flicker, random colors | no common ground, no level shifter, or audio still on |
| Pi restarts when bright | too many LEDs on the Pi's 5 V |
| Far end yellow or dim | needs power injection |
| Shifted colors | an RGBW strip |

## Sources

- [Raspberry Pi documentation](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)
- [rpi_ws281x](https://github.com/jgarff/rpi_ws281x)
- Datasheets: [WS2812B-V5](https://www.world-semi.com/web/userfiles/productfile/WS2812B_V5WDatasheet_V6.1_EN.pdf), [WS2812B](https://cdn-shop.adafruit.com/datasheets/WS2812B.pdf)
- Adafruit: [NeoPixels on Raspberry Pi](https://learn.adafruit.com/neopixels-on-raspberry-pi/raspberry-pi-wiring), [powering](https://learn.adafruit.com/adafruit-neopixel-uberguide/powering-neopixels), [best practices](https://learn.adafruit.com/adafruit-neopixel-uberguide/best-practices)
- [WLED wiring guide](https://kno.wled.ge/advanced/wiring/), [QuinLED power measurements](https://quinled.info/2020/03/12/digital-led-power-usage/) and [power injection](https://quinled.info/the-ultimate-led-strip-power-injection-guide/)
