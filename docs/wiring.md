# How to wire a WS2812B LED strip to a Raspberry Pi

Which parts you need depends on how many LEDs you have. A short strip needs three wires and nothing else.

This guide is based on datasheets, Raspberry Pi documentation ([sources](#sources)) and [our own measurement](#measured-power-draw) of 16 LEDs on a Pi Zero 2 W. The setups with a separate power supply have not been tested on real hardware.

## Which setup do I need?

| Your strip | Power from | Extra parts | Go to |
|---|---|---|---|
| 5 V, **up to 16 LEDs** (see [the limit per Pi](#how-many-leds-can-the-pi-power)) | the Raspberry Pi | none | [Setup A](#setup-a-powered-by-the-pi-three-wires) |
| 5 V, **17 to 100 LEDs** | its own 5 V supply | recommended: level shifter, resistor, capacitor | [Setup B](#setup-b-separate-power-supply) |
| 5 V, **more than 100 LEDs** | its own 5 V supply | the same, plus [power injection](#long-strips-power-injection) and fuses | [Setup B](#setup-b-separate-power-supply) |
| **12 V** (WS2815), any length | its own 12 V supply | recommended: level shifter, resistor, capacitor | [Setup C](#setup-c-12-v-strips-ws2815) |

Supported strips: WS2812B, WS2813, SK6812 **RGB** and WS2815.

**RGBW strips (SK6812 RGBW, four LEDs per pixel) are not supported yet.** The software drives three colors, so an RGBW strip shows wrong colors.

## Raspberry Pi pin layout

The same 40-pin header is on the Pi Zero W, Zero 2 W, 3 and 4. Pin 1 has a square solder pad, at the end of the header near the SD card slot. A Pi Zero without the "H" in its name has no pins soldered on.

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

| Wire | Pin on the Pi |
|---|---|
| Data (DIN) | **pin 12** (GPIO 18) |
| Ground (GND) | **pin 6**, or any other GND pin |
| Power (5 V), only in Setup A | **pin 2** or **pin 4** |

## The strip: use the input end

A strip has a direction. Connect to the end marked **DIN** or **DI**. The arrows on the strip point away from the Pi. The other end (DOUT, DO) stays open.

Wire colors differ between sellers. Go by the labels printed on the strip, not by the color.

WS2813 and WS2815 strips have a fourth wire, **BI** (backup data). Connect BI of the first pixel to ground.

## Setup A: powered by the Pi, three wires

No power supply, no level shifter, no resistor, no capacitor.

```text
  Raspberry Pi                       LED strip (up to 16 LEDs)
  pin 2   (5 V)      ───────────────  5V
  pin 6   (GND)      ───────────────  GND
  pin 12  (GPIO 18)  ───────────────  DIN
```

Keep the data wire short (a few centimeters to about 20 cm).

### How many LEDs can the Pi power?

| Your Raspberry Pi | Power supply | LEDs on the 5 V pin |
|---|---|---|
| Zero 2 W, 3B, 3B+, 4B | the official one (Zero 2 W: at least 2 A) | up to **16** |
| Zero W | 2 A or more | up to **16** |
| Zero W | 1.2 A | up to **10** |

Do not power hungry USB devices (a disk, a modem) from the same Pi.

The software dims white to about half by default. Within this table you can [turn that off](../Client/readme.md#strip) for white at 100 %.

The table assumes the worst case of 60 mA for each LED at full white: 16 LEDs are then about 1 A. Real strips usually draw less. Ours drew about half of that ([measurement](#measured-power-draw)), but you cannot tell from a product page which kind you get. Raspberry Pi publishes no current limit for the 5 V pins, so the limit of 1 A is a cautious choice. Too many LEDs may seem to work in dim colors, then crash the Pi the first time they turn white.

If the strip flickers or the first LED shows a wrong color, add a [level shifter](#level-shifter).

## Setup B: separate power supply

The strip gets its own 5 V supply. The Pi keeps its own USB power supply. They share **only the ground**.

```text
  DATA      Pi pin 12 (GPIO 18) ──► level shifter ──► resistor 300-500 Ω ──► strip DIN

  GROUND    Pi pin 6 (GND) ───────┐
            supply minus (−) ─────┼──► strip GND
            level shifter GND ────┘

  POWER     supply plus (+) ──────┬──► strip 5V
                                  └──► level shifter VCC

  CAPACITOR 1000 µF between strip 5V and strip GND, right at the strip

  PI POWER  the Pi stays on its own USB power supply
```

**Never connect the strip supply's 5 V to a 5 V pin of the Pi** while the Pi has its own USB power. Two supplies would push against each other.

Connect everything with the power off. Switch the strip supply on before or together with the Pi.

### How big must the power supply be?

| LEDs | Maximum current at full white | Buy at least |
|---|---|---|
| 30 | 1.8 A | 5 V, 3 A |
| 60 | 3.6 A | 5 V, 5 A |
| 150 | 9 A | 5 V, 10 A |
| 300 | 18 A | 5 V, 20 A |

The rule is 60 mA for each LED. Real strips often draw less. The [white limit](../Client/readme.md#strip) of the software only dims near-white and does not cap the current, so size for full white.

## Setup C: 12 V strips (WS2815)

Wire it like Setup B, with these differences:

- Use a **12 V** supply. For 60 LEDs take at least 2 A, for 150 LEDs 3 A, for 300 LEDs 6 A.
- The capacitor must be rated for **25 V or more**.
- The level shifter is still powered with **5 V** (from the Pi's pin 2), not with 12 V.
- Connect **BI** of the first pixel to ground.
- Keep 12 V away from every pin of the Pi. It destroys the Pi at once.

## The extra parts, and when you can skip them

### Level shifter

The Pi sends data at 3.3 V. The strip runs at 5 V, and many chips want a data signal above 3.5 V. Newer WS2812B versions accept less, but you usually cannot tell which version you bought.

- **Skip it** on a very short strip with a short data wire. Often it works. Test with a rainbow effect for a few minutes.
- **Add it** if you see flicker, random colors or a wrong first LED. Add it from the start for SK6812, WS2815, long data wires or an installation that is hard to open again.

Use a **74AHCT125** or **74HCT245**. The "T" in the name matters: a plain 74HC part does not work reliably. Wiring one channel of a 74AHCT125:

| 74AHCT125 pin | Connect to |
|---|---|
| 14 (VCC) | 5 V |
| 7 (GND) | ground |
| 1 (output enable) | ground |
| 2 (input) | Pi pin 12 (GPIO 18) |
| 3 (output) | the resistor, then DIN |

### Resistor

300 to 500 ohms in the data wire, close to the strip. It protects the first LED from voltage spikes.

- **Skip it** in Setup A.
- **Add it** in all other setups. It costs almost nothing.

### Capacitor

500 to 1000 µF between 5 V and GND, close to the strip. Mind the polarity: the stripe marks the minus side. It absorbs the surge when a power supply switches on.

- **Skip it** in Setup A.
- **Add it** when the strip has its own power supply.

## Long strips: power injection

The voltage drops along a strip. The far end then looks yellow or dim. The fix is to connect 5 V and GND from the supply to the strip at a second point.

| Strip | One connection is enough up to | Then |
|---|---|---|
| 30 LEDs per meter, 5 V | about 3 to 5 m | connect both ends |
| 60 LEDs per meter, 5 V | about 2 m | connect both ends; add the middle at 5 m |
| 144 LEDs per meter, 5 V | 1 m | connect every meter |
| 60 LEDs per meter, 12 V | about 5 m | connect both ends |

These distances are guidance. The test: set the whole strip to full white. If one end looks warmer or darker, add a connection there.

For the power wires use at least 0.5 mm² (20 AWG) up to 1 m, and 1.5 mm² (16 AWG) or thicker for longer runs or higher currents. With more than about 100 W, put a fuse in each plus wire, close to the supply.

Do not open or wire the mains side of a power supply unless you are qualified to.

## Measured power draw

16 WS2812B LEDs powered by a Pi Zero 2 W, measured at the wall with a smart plug, so the losses of the power supply are included. The values are what the LEDs add on top of the Pi with all LEDs off, at full brightness.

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

- Full white is about **0.16 W for each LED** at the wall, or roughly 25 to 35 mA at 5 V. The common figure of 60 mA is a safe upper limit, not what this strip draws.
- The plug measures in steps of about 1.2 W, so we added a constant load and averaged each level over about 3 minutes. Treat the values as accurate to about ±0.5 W.
- Other strips differ. Measurements by others range from about 30 to 55 mA for each LED at full white.

## Using another data pin

GPIO 18 is the default. The installer's `--pin` option changes it. Some pins also need a different `LED_CHANNEL` in the [strip settings](../Client/readme.md#strip):

| GPIO | Pin | `LED_CHANNEL` | Note |
|---|---|---|---|
| **18** | 12 | 0 | default |
| 12 | 32 | 0 | |
| 13 | 33 | **1** | |
| 19 | 35 | **1** | |
| 21 | 40 | 0 | no I2S sound cards at the same time |
| 10 | 19 | 0 | uses SPI, which must be enabled and needs extra boot settings |

Other pins do not work.

## Sound and GPIO 18

The Pi's headphone output uses the same hardware as GPIO 12, 13, 18 and 19. The [installer](install.md) turns the onboard audio off. HDMI and USB audio keep working.

## Common mistakes

| Symptom | Likely cause |
|---|---|
| Nothing lights up | connected to the DOUT end; no common ground; strip supply off |
| Flicker or random colors | no common ground; level shifter missing; onboard audio still on |
| Pi restarts when the strip turns bright | too many LEDs on the Pi's 5 V pin |
| Far end looks yellow or dim | needs power injection |
| Colors are shifted | RGBW strip (not supported) |

More: [Troubleshooting the software](../Client/readme.md#troubleshooting).

## Sources

- [Raspberry Pi documentation](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html): power supplies and GPIO voltage levels
- [rpi_ws281x](https://github.com/jgarff/rpi_ws281x): supported pins and channels
- Datasheets: [WS2812B-V5](https://www.world-semi.com/web/userfiles/productfile/WS2812B_V5WDatasheet_V6.1_EN.pdf), [WS2812B (original)](https://cdn-shop.adafruit.com/datasheets/WS2812B.pdf)
- Adafruit: [NeoPixels on Raspberry Pi](https://learn.adafruit.com/neopixels-on-raspberry-pi/raspberry-pi-wiring), [powering NeoPixels](https://learn.adafruit.com/adafruit-neopixel-uberguide/powering-neopixels), [best practices](https://learn.adafruit.com/adafruit-neopixel-uberguide/best-practices)
- [WLED wiring guide](https://kno.wled.ge/advanced/wiring/): fuses and wire thickness
- [QuinLED power measurements](https://quinled.info/2020/03/12/digital-led-power-usage/) and [power injection guide](https://quinled.info/the-ultimate-led-strip-power-injection-guide/)
