# Raspberry Pi and service operation

How to run the client and the server at boot with systemd. There is no installer.

The unit files in [`deploy`](../deploy) expect the repository in `/opt/LED-Controller-Websocket` with a venv in `.venv`. If you use another path, change `WorkingDirectory` and `ExecStart`.

## Prepare the folder

```bash
sudo git clone https://github.com/LetsGaming/LED-Controller-Websocket.git /opt/LED-Controller-Websocket
sudo chown -R "$USER": /opt/LED-Controller-Websocket
cd /opt/LED-Controller-Websocket
python3 -m venv .venv
```

## Client service (on each Pi)

```bash
.venv/bin/pip install -r Client/requirements.txt
cp Client/config_structure.json Client/config.json
nano Client/config.json
sudo cp deploy/led-client.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now led-client
```

If pip finds no ready `rpi_ws281x` package, it compiles it. Then first run `sudo apt install build-essential python3-dev`.

The client runs as root, because the LED driver needs it. The strip shows the host name of the Pi. For another name, add `--name "Living room"` to `ExecStart`.

## Server service

The server does not need root. The unit runs it as the user `led`, which must be able to write the log folder:

```bash
.venv/bin/pip install -r Server/requirements.txt
cp Server/config_structure.json Server/config.json
nano Server/config.json
sudo useradd --system --no-create-home led
sudo install -d -o led -g led Server/logs
sudo chown -R led:led Server/logs
sudo cp deploy/led-server.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now led-server
```

If the server and a client run on the same Pi, both can use this one folder and venv.

## Status and logs

```bash
systemctl status led-client
journalctl -u led-client -f
```

Use `led-server` for the server.

| What | Where |
|---|---|
| Client logs | `Client/logs/info.log`, `Client/logs/error.log` |
| Server logs | `Server/logs/info.log`, `Server/logs/error.log` |
| Strip state | `Client/saved_animation.json` |

A restart restores the saved state. Delete `saved_animation.json` while the service is stopped to start fresh.

## Update

Update the server, the GUI and every Pi together.

```bash
cd /opt/LED-Controller-Websocket
git pull
.venv/bin/pip install -r Client/requirements.txt
sudo systemctl restart led-client
```

On the server, use `Server/requirements.txt` and `led-server`. Coming from the old version, read the upgrade section of the [README](../README.md) first.
