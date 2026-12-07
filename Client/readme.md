# Client

Drives one WS281x strip on a Raspberry Pi and connects to the server. Requires Python 3.11 or newer.

## Install and run

From the repository root on the Pi:

```bash
python3 -m venv .venv
.venv/bin/pip install -r Client/requirements.txt
cp Client/config_structure.json Client/config.json
cd Client
sudo ../.venv/bin/python main.py --name NAME
```

pip compiles `rpi_ws281x` from source if it finds no ready package. Then it needs a C compiler and the Python headers (on Raspberry Pi OS: `sudo apt install build-essential python3-dev`).

Edit `config.json` before the first start. The client does not start without it. `--name` is optional; the default is the host name.

The LED driver needs root. Use the full path of the venv's Python with `sudo`, because plain `sudo python` uses the system Python.

To start at boot, see [Raspberry Pi and service operation](../docs/pi-operation.md).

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

Each client needs its own ID. Two clients with the same ID replace each other on the server. The generated ID stays the same after a reboot.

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

Times can be `20:00`, `2000` or `8:00 PM`.

The schedule acts once for each scheduled time. A manual change stays until the next one. A time that passed while the Pi was off is applied at the next start. With an invalid `time_zone`, the client runs without the schedule and logs the error.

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

All in this folder, owned by root when the client runs with `sudo`:

| File | Content |
|---|---|
| `config.json` | your settings |
| `saved_animation.json` | last state of the strip |
| `logs/info.log`, `logs/error.log` | logs (10 MB each, 5 backups) |
