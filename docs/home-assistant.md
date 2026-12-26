# Home Assistant

The server publishes every connected strip over MQTT, and Home Assistant picks it up by itself: one device per strip with a light, four sliders, two power sensors and five schedule controls.

## What you need

- Home Assistant 2025.10 or newer
- An MQTT broker (for example the Mosquitto app of Home Assistant OS) and the MQTT integration
- Server and strips on the same version

MQTT is not encrypted here and the password goes over the network in plain text, so only use it on your home network.

## Set it up

1. Make a login for the server (an entry in `logins` of the Mosquitto app, or its own HA user).
2. Add the `mqtt` section to `/opt/led-controller/server/config.json` and keep the other settings:

```json
"mqtt": {"host": "192.168.2.20", "port": 1883, "username": "ledctl", "password": "your-password"}
```

3. `sudo systemctl restart led-server`

The strips appear under the MQTT integration. If not, look at `journalctl -u led-server`. All keys are in [Configuration](configuration.md#server).

## The light

| You do in HA | The strip does |
|---|---|
| on, off, brightness | the same |
| pick an effect | starts it with the settings you last used on this strip, in the last picked color |
| effect `off` | solid color |
| pick a color during an effect with one color | keeps the effect in the new color |
| pick a color during `Pulsing: Fade` | changes the first color of the fade |
| pick a color during an effect without one, or during `Rainbow: Custom Colors` | switches to a solid color |

The effect names start with their group, because HA shows them as one long list:

| Group | Effects |
|---|---|
| Moving | Color Chase, Color Wipe, Random Bounce, Ripple, Scanner, Theater Chase, Yoyo |
| Pulsing | Blink, Breathing, Fade, Sparkle, Strobe |
| Rainbow | Bounce, Comet, Custom Colors, Cycle, Theater Chase |
| Static | Partial Fill, Ranges |

`off` covers both the solid color and White.

## Sliders

| Slider | Range | Used by |
|---|---|---|
| Speed | 1 to 100 | every moving effect |
| Tail length | 1 to 50 | Scanner |
| Sparkles | 1 to 100 | Sparkle |
| Fill | 0 to 100 % | Partial Fill |

A slider is unavailable while the effect does not use it. Changing one restarts the effect (and turns the strip on). The second color and the steps of Fade and the color list are set in the web app.

The two Theater Chase effects flash about 7 times per second at speed 100, their normal pace. Keep that in mind with photosensitive people around.

For one control for all strips, make a light group in HA.

## Schedule

Each strip has one basic schedule that runs on the Pi, so it works when the server or HA is down. For anything more, turn it off and use HA automations, otherwise the two fight each other.

On the device page under Configuration:

| Control | Meaning |
|---|---|
| Schedule | on or off |
| Turn on at sunset | on: at sunset. off: at `Turn on time` |
| Turn on time | `HH:MM`, empty means never |
| Sunset offset | -120 to 120 minutes, negative is before sunset. If it pushes the turn-on to the turn-off time or later, it doesn't turn on that day |
| Turn off time | `HH:MM`, empty means never |

A change counts from the next time on and never switches the strip right away. Times use the [time zone of the strip](configuration.md#sunset_provider).

## LED ranges as a status display

You can color parts of a strip on their own, for example one block for your builds and one for your backups. There is a script blueprint with a form for it.

Set it up once: Settings, Automations & scenes, Blueprints, Import blueprint, with this address:

```
https://github.com/LetsGaming/LED-Controller-Websocket/blob/main/homeassistant/blueprints/script/set_led_range.yaml
```

Then pick `Set LED range` and save it as a script. In an automation add the action `Set LED range`:

| Field | Meaning |
|---|---|
| Strip | which strip |
| First LED, Last LED | both included, the first LED is 1 |
| Color | black turns the range off |
| Clear all first | turns all other LEDs off |

Each action only paints its range, so one automation per status works. The strip switches to `Static: Ranges` and turns on, and the ranges survive restarts. A range past the last LED is rejected (the server log says so).

Only admins can publish MQTT in HA, so a dashboard button running this script fails for other users. Automations work.

## Power and energy

| Sensor | Meaning |
|---|---|
| Power | estimated watts, averaged over 30 seconds |
| Energy | estimated kWh, add it to the Energy dashboard as a device |

Both are estimated from the colors, not measured ([how](power.md), [calibrate](configuration.md#power)). Time without power is not counted, and a power cut loses up to 5 minutes. On a brand new strip HA can read such a loss as a meter reset and count a few Wh twice.

## Remove a strip

The broker keeps what the server published, so a strip you retire stays in HA until you clear it. Disconnect it first, then:

```bash
curl -X DELETE http://localhost:5000/led/strips/<id>/home-assistant
```

`<id>` is the one from `GET /led/strips`. "removed" means the clear messages were handed to the MQTT client. With the broker down they are only queued.

The server publishes at most 64 strips, and a disconnected one the broker still holds counts. Once that is reached, new strips stay out of HA until you remove one (the server log says so).

By hand: delete the device in HA, then clear the retained topics, for each of `homeassistant/device/ledctl_<id>/config` and `ledctl/<id>/` with `availability`, `state`, `params`, `power` and `schedule`:

```bash
mosquitto_pub -h <broker> -u <user> -P <password> -r -n -t ledctl/<id>/state
```

`ledctl` and `homeassistant` are your `base_topic` and `discovery_prefix`. If the ID has characters other than letters, digits, `-` and `_`, the topic uses a changed one, so read the exact name in an MQTT client.

## MQTT directly

Commands go to `<base_topic>/<id>/set` as JSON with `"state": "ON"` or `"OFF"`, and optionally one of `brightness`, `color` (`{"r","g","b"}`), `effect`, `param` (one slider value), `schedule` or `range`. Retained commands are ignored.

## Two servers on one broker

Give each its own `base_topic`, otherwise they mark each other's strips as offline. Don't connect the same strip to both, because its device entry does not depend on the topic and they overwrite each other.
