import json
import logging
import socket
import threading
import time
from types import SimpleNamespace

import pytest

from service import mqtt_bridge
from service.mqtt_bridge import BridgeDisabled, MqttBridge, MqttSettings, StripConnected
from websocket.strip_hub import StripTimeout, UnknownStrip

STATE = {"on": True, "brightness": 128, "rgb_color": [1, 2, 3], "effect": None, "params": {}}
SERVER = "ledctl/server/availability"


def strip(strip_id, state=STATE):
    return {"id": strip_id, "name": strip_id.upper(), "state": state}


class FakeClient:
    def __init__(self):
        self.calls = []
        self.published = []
        self.qos = []

    def will_set(self, topic, payload, qos=0, retain=False):
        self.calls.append(("will", topic, payload, retain))

    def username_pw_set(self, username, password):
        self.calls.append(("login", username, password))

    def reconnect_delay_set(self, min_delay, max_delay):
        self.calls.append(("reconnect_delay", min_delay, max_delay))

    def connect_async(self, host, port):
        self.calls.append(("connect", host, port))

    def loop_start(self):
        self.calls.append(("loop_start",))

    def publish(self, topic, payload=None, qos=0, retain=False):
        self.published.append((topic, payload, retain))
        self.qos.append(qos)

    def subscribe(self, topics):
        self.calls.append(("subscribe", [topic for topic, _ in topics]))

    def disconnect(self):
        self.calls.append(("disconnect",))

    def loop_stop(self):
        self.calls.append(("loop_stop",))


class FakeHub:
    def __init__(self, *strips):
        self.connected = {item["id"]: item for item in strips}
        self.listeners = []

    def subscribe(self, listener):
        self.listeners.append(listener)

    def strips(self):
        return list(self.connected.values())

    def get(self, strip_id):
        return self.connected.get(strip_id)

    def emit(self, event, item):
        for listener in self.listeners:
            listener(event, item)


class FakeService:
    def __init__(self, hub):
        self.hub = hub
        self.calls = []
        self.threads = []
        self.behaviour = {}

    def get(self, strip_id):
        item = self.hub.get(strip_id)
        if item is None:
            raise UnknownStrip(strip_id)
        return item

    def _call(self, method, strip_id, *args):
        self.threads.append(threading.current_thread())
        self.behaviour.get(strip_id, lambda: None)()
        self.calls.append((method, strip_id, *args))

    def set_power(self, strip_id, on):
        self._call("set_power", strip_id, on)

    def set_brightness(self, strip_id, brightness):
        self._call("set_brightness", strip_id, brightness)

    def start_effect(self, strip_id, effect, params, brightness=None):
        self._call("start_effect", strip_id, effect, params, brightness)


@pytest.fixture
def setup():
    hub = FakeHub(strip("a"), strip("b"))
    client, service = FakeClient(), FakeService(hub)
    bridge = MqttBridge(hub, service, MqttSettings(host="broker"), "1.0", client)
    bridge.start()
    yield SimpleNamespace(hub=hub, client=client, service=service, bridge=bridge)
    bridge.stop()


def connect(client, failure=False):
    client.on_connect(client, None, None, SimpleNamespace(is_failure=failure), None)


def receive(client, topic, payload, retain=False):
    client.on_message(client, None, SimpleNamespace(topic=topic, payload=payload, retain=retain))


def wait_for(condition):
    deadline = time.monotonic() + 2
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.005)


def test_start_sets_the_will_before_connecting(setup):
    assert setup.client.calls == [
        ("will", SERVER, "offline", True), ("reconnect_delay", 1, 30), ("connect", "broker", 1883), ("loop_start",)
    ]


def test_login_only_with_a_username():
    client, hub = FakeClient(), FakeHub()
    bridge = MqttBridge(hub, FakeService(hub), MqttSettings(host="h", username="u", password="p"), client=client)
    bridge.start()
    bridge.stop()

    assert ("login", "u", "p") in client.calls


def assert_full_publish(published):
    assert published[0] == (SERVER, "online", True)
    assert all(retain for _, _, retain in published)
    assert [topic for topic, _, _ in published[1:]] == [
        topic
        for item in ("a", "b")
        for topic in (
            f"homeassistant/device/ledctl_{item}/config",
            f"ledctl/{item}/availability",
            f"ledctl/{item}/state",
            f"ledctl/{item}/params",
        )
    ]
    assert json.loads(published[1][1])["origin"]["sw_version"] == "1.0"
    assert published[2][1] == "online"
    assert json.loads(published[3][1])["state"] == "ON"


