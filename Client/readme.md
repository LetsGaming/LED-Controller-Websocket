# Client

Drives one WS281x strip on a Raspberry Pi and connects to the server. Requires Python 3.11 or newer.

## Install and run

Wire the strip ([Hardware](#hardware)), then run the one-command install on the Pi. The command, all options, what it changes and how to undo it are in the [Install guide](../docs/install.md#strip-client-on-each-raspberry-pi). The installer needs Python 3.11 or newer, `curl`, root access and internet access.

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

Pin layout, wiring and the parts your strip needs: [Wiring guide](../docs/wiring.md). RGBW strips are not supported.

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

All keys are required, except `WHITE_LIMIT`.

| Key | Template | Meaning |
|---|---|---|
| `LED_COUNT` | `300` | number of LEDs |
| `LED_PIN` | `18` | GPIO pin of the data line (BCM number) |
| `LED_FREQ_HZ` | `800000` | signal frequency |
| `LED_DMA` | `10` | DMA channel |
| `LED_BRIGHTNESS` | `255` | brightness (0 to 255) until a saved state sets another one. It is not an upper limit |
| `LED_INVERT` | `false` | invert the signal |
| `LED_CHANNEL` | `0` | PWM channel |
| `WHITE_LIMIT` | `true` (not in the template) | dims near-white above brightness 127, in every effect, so that white draws about half the power |

Set `WHITE_LIMIT` to `false` for white at 100 %. Do this only if the power supply can deliver [full white](../docs/wiring.md#how-big-must-the-power-supply-be), or for a short strip within [the limit of the Pi](../docs/wiring.md#how-many-leds-can-the-pi-power). Add the line to the `strip` section and restart with `sudo systemctl restart led-client`:

```json
"WHITE_LIMIT": false
```

### websocket

| Key | Template | Meaning |
|---|---|---|
| `server_address` | `192.168.2.10` | LAN address of the server (required) |
| `server_port` | `"8888"` | hub port of the server (required) |
| `strip_id` | `""` | optional ID, at most 128 characters, without `/`, and not `.` or `..`. Empty: `<Pi serial>-<LED_CHANNEL>` |

Each client needs its own ID. Two clients with the same ID replace each other on the server. The generated ID stays the same after a reboot. An invalid `strip_id` stops the client at start with a "Fatal error" log entry.

### power

Optional. The client [estimates the power draw](../docs/home-assistant.md#power-and-energy) from the colours it shows. It uses figures [measured on one setup](../docs/power.md) (WS2812B on a Pi Zero 2 W), which need no setup. They include the Pi and its power supply. Your strip type, LED density, power supply or Pi model MAY differ. If the numbers are far off, calibrate once with a smart plug that measures power:

1. Plug the power supply of the strip into the smart plug.
2. Turn the lights off. Note the watts.
3. Select `White` (in Home Assistant: effect `off`, colour white) at full brightness. Note the watts.
4. Add both numbers to `config.json` and restart with `sudo systemctl restart led-client`.

```json
"power": {"idle_watts": 2.1, "white_watts": 21.4}
```

| Key | Meaning |
|---|---|
| `idle_watts` | measured watts with the lights off |
| `white_watts` | measured watts with white at full brightness. Must be more than `idle_watts` |

With these values the estimate covers everything on that plug. An invalid section is logged and ignored.

### sunset_provider

The section is required. The schedule turns the strip on and off at the given times.

These are the first values. You can change the schedule in the web app and in Home Assistant, including an offset from sunset. After the first change there, the saved settings win, and later edits of `disable_provider`, `turn_on_time` and `turn_off_time` here have no effect. `time_zone`, `use_static`, `static_location` and `allow_lookups` are always read from here.

| Key | Template | Meaning |
|---|---|---|
| `disable_provider` | `false` | `true` starts with the schedule off. With a `time_zone` you can still turn it on later |
| `time_zone` | `Europe/Berlin` | time zone name for all times |
| `use_static` | `false` | `true` uses `static_location` for the sunset time |
| `static_location` | `["lat", "long"]` | latitude and longitude, for example `["52.52", "13.40"]` |
| `allow_lookups` | `true` | `false` never asks a service for the location of the Pi. Sunset then works only with `use_static: true`. See [Privacy](#privacy) |
| `turn_on_time` | `sunset` | `sunset`, a time, or `""` for no turn-on |
| `turn_off_time` | `00:00` | a time, or `""` for no turn-off. `sunset` is not valid here |

Times can be `20:00`, `2000` or `8:00 PM`. A typo in `turn_on_time` skips the turn-on and logs an error.

The schedule acts once for each scheduled time. A manual change stays until the next one. A time that passed while the Pi was off is applied at the next start. This also happens after you delete `saved_animation.json`: the newest past event then applies. With an invalid `time_zone`, the client runs without the schedule and logs the error.

### Privacy

The sunset lookup needs the internet. It runs when the schedule turns the strip on at sunset. That is the case with `turn_on_time: "sunset"`. It is also the case after someone chooses Sunset in the web app or in Home Assistant, whatever `turn_on_time` says here.

- With `use_static: false`, the Pi sends a request to `ipinfo.io` to find its location. That service sees your public IP address.
- In both cases the Pi sends the latitude and longitude to `api.sunrise-sunset.org`.

To send nothing, set `allow_lookups: false` and keep `use_static: false`. The strip then refuses Sunset and asks no service. A fixed `turn_on_time` or a disabled schedule also sends nothing, but only until someone changes the schedule in the web app or in Home Assistant.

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
| The strip shows the wrong name | Set it with `--name` and restart the service ([Install guide](../docs/install.md#strip-client-on-each-raspberry-pi)). |
| A change in `config.json` has no effect | Restart the service: `sudo systemctl restart led-client`. |
| pip fails on `rpi_ws281x` | Install the compiler: `sudo apt install build-essential python3-dev`, then run the installer again. |
