# LED Controller

Control WS2812B LED strips (and other WS281x) from your phone, your browser or Home Assistant. A Raspberry Pi drives each strip, and one small server on your network talks to all of them. No cloud, no account.

![The web app with animated previews of the effects](docs/images/web-app-effects.png)

## What you get

- **A web app** with color, brightness and 19 effects, each with a preview
- **Several strips**, one by one or all at once
- **Home Assistant**: every strip shows up by itself as a light with effects (over MQTT)
- **A schedule**: on at a time or around sunset, off at a time you set
- **One command** to set up a fresh Raspberry Pi

It runs on my own setup: the strip software, the installer, the server with the web app and Home Assistant.

## Automation belongs in Home Assistant

The web app is for controlling your strips. It has one basic schedule (on and off, once a day) and it will stay that way, because Home Assistant already does the rest much better (a different effect each evening, weekdays, scenes, sensors, notifications).

So please don't open issues or pull requests for those. Do open one if an automation needs something the [Home Assistant integration](docs/home-assistant.md) doesn't offer yet.

## Quick start

You need one computer for the server (any Linux machine, a Raspberry Pi works) and a Raspberry Pi Zero W, Zero 2 W, 3 or 4 for each strip. One Pi can be both. The Raspberry Pi 5 is not supported.

### 1. Wire the strip

| Wire | Raspberry Pi pin |
|---|---|
| Data (DIN) | pin 12 (GPIO 18) |
| Ground | pin 6 |
| 5 V | pin 2, **only up to about 30 LEDs** ([why](docs/wiring.md#how-many-leds-can-the-pi-power)) |

Longer strips need their own power supply. The [wiring guide](docs/wiring.md) shows how.

### 2. Install the server

Once, on the computer that stays on:

```bash
curl -fLO https://github.com/LetsGaming/LED-Controller-Websocket/releases/latest/download/install.sh
sudo bash install.sh server
sudo systemctl start led-server
```

The installer prints a command at the end. Keep it, you need it for every strip. It looks like this:

```bash
curl -fsSL https://github.com/LetsGaming/LED-Controller-Websocket/releases/latest/download/install.sh | sudo bash -s -- client --server 192.168.2.10 --key 3f9c2a...
```

Lost it? `sudo led-update --strip-command` on the server prints it again.

### 3. Add a strip

Run that command on the Pi with the strip, with `--reboot` added at the end. It asks for the number of LEDs and a name, then reboots. After that the strip shows up in the web app at `http://<server-address>:5000`.

### 4. Home Assistant (optional)

Put your MQTT broker into the server settings. [Guide](docs/home-assistant.md).

## Documentation

| I want to | Read |
|---|---|
| Wire a strip | [Wiring](docs/wiring.md) |
| Know how much power it draws | [Power draw](docs/power.md) |
| Install, add a strip, remove it all | [Install](docs/install.md) |
| Change a setting | [Configuration](docs/configuration.md) |
| Update, roll back, read logs, fix problems | [Operation](docs/operation.md) |
| Use Home Assistant | [Home Assistant](docs/home-assistant.md) |
| Control strips from my own code | [HTTP API](docs/api.md) |
| Work on the code | [Development](docs/development.md) |

## Keep it on your home network

The web app and the API have no login, and nothing is encrypted. Everyone on your network can control your lights. Don't forward port 5000 or 8888 to the internet, otherwise anyone can do that. The strip key only keeps strange devices from posing as strips ([details](docs/install.md#security)).

## License

[MIT](LICENSE.md)
