import json
import sys
import time

import pytest


def test_commands_over_http_and_state_survives_a_client_restart(stack):
    [strip] = stack.request("GET", "/led/strips")["data"]
    assert strip["name"] == "e2e"
    path = f"/led/strips/{strip['id']}"

    state = stack.request("POST", f"{path}/power", {"on": False})["data"]["state"]
    assert state["on"] is False

    state = stack.request("POST", f"{path}/brightness", {"brightness": 100})["data"]["state"]
    assert state["brightness"] == 100

    state = stack.request("POST", f"{path}/effect", {"effect": "blink", "params": {"red": 1}})["data"]["state"]
    assert (state["on"], state["effect"], state["params"]["red"]) == (True, "blink", 1)

    stack.request("POST", f"{path}/effect", {"effect": "rainbow_cycle"})
    state = stack.request("POST", f"{path}/effect", {"effect": "blink"})["data"]["state"]
    assert (state["effect"], state["params"]["red"]) == ("blink", 1)

    [result] = stack.request("POST", "/led/all/set_brightness", {"brightness": 42})["results"]
    assert result == {"id": strip["id"], "name": "e2e", "ok": True, "error": None}
    before = stack.request("GET", path)["data"]
    assert before["state"]["brightness"] == 42

    stack.restart_client()

    after = stack.request("GET", path)["data"]
    # Live readings, which depend on the moment of the sample.
    assert after["state"].pop("power").keys() == before["state"].pop("power").keys()
    assert after == before


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends the process without a signal")
def test_sigterm_saves_the_counted_energy(stack):
    [strip] = stack.request("GET", "/led/strips")["data"]
    stack.request("POST", f"/led/strips/{strip['id']}/power", {"on": True})
    state_file = stack.client_dir / "saved_animation.json"
    before = json.loads(state_file.read_text())["energy_wh"]
    time.sleep(1.5)
    assert stack.terminate_client() == 0
    assert json.loads(state_file.read_text())["energy_wh"] > before + 1
