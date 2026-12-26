import json
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.frames import Frame, Opcode
from websockets.sync.client import connect

from websocket import strip_hub
from websocket.strip_hub import StripError, StripHub, StripTimeout, UnknownStrip

WAIT = 3.0


def state(**changes):
    return {"on": True, "brightness": 128, "rgb_color": [255, 147, 41], "effect": None, "params": {}} | changes


def hello(strip_id="a", name="desk", **changes):
    return {"type": "hello", "protocol": 2, "id": strip_id, "name": name, "state": state()} | changes


def wait_until(condition):
    deadline = time.monotonic() + WAIT
    while not condition():
        assert time.monotonic() < deadline, "condition not met in time"
        time.sleep(0.005)


class FakeStrip:
    def __init__(self, port):
        self.socket = connect(f"ws://127.0.0.1:{port}", open_timeout=WAIT, close_timeout=WAIT, legacy=True)

    def say(self, message):
        self.socket.send(message if isinstance(message, str) else json.dumps(message))

    def command(self):
        return json.loads(self.socket.recv(timeout=WAIT))

    def answer(self, command, error=None, **changes):
        self.say({"type": "result", "request_id": command["request_id"], "ok": error is None,
                  "error": error, "state": state(**changes)})

    def close_code(self):
        with pytest.raises(ConnectionClosed):
            self.socket.recv(timeout=WAIT)
        return self.socket.close_code, self.socket.close_reason


@pytest.fixture
def hub():
    hub = StripHub()
    hub.port = hub.start(0, "127.0.0.1")
    yield hub
    hub.stop()


@pytest.fixture
def join(hub):
    clients = []

    def join(strip_id="a", name="desk"):
        client = FakeStrip(hub.port)
        clients.append(client)
        client.say(hello(strip_id, name))
        wait_until(lambda: (hub.get(strip_id) or {}).get("name") == name)
        return client

    yield join
    for client in clients:
        client.socket.close()


@pytest.fixture
def pool():
    with ThreadPoolExecutor() as pool:
        yield pool


def test_hello_lists_strip(hub, join):
    join()
    assert hub.strips() == [{"id": "a", "name": "desk", "state": state()}]
    assert hub.get("a") == hub.strips()[0]


def test_returned_strips_are_copies(hub, join):
    join()
    hub.strips()[0]["state"]["rgb_color"][0] = 0
    hub.get("a")["state"]["on"] = False
    assert hub.get("a")["state"] == state()


@pytest.mark.parametrize("first", [{"name": "desk"}, hello(protocol=1), "x", "[]"])
def test_missing_protocol_is_closed_with_1008(hub, first):
    client = FakeStrip(hub.port)
    client.say(first)
    assert client.close_code() == (1008, "protocol 2 required")
    assert hub.strips() == []


@pytest.mark.parametrize("changes", [{"id": "a/b"}, {"id": "."}, {"id": ".."}, {"id": ""}, {"id": 1}, {"name": None}, {"state": {"on": True}}])
def test_invalid_hello_is_closed(hub, changes):
    client = FakeStrip(hub.port)
    client.say(hello(**changes))
    assert client.close_code()[0] == 1008
    assert hub.strips() == []


def test_reconnect_same_id_replaces_and_survives_old_close(hub, join):
    first = join(name="old")
    second = join(name="new")
    first.close_code()
    first.socket.close()
    time.sleep(0.1)
    assert [strip["name"] for strip in hub.strips()] == ["new"]
    second.say({"type": "state", "state": state(brightness=7)})
    wait_until(lambda: hub.get("a")["state"]["brightness"] == 7)


def dead_strip(port):
    """A peer that sends a hello and then never reads or answers a close."""
    peer = socket.create_connection(("127.0.0.1", port), timeout=WAIT)
    peer.sendall((
        "GET / HTTP/1.1\r\n"
        "Host: hub\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        "\r\n"
    ).encode())
    assert b"101" in peer.recv(4096)
    peer.sendall(Frame(Opcode.TEXT, json.dumps(hello(name="old")).encode()).serialize(mask=True))
    return peer


