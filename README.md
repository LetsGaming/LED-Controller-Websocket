# LED Controller

Control WS281x LED strips on Raspberry Pis from a web GUI on your local network. The server can also publish the strips to [Home Assistant](docs/home-assistant.md) over MQTT.

| Folder | Part | Runs on |
|---|---|---|
| `Server` | HTTP API (port 5000) and strip hub (WebSocket, port 8888) | any machine on the LAN |
| `Client` | drives one LED strip and connects to the hub | each Raspberry Pi |
| `GUI` | Ionic Vue web app that calls the HTTP API | the server serves it from a release |

More: [HTTP API](docs/api.md), [Raspberry Pi and service operation](docs/pi-operation.md), [Server settings](Server/README.md), [Client settings](Client/readme.md).

## Security: local deployment only

Use this project on a trusted LAN only. Never forward port 5000 or 8888 to the internet.

- There is no authentication, no encryption and no rate limit. Each device on the network can control every strip.
- The server does not check the `Host` header. A hostile web page that you open in a browser on your network could use DNS rebinding to control the lights.
- `allowed_origins` limits which web pages may call the API from a browser (CORS). It is not access control.
- The hub refuses WebSocket connections that send an `Origin` header, so a web page cannot register as a strip. Any other program on the network can.

## Requirements

- Python 3.11 or newer on the server and on every Pi, with `python3-venv` and `curl`. On a Raspberry Pi this means Raspberry Pi OS Bookworm or newer: Bullseye has Python 3.9, and the installer stops with a message. CI tests Python 3.11. Python 3.13 (Trixie) is untested with this project's pinned LED driver.
- Linux with systemd on the server and on every Pi
- Internet access during the install and each update: the installer downloads the release from GitHub and the Python packages with pip
- Root access (`sudo`). The installer creates `/opt/led-controller`, a systemd unit and, for the server, the user `led`.
- A Raspberry Pi with a WS281x strip. The pinned `rpi_ws281x` 5.0.0 does not support the Raspberry Pi 5.

## Install

