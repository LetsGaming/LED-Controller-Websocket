"""The server with simulated strips, to work on the web app without hardware.

Usage, from the repository root: python tests/sim/strips.py [port]
It serves GUI/dist when the web app is built. The API allows the dev server of the web app.
"""
import asyncio
import json
import logging
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Server"))

from websockets.asyncio.client import connect  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

from app import create_app  # noqa: E402
from service.strip_service import StripService  # noqa: E402
from websocket.strip_hub import PROTOCOL, StripHub  # noqa: E402

DEV_ORIGIN = "http://localhost:5173"
SCHEDULE = {"enabled": True, "on_at_sunset": True, "on_time": "", "sunset_offset": -15, "off_time": "23:30"}
# One strip of each look: a plain color, an effect with a long name, and one that is off.
STRIPS = (
    ("sim-living", "Living room", {
        "on": True, "brightness": 200, "rgb_color": [255, 147, 41], "effect": None,
        "params": {"red": 255, "green": 147, "blue": 41}, "power": {"watts": 2.4, "energy_wh": 153.2},
        "schedule": dict(SCHEDULE),
    }),
    ("sim-desk", "Desk shelf behind the monitor in the upstairs office", {
        "on": True, "brightness": 120, "rgb_color": None, "effect": "rainbow_cycle", "params": {"speed": 50},
        "power": {"watts": 1.9, "energy_wh": 20.0}, "schedule": dict(SCHEDULE, enabled=False),
    }),
    ("sim-shelf", "Shelf", {
        "on": False, "brightness": 255, "rgb_color": [0, 0, 255], "effect": None,
        "params": {"red": 0, "green": 0, "blue": 255}, "power": {"watts": 1.2, "energy_wh": 3.0},
    }),
)


def apply(state: dict, command: str, args: dict) -> None:
    """Changes the state as a strip would, as far as the web app can see it."""
    if command == "set_power":
        state["on"] = args["on"]
    elif command == "set_brightness":
        state["brightness"], state["on"] = args["brightness"], True
    elif command == "start_effect":
        effect, params = args["effect"], args.get("params") or {}
        state["on"] = True
        state["effect"] = None if effect in ("white", "custom_color") else effect
        state["params"] = dict(params)
        if "red" in params:
            state["rgb_color"] = [params["red"], params["green"], params["blue"]]
        state["brightness"] = args.get("brightness", state["brightness"])
    elif command == "set_schedule" and "schedule" in state:
        state["schedule"].update(args)


async def run_strip(port: int, strip_id: str, name: str, state: dict) -> None:
    async with connect(f"ws://127.0.0.1:{port}", proxy=None) as socket:
        hello = {"type": "hello", "protocol": PROTOCOL, "id": strip_id, "name": name, "state": state}
        await socket.send(json.dumps(hello))
        async for raw in socket:
            message = json.loads(raw)
            apply(state, message["command"], message["args"])
            result = {"type": "result", "request_id": message["request_id"], "ok": True, "error": None}
            await socket.send(json.dumps(result | {"state": state}))


async def run_strips(port: int) -> None:
    await asyncio.gather(*(run_strip(port, *strip) for strip in STRIPS))


def main() -> None:
    # One line per request would bury the findings of the accessibility check.
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    hub = StripHub()
    hub_port = hub.start(0, "127.0.0.1")
    threading.Thread(target=lambda: asyncio.run(run_strips(hub_port)), daemon=True).start()
    app = create_app(StripService(hub), [DEV_ORIGIN], str(ROOT / "GUI" / "dist"))
    api = make_server("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 5000, app, threaded=True)
    print(f"ready on port {api.server_port}", flush=True)
    api.serve_forever()


if __name__ == "__main__":
    main()
