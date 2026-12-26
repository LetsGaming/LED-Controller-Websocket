# Development

You need Python 3.11 or newer and, for the web app, Node 24.

```bash
git clone https://github.com/LetsGaming/LED-Controller-Websocket.git
cd LED-Controller-Websocket
python3 -m venv .venv
. .venv/bin/activate
```

On Windows PowerShell activate with `.venv\Scripts\Activate.ps1`. All commands below start in this folder, and folder names are case sensitive on Linux.

## Scope first

The web app controls strips, and its only automation is the basic on and off schedule. That stays that way. Everything else belongs in Home Assistant, so don't add rules, scenes or triggers to the app, the server or the strip. If Home Assistant can't do something because the integration lacks it, extend the integration. Pull requests that rebuild Home Assistant features get closed.

## Server

```bash
pip install -r Server/requirements.txt
cp Server/config_structure.json Server/config.json
cd Server && python app.py
```

Without a `websocket.key` every strip is accepted (the server logs a warning). Settings are in [Configuration](configuration.md#server).

## Strip

On a Pi with a strip:

```bash
.venv/bin/pip install -r Client/requirements.txt
cp Client/config_structure.json Client/config.json
cd Client && sudo ../.venv/bin/python main.py --name "Living room"
```

Set at least `websocket.server_address` (not `localhost`), `websocket.server_port`, `websocket.key` if the server has one, `strip.LED_COUNT` and your time zone. The LED driver needs root, and root has to use the Python of the venv.

## Web app

```bash
cd GUI
cp config_structure.json config.json
npm ci
npm run dev
```

Open <http://localhost:5173> and add that address to `api.allowed_origins` of the server.

`GUI/config.json` has `server.baseUrl` (server address without port) and `server.port` (`0` adds no port). To use it from a phone, set `baseUrl` to the LAN address of the server, start with `npm run dev -- --host` and add the dev address to `allowed_origins`. `npm run build` writes these values into `GUI/dist`, so build again after a change.

No strip at hand? `python tests/sim/strips.py` serves the built app on port 5000 with three simulated strips. The design rules are in [design-system.md](design-system.md).

## Checks

CI runs these, run them before a pull request:

```bash
pip install -r Server/requirements.txt -r requirements-dev.txt websockets pytz requests
ruff check .
pytest Client/tests
pytest Server/tests
pytest tests/e2e
cd GUI && npm run lint && npm run test:unit && npm run build && npm run check:a11y
```

The strip tests use a fake LED driver from `tests/fakes`. Three server tests need the `mosquitto` broker and are skipped without it. `check:a11y` measures contrast, target sizes, overflow, headings and focus in a real browser (`npx playwright install chromium`, or `A11Y_CHANNEL=msedge` to use Edge). `deploy/test-install.sh` and `deploy/test-build.sh` need Linux.

## Releases

1. Add a section for the new version to `CHANGELOG.md` (it becomes the release notes).
2. Push a tag `vX.Y.Z` on main.

CI runs first. A tag with a suffix like `v3.1.0-rc.1` becomes a pre-release. Versions only go up, because a later patch on an older line would become "latest" and downgrade machines. If publishing fails, delete a partial release of that tag and run the failed job again. A manual run of the Release workflow is a trial that publishes nothing.