def test_dead_but_open_socket_is_replaced_and_its_send_fails_at_once(hub, join, pool):
    with dead_strip(hub.port):
        wait_until(lambda: hub.get("a") is not None)
        pending = pool.submit(hub.send, "a", "set_power", {"on": True})
        time.sleep(0.1)
        client = join(name="new")
        with pytest.raises(StripError) as error:
            pending.result(timeout=1)
        assert error.value.code == "disconnected"
        assert [strip["name"] for strip in hub.strips()] == ["new"]
        sent = pool.submit(hub.send, "a", "set_power", {"on": True})
        client.answer(client.command())
        assert sent.result(timeout=WAIT)["name"] == "new"


def test_same_name_different_id_both_listed(hub, join):
    join("b", "desk")
    join("a", "desk")
    join("c", "attic")
    assert [strip["id"] for strip in hub.strips()] == ["c", "a", "b"]


def test_a_strip_over_the_limit_is_closed_and_a_known_strip_can_still_reconnect(hub, join, monkeypatch):
    monkeypatch.setattr(strip_hub, "MAX_STRIPS", 2)
    join("a")
    join("b")
    extra = FakeStrip(hub.port)
    extra.say(hello("c"))
    assert extra.close_code() == (1008, "too many strips")
    assert hub.get("c") is None
    join("b", "again")
    assert [strip["id"] for strip in hub.strips()] == ["b", "a"]


def test_one_address_cannot_take_all_places(hub, join, monkeypatch):
    monkeypatch.setattr(strip_hub, "MAX_STRIPS_PER_HOST", 1)
    join("a")
    extra = FakeStrip(hub.port)
    extra.say(hello("b"))
    assert extra.close_code() == (1008, "too many strips from this address")
    join("a", "again")
    assert [strip["id"] for strip in hub.strips()] == ["a"]


@pytest.fixture
def keyed():
    hub = StripHub(key="s3cret")
    hub.port = hub.start(0, "127.0.0.1")
    yield hub
    hub.stop()


@pytest.mark.parametrize("changes", [{}, {"key": ""}, {"key": "wrong"}, {"key": 5}, {"key": None}])
def test_a_strip_without_the_right_key_is_refused_and_counted(keyed, changes):
    strip = FakeStrip(keyed.port)
    strip.say(hello("a", **changes))
    assert strip.close_code() == (1008, "wrong or missing strip key")
    assert keyed.get("a") is None
    assert keyed.refused() == 1


def test_a_strip_with_the_key_connects_and_cannot_be_replaced_without_it(keyed):
    strip = FakeStrip(keyed.port)
    strip.say(hello("a", "desk", key="s3cret"))
    wait_until(lambda: keyed.get("a") is not None)
    other = FakeStrip(keyed.port)
    other.say(hello("a", "intruder"))
    assert other.close_code() == (1008, "wrong or missing strip key")
    assert keyed.get("a")["name"] == "desk"
    strip.socket.close()


def test_the_key_is_not_logged(keyed, caplog):
    strip = FakeStrip(keyed.port)
    strip.say(hello("a", key="not-the-s3cret"))
    strip.close_code()
    assert "s3cret" not in caplog.text
    assert "strip key" in caplog.text


def test_a_refusal_is_forgotten_after_a_minute(keyed, monkeypatch):
    strip = FakeStrip(keyed.port)
    strip.say(hello("a"))
    strip.close_code()
    later = time.monotonic() + 61
    monkeypatch.setattr(time, "monotonic", lambda: later)
    assert keyed.refused() == 0


def test_without_a_configured_key_every_strip_connects(hub, join):
    join("a")
    assert hub.refused() == 0


def test_parallel_sends_get_their_own_reply(hub, join, pool):
    client = join()
    sends = {value: pool.submit(hub.send, "a", "set_brightness", {"brightness": value}) for value in (10, 20)}
    commands = [client.command(), client.command()]
    assert commands[0]["request_id"] != commands[1]["request_id"]
    for command in reversed(commands):
        assert command["type"] == "command" and command["command"] == "set_brightness"
        client.answer(command, brightness=command["args"]["brightness"])
    for value, sent in sends.items():
        assert sent.result(timeout=WAIT) == {"id": "a", "name": "desk", "state": state(brightness=value)}


def test_fast_send_does_not_wait_a_second(hub, join, pool):
    client = join()
    started = time.monotonic()
    sent = pool.submit(hub.send, "a", "set_power", {"on": False})
    client.answer(client.command(), on=False)
    assert sent.result(timeout=WAIT)["state"]["on"] is False
    assert time.monotonic() - started < 0.5
    assert hub.get("a")["state"]["on"] is False


