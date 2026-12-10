# Wiring: extra parts, long strips and other pins

Background for the [wiring guide](wiring.md). It is based on datasheets and Raspberry Pi documentation. Only [Setup A](wiring.md#setup-a-powered-by-the-pi-three-wires) has been tested on real hardware.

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

## Sources

- [Raspberry Pi documentation](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html): power supplies and GPIO voltage levels
- [rpi_ws281x](https://github.com/jgarff/rpi_ws281x): supported pins and channels
- Datasheets: [WS2812B-V5](https://www.world-semi.com/web/userfiles/productfile/WS2812B_V5WDatasheet_V6.1_EN.pdf), [WS2812B (original)](https://cdn-shop.adafruit.com/datasheets/WS2812B.pdf)
- Adafruit: [NeoPixels on Raspberry Pi](https://learn.adafruit.com/neopixels-on-raspberry-pi/raspberry-pi-wiring), [powering NeoPixels](https://learn.adafruit.com/adafruit-neopixel-uberguide/powering-neopixels), [best practices](https://learn.adafruit.com/adafruit-neopixel-uberguide/best-practices)
- [WLED wiring guide](https://kno.wled.ge/advanced/wiring/): fuses and wire thickness
- [QuinLED power measurements](https://quinled.info/2020/03/12/digital-led-power-usage/) and [power injection guide](https://quinled.info/the-ultimate-led-strip-power-injection-guide/)
