# Install

The installer downloads the latest [release](https://github.com/LetsGaming/LED-Controller-Websocket/releases), checks its checksums and sets up a systemd service. To run the code from a clone instead, see [Development](development.md).

## What you need

- Linux with systemd on the server and on every Pi
- Python 3.11 or newer with `python3-venv`, and `curl` (on a Pi that means Raspberry Pi OS Bookworm or newer, because Bullseye only has Python 3.9). On Debian and Raspberry Pi OS: `sudo apt install python3-venv`. A strip install adds it by itself, a server install stops without it
- Root access (`sudo`)
- Internet during install and updates, for GitHub and the Python packages
- For each strip a Raspberry Pi Zero W, Zero 2 W, 3 or 4. The Pi 5 does not work with the LED driver this project uses.

## Server

```bash
curl -fLO https://github.com/LetsGaming/LED-Controller-Websocket/releases/latest/download/install.sh
sudo bash install.sh server
sudo systemctl start led-server
```

The installer installs into `/opt/led-controller/server`, creates the user `led`, creates the strip key and enables the service without starting it. At the end it prints the command for your strips.

The web app is at `http://<server>:5000`. Open the ports 5000 (web) and 8888 (strips) in the firewall of the server. The Pis only connect out, so they need no open port.

## Add a strip

Wire it first ([Wiring](wiring.md)). Then run the command the server printed on the strip Pi:

```bash
curl -fsSL https://github.com/LetsGaming/LED-Controller-Websocket/releases/latest/download/install.sh | sudo bash -s -- client --server 192.168.2.10 --key <key> --reboot
```

The server prints the command without `--reboot`. A fresh Pi needs one reboot (because of the audio change below), so add it, or run `sudo reboot` yourself.

On the first install the installer asks for what you did not give: the server address, the number of LEDs and a name. Press Enter to keep the default.

The server address the command holds is the IP of the server at that moment. If you use a host name like `pi-server.local`, replace it.

### The strip key

A strip is only accepted if it sends the key of your server. That way not every device on the network can pose as a strip and fill up Home Assistant.

- Show the command with the key: `sudo led-update --strip-command` (on the server)
- Give an existing strip the key: run that command on its Pi. It updates the strip, stores the key and sets the server address (and port, if not 8888) from the command. All other settings stay.
- A strip without the right key is refused. The server log says so, the strip log says what to run, and the web app shows how many were refused.
- Turn the check off: set `"key": ""` under `websocket` in the server config and restart. Updates don't turn it back on.

### Options

| Option | What it does | Allowed |
|---|---|---|
| `--server HOST` | server address | host name, IPv4, or IPv6 in brackets like `[::1]` |
| `--server-port N` | strip port of the server | 1 to 65535 |
| `--key KEY` | strip key | 8 to 128 letters, digits, `-` or `_` |
| `--leds N` | number of LEDs | 1 to 10000 |
| `--pin N` | GPIO pin of the data line | 0 to 40 |
| `--name NAME` | name shown in the app | 1 to 128 characters |
| `--no-schedule` | turn the schedule off | |
| `--reboot` | reboot at the end if needed | |
| `--no-system` | don't use apt and don't touch boot settings | |
| `--no-service` | don't touch systemd, users or file owners (not with `--name`) | |
| `--version vX.Y.Z` | install this release | a release tag |

A wrong value stops the installer before it changes anything. `bash install.sh --help` shows the same list.

You can run the client command again at any time to change a setting. It only replaces the values you give and asks nothing. It restarts a running client if you give `--key` or if it installs another version. Otherwise restart it yourself: `sudo systemctl restart led-client`. After you set `--no-schedule`, a schedule that you changed in the web app still wins, so turn it off there.

### What the installer changes on a strip Pi

1. It installs into `/opt/led-controller/client` and enables the service `led-client`.
2. It installs `python3-venv`, `build-essential` and `python3-dev` with apt, but only if creating the environment or pip fails without them.
3. It turns the onboard audio off, because audio blocks GPIO 18. It sets `dtparam=audio=off` in the boot config (`/boot/firmware/config.txt`, older systems `/boot/config.txt`), keeps the original as `config.txt.led-backup` and adds `blacklist snd_bcm2835` to `/etc/modprobe.d/snd-blacklist.conf`. HDMI and USB audio still work.
4. It starts the service and checks that it stays up for 15 seconds. Without a server address it leaves the service stopped.

If the boot settings changed or the audio module is still loaded, the service starts after a reboot (`--reboot` does it right away, if a server address is known). If a boot step fails, the installer says what to do by hand and does not reboot.

### Without changing the system

With `--no-system` install the packages yourself first:

```bash
sudo apt install python3-venv build-essential python3-dev
curl -fLO https://github.com/LetsGaming/LED-Controller-Websocket/releases/latest/download/install.sh
sudo bash install.sh client --no-system
sudo nano /opt/led-controller/client/config.json
```

Then turn the audio off yourself (step 3 above), reboot and check `sudo systemctl status led-client`. The settings are explained in [Configuration](configuration.md#strip).

## Remove the software

There is no uninstall command. These commands remove what the installer put on the machine (I have not run them on hardware):

```bash
sudo systemctl disable --now led-client led-server
sudo rm -f /etc/systemd/system/led-client.service /etc/systemd/system/led-server.service
sudo rm -rf /etc/systemd/system/led-client.service.d
sudo systemctl daemon-reload
sudo rm -f /usr/local/bin/led-update
sudo rm -rf /opt/led-controller
sudo userdel led
```

Copy what you want to keep first, because `/opt/led-controller` holds your settings (on the server with the MQTT password and the strip key). A machine with only one part complains about the other unit, which is fine. The user `led` only exists on a server.

To undo the boot changes on a strip Pi:

```bash
sudo cp /boot/firmware/config.txt.led-backup /boot/firmware/config.txt
sudo rm /etc/modprobe.d/snd-blacklist.conf
sudo reboot
```

Only delete `snd-blacklist.conf` if it holds nothing else.

## Security

Use this on your home network only.

- The web app and the API have no login. Everyone on the network can control every strip.
- Nothing is encrypted, the strip key included. It keeps out devices that guess or misbehave, not someone who records your network traffic.
- The server limits strips: 64 at once, 8 from one address, and 64 published to Home Assistant until you remove one.
- A web page you open in your browser could reach the server over DNS rebinding, because the `Host` header is not checked by default. To close that, list the names you use in `api.allowed_hosts` ([Configuration](configuration.md#server)).
- `api.allowed_origins` only says which web pages may call the API from a browser. It is not access control.
- Browsers can't register as a strip, because the server refuses connections with an `Origin` header.