The install uses the files of the latest [release](https://github.com/LetsGaming/LED-Controller-Websocket/releases). The installer checks their checksums. To run the code from a clone instead, see [Development](#development). The client has not yet run on a real LED strip. CI installs it on a machine without LED hardware and does not start it.

### Server

```bash
curl -fLO https://github.com/LetsGaming/LED-Controller-Websocket/releases/latest/download/install.sh
sudo bash install.sh server
```

The installer enables the service and does not start it. Edit the settings ([Server settings](Server/README.md)), then start:

```bash
sudo nano /opt/led-controller/server/config.json
sudo systemctl start led-server
```

Open `http://<server>:5000` (the port is `api.port`). The server serves the GUI itself. The GUI needs no configuration and no `allowed_origins` entry. Open the API port and the hub port (`websocket.port`, default 8888) in the firewall of the server. The Pis only connect out to the hub and need no open port.

### Client (on each Raspberry Pi)

Wire the strip first ([Hardware](Client/readme.md#hardware)). Then run one command:

```bash
curl -fLO https://github.com/LetsGaming/LED-Controller-Websocket/releases/latest/download/install.sh
sudo bash install.sh client --server 192.168.2.10 --leds 150 --name "Living room" --reboot
```

Replace the address with the address of your server. A fresh Pi needs a reboot after the audio change. Without `--reboot` the installer prints "reboot now: sudo reboot" instead. The `--name` option needs a client release that supports `LED_NAME` (this release or newer). All options are optional:

| Option | Meaning | Allowed values |
|---|---|---|
| `--server HOST` | server address (`websocket.server_address`) | host name, IPv4 address, or IPv6 address in brackets like `[::1]` |
| `--server-port N` | server hub port (`websocket.server_port`) | 1 to 65535 |
| `--leds N` | number of LEDs (`strip.LED_COUNT`) | 1 to 10000 |
| `--pin N` | GPIO pin of the strip (`strip.LED_PIN`) | 0 to 40 |
| `--name NAME` | strip name. Written to a systemd drop-in, so it needs the service | 1 to 128 characters, no control characters |
| `--no-schedule` | turn the sunset schedule off (`sunset_provider.disable_provider`) | none |
| `--reboot` | reboot at the end if the boot settings changed in this run | none |
| `--no-system` | do not use apt and do not change the boot settings | none |
| `--no-service` | do not touch systemd, unit files, users or file owners. Cannot be used with `--name` | none |
| `--version vX.Y.Z` | install this release instead of the latest | a release tag |

Run `bash install.sh --help` for the same list. The options write to `config.json` and keep every other key. A wrong value stops the installer before it changes anything.

Questions:

- The installer asks only on a first install, and only for a value you did not give: the server address, the number of LEDs and the strip name. It never asks for the port or the pin.
- It reads the answers from the terminal (`/dev/tty`), also when you pipe the script from `curl`. If no terminal can be read, it asks nothing and uses the template values.
- An empty answer keeps the template value. For the server address, the installer asks once more first. If you keep the template address, it warns you. Then the service is not started until you set the address in `config.json`.
- The strip name is optional. Without a name the strip shows the host name of the Pi. The client reads `--name`, then the variable `LED_NAME`, then the host name. The installer sets `LED_NAME` in a systemd drop-in.

What the installer does to the Pi (not tested on hardware, see [Hardware](Client/readme.md#hardware)):

1. It installs the client in `/opt/led-controller/client` and enables the service `led-client`.
2. It installs `python3-venv` with apt only if creating the venv fails. It installs `build-essential` and `python3-dev` only if pip fails.
3. It turns the onboard audio off, because it blocks GPIO 18. It sets `dtparam=audio=off` in the boot config (`/boot/firmware/config.txt`, or `/boot/config.txt`) and saves the original once as `config.txt.led-backup` in the same folder. It adds the line `blacklist snd_bcm2835` to `/etc/modprobe.d/snd-blacklist.conf`. This follows general `rpi_ws281x` guidance.
4. It starts the service and checks that it stays up for 15 seconds. This needs a known server address. Without one, the service stays enabled and stopped.

A reboot is needed if the boot settings changed in this run, or if the audio module is still loaded. Then the installer does not start the service. It asks you to run `sudo reboot`, and the service starts at boot. With `--reboot` it reboots at once, but only if a server address is known (given with `--server`, or already set in `config.json`).

If a boot step fails, the installer prints a warning with the manual step, does not start the service, does not reboot and exits with an error. The rest of the install stays. Fix the boot settings, then run the command again.

Run it again to change a setting. The options replace the values in `config.json`. Nothing is asked. A boot setting that is in place is not changed, and the backup is not replaced. Restart a running service after a change: `sudo systemctl restart led-client`.

To undo the system changes:

1. Restore the boot config: `sudo cp /boot/firmware/config.txt.led-backup /boot/firmware/config.txt` (or the same file in `/boot`).
2. Delete the line `blacklist snd_bcm2835` from `/etc/modprobe.d/snd-blacklist.conf`, or delete the file if it holds nothing else.
3. Delete `/etc/systemd/system/led-client.service.d/10-name.conf`, then run `sudo systemctl daemon-reload`.
4. Reboot.

`--no-system` and `--no-service` skip the system step. `led-update` never changes the boot settings, packages or the strip name. It also does not accept the client options.

To set up by hand, see [Manual setup](Client/readme.md#manual-setup). If the client does not start, see [Troubleshooting](Client/readme.md#troubleshooting).

If an install from before this change has the file `/etc/systemd/system/led-client.service.d/10-name.conf` with a line `ExecStart=`, remove it. That file copies the start command, so later releases cannot change it. Delete the file and run the command again with `--name`. The new drop-in sets only `LED_NAME`.

### Update

```bash
sudo led-update
```

Update the server and every Pi to the same version. Versions, rollback, file locations and service changes: [Raspberry Pi and service operation](docs/pi-operation.md).

## Upgrade from the old version

The protocol and the HTTP API changed. Old and new parts do not work together. Update the server and every Pi at the same time.

To move from a cloned install to a release install, follow [Move from a cloned install](docs/pi-operation.md#move-from-a-cloned-install). Then compare each `config.json` with its `config_structure.json`:

- `websocket.allow_duplicate_names` (server) is gone. Strips are told apart by ID, so equal names are allowed.
- `websocket.strip_id` (client) is new and optional.
- Check `api.allowed_origins` (server). Only a GUI on another web address needs an entry.
- If you run the GUI from a clone, set `server.port` in `GUI/config.json` to `5000` (the old template had `-1`).

What happens on a Pi:

- `saved_animation.json` is converted on the first start. A saved effect with values outside the new ranges is dropped, and the strip shows the default colour.
- With the schedule enabled, the Pi applies the last past schedule time on its first start. The strip can turn on or off at once.

The Android app ID is now `io.github.letsgaming.ledcontroller`. Android treats it as a new app. Remove the old one.

The Android build is untested and probably blocked: the app is served with the `https` scheme, and the API uses `http`.

## Development

To work on the code, run it from a clone. This needs Node 24 for the GUI. Clone on the server, on every Pi and on the machine that builds the GUI:

```bash
git clone https://github.com/LetsGaming/LED-Controller-Websocket.git
cd LED-Controller-Websocket
```

All commands below start in this folder. Folder names are case sensitive on Linux.

### Server

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r Server/requirements.txt
cp Server/config_structure.json Server/config.json
```

On Windows PowerShell, use `python -m venv .venv` and `.venv\Scripts\Activate.ps1`.

`Server/config.json`:

| Key | Default | Meaning |
|---|---|---|
| `api.port` | `5000` | HTTP API port |
| `api.allowed_origins` | none | web addresses of the GUI that browsers may call the API from |
| `websocket.port` | `8888` | strip hub port |

An origin is scheme, host and port, exactly as the browser shows the GUI, without a path. The template lists none. To develop the GUI with its dev server, add `http://localhost:5173`. Example:

```json
"allowed_origins": ["http://localhost:5173", "http://192.168.2.10:5173"]
```

Replace `192.168.2.10` with the LAN address of the machine that serves the GUI. Then start the server:

```bash
cd Server
python app.py
```

Both ports listen on all interfaces. Open them in the firewall of the server.

### Clients (on each Raspberry Pi)

```bash
python3 -m venv .venv
.venv/bin/pip install -r Client/requirements.txt
cp Client/config_structure.json Client/config.json
```

Edit `Client/config.json`. All keys are explained in [Client settings](Client/readme.md). At least set:

- `websocket.server_address`: LAN address of the server (not `localhost`)
- `websocket.server_port`: the same value as `websocket.port` of the server
- `strip.LED_COUNT` and `strip.LED_PIN`: your strip
- `sunset_provider`: your time zone and times, or `"disable_provider": true`

Start the client. The LED driver needs root, and root must use the Python of the venv:

```bash
cd Client
sudo ../.venv/bin/python main.py --name "Living room"
```

`--name` is optional. Without it the strip shows the host name of the Pi.

### GUI

```bash
cd GUI
cp config_structure.json config.json
npm ci
npm run dev
```

Open <http://localhost:5173>.

`GUI/config.json`:

| Key | Default in the template | Meaning |
|---|---|---|
| `server.baseUrl` | `http://localhost` | scheme and address of the server, without port |
| `server.port` | `5000` | API port; `0` or a negative value adds no port to the URL |

To open the GUI from a phone or a second machine:

1. Set `server.baseUrl` to the LAN address of the server, for example `http://192.168.2.10`. `localhost` would point at the phone.
2. Start the GUI with `npm run dev -- --host`.
3. Add the GUI address (for example `http://192.168.2.10:5173`) to `api.allowed_origins` and restart the server.

For a static build, run `npm run build` and serve `GUI/dist` with any web server. The build contains the values of `config.json`, so build again after a change. Add the address of that web server to `allowed_origins`.

## Contributing

We welcome contributions! If you find any issues or have suggestions for improvements, please open an issue or create a pull request.

## License

This project is licensed under the [MIT License](LICENSE.md). Feel free to use, modify, and distribute it as per the terms of the license.