def test_timeout_raises_and_late_result_is_ignored(hub, join, pool):
    client = join()
    sent = pool.submit(hub.send, "a", "set_power", {"on": False}, 0.1)
    late = client.command()
    with pytest.raises(StripTimeout):
        sent.result(timeout=WAIT)
    client.answer(late, brightness=1)
    time.sleep(0.1)
    assert hub.get("a")["state"] == state()
    sent = pool.submit(hub.send, "a", "set_power", {"on": True})
    client.answer(client.command(), brightness=2)
    assert sent.result(timeout=WAIT)["state"]["brightness"] == 2
    assert hub.get("a")["state"]["brightness"] == 2


def test_disconnect_fails_pending_send_at_once(hub, join, pool):
    client = join()
    sent = pool.submit(hub.send, "a", "set_power", {"on": True})
    client.command()
    started = time.monotonic()
    client.socket.close()
    with pytest.raises(StripError) as error:
        sent.result(timeout=WAIT)
    assert error.value.code == "disconnected"
    assert time.monotonic() - started < 1
    wait_until(lambda: hub.strips() == [])


def test_stop_fails_pending_send_at_once(hub, join, pool):
    client = join()
    sent = pool.submit(hub.send, "a", "set_power", {"on": True})
    client.command()
    hub.stop()
    with pytest.raises(StripError) as error:
        sent.result(timeout=1)
    assert error.value.code == "disconnected"
    assert hub.strips() == []
    with pytest.raises(UnknownStrip):
        hub.send("a", "set_power", {"on": True})


def test_error_result_raises_strip_error(hub, join, pool):
    client = join()
    sent = pool.submit(hub.send, "a", "set_brightness", {"brightness": 999})
    client.answer(client.command(), error={"code": "invalid_args", "message": "too bright"}, brightness=9)
    with pytest.raises(StripError) as error:
        sent.result(timeout=WAIT)
    assert (error.value.code, error.value.message) == ("invalid_args", "too bright")
    assert hub.get("a")["state"]["brightness"] == 9


def test_state_message_updates_cache(hub, join):
    client = join()
    client.say({"type": "state", "state": state(on=False, effect="rainbow_cycle", rgb_color=None)})
    wait_until(lambda: hub.get("a")["state"]["on"] is False)
    assert hub.get("a")["state"] == state(on=False, effect="rainbow_cycle", rgb_color=None)


@pytest.mark.parametrize("junk", [
    "x",
    "[]",
    '{"type":"state"}',
    '{"type":"nope"}',
    '{"type":"state","state":{"on":true}}',
    '{"type":"result","request_id":[],"ok":true,"error":null}',
    json.dumps({"type": "result", "request_id": "r", "ok": False, "error": None, "state": state()}),
])
def test_junk_closes_only_that_socket(hub, join, pool, junk):
    bad = join("bad")
    good = join("good", "shelf")
    bad.say(junk)
    assert bad.close_code()[0] == 1008
    wait_until(lambda: hub.get("bad") is None)
    sent = pool.submit(hub.send, "good", "set_power", {"on": True})
    good.answer(good.command())
    assert sent.result(timeout=WAIT)["id"] == "good"


def test_unknown_strip(hub):
    assert hub.get("nope") is None
    with pytest.raises(UnknownStrip):
        hub.send("nope", "set_power", {"on": True})


def test_start_raises_if_the_port_is_taken():
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        hub = StripHub()
        with pytest.raises(OSError):
            hub.start(taken.getsockname()[1], "127.0.0.1")
        hub.stop()


def nested(depth):
    return "[" * depth + "]" * depth


def raw_message(kind, state_json):
    """Builds the text by hand: json.dumps cannot express every hostile value."""
    head = {
        "hello": '"type":"hello","protocol":2,"id":"bad","name":"desk"',
        "state": '"type":"state"',
        "result": '"type":"result","request_id":"r","ok":true,"error":null',
    }[kind]
    return "{" + head + ',"state":' + state_json + "}"


def state_with(key, value_json):
    return json.dumps(state(**{key: "@"})).replace('"@"', value_json)


