# Client

Drives one WS281x strip on a Raspberry Pi and connects to the server. Requires Python 3.11 or newer.

## Install and run

Wire the strip ([Hardware](#hardware)), then run the one-command install on the Pi. The command, all options, what it changes and how to undo it are in the [README](../README.md#client-on-each-raspberry-pi). The installer needs Python 3.11 or newer, `curl`, root access and internet access.

The strip shows the host name of the Pi unless you give `--name`. To change the name later, run the installer again with `--name`, or see [Change the service](../docs/pi-operation.md#change-the-service). The client takes the name from `--name`, then from the variable `LED_NAME`, then from the host name. Updates and rollback: [Raspberry Pi and service operation](../docs/pi-operation.md).

The client has not yet run on a real LED strip. CI installs it without starting it.

## Manual setup

Use this if you do not want the installer to change the system. Do the steps of the installer yourself.

1. Install the client without the system step and without the options:

   ```bash
   curl -fLO https://github.com/LetsGaming/LED-Controller-Websocket/releases/latest/download/install.sh
   sudo bash install.sh client --no-system
   ```

   The installer asks up to three questions (server address, number of LEDs, name). Press Enter to skip one. Give the options instead to avoid the questions.

   The installer fails if `python3-venv` is missing: run `sudo apt install python3-venv` and run it again. pip compiles `rpi_ws281x` from source if it finds no ready package. Then it needs a C compiler and the Python headers: `sudo apt install build-essential python3-dev`.

2. Edit the settings, unless you answered the questions. At least set `websocket.server_address`, `websocket.server_port`, `strip.LED_COUNT`, `strip.LED_PIN` and `sunset_provider` (see [config.json](#configjson)):

   ```bash
   sudo nano /opt/led-controller/client/config.json
   ```

3. Optional: set the strip name with a [drop-in](../docs/pi-operation.md#change-the-service). The `--name` option and the drop-in need a client release that supports `LED_NAME` (this release or newer).

4. Turn the onboard audio off, because it blocks GPIO 18 ([Hardware](#hardware)). With `--no-system` the installer leaves the audio on until you do this step. Do it after the settings above, because the last command reboots the Pi. Save the boot config first, then set `dtparam=audio=off` (replace `dtparam=audio=on`) in `/boot/firmware/config.txt` (older systems: `/boot/config.txt`):

   ```bash
   sudo cp /boot/firmware/config.txt /boot/firmware/config.txt.led-backup
   sudo nano /boot/firmware/config.txt
   echo "blacklist snd_bcm2835" | sudo tee -a /etc/modprobe.d/snd-blacklist.conf
   sudo reboot
   ```

5. After the reboot, start the service if it is not running:

   ```bash
   sudo systemctl start led-client
   ```

   The installer has already enabled it, so it also starts at boot.

## Hardware

This section is general knowledge about WS281x strips and the `rpi_ws281x` library. This project did not test any of it on hardware.

**Board.** A Raspberry Pi Zero W, Zero 2 W, 3 or 4. The pinned `rpi_ws281x` 5.0.0 does not support the Raspberry Pi 5.

**Data pin.** The template uses GPIO 18 (BCM number, pin 12 on the header) with `LED_CHANNEL` 0. This pin uses the PWM hardware that the onboard audio output also uses. The installer turns the onboard audio off for this reason. Without it, the strip can flicker or stay dark. The Pi then has no analog audio on the headphone jack. HDMI audio and USB sound cards are not affected.

**Wiring.**

- The Pi sends 3.3 V logic. Most strips expect 5 V logic. Put a level shifter between the Pi and the first LED (for example a 74AHCT125 or 74HCT245 powered with 5 V). Some strips work without one, but it is not reliable.
- Put a resistor of about 300 to 470 ohms in series in the data line, close to the first LED.
- Connect the ground of the Pi, the ground of the strip supply and the ground of the level shifter together. Without a common ground the data signal does not work.
- Power the strip from its own 5 V supply. Do not power it from the 5 V pin of the Pi. Add a capacitor of about 1000 microfarad across the supply at the strip.
- Power the Pi from its own supply as usual.

**Power budget.** One LED draws up to about 60 mA at full white (20 mA for each color). Multiply by `LED_COUNT`: 150 LEDs need up to 9 A, 300 LEDs up to 18 A. Choose a supply with some margin. For long strips, connect the supply at more than one point, because the voltage drops along the strip and the far end turns yellow or dim. A lower `LED_BRIGHTNESS` lowers the load, but the strip can still be set to full white.

## Development

From the repository root of a clone on the Pi:

```bash
python3 -m venv .venv
.venv/bin/pip install -r Client/requirements.txt
cp Client/config_structure.json Client/config.json
cd Client
sudo ../.venv/bin/python main.py --name NAME
```

Edit `config.json` before the first start. The client does not start without it. `--name` is optional; the default is the host name.

The LED driver needs root. Use the full path of the venv's Python with `sudo`, because plain `sudo python` uses the system Python.

## config.json

### strip

All keys are required.

| Key | Template | Meaning |
|---|---|---|
| `LED_COUNT` | `300` | number of LEDs |
| `LED_PIN` | `18` | GPIO pin of the data line (BCM number) |
| `LED_FREQ_HZ` | `800000` | signal frequency |
| `LED_DMA` | `10` | DMA channel |
| `LED_BRIGHTNESS` | `255` | brightness (0 to 255) until a saved state sets another one. It is not an upper limit |
| `LED_INVERT` | `false` | invert the signal |
| `LED_CHANNEL` | `0` | PWM channel |

### websocket

| Key | Template | Meaning |
|---|---|---|
| `server_address` | `192.168.2.10` | LAN address of the server (required) |
| `server_port` | `"8888"` | hub port of the server (required) |
| `strip_id` | `""` | optional ID, at most 128 characters, without `/`, and not `.` or `..`. Empty: `<Pi serial>-<LED_CHANNEL>` |

Each client needs its own ID. Two clients with the same ID replace each other on the server. The generated ID stays the same after a reboot. An invalid `strip_id` stops the client at start with a "Fatal error" log entry.

### sunset_provider

The section is required. The schedule turns the strip on and off at the given times.

| Key | Template | Meaning |
|---|---|---|
| `disable_provider` | `false` | `true` turns the schedule off; the other keys are then not read |
| `time_zone` | `Europe/Berlin` | time zone name for all times |
| `use_static` | `false` | `true` uses `static_location` for the sunset time |
| `static_location` | `["lat", "long"]` | latitude and longitude, for example `["52.52", "13.40"]` |
| `turn_on_time` | `sunset` | `sunset`, a time, or `""` for no turn-on |
| `turn_off_time` | `00:00` | a time, or `""` for no turn-off. `sunset` is not valid here |

Times can be `20:00`, `2000` or `8:00 PM`. A typo in `turn_on_time` skips the turn-on and logs an error.

The schedule acts once for each scheduled time. A manual change stays until the next one. A time that passed while the Pi was off is applied at the next start. This also happens after you delete `saved_animation.json`: the newest past event then applies. With an invalid `time_zone`, the client runs without the schedule and logs the error.

### Privacy

The sunset lookup needs the internet and is used only with `turn_on_time: "sunset"`.

- With `use_static: false`, the Pi sends a request to `ipinfo.io` to find its location. That service sees your public IP address.
- In both cases the Pi sends the latitude and longitude to `api.sunrise-sunset.org`.

Set a fixed `turn_on_time` or disable the schedule to send nothing.

## Behavior

- At start the strip fades to green for about 2 seconds, then restores the saved on/off state, brightness and effect.
- A brightness or effect command to a strip that is off turns it on.
- If the server is not reachable, the client tries again every 5 seconds. The strip and the schedule keep running.

## Files

In `/opt/led-controller/client` after a release install, or in this folder when you run from a clone. The client runs as root, so root owns the files it writes:

| File | Content |
|---|---|
| `config.json` | your settings |
| `saved_animation.json` | last state of the strip |
| `logs/info.log`, `logs/error.log` | logs (10 MB each, 5 backups) |

## Troubleshooting

Start with the log of the service:

```bash
systemctl status led-client
journalctl -u led-client -n 50 --no-pager
```

The client also writes `/opt/led-controller/client/logs/error.log` (and `info.log`). A crash is logged there with the entry "Fatal error". The service restarts the client 5 seconds after a crash, so the same error repeats until you fix it.

Common causes:

| Symptom | Cause and fix |
|---|---|
| The installer says the service does not stay up | Read the last log lines that it prints. Fix the cause, then run the installer again. |
| The installer did not start the service | No server address is set, or the boot settings need a reboot. Set `websocket.server_address` in `config.json`, then run `sudo reboot` or `sudo systemctl start led-client`. |
| "Fatal error" and a `KeyError` or a JSON error | `config.json` is invalid or lacks a key. Compare it with `config_structure.json`. |
| "Fatal error" and a message about `strip_id` | `websocket.strip_id` is invalid. See [websocket](#websocket). |
| The strip stays dark, and the log shows no error | Check the wiring, the common ground and the power supply ([Hardware](#hardware)). Check that `LED_PIN` and `LED_COUNT` match the strip. Check that the onboard audio is off (a reboot is needed after the change). |
| The strip flickers or shows wrong colors | Usually the level shifter, the resistor, the ground or the power supply. Also check that the onboard audio is off. |
| The client runs but the server shows no strip | `websocket.server_address` or `websocket.server_port` is wrong, the server is down, or a firewall blocks the hub port. The client tries again every 5 seconds. |
| The strip shows the wrong name | Set it with `--name` and restart the service ([README](../README.md#client-on-each-raspberry-pi)). |
| A change in `config.json` has no effect | Restart the service: `sudo systemctl restart led-client`. |
| pip fails on `rpi_ws281x` | Install the compiler: `sudo apt install build-essential python3-dev`, then run the installer again. |