def test_connect_publishes_everything_and_subscribes(setup):
    connect(setup.client)

    assert_full_publish(setup.client.published)
    assert setup.client.calls[-1] == (
        "subscribe", ["ledctl/+/set", "ledctl/+/availability", "homeassistant/status"]
    )


def test_refused_connection_is_logged_without_credentials(caplog):
    client, hub = FakeClient(), FakeHub()
    settings = MqttSettings(host="h", username="someone", password="hunter2")
    bridge = MqttBridge(hub, FakeService(hub), settings, client=client)
    bridge.start()

    connect(client, failure=True)
    bridge.stop()

    assert client.published == [(SERVER, "offline", True)]
    assert any(record.levelno == logging.WARNING for record in caplog.records)
    assert "hunter2" not in caplog.text and "someone" not in caplog.text


def test_home_assistant_birth_republishes(setup):
    receive(setup.client, "homeassistant/status", b"offline")
    assert setup.client.published == []

    receive(setup.client, "homeassistant/status", b"online")
    assert_full_publish(setup.client.published)


@pytest.mark.parametrize("event, topics", [
    ("connected", ["homeassistant/device/ledctl_a/config", "ledctl/a/availability", "ledctl/a/state", "ledctl/a/params"]),
    ("changed", ["ledctl/a/state", "ledctl/a/params"]),
    ("disconnected", ["ledctl/a/availability"]),
])
def test_hub_events(setup, event, topics):
    if event == "disconnected":
        setup.hub.emit("connected", strip("a"))
        setup.client.published.clear()
    setup.hub.emit(event, strip("a"))

    assert [topic for topic, _, _ in setup.client.published] == topics
    if event == "disconnected":
        assert setup.client.published == [("ledctl/a/availability", "offline", True)]


def test_stale_availability_is_corrected(setup):
    receive(setup.client, "ledctl/gone/availability", b"online", retain=True)
    receive(setup.client, SERVER, b"online", retain=True)
    receive(setup.client, "ledctl/a/availability", b"online", retain=True)
    receive(setup.client, "ledctl/other/availability", b"offline", retain=True)

    assert setup.client.published == [("ledctl/gone/availability", "offline", True)]


def test_set_calls_the_service_off_the_calling_thread(setup):
    receive(setup.client, "ledctl/a/set", b'{"state": "ON", "brightness": 9}')

    wait_for(lambda: setup.service.calls)
    assert setup.service.calls == [("set_brightness", "a", 9)]
    assert setup.service.threads[0] is not threading.current_thread()


def test_retained_and_unknown_set_do_nothing(setup):
    receive(setup.client, "ledctl/a/set", b'{"state": "OFF"}', retain=True)
    receive(setup.client, "ledctl/gone/set", b'{"state": "OFF"}')
    receive(setup.client, "ledctl/a/set", b'{"state": "ON"}')

    wait_for(lambda: setup.service.calls)
    assert setup.service.calls == [("set_power", "a", True)]
    assert setup.client.published == []


def _time_out():
    raise StripTimeout("slow")


@pytest.mark.parametrize("payload", [b"{", b"\xff", b"[]", b'{"state": "OFF"}'])
def test_failed_command_republishes_the_state(setup, payload):
    setup.service.behaviour["a"] = _time_out
    receive(setup.client, "ledctl/a/set", payload)
    wait_for(lambda: len(setup.client.published) == 2)
    assert [topic for topic, _, _ in setup.client.published] == ["ledctl/a/state", "ledctl/a/params"]

    setup.service.behaviour.clear()
    receive(setup.client, "ledctl/a/set", b'{"state": "ON"}')
    wait_for(lambda: setup.service.calls)
    assert setup.service.calls == [("set_power", "a", True)]


def test_slow_strip_does_not_delay_another(setup):
    release = threading.Event()
    setup.service.behaviour["a"] = lambda: release.wait(1)
    receive(setup.client, "ledctl/a/set", b'{"state": "OFF"}')
    receive(setup.client, "ledctl/b/set", b'{"state": "OFF"}')

    wait_for(lambda: setup.service.calls)
    assert setup.service.calls == [("set_power", "b", False)]
    release.set()


def test_stop_publishes_offline_last(setup):
    setup.bridge.stop()
    setup.hub.emit("disconnected", strip("a"))
    connect(setup.client)

    assert setup.client.published == [(SERVER, "offline", True)]
    assert setup.client.calls[-2:] == [("disconnect",), ("loop_stop",)]


