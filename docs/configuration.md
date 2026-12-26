# Configuration

Both parts read a `config.json` at start. Restart the service after a change.

## Server

`/opt/led-controller/server/config.json`, then `sudo systemctl restart led-server`. It can hold the MQTT password and the strip key, so it belongs to `root:led` with mode `640`. Keep that when you edit it.

| Key | Default | Meaning |
|---|---|---|
| `api.port` | `5000` | web app and API |
| `api.allowed_origins` | `[]` | other web addresses whose pages may call the API. The web app the server serves needs no entry. Entries with regular expression characters are read as a pattern |
| `api.allowed_hosts` | `[]` | names and addresses (without port) under which browsers may reach the server, like `["192.168.2.10", "pi.local"]`. Empty turns the check off. A wrong list gives `403 forbidden_host` |
| `websocket.port` | `8888` | port the strips connect to |
| `websocket.key` | created by the installer | the strip key. `""` accepts every strip |
| `mqtt.host` | `""` | MQTT broker for [Home Assistant](home-assistant.md). Empty turns MQTT off |
| `mqtt.port` | `1883` | broker port (no TLS) |
| `mqtt.username` / `mqtt.password` | `""` | broker login |
| `mqtt.base_topic` | `ledctl` | start of the strip topics. Use a different one per server on the same broker |
| `mqtt.discovery_prefix` | `homeassistant` | discovery prefix of Home Assistant |

An invalid value logs a warning and the default is used. One exception: if the config cannot be read or the key is not text, the server refuses every strip instead of letting everyone in.

A topic must not be empty, contain `+` or `#`, or start or end with `/`.

## Strip

`/opt/led-controller/client/config.json`, then `sudo systemctl restart led-client`.

### strip

| Key | Template | Meaning |
|---|---|---|
| `LED_COUNT` | `300` | number of LEDs |
| `LED_PIN` | `18` | GPIO pin of the data line (BCM number, [other pins](wiring.md#another-data-pin)) |
| `LED_FREQ_HZ` | `800000` | signal frequency |
| `LED_DMA` | `10` | DMA channel |
| `LED_BRIGHTNESS` | `255` | brightness until you set one. It is not an upper limit |
| `LED_INVERT` | `false` | invert the signal |
| `LED_CHANNEL` | `0` | PWM channel |
| `WHITE_LIMIT` | not in the template, `true` | dims near-white above brightness 127, so white draws about half |

Only set `"WHITE_LIMIT": false` if your supply can deliver [full white](wiring.md#how-big-must-the-power-supply-be), or your strip is short enough for [the Pi](wiring.md#how-many-leds-can-the-pi-power).

### websocket

| Key | Template | Meaning |
|---|---|---|
| `server_address` | `192.168.2.10` | address of the server |
| `server_port` | `"8888"` | strip port of the server |
| `key` | `""` | the strip key of the server |
| `strip_id` | `""` | your own ID (up to 128 characters, no `/`). Empty uses the serial of the Pi and the channel |

Every strip needs its own ID, otherwise two of them keep replacing each other. An invalid ID stops the client with a "Fatal error" in the log.

The installer sets the name of a strip with `--name` (a systemd drop-in, see [Operation](operation.md#change-the-service)). Without it the strip shows the host name of the Pi.

### sunset_provider

The schedule of the strip. This section must exist.

| Key | Template | Meaning |
|---|---|---|
| `disable_provider` | `false` | `true` starts with the schedule off |
| `time_zone` | `Europe/Berlin` | time zone of all times |
| `turn_on_time` | `sunset` | `sunset`, a time, or `""` for never |
| `turn_off_time` | `00:00` | a time or `""` (`sunset` is not allowed here) |
| `use_static` | `false` | use `static_location` for the sunset |
| `static_location` | `["lat", "long"]` | latitude and longitude, like `["52.52", "13.40"]` |
| `allow_lookups` | `true` | `false` never asks a service where the Pi is |

Times look like `20:00`, `2000` or `8:00 PM`.

`disable_provider`, `turn_on_time` and `turn_off_time` are only the first values. Once you change the schedule in the web app or in Home Assistant, the saved one wins. The other keys are always read from the file.

The schedule acts once per time. What you switch by hand stays until the next one. A time that passed while the Pi was off is applied at the next start.

#### What gets sent to the internet

Only for sunset, and only when the strip turns on at sunset (from the config, or chosen in the web app or Home Assistant):

- with `use_static: false` the Pi asks `ipinfo.io` where it is (that service sees your public IP)
- it sends latitude and longitude to `api.sunrise-sunset.org`

To send nothing, set `allow_lookups: false` and keep `use_static: false`. The strip then refuses Sunset.

### power

Optional. The strip [estimates its power draw](home-assistant.md#power-and-energy) from the colors it shows, with figures [measured on my setup](power.md). If yours are far off, measure with a smart plug once:

1. Plug the power supply of the strip into the smart plug.
2. Turn the lights off and note the watts.
3. Select White at full brightness (in Home Assistant effect `off` with white) and note the watts.
4. Add both:

```json
"power": {"idle_watts": 2.1, "white_watts": 21.4}
```

`white_watts` must be more than `idle_watts`, otherwise the section is ignored and logged.

### What the strip does on its own

At start it fades to green for about 2 seconds and then restores what it showed before. A brightness or effect command turns it on. If the server is gone it retries every 5 seconds, and the strip and the schedule keep running.

## Web app

Only for running it from a clone or hosting it elsewhere, see [Development](development.md#web-app).
