# Server

A Flask HTTP API for the GUI, and a WebSocket hub that the Raspberry Pi clients connect to.

Requires Python 3.11 or newer. Setup is in the [root README](../README.md). Read its security section first: the server has no authentication.

## Run

From the repository root, with the venv active:

```bash
pip install -r Server/requirements.txt
cd Server
python app.py
```

## Configuration

Copy `config_structure.json` to `config.json` in this folder. The server reads it at startup.

| Key | Default | Meaning |
|---|---|---|
| `api.port` | `5000` | HTTP API port, all interfaces |
| `api.allowed_origins` | `[]` | browser origins that may call the API, for example `http://localhost:5173`. An entry with regular expression characters is read as a pattern |
| `websocket.port` | `8888` | strip hub port, all interfaces |

Without `config.json`, or with an invalid value, the server logs a warning and uses the default. With the default `allowed_origins`, a browser GUI on another origin cannot call the API.

## API

See [docs/api.md](../docs/api.md).

## Strips

Each client connects to the hub and reports its ID, name and state. The list holds connected strips only. A client that vanishes without closing leaves the list after the WebSocket keepalive fails (about 40 seconds). A second connection with the same ID replaces the first.

## Logs

`logs/info.log` and `logs/error.log` in this folder (10 MB each, 5 backups), and the console.