HOSTILE_STATES = {
    "deep params": state_with("params", '{"a":' + nested(600) + "}"),
    "deep colors": state_with("params", '{"colors":' + nested(600) + "}"),
    "deep rgb": state_with("rgb_color", nested(600)),
    "nan": state_with("params", '{"speed":NaN}'),
    "infinity": state_with("params", '{"speed":1e999}'),
}


@pytest.mark.parametrize("kind", ["hello", "state", "result"])
@pytest.mark.parametrize("bad_state", HOSTILE_STATES.values(), ids=HOSTILE_STATES.keys())
def test_hostile_state_closes_only_that_socket(hub, join, kind, bad_state):
    join("good", "shelf")
    if kind == "hello":
        bad = FakeStrip(hub.port)
    else:
        bad = join("bad")
    bad.say(raw_message(kind, bad_state))
    assert bad.close_code()[0] == 1008
    wait_until(lambda: [strip["id"] for strip in hub.strips()] == ["good"])


@pytest.mark.parametrize("changes", [
    {"brightness": -1},
    {"brightness": 256},
    {"brightness": True},
    {"rgb_color": [0, 0, 256]},
    {"rgb_color": [0, -1, 0]},
    {"effect": "e" * 65},
    {"params": {f"p{index}": 1 for index in range(17)}},
    {"params": {"p" * 65: 1}},
    {"params": {"speed": True}},
    {"params": {"speed": 1.5}},
    {"params": {"speed": "1"}},
    {"params": {"speed": 1_000_001}},
    {"params": {"speed": -1_000_001}},
    {"params": {"speed": [[1, 2, 3]]}},
    {"params": {"colors": [[1, 2, 3]] * 9}},
    {"params": {"colors": [[1, 2]]}},
    {"params": {"colors": [[1, 2, 256]]}},
])
def test_out_of_contract_state_is_rejected(hub, join, changes):
    client = join()
    client.say({"type": "state", "state": state(**changes)})
    assert client.close_code()[0] == 1008


def test_state_at_the_limits_is_accepted(hub, join):
    client = join("i" * 128, "n" * 128)
    params = {f"p{index}": -1_000_000 for index in range(14)} | {"k" * 64: 1_000_000, "colors": [[0, 128, 255]] * 8}
    limits = state(brightness=0, rgb_color=[0, 0, 255], effect="e" * 64, params=params)
    client.say({"type": "state", "state": limits})
    wait_until(lambda: hub.get("i" * 128)["state"] == limits)


@pytest.mark.parametrize("changes", [{"id": "i" * 129}, {"name": "n" * 129}])
def test_overlong_identity_is_closed(hub, changes):
    client = FakeStrip(hub.port)
    client.say(hello(**changes))
    assert client.close_code()[0] == 1008
    assert hub.strips() == []


def test_oversized_message_closes_the_socket(hub, join):
    client = join()
    client.say(" " * 65537)
    assert client.close_code()[0] == 1009
    wait_until(lambda: hub.strips() == [])


def test_socket_without_hello_is_closed():
    hub = StripHub(hello_timeout=0.1)
    try:
        client = FakeStrip(hub.start(0, "127.0.0.1"))
        assert client.close_code() == (1008, "hello timeout")
    finally:
        hub.stop()


def test_hello_deadline_does_not_apply_after_hello():
    hub = StripHub(hello_timeout=0.1)
    try:
        client = FakeStrip(hub.start(0, "127.0.0.1"))
        client.say(hello())
        time.sleep(0.3)
        assert hub.get("a") is not None
        client.socket.close()
    finally:
        hub.stop()


def test_send_raises_strip_timeout_when_the_loop_is_stuck(hub, join):
    join()
    hub._loop.call_soon_threadsafe(time.sleep, 1.5)
    with pytest.raises(StripTimeout):
        hub.send("a", "set_power", {"on": True}, timeout=0.1)


def run_together(*calls):
    barrier = threading.Barrier(len(calls))

    def run(call):
        barrier.wait(WAIT)
        return call()

    with ThreadPoolExecutor(len(calls)) as pool:
        return [pool.submit(run, call) for call in calls]


def test_concurrent_stop_calls(hub):
    for done in run_together(*[hub.stop] * 8):
        done.result()


