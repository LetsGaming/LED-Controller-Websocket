# HTTP API

Base URL: `http://<server>:5000`. The port is `api.port` in `Server/config.json`.

There is no authentication. See the security section of the [README](../README.md).

## Routes

| Method and path | Body | Success |
|---|---|---|
| `GET /led/strips` | | 200 `{"data": [Strip]}`, also when empty |
| `GET /led/strips/<id>` | | 200 `{"data": Strip}` |
| `POST /led/strips/<id>/power` | `{"on": bool}` | 200 `{"data": Strip}` |
| `POST /led/strips/<id>/brightness` | `{"brightness": 0..255}` | 200 `{"data": Strip}` |
| `POST /led/strips/<id>/effect` | `{"effect": str, "params": {}, "brightness": 0..255}` | 200 `{"data": Strip}` |
| `POST /led/strips/<id>/schedule` | any of the [schedule](#objects) settings | 200 `{"data": Strip}` |
| `POST /led/strips/<id>/range` | `{"first": 1.., "last": 1.., "color": [r, g, b], "clear": bool}` | 200 `{"data": Strip}` |
| `DELETE /led/strips/<id>/home-assistant` | | 200 `{"data": {"removed": true}}` |
| `GET /led/effects` | | 200 `{"data": [Effect]}` |
| `POST /led/all/set_online_state` | `{"online": bool}` | 200 `{"results": [Result]}` |
| `POST /led/all/set_brightness` | `{"brightness": 0..255}` | 200 `{"results": [Result]}` |
| `POST /led/all/<effect>` | the params object, may be `{}` | 200 `{"results": [Result]}` |

- Every `POST` needs `Content-Type: application/json` and a JSON object of at most 64 KiB.
- `params` is optional and can be partial. Omitted params keep the last values that the strip used for this effect. A value that was never set has its default.
- The colour is the exception: an omitted colour is the last colour that was picked on this strip, in any effect. `white` counts as picking white. This applies to `red`, `green`, `blue` and to the `from` colour of `fade`.
- The range route colours the LEDs `first` to `last` (counted from 1, both included) and keeps the other ranges. Black turns a range off, `clear` (optional) turns all others off first. It switches to the effect `ranges` and turns the strip on.
- `brightness` of the effect route is optional. If you omit it, the brightness does not change.
- Brightness and effect commands turn on a strip that is off.
- The server waits up to 5 seconds for the reply of a strip.
- `DELETE /led/strips/<id>/home-assistant` clears the retained MQTT topics of a retired strip (discovery, availability, state, params, power and schedule). "removed" means the clear messages were handed to the MQTT client. With the broker down they are queued, not confirmed. It works for an ID that is not connected, also one that was never published. See [Home Assistant](home-assistant.md#remove-a-strip).

```bash
curl -X POST http://localhost:5000/led/all/blink \
  -H "Content-Type: application/json" -d '{"speed": 70}'
```

## Objects

```json
{
  "id": "10000000abcdef01-0",
  "name": "Living room",
  "state": {
    "on": true,
    "brightness": 128,
    "rgb_color": [255, 147, 41],
    "effect": "blink",
    "params": {"red": 255, "green": 147, "blue": 41, "speed": 50},
    "power": {"watts": 12.4, "energy_wh": 318.57},
    "schedule": {"enabled": true, "on_at_sunset": true, "on_time": "", "sunset_offset": -30, "off_time": "23:00"}
  }
}
```

- `id` is one URL path segment: it contains no `/` and is not `.` or `..`. The hub rejects other IDs.
- `effect` is `null` for `custom_color` and `white` (they are plain colours), and before any effect was set.
- `rgb_color` is the colour of a one-colour effect, the `from` colour of `fade`, white for `white`, else `null`.
- `params` are the full arguments of the current effect.
- `power` is the [estimated](home-assistant.md#power-and-energy) draw in W, and the energy counted so far in Wh. It updates every 30 seconds. Older clients do not send it.
- `schedule` is the basic schedule of the strip. Times are `HH:MM`, and `""` means never. `sunset_offset` is -120 to 120 minutes and applies when `on_at_sunset` is true. A change never switches the strip at once. A strip without a schedule has no `schedule`.

`Result` is `{"id": str, "name": str, "ok": bool, "error": null | {"code": str, "message": str}}`, one for each connected strip.

`Effect` is `{"name": str, "label": str, "color": "none" | "one" | "two" | "list", "params": [{"name", "min", "max", "default", "label"}]}`.

## Errors

An error response is `{"error": {"code": str, "message": str}}`.

| Status | Code | Cause |
|---|---|---|
| 400 | `invalid_body` | wrong content type, or the body is not a JSON object |
| 400 | `invalid_args` | unknown effect or argument, wrong type, or value out of range |
| 403 | `forbidden_host` | the host name of the request is not in `api.allowed_hosts`. Only when that list is set |
| 404 | `unknown_strip` | no connected strip has this ID |
| 404 | `not_found` | no such route |
| 405 | `method_not_allowed` | wrong method |
| 409 | `strip_connected` | the strip to clear from Home Assistant is connected |
| 413 | `invalid_body` | body over 64 KiB |
| 500 | `internal` | unexpected server error |
| 502 | `strip_error` | the strip rejected the command, or disconnected before it replied. The strip, not the server, rejects a range past its last LED and a schedule change on a strip without a schedule |
| 503 | `mqtt_disabled` | the MQTT bridge is not running |
| 504 | `strip_timeout` | no reply from the strip in time |

The `/led/all` routes answer 200 when the request is valid. A failure of one strip is in its `Result`, with code `unknown_strip`, `strip_timeout`, `strip_error` or `internal`.

## Effect catalogue

All values are integers. `GET /led/effects` returns this catalogue.

| `color` | Arguments | Default |
|---|---|---|
| `none` | none | |
| `one` | `red`, `green`, `blue` (0 to 255) | 255, 147, 41 |
| `two` | `from_red`, `from_green`, `from_blue`, `to_red`, `to_green`, `to_blue` (0 to 255) | from 255, 147, 41; to 0, 0, 255 |
| `list` | `colors`: 2 to 8 `[r, g, b]` lists | red, green, blue |

| `color` | Effects |
|---|---|
| `none` | `ranges`, `white`, `rainbow_cycle`, `rainbow_comet`, `theater_chase_rainbow`, `rainbow_bounce`, `random_bounce` |
| `one` | `custom_color`, `custom_fill`, `color_wipe`, `theater_chase`, `strobe`, `color_chase`, `blink`, `sparkle`, `scanner_effect`, `yoyo_theater`, `breathing_effect`, `color_ripple` |
| `two` | `fade` |
| `list` | `custom_rainbow_cycle` |

Extra parameters:

| Effect | Parameter | Min | Max | Default | Label |
|---|---|---|---|---|---|
| all except `white`, `custom_color`, `custom_fill`, `ranges` | `speed` | 1 | 100 | 50 (`strobe`, `theater_chase`, `theater_chase_rainbow`: 100) | Speed |
| `custom_fill` | `percentage` | 0 | 100 | 50 | Filled part (%) |
| `sparkle` | `sparkle_count` | 1 | 100 | 20 | Sparkles |
| `scanner_effect` | `tail_length` | 1 | 50 | 8 | Tail length |
| `fade` | `steps` | 2 | 200 | 50 | Steps |

A higher `speed` is faster: 100 is four times as fast as 50, and 1 is a quarter. For `strobe`, `theater_chase` and `theater_chase_rainbow`, 100 is the normal pace, and lower values are slower.

For photosensitivity, no pixel lights up more than 3 times per second, so the top speeds of some effects are limited, above all on short strips. The exception is the two theater chase effects: at 100 they light each pixel about 7 times per second.
