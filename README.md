# LED Controller: WS2812B LED strips on Raspberry Pi, with web app and Home Assistant

Control addressable LED strips (WS2812B and other WS281x) from your phone, your browser or Home Assistant. A Raspberry Pi drives each strip, and one small server on your network controls them all. Self-hosted: no cloud, no account.

![Web app with animated previews of the LED effects](docs/images/web-app-effects.png)

## Features

- **Web app** for color, brightness and 18 animated effects, each with a live preview
- **Several strips**, controlled one by one or all at once
- **Home Assistant**: each strip shows up by itself as a light with effects (MQTT discovery)
- **Schedule**: on at a time or around sunset, off at a time you set. Editable in the web app and Home Assistant
- **One-command setup**, from a fresh Raspberry Pi OS to a running strip

## Scope: automation belongs in Home Assistant

The web app is for controlling your strips. It has one basic schedule (on and off, once a day) on purpose, and it will not get more automation than that.

Everything smarter belongs in [Home Assistant](docs/home-assistant.md): a different effect each evening, weekdays, scenes, sensors, notifications. This project does not duplicate what Home Assistant already does. Please do not open issues or pull requests for such features. Do open one if an automation needs something that the Home Assistant integration does not offer yet.

## Quick start

You need a computer for the server (any Linux machine or Raspberry Pi) and a Raspberry Pi Zero W, Zero 2 W, 3 or 4 for each strip. One Pi can be both. The Raspberry Pi 5 is not supported yet.

### 1. Wire the strip

| Wire | Raspberry Pi pin |
|---|---|
| Data (DIN) | pin 12 (GPIO 18) |
| Ground | pin 6 |
| 5 V | pin 2, **only for up to about 30 LEDs** ([when to stay at 16](docs/wiring.md#how-many-leds-can-the-pi-power)) |

Longer strips need their own power supply. The [wiring guide](docs/wiring.md) has the pin layout and shows which parts your strip needs.

### 2. Install the server

Once, on the computer that stays on:

```bash
curl -fLO https://github.com/LetsGaming/LED-Controller-Websocket/releases/latest/download/install.sh
sudo bash install.sh server
sudo systemctl start led-server
```

Open `http://<server-address>:5000`.

### 3. Set up each strip

On the Raspberry Pi with the strip. Change the server address, the number of LEDs and the name:

```bash
curl -fsSL https://github.com/LetsGaming/LED-Controller-Websocket/releases/latest/download/install.sh \
  | sudo bash -s -- client --server 192.168.2.10 --leds 60 --name "Living room" --reboot
```

After the reboot the strip appears in the web app. [All options and what the installer changes](docs/install.md).

### 4. Add Home Assistant (optional)

Enter your MQTT broker in the server settings. [Home Assistant guide](docs/home-assistant.md).

## Documentation

| I want to | Read |
|---|---|
| Wire a strip, see the pin layout | [Wiring guide](docs/wiring.md) |
| Know how much power the LEDs draw | [Power draw](docs/power.md) |
| Change install options or undo the install | [Install guide](docs/install.md) |
| Use it in Home Assistant | [Home Assistant](docs/home-assistant.md) |
| Fix a strip that stays dark or flickers | [Troubleshooting](Client/readme.md#troubleshooting) |
| Update, roll back, read logs | [Operating the Pi](docs/pi-operation.md) |
| Change settings | [Server](Server/README.md), [strip](Client/readme.md) |
| Control strips from my own code | [HTTP API](docs/api.md) |
| Work on the code | [Development](docs/development.md) |
| Upgrade from version 1 | [Upgrade notes](docs/upgrading.md) |

## Home network only

There is no login and no encryption: anyone on your network can control your lights. Never forward port 5000 or 8888 to the internet. [Details](docs/install.md#security-local-network-only).

## Status

The server, the web app and the Home Assistant integration are in use. The strip software and its installer pass automated tests but have not yet run on a real LED strip. If you try it, please [open an issue](https://github.com/LetsGaming/LED-Controller-Websocket/issues) and say what worked.

## License

[MIT](LICENSE.md)
