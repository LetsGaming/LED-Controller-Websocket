# How to wire a WS2812B LED strip to a Raspberry Pi

A short strip needs three wires and nothing else.

## Which setup do I need?

| Your strip | Setup |
|---|---|
| 5 V, up to about 30 LEDs | [A: powered by the Pi](#setup-a-powered-by-the-pi-three-wires) |
| 5 V, more than that | [B: separate power supply](#setup-b-separate-power-supply) |
| 12 V (WS2815) | [C: 12 V supply](#setup-c-12-v-strips-ws2815) |

Supported: WS2812B, WS2813, SK6812 RGB and WS2815. **RGBW strips are not supported.**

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

Connect to the end of the strip marked **DIN** or **DI**. The arrows on the strip point away from the Pi. Go by the printed labels, not by the wire colors.

## Setup A: powered by the Pi, three wires

```text
  Raspberry Pi                       LED strip
  pin 2   (5 V)      ───────────────  5V
  pin 6   (GND)      ───────────────  GND
  pin 12  (GPIO 18)  ───────────────  DIN
```

Keep the data wire short (up to about 20 cm). Use the official power supply of your Pi.

### How many LEDs can the Pi power?

**Up to about 30.** Stay at **16**, or use [Setup B](#setup-b-separate-power-supply), if the Pi restarts when the strip turns bright, or if you use a Pi Zero W with its 1.2 A supply. Why: [Power draw](power.md).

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
```

**Never connect the strip supply's 5 V to a 5 V pin of the Pi.** Connect everything with the power off.

The [level shifter, resistor and capacitor](wiring-parts.md#the-extra-parts-and-when-you-can-skip-them) are recommended. Strips of more than 100 LEDs also need [power injection](wiring-parts.md#long-strips-power-injection).

### How big must the power supply be?

| LEDs | Buy at least |
|---|---|
| 60 | 5 V, 5 A |
| 150 | 5 V, 10 A |
| 300 | 5 V, 20 A |

For other lengths, count 60 mA for each LED.

## Setup C: 12 V strips (WS2815)

Wire it like Setup B, with these differences:

- Use a **12 V** supply. For 60 LEDs take at least 2 A, for 150 LEDs 3 A, for 300 LEDs 6 A.
- The capacitor must be rated for **25 V or more**.
- The level shifter is still powered with **5 V** (from the Pi's pin 2), not with 12 V.
- Connect **BI** of the first pixel to ground.
- Keep 12 V away from every pin of the Pi. It destroys the Pi at once.

## Common mistakes

| Symptom | Likely cause |
|---|---|
| Nothing lights up | connected to the DOUT end; no common ground; strip supply off |
| Flicker or random colors | no common ground; [level shifter](wiring-parts.md#level-shifter) missing; onboard audio still on |
| Pi restarts when the strip turns bright | too many LEDs on the Pi's 5 V pin |
| Far end looks yellow or dim | needs [power injection](wiring-parts.md#long-strips-power-injection) |
| Colors are shifted | RGBW strip (not supported) |

More: [Troubleshooting the software](../Client/readme.md#troubleshooting). Another data pin: [Other pins](wiring-parts.md#using-another-data-pin).
