# HTTP API

Base URL `http://<server>:5000` (the port is `api.port`). There is no login, so keep it on your [home network](install.md#security).

## Routes

| Method and path | Body | Answer |
|---|---|---|
| `GET /led/strips` | | `{"data": [Strip], "refused": n}` |
| `GET /led/strips/<id>` | | `{"data": Strip}` |
| `POST /led/strips/<id>/power` | `{"on": bool}` | `{"data": Strip}` |
| `POST /led/strips/<id>/brightness` | `{"brightness": 0..255}` | `{"data": Strip}` |
| `POST /led/strips/<id>/effect` | `{"effect": str, "params": {}, "brightness": 0..255}` | `{"data": Strip}` |
| `POST /led/strips/<id>/schedule` | any [schedule](#objects) settings | `{"data": Strip}` |
| `POST /led/strips/<id>/range` | `{"first": 1.., "last": 1.., "color": [r, g, b], "clear": bool}` | `{"data": Strip}` |
| `DELETE /led/strips/<id>/home-assistant` | | `{"data": {"removed": true}}` |
| `GET /led/effects` | | `{"data": [Effect]}` |
| `POST /led/all/set_online_state` | `{"online": bool}` | `{"results": [Result]}` |
| `POST /led/all/set_brightness` | `{"brightness": 0..255}` | `{"results": [Result]}` |
| `POST /led/all/<effect>` | the params, may be `{}` | `{"results": [Result]}` |

`refused` is the number of addresses that were just refused for a wrong or missing [strip key](install.md#the-strip-key).

- Every `POST` needs `Content-Type: application/json` and a JSON object up to 64 KiB.
- `params` can be partial. What you leave out keeps the last value the strip used for that effect, or the default.
- A color you leave out is the last color picked on this strip, in any effect (`white` counts as picking white).
- `brightness` on the effect route is optional.
- A brightness or effect command turns a strip on.
- The range route colors LEDs `first` to `last` (from 1, both included) and keeps the other ranges. Black turns a range off, `clear` turns all others off first. It switches to the effect `ranges`.
- The server waits up to 5 seconds for a strip.

```bash
curl -X POST http://localhost:5000/led/all/blink -H "Content-Type: application/json" -d '{"speed": 70}'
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
    "power": {"watts": 1.9, "energy_wh": 318.57},
    "schedule": {"enabled": true, "on_at_sunset": true, "on_time": "", "sunset_offset": -30, "off_time": "23:00"}
  }
}
```

- `effect` is `null` for a solid color or white, and before any effect.
- `rgb_color` is the color of a one-color effect, the first color of `fade`, white for `white`, otherwise `null`.
- `params` are the full settings of the current effect.
- `power` is the [estimate](home-assistant.md#power-and-energy), updated every 30 seconds.
- `schedule` times are `HH:MM` or `""` for never. `sunset_offset` is -120 to 120 minutes. A strip without a schedule has no `schedule`.

`Result` is `{"id", "name", "ok": bool, "error": null | {"code", "message"}}`, one per connected strip.

`Effect` is `{"name", "label", "color": "none" | "one" | "two" | "list", "params": [{"name", "min", "max", "default", "label"}]}`.

## Errors

`{"error": {"code": str, "message": str}}`

| Status | Code | Cause |
|---|---|---|
| 400 | `invalid_body` | wrong content type or not a JSON object |
| 400 | `invalid_args` | unknown effect or argument, wrong type, out of range |
| 403 | `forbidden_host` | the host name is not in `api.allowed_hosts` |
| 404 | `unknown_strip` | no connected strip with this ID |
| 404 | `not_found` | no such route |
| 405 | `method_not_allowed` | wrong method |
| 409 | `strip_connected` | the strip to remove from HA is still connected |
| 413 | `invalid_body` | body over 64 KiB |
| 500 | `internal` | server error |
| 502 | `strip_error` | the strip rejected the command or disconnected. A range past its last LED, a schedule change on a strip without one and Sunset on a strip that may not look up its location end up here |
| 503 | `mqtt_disabled` | MQTT is not running |
| 504 | `strip_timeout` | no answer from the strip in time |

The `/led/all` routes answer 200 when the request is valid, and each failed strip says why in its `Result`.

## Effects

All values are integers, and `GET /led/effects` returns this list.

| `color` | Arguments | Default |
|---|---|---|
| `none` | none | |
| `one` | `red`, `green`, `blue` (0 to 255) | 255, 147, 41 |
| `two` | `from_red`, `from_green`, `from_blue`, `to_red`, `to_green`, `to_blue` | from 255, 147, 41, to 0, 0, 255 |
| `list` | `colors`: 2 to 8 `[r, g, b]` | red, green, blue |

| `color` | Effects |
|---|---|
| `none` | `white`, `ranges`, `rainbow_cycle`, `rainbow_comet`, `theater_chase_rainbow`, `rainbow_bounce`, `random_bounce` |
| `one` | `custom_color`, `custom_fill`, `color_wipe`, `theater_chase`, `strobe`, `color_chase`, `blink`, `sparkle`, `scanner_effect`, `yoyo_theater`, `breathing_effect`, `color_ripple` |
| `two` | `fade` |
| `list` | `custom_rainbow_cycle` |

| Effect | Parameter | Min | Max | Default |
|---|---|---|---|---|
| all except `white`, `custom_color`, `custom_fill`, `ranges` | `speed` | 1 | 100 | 50 (`strobe` and the theater chases: 100) |
| `custom_fill` | `percentage` | 0 | 100 | 50 |
| `sparkle` | `sparkle_count` | 1 | 100 | 20 |
| `scanner_effect` | `tail_length` | 1 | 50 | 8 |
| `fade` | `steps` | 2 | 200 | 50 |

`speed` 100 is four times as fast as 50, 1 is a quarter. For `strobe` and the theater chases 100 is the normal pace and lower is slower.

Because of photosensitivity no pixel lights up more than 3 times per second, which limits the top speed of some effects, mostly on short strips. The exception are the two theater chases with about 7 times per second at 100.