def test_concurrent_start_calls_start_once():
    hub = StripHub()
    try:
        results = run_together(*[lambda: hub.start(0, "127.0.0.1")] * 8)
        errors = [done.exception() for done in results]
        assert errors.count(None) == 1
        assert all(isinstance(error, RuntimeError) for error in errors if error)
    finally:
        hub.stop()


def test_origin_header_is_rejected(hub):
    uri = f"ws://127.0.0.1:{hub.port}"
    with pytest.raises(InvalidStatus) as error:
        connect(uri, origin="http://evil.example", open_timeout=WAIT, legacy=True)
    assert error.value.response.status_code == 403
    with connect(uri, open_timeout=WAIT, legacy=True) as socket:
        socket.send(json.dumps(hello()))
        wait_until(lambda: hub.get("a") is not None)


@pytest.fixture
def events(hub):
    events = []
    hub.subscribe(lambda event, strip: events.append((event, strip)))
    return events


def listed(name="desk", **changes):
    return {"id": "a", "name": name, "state": state(**changes)}


def test_listener_reports_connect_change_and_disconnect(join, events, hub, pool):
    client = join()
    wait_until(lambda: len(events) == 1)
    client.say({"type": "state", "state": state(brightness=7)})
    wait_until(lambda: len(events) == 2)
    sent = pool.submit(hub.send, "a", "set_brightness", {"brightness": 9})
    client.answer(client.command(), brightness=9)
    sent.result(timeout=WAIT)
    client.socket.close()
    wait_until(lambda: len(events) == 4)
    assert events == [
        ("connected", listed()),
        ("changed", listed(brightness=7)),
        ("changed", listed(brightness=9)),
        ("disconnected", listed(brightness=9)),
    ]


def test_listener_gets_a_copy(join, events, hub):
    join()
    wait_until(lambda: len(events) == 1)
    events[0][1]["state"]["rgb_color"][0] = 0
    assert hub.get("a")["state"] == state()


def test_replacing_connection_reports_no_disconnect(join, events):
    first = join(name="old")
    join(name="new")
    first.close_code()
    first.socket.close()
    time.sleep(0.1)
    assert events == [("connected", listed("old")), ("connected", listed("new"))]


def test_raising_listener_does_not_close_the_strip(hub, join, pool):
    def broken(event, strip):
        raise RuntimeError("broken listener")

    seen = []
    hub.subscribe(broken)
    hub.subscribe(lambda event, strip: seen.append(event))
    client = join()
    client.say({"type": "state", "state": state(brightness=7)})
    wait_until(lambda: seen == ["connected", "changed"])
    sent = pool.submit(hub.send, "a", "set_power", {"on": True})
    client.answer(client.command())
    assert sent.result(timeout=WAIT)["id"] == "a"


def test_power_readings_are_kept(hub, join):
    client = join()
    client.say({"type": "state", "state": state(power={"watts": 12.5, "energy_wh": 0, "extra": 1})})
    wait_until(lambda: "power" in hub.get("a")["state"])
    assert hub.get("a")["state"]["power"] == {"watts": 12.5, "energy_wh": 0}


@pytest.mark.parametrize("power", [
    "x", None, {"watts": 1}, {"watts": -1, "energy_wh": 0}, {"watts": True, "energy_wh": 0},
    {"watts": "1", "energy_wh": 0}, {"watts": 1, "energy_wh": 1e300},
])
def test_bad_power_readings_are_rejected(hub, join, power):
    client = join()
    client.say({"type": "state", "state": state(power=power)})
    assert client.close_code()[0] == 1008


SCHEDULE = {"enabled": True, "on_at_sunset": True, "on_time": "", "sunset_offset": -30, "off_time": "23:00"}


def test_schedule_is_kept(hub, join):
    client = join()
    client.say({"type": "state", "state": state(schedule=SCHEDULE)})
    wait_until(lambda: "schedule" in hub.get("a")["state"])
    assert hub.get("a")["state"]["schedule"] == SCHEDULE


@pytest.mark.parametrize("schedule", ["x", None, {}, SCHEDULE | {"extra": 1}, SCHEDULE | {"off_time": "x"}])
def test_bad_schedule_is_rejected(hub, join, schedule):
    client = join()
    client.say({"type": "state", "state": state(schedule=schedule)})
    assert client.close_code()[0] == 1008
