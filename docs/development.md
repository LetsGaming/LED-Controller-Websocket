# Development

To work on the code, run it from a clone. This needs Node 24 for the GUI. Clone on the server, on every Pi and on the machine that builds the GUI:

```bash
git clone https://github.com/LetsGaming/LED-Controller-Websocket.git
cd LED-Controller-Websocket
```

All commands below start in this folder. Folder names are case sensitive on Linux.

## Scope

Read this before you add a feature. The web GUI controls strips, and its only automation is the basic on and off schedule. That scope is final.

All other automation belongs in Home Assistant. Do not add scheduling, rules, scenes or triggers to the GUI, the server or the client. If an automation cannot be built in HA because the integration lacks something, extend the integration so that HA can do it. Pull requests that duplicate HA functionality are closed.

## Server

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

## Clients (on each Raspberry Pi)

```bash
python3 -m venv .venv
.venv/bin/pip install -r Client/requirements.txt
cp Client/config_structure.json Client/config.json
```

Edit `Client/config.json`. All keys are explained in [Client settings](../Client/readme.md). At least set:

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

## GUI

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

## Checks

CI runs these. Run them before you open a pull request:

```bash
pip install -r requirements-dev.txt websockets pytz requests
ruff check .
pytest Client/tests
pytest Server/tests
pytest tests/e2e
cd GUI && npm run lint && npm run test:unit && npm run build
```

`npm run check:a11y` measures the built web app in a real browser: contrast, target sizes, overflow, headings, focus and layout, on every screen, at four sizes and in both themes. It needs `npm run build` first and a browser: `npx playwright install chromium`, or set `A11Y_CHANNEL=msedge` to use an installed Edge.

To work on the web app without a strip, run `python tests/sim/strips.py` from the repository root. It starts the server on port 5000 with three simulated strips.

The client tests use a fake LED driver from `tests/fakes`, so they need no hardware. Three server tests need the `mosquitto` broker and are skipped without it. `deploy/test-install.sh` and `deploy/test-build.sh` need Linux.

For a static build, run `npm run build` and serve `GUI/dist` with any web server. The build contains the values of `config.json`, so build again after a change. Add the address of that web server to `allowed_origins`.