def test_unreachable_broker_does_not_block(caplog):
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]
    hub = FakeHub()
    bridge = MqttBridge(hub, FakeService(hub), MqttSettings(host="127.0.0.1", port=port))

    started = time.monotonic()
    bridge.start()
    assert time.monotonic() - started < 1

    # Windows takes about 2 s to refuse a connection.
    deadline = time.monotonic() + 10
    while "failed" not in caplog.text and time.monotonic() < deadline:
        time.sleep(0.05)
    bridge.stop()
    # The reason is the OSError text, which the OS translates.
    assert "failed: [" in caplog.text


def block(setup, strip_id):
    started, release = threading.Event(), threading.Event()

    def behaviour():
        started.set()
        release.wait(2)

    setup.service.behaviour[strip_id] = behaviour
    receive(setup.client, f"ledctl/{strip_id}/set", b'{"state": "OFF"}')
    assert started.wait(2)
    return release


def set_brightness(setup, *values):
    for value in values:
        receive(setup.client, "ledctl/a/set", json.dumps({"state": "ON", "brightness": value}).encode())


def test_backlog_keeps_only_the_newest_commands(setup, caplog, monkeypatch):
    monkeypatch.setattr(mqtt_bridge, "MAX_PENDING_COMMANDS", 5)
    release = block(setup, "a")
    set_brightness(setup, *range(1, 10))
    release.set()

    wait_for(lambda: not setup.bridge._pending)
    assert setup.service.calls == [("set_power", "a", False)] + [("set_brightness", "a", v) for v in range(5, 10)]
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1


def test_disconnect_drops_pending_commands(setup):
    release = block(setup, "a")
    set_brightness(setup, 1, 2)
    setup.hub.emit("disconnected", strip("a"))
    release.set()

    wait_for(lambda: not setup.bridge._pending)
    assert setup.service.calls == [("set_power", "a", False)]


def test_logged_command_error_is_truncated(setup, caplog):
    receive(setup.client, "ledctl/a/set", json.dumps({"state": "ON", "effect": "x" * 5000}).encode())

    wait_for(lambda: setup.client.published)
    [record] = caplog.records
    assert len(record.getMessage()) < 300


def test_forget_clears_all_topics_of_a_strip(setup):
    setup.hub.connected.pop("a")
    setup.client.published.clear()
    setup.client.qos.clear()

    setup.bridge.forget("a")

    assert setup.client.published == [
        ("homeassistant/device/ledctl_a/config", b"", True),
        ("ledctl/a/availability", b"", True),
        ("ledctl/a/state", b"", True),
        ("ledctl/a/params", b"", True),
        ("ledctl/a/power", b"", True),
        ("ledctl/a/schedule", b"", True),
    ]
    assert setup.client.qos == [1, 1, 1, 1, 1, 1]


def test_forget_uses_the_safe_topic_id(setup):
    setup.bridge.forget("a/b c")

    topics = [topic for topic, _, _ in setup.client.published[-6:]]
    assert all("a/b c" not in topic for topic in topics)
    assert topics[1].startswith("ledctl/a_b_c-") and topics[1].endswith("/availability")


def test_forget_refuses_a_connected_strip(setup):
    before = list(setup.client.published)

    with pytest.raises(StripConnected):
        setup.bridge.forget("a")

    assert setup.client.published == before


def test_forget_of_an_unknown_strip_still_clears(setup):
    setup.client.published.clear()

    setup.bridge.forget("never-seen")

    assert len(setup.client.published) == 6


def test_forget_fails_after_stop(setup):
    setup.bridge.stop()
    setup.client.published.clear()

    with pytest.raises(BridgeDisabled):
        setup.bridge.forget("gone")

    assert setup.client.published == []


def test_disconnect_after_forget_publishes_nothing(setup):
    gone = setup.hub.connected.pop("a")
    setup.bridge.forget("a")
    setup.client.published.clear()

    setup.hub.emit("disconnected", gone)

    assert setup.client.published == []


def test_connect_after_forget_publishes_normally_and_later_disconnect_goes_offline(setup):
    gone = setup.hub.connected.pop("a")
    setup.bridge.forget("a")
    setup.client.published.clear()

    setup.hub.connected["a"] = gone
    setup.hub.emit("connected", gone)
    assert ("ledctl/a/availability", "online", True) in setup.client.published

    setup.hub.connected.pop("a")
    setup.client.published.clear()
    setup.hub.emit("disconnected", gone)
    assert setup.client.published == [("ledctl/a/availability", "offline", True)]


def test_forget_record_is_bounded(setup, monkeypatch):
    monkeypatch.setattr("service.mqtt_bridge.MAX_FORGOTTEN", 2)
    for name in ("x", "y", "z"):
        setup.bridge.forget(name)

    assert list(setup.bridge._forgotten) == ["y", "z"]
    setup.client.published.clear()
    setup.hub.emit("disconnected", strip("x"))
    assert setup.client.published == []


