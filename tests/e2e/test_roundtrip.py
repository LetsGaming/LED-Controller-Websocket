def test_brightness_and_id_survive_a_client_restart(stack):
    strip_id = stack.strip()["id"]
    reply = stack.hub.send(strip_id, "set_brightness", {"brightness": 100})
    assert (reply["state"]["on"], reply["state"]["brightness"]) == (True, 100)

    stack.restart_client()

    strip = stack.strip()
    assert (strip["id"], strip["name"]) == (strip_id, "e2e")
    assert (strip["state"]["on"], strip["state"]["brightness"]) == (True, 100)
