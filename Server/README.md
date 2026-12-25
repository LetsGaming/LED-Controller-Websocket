# Server

A Flask HTTP API for the GUI, and a WebSocket hub that the Raspberry Pi clients connect to.

Requires Python 3.11 or newer. Installation is in the [Install guide](../docs/install.md). Read its security section first: the server has no authentication.

## Run

A release install runs as the systemd service `led-server` and serves the GUI at `http://<server>:<port>`. The port is `api.port`. Its settings are in `/opt/led-controller/server/config.json`. Restart after a change:

```bash
sudo systemctl restart led-server
```

## Development

From the repository root of a clone, with the venv active:

```bash
pip install -r Server/requirements.txt
cd Server
python app.py
```

A clone has no built GUI in `Server/web`, so start the GUI separately ([Development](../docs/development.md#gui)).

## Configuration

The installer creates `config.json` from `config_structure.json`. In a clone, copy it yourself in this folder. The server reads it at startup.

| Key | Default | Meaning |
|---|---|---|
| `api.port` | `5000` | HTTP API port, all interfaces |
| `api.allowed_origins` | `[]` | browser origins that may call the API, for example `http://localhost:5173`. An entry with regular expression characters is read as a pattern |
| `api.allowed_hosts` | `[]` | names and addresses under which browsers may reach the server, without the port, for example `["192.168.2.10", "pi.local"]`. Empty turns the check off. See [Security](../docs/install.md#security-local-network-only) |
| `websocket.port` | `8888` | strip hub port, all interfaces. At most 64 strips connect at the same time, and at most 8 from one address |
| `mqtt.host` | `""` | address of the MQTT broker for [Home Assistant](../docs/home-assistant.md). Empty turns MQTT off |
| `mqtt.port` | `1883` | broker port, no TLS |
| `mqtt.username` | `""` | broker login. Empty connects without a login |
| `mqtt.password` | `""` | broker password |
| `mqtt.base_topic` | `ledctl` | first part of the strip topics. Different for each server on one broker |
| `mqtt.discovery_prefix` | `homeassistant` | discovery prefix of Home Assistant |

Without `config.json`, or with an invalid value, the server logs a warning and uses the default. With the default `allowed_origins`, a browser GUI on another origin cannot call the API. The GUI that the server serves needs no entry. The `config_structure.json` that the installer copies has an empty list. Add `http://localhost:5173` only to develop the GUI.

A topic value must not be empty, contain `+` or `#`, or start or end with `/`.

A release install with services keeps `config.json` as `root:led` with mode `640`, because it can contain the broker password.

## API

See [docs/api.md](../docs/api.md).

## Strips

Each client connects to the hub and reports its ID, name and state. The list holds connected strips only. A client that vanishes without closing leaves the list after the WebSocket keepalive fails (about 40 seconds). A second connection with the same ID replaces the first.

## Logs

`logs/info.log` and `logs/error.log` in the server folder (10 MB each, 5 backups), and the console.
