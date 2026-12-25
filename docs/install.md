# Install

How to install the server and the strip clients from a release. For the short version, see the [README](../README.md#quick-start).

The installer downloads the latest [release](https://github.com/LetsGaming/LED-Controller-Websocket/releases) and checks its checksums. To run the code from a clone instead, see [Development](development.md). The client has not yet run on a real LED strip. CI installs it on a machine without LED hardware and does not start it.

## Requirements

- Python 3.11 or newer on the server and on every Pi, with `python3-venv` and `curl`. On a Raspberry Pi this means Raspberry Pi OS Bookworm or newer: Bullseye has Python 3.9, and the installer stops with a message. CI tests Python 3.11. Python 3.13 (Trixie) is untested with this project's pinned LED driver.
- Linux with systemd on the server and on every Pi
- Internet access during the install and each update: the installer downloads the release from GitHub and the Python packages with pip
- Root access (`sudo`). The installer creates `/opt/led-controller`, a systemd unit and, for the server, the user `led`.
- A Raspberry Pi with a WS281x strip. The pinned `rpi_ws281x` 5.0.0 does not support the Raspberry Pi 5.

## Server

```bash
curl -fLO https://github.com/LetsGaming/LED-Controller-Websocket/releases/latest/download/install.sh
sudo bash install.sh server
```

The installer enables the service and does not start it. Edit the settings ([Server settings](../Server/README.md)), then start:

```bash
sudo nano /opt/led-controller/server/config.json
sudo systemctl start led-server
```

Open `http://<server>:5000` (the port is `api.port`). The server serves the GUI itself. The GUI needs no configuration and no `allowed_origins` entry. Open the API port and the hub port (`websocket.port`, default 8888) in the firewall of the server. The Pis only connect out to the hub and need no open port.

## Strip client (on each Raspberry Pi)

Wire the strip first ([Wiring](wiring.md)). Then run one command:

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
| `--no-schedule` | turn the sunset schedule off (`sunset_provider.disable_provider`). No effect after a schedule change in the web app or Home Assistant: turn it off there | none |
| `--reboot` | reboot at the end if the boot settings changed in this run, or if the audio module is still loaded | none |
| `--no-system` | do not use apt and do not change the boot settings | none |
| `--no-service` | do not touch systemd, unit files, users or file owners. Cannot be used with `--name` | none |
| `--version vX.Y.Z` | install this release instead of the latest | a release tag |

Run `bash install.sh --help` for the same list. The options write to `config.json` and keep every other key. A wrong value stops the installer before it changes anything.

Questions:

- The installer asks only on a first install, and only for a value you did not give: the server address, the number of LEDs and the strip name. It never asks for the port or the pin.
- It reads the answers from the terminal (`/dev/tty`), also when you pipe the script from `curl`. If no terminal can be read, it asks nothing and uses the template values.
- An empty answer keeps the template value. For the server address, the installer asks once more first. If you keep the template address, it warns you. Then the service is not started until you set the address in `config.json`.
- The strip name is optional. Without a name the strip shows the host name of the Pi. The client reads `--name`, then the variable `LED_NAME`, then the host name. The installer sets `LED_NAME` in a systemd drop-in.

What the installer does to the Pi (not tested on hardware, see [Wiring](wiring.md)):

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

To remove the software as well, see [Remove the software](pi-operation.md#remove-the-software).

`--no-system` and `--no-service` skip the system step. `led-update` never changes the boot settings, packages or the strip name. It also does not accept the client options.

To set up by hand, see [Manual setup](../Client/readme.md#manual-setup). If the client does not start, see [Troubleshooting](../Client/readme.md#troubleshooting).

If an install from before this change has the file `/etc/systemd/system/led-client.service.d/10-name.conf` with a line `ExecStart=`, remove it. That file copies the start command, so later releases cannot change it. Delete the file and run the command again with `--name`. The new drop-in sets only `LED_NAME`.

## Update

```bash
sudo led-update
```

Update the server and every Pi to the same version. Versions, rollback, file locations and service changes: [Raspberry Pi and service operation](pi-operation.md).

## Security: local network only

Use this project on a trusted LAN only. Never forward port 5000 or 8888 to the internet.

- There is no authentication, no encryption and no rate limit. Each device on the network can control every strip.
- By default the server does not check the `Host` header. A hostile web page that you open in a browser on your network could then use DNS rebinding to control the lights. This default is an accepted risk: a check that is on would need the names of each install.
- To close that gap, list every name and address under which you open the GUI in `api.allowed_hosts` of the [server config](../Server/README.md#configuration), for example `["192.168.2.10", "pi.local"]`, and restart the server. A request under any other name gets `403 forbidden_host`. If the GUI then answers 403, the name in your address bar is missing from the list. This does not add a login: each device on the network can still control every strip.
- `allowed_origins` limits which web pages may call the API from a browser (CORS). It is not access control.
- The hub refuses WebSocket connections that send an `Origin` header, so a web page cannot register as a strip. Any other program on the network can.
