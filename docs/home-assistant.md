# Home Assistant

The server can publish each connected strip to Home Assistant (HA) over MQTT. HA creates one device for each strip, with one RGB light, four sliders, two power sensors and five schedule controls. The web GUI continues to work.

## Requirements

- Home Assistant 2025.10 or newer.
- An MQTT broker, for example the Mosquitto app of Home Assistant OS, and the MQTT integration in HA.
- The server and all clients on the same version. Update them together.

The MQTT connection is not encrypted. The password crosses the network as plain text. Use MQTT on a trusted LAN only ([issue #17](https://github.com/LetsGaming/LED-Controller-Websocket/issues/17) tracks authentication).

## Set up

1. Create a login for the server. In the configuration of the Mosquitto app, add an entry to the `logins` option, or create a dedicated HA user.
2. Add the `mqtt` section to `/opt/led-controller/server/config.json`. An update does not add it.

   ```bash
   sudo nano /opt/led-controller/server/config.json
   ```

   ```json
   {
     "api": {"port": 5000},
     "websocket": {"port": 8888},
     "mqtt": {
       "host": "192.168.2.20",
       "port": 1883,
       "username": "ledctl",
       "password": "your-password",
       "base_topic": "ledctl",
       "discovery_prefix": "homeassistant"
     }
   }
   ```

   Keep your other settings. `host` is the address of the broker. All keys: [Server settings](../Server/README.md#configuration).

3. Restart the server.

   ```bash
   sudo systemctl restart led-server
   ```

The strips appear under the MQTT integration. If they do not, read the log with `journalctl -u led-server`.

The file contains the password. In a release install with services, the installer and each start of the service set it to owner `root`, group `led`, mode `640`. After an update from 2.0.0, the file can be readable by other users until the service starts, so do step 3 immediately.

Keep these values when you edit or replace the file:

```bash
sudo chown root:led /opt/led-controller/server/config.json
sudo chmod 640 /opt/led-controller/server/config.json
```

## Schedule

Each strip has one basic schedule of its own. It runs on the Pi, so it works when the server or HA is down. For anything more, use HA automations and turn the schedule off, or the two work against each other.

The controls are on the device page of the strip, under Configuration:

| Control | Meaning |
|---|---|
| `Schedule` | Turns the schedule on or off |
| `Turn on at sunset` | On: the strip turns on at sunset. Off: it uses `Turn on time` |
| `Turn on time` | `HH:MM`. Empty: it never turns on by itself |
| `Sunset offset` | -120 to 120 minutes. Negative is before sunset. On a day when the offset moves the turn-on to the turn-off time or later, the strip does not turn on |
| `Turn off time` | `HH:MM`. Empty: it never turns off by itself |

A change applies from the next scheduled time and never switches the strip at once. The times use the time zone from the [client settings](../Client/readme.md#sunset_provider). A strip without a valid time zone there, or with an older client, has no schedule controls.

The strip does not turn on with a chosen look. For that, use an HA automation.

## The light

| Action in HA | Result on the strip |
|---|---|
| On, off, brightness | The same on the strip |
| Select an effect | The effect starts with the settings last used on this strip, in the last picked colour |
| Effect `off` | Solid colour |
| Pick a colour during an effect with one colour | The effect continues in the new colour |
| Pick a colour during `Fade` | The new colour replaces the first colour of the fade |
| Pick a colour during an effect without a colour, or during `Rainbow: Custom Colors` | The strip changes to a solid colour |

`Rainbow: Custom Colors` has a list of colours, so one picked colour cannot change it.

The effect names start with their group: `Moving`, `Pulsing`, `Rainbow` or `Static`. The web GUI shows other names for the same effects.

| HA effect | Web GUI effect |
|---|---|
| `Moving: Color Chase`, `Moving: Color Wipe`, `Moving: Random Bounce`, `Moving: Ripple`, `Moving: Scanner`, `Moving: Theater Chase`, `Moving: Yoyo` | `color_chase`, `color_wipe`, `random_bounce`, `color_ripple`, `scanner_effect`, `theater_chase`, `yoyo_theater` |
| `Pulsing: Blink`, `Pulsing: Breathing`, `Pulsing: Fade`, `Pulsing: Sparkle`, `Pulsing: Strobe` | `blink`, `breathing_effect`, `fade`, `sparkle`, `strobe` |
| `Rainbow: Bounce`, `Rainbow: Comet`, `Rainbow: Custom Colors`, `Rainbow: Cycle`, `Rainbow: Theater Chase` | `rainbow_bounce`, `rainbow_comet`, `custom_rainbow_cycle`, `rainbow_cycle`, `theater_chase_rainbow` |
| `Static: Partial Fill` | `custom_fill` |
| `off` | `custom_color` and `white`. HA shows `off` for both |

## The sliders

| Slider | Range | Used by |
|---|---|---|
| `Speed` | 1 to 100 | Every effect that moves |
| `Tail length` | 1 to 50 | `Moving: Scanner` |
| `Sparkles` | 1 to 100 | `Pulsing: Sparkle` |
| `Fill` | 0 to 100 % | `Static: Partial Fill` |

The two `Theater Chase` effects and `Pulsing: Strobe` are fastest at 100, their normal pace. The theater chase effects flash about 7 times per second there.

A slider is unavailable if the running effect does not use it. A change restarts the effect with the new value. If the strip is off, it turns on.

Set the second colour of `Fade`, the steps of `Fade` and the colour list in the web GUI.

For one control for all strips, create a light group in HA.

A strip shows `unavailable` if it is not connected to the server, or if the server is not connected to the broker.

## LED ranges: a status display

Color parts of a strip independently, for example one block for your builds and one for your backups. A script blueprint gives you a form for it.

The server and the strip both need a release with this feature. With an old server the `Strip` list is empty. With an old strip client nothing lights up.

### Set up, once

1. In HA, open Settings, then Automations & scenes, then Blueprints. Select Import blueprint, enter this address, preview it and confirm the import:

   ```
   https://github.com/LetsGaming/LED-Controller-Websocket/blob/main/homeassistant/blueprints/script/set_led_range.yaml
   ```

2. Select the new blueprint `Set LED range`, then Save. HA creates the script `Set LED range`.

### Use it

In an automation, add the action `Set LED range` and fill in the form:

| Field | Meaning |
|---|---|
| `Strip` | The strip to paint |
| `First LED`, `Last LED` | The range, both included. The first LED of the strip is 1 |
| `Color` | Color of the range. Black turns it off |
| `Clear all first` | Turns all other LEDs off |

Each action paints only its range, so one automation per status works. The strip switches to the effect `Static: Ranges` and turns on. The ranges survive restarts. After another effect, select `Static: Ranges` to see them again. Brightness applies to the whole strip.

A range that ends past the last LED is rejected, and the log of the server says so.

HA lets only administrators publish MQTT messages. A dashboard button that runs the script fails for other users. Automations work.

## Power and energy

| Sensor | Meaning |
|---|---|
| `Power` | Estimated draw in W, averaged over the last 30 seconds |
| `Energy` | Estimated total in kWh. Add it to the Energy dashboard of HA as an individual device |

The values are an estimate from the colours on the strip, not a measurement. They count the whole time the client runs, also while the lights are off or the server is unreachable. Time without power on the Pi is not counted, and a power cut can lose the last 5 minutes. In the first hours of a new strip, while the total is below about 4 Wh, HA can read that loss as a meter reset and count up to 4 Wh twice.

The built-in figures were [measured](power.md) on a WS2812B strip with a Pi Zero 2 W. Your setup MAY need [calibration](../Client/readme.md#power).

A client older than this feature has no power sensors.

## Remove a strip

The server publishes only connected strips, and the broker keeps what it published. A retired strip stays in HA until you clear it. Disconnect the strip first. The server refuses to clear a connected strip, because it would publish itself again. "removed" in the reply means the clear messages were handed to the MQTT client. With the broker down they are queued, not confirmed. This is untested with a real HA.

The server publishes at most 64 strips. A strip that the broker still holds counts, also when it is disconnected. When the limit is reached, the server log says so and new strips stay out of HA until you remove an old one.

With the API (`<id>` is the ID of the strip, as in `GET /led/strips`):

```bash
curl -X DELETE http://localhost:5000/led/strips/<id>/home-assistant
```

By hand:

1. Delete the device in HA.
2. Clear the retained topics on the broker. Replace `<id>` with the ID of the strip. If the ID has characters other than letters, digits, `-` and `_`, the topic has a changed ID, so read the exact name in an MQTT client.

   ```bash
   mosquitto_pub -h <broker> -u <user> -P <password> -r -n -t homeassistant/device/ledctl_<id>/config
   mosquitto_pub -h <broker> -u <user> -P <password> -r -n -t ledctl/<id>/availability
   mosquitto_pub -h <broker> -u <user> -P <password> -r -n -t ledctl/<id>/state
   mosquitto_pub -h <broker> -u <user> -P <password> -r -n -t ledctl/<id>/params
   mosquitto_pub -h <broker> -u <user> -P <password> -r -n -t ledctl/<id>/power
   mosquitto_pub -h <broker> -u <user> -P <password> -r -n -t ledctl/<id>/schedule
   ```

   `ledctl` and `homeassistant` are your `base_topic` and `discovery_prefix`.

## Two servers on one broker

Give each server a different `base_topic`. With the same `base_topic`, the servers share one availability topic. Each server then marks the strips of the other server as offline when it connects, and when one server stops, the strips of the other show `unavailable`.

Do not connect the same strip to two servers. The discovery topic and the unique ID of a strip do not depend on `base_topic`, so the two servers overwrite each other's entry.

## Update from an earlier version

- Update the server and all clients together.
- Each strip now remembers its own effect settings. Effect settings that a browser saved before the update are lost once.