def small_bridge(monkeypatch, limit=1):
    monkeypatch.setattr(mqtt_bridge, "MAX_KNOWN_STRIPS", limit)
    hub, client = FakeHub(), FakeClient()
    bridge = MqttBridge(hub, FakeService(hub), MqttSettings(host="broker"), "1.0", client)
    bridge.start()
    return hub, client, bridge


def test_strips_beyond_the_limit_are_not_published_until_one_is_forgotten(monkeypatch, caplog):
    hub, client, bridge = small_bridge(monkeypatch)
    hub.emit("connected", strip("a"))
    hub.emit("disconnected", strip("a"))
    client.published.clear()

    for event in ("connected", "changed", "disconnected"):
        hub.emit(event, strip("b"))
    assert client.published == []
    assert caplog.text.count("not publishing more") == 1

    bridge.forget("a")
    client.published.clear()
    hub.emit("connected", strip("b"))
    assert "homeassistant/device/ledctl_b/config" in [topic for topic, _, _ in client.published]
    bridge.stop()


def test_a_disconnect_after_forget_does_not_count_the_strip_again(monkeypatch):
    hub, client, bridge = small_bridge(monkeypatch)
    hub.emit("connected", strip("a"))
    bridge.forget("a")
    hub.emit("disconnected", strip("a"))
    client.published.clear()
    hub.emit("connected", strip("b"))
    assert "homeassistant/device/ledctl_b/config" in [topic for topic, _, _ in client.published]
    bridge.stop()


def test_every_strip_that_the_broker_holds_counts(monkeypatch):
    hub, client, bridge = small_bridge(monkeypatch)
    for name in ("old", "older"):
        receive(client, f"ledctl/{name}/availability", b"offline", retain=True)
    bridge.forget("old")
    hub.emit("connected", strip("b"))
    assert [topic for topic, _, _ in client.published if "ledctl_b" in topic] == []
    bridge.stop()


def test_a_strip_that_the_broker_still_holds_counts_towards_the_limit(monkeypatch):
    hub, client, bridge = small_bridge(monkeypatch)
    receive(client, "ledctl/old/availability", b"offline", retain=True)
    hub.emit("connected", strip("b"))
    assert client.published == []
    hub.emit("connected", strip("old"))
    assert "homeassistant/device/ledctl_old/config" in [topic for topic, _, _ in client.published]
    bridge.stop()


def test_power_readings_are_published_retained(setup):
    setup.hub.emit("changed", strip("a", STATE | {"power": {"watts": 3.5, "energy_wh": 7.0}}))

    topic, payload, retain = setup.client.published[-1]
    assert (topic, json.loads(payload), retain) == ("ledctl/a/power", {"watts": 3.5, "energy_wh": 7.0}, True)


def test_schedule_is_published_retained(setup):
    schedule = {"enabled": True, "on_at_sunset": False, "on_time": "", "sunset_offset": 0, "off_time": ""}
    setup.hub.emit("changed", strip("a", STATE | {"schedule": schedule}))

    topic, payload, retain = setup.client.published[-1]
    assert (topic, json.loads(payload), retain) == ("ledctl/a/schedule", schedule, True)


def test_twenty_commands_at_once_all_arrive_in_order(setup):
    release = threading.Event()
    setup.service.behaviour["a"] = lambda: release.wait(2)
    for brightness in range(1, 21):
        receive(setup.client, "ledctl/a/set", json.dumps({"state": "ON", "brightness": brightness}).encode())
    release.set()
    wait_for(lambda: len(setup.service.calls) == 20)
    assert [call[2] for call in setup.service.calls] == list(range(1, 21))


def test_a_timeout_drops_the_commands_that_wait(setup, caplog):
    started, release = threading.Event(), threading.Event()

    def behaviour():
        started.set()
        release.wait(2)
        raise StripTimeout("slow")

    setup.service.behaviour["a"] = behaviour
    receive(setup.client, "ledctl/a/set", b'{"state": "OFF"}')
    assert started.wait(2)
    set_brightness(setup, 1, 2)
    setup.service.behaviour.clear()
    release.set()

    wait_for(lambda: not setup.bridge._pending)
    assert setup.service.calls == []
    assert "dropping 2 waiting MQTT commands" in caplog.text

    set_brightness(setup, 3)
    wait_for(lambda: setup.service.calls)
    assert setup.service.calls == [("set_brightness", "a", 3)]
