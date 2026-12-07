# LED Controller

Control WS281x LED strips on Raspberry Pis from a web GUI on your local network.

| Folder | Part | Runs on |
|---|---|---|
| `Server` | HTTP API (port 5000) and strip hub (WebSocket, port 8888) | any machine on the LAN |
| `Client` | drives one LED strip and connects to the hub | each Raspberry Pi |
| `GUI` | Ionic Vue web app that calls the HTTP API | built or served on any machine |

More: [HTTP API](docs/api.md), [Raspberry Pi and service operation](docs/pi-operation.md), [Server settings](Server/README.md), [Client settings](Client/readme.md).

## Security: local deployment only

Use this project on a trusted LAN only. Never forward port 5000 or 8888 to the internet.

- There is no authentication, no encryption and no rate limit. Each device on the network can control every strip.
- The server does not check the `Host` header. A hostile web page that you open in a browser on your network could use DNS rebinding to control the lights.
- `allowed_origins` limits which web pages may call the API from a browser (CORS). It is not access control.
- The hub refuses WebSocket connections that send an `Origin` header, so a web page cannot register as a strip. Any other program on the network can.

## Requirements

- Python 3.11 or newer on the server and on every Pi
- Node 24 for the GUI
- A Raspberry Pi with a WS281x strip. The pinned `rpi_ws281x` 5.0.0 does not support the Raspberry Pi 5.

## Setup

Clone on the server, on every Pi and on the machine that builds the GUI:

```bash
git clone https://github.com/LetsGaming/LED-Controller-Websocket.git
cd LED-Controller-Websocket
```

All commands below start in this folder. Folder names are case sensitive on Linux.

### 1. Server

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

An origin is scheme, host and port, exactly as the browser shows the GUI, without a path. The template allows the GUI development server on the same machine (`http://localhost:5173`). Replace the other entries, for example:

```json
"allowed_origins": ["http://localhost:5173", "http://192.168.2.10:5173"]
```

Replace `192.168.2.10` with the LAN address of the machine that serves the GUI. Then start the server:

```bash
cd Server
python app.py
```

Both ports listen on all interfaces. Open them in the firewall of the server.

### 2. Clients (on each Raspberry Pi)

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

### 3. GUI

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

## Upgrade from the old version

The protocol and the HTTP API changed. Old and new parts do not work together.

1. Update the server, the GUI and every Pi at the same time.
2. Make sure that the server and every Pi have Python 3.11 or newer. Create the venvs again if not.
3. Install the dependencies again (`pip install -r ...`, `npm ci`).
4. Compare each `config.json` with its `config_structure.json`:
   - `websocket.allow_duplicate_names` (server) is gone. Strips are told apart by ID, so equal names are allowed.
   - `websocket.strip_id` (client) is new and optional.
   - Set `server.port` in `GUI/config.json` to `5000` (the old template had `-1`).
   - Check `api.allowed_origins` (server).

What happens on a Pi:

- `Client/saved_animation.json` is converted on the first start. A saved effect with values outside the new ranges is dropped, and the strip shows the default colour.
- With the schedule enabled, the Pi applies the last past schedule time on its first start. The strip can turn on or off at once.

The Android app ID is now `io.github.letsgaming.ledcontroller`. Android treats it as a new app. Remove the old one.

The Android build is untested and probably blocked: the app is served with the `https` scheme, and the API uses `http`.

## Contributing

We welcome contributions! If you find any issues or have suggestions for improvements, please open an issue or create a pull request.

## License

This project is licensed under the [MIT License](LICENSE.md). Feel free to use, modify, and distribute it as per the terms of the license.
