"""The bridge against a real Mosquitto. Skipped where there is no broker binary."""
import json
import os
import shutil
import socket
import subprocess

import paho.mqtt.client as mqtt
import pytest

from service.mqtt_bridge import MqttBridge, MqttSettings
from service.strip_service import StripService
from test_strip_hub import FakeStrip, hello, wait_until
from websocket.strip_hub import StripHub

# Debian installs it outside the PATH of a normal user.
MOSQUITTO = shutil.which("mosquitto") or shutil.which("mosquitto", path="/usr/sbin")
DISCOVERY = "homeassistant/device/ledctl_a/config"
SERVER = "ledctl/server/availability"
AVAILABILITY = "ledctl/a/availability"
STATE = "ledctl/a/state"
STALE = "ledctl/gone/availability"
RETAINED = (DISCOVERY, SERVER, AVAILABILITY, STATE)

pytestmark = pytest.mark.skipif(MOSQUITTO is None, reason="mosquitto is not installed")


class Broker:
    def __init__(self, directory):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        self._config = os.path.join(directory, "mosquitto.conf")
        with open(self._config, "w", encoding="utf-8") as config:
            config.write(f"listener {self.port} 127.0.0.1\nallow_anonymous true\n")
        self._process = None

    def start(self):
        self._process = subprocess.Popen([MOSQUITTO, "-c", self._config])
        wait_until(self._accepts)

    def _accepts(self):
        assert self._process.poll() is None, "mosquitto ended"
        with socket.socket() as probe:
            return probe.connect_ex(("127.0.0.1", self.port)) == 0

    def stop(self):
        if self._process is not None:
            self._process.terminate()
            self._process.wait(5)
            self._process = None


class Watcher:
    """An MQTT client that keeps the last message of every topic."""

    def __init__(self, port):
        self.messages = {}
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.on_connect = lambda client, *args: client.subscribe("#")
        self.client.on_message = lambda client, userdata, message: self.messages.update(
            {message.topic: (message.payload.decode(), message.retain)}
        )
        self.client.connect("127.0.0.1", port)
        self.client.loop_start()

    def wait_for(self, *topics):
        wait_until(lambda: all(topic in self.messages for topic in topics))

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()


@pytest.fixture
def broker(tmp_path):
    broker = Broker(tmp_path)
    try:
        broker.start()
        yield broker
    finally:
        broker.stop()


@pytest.fixture
def watch(broker):
    watchers = []

    def watch():
        watchers.append(Watcher(broker.port))
        return watchers[-1]

    yield watch
    for watcher in watchers:
        watcher.close()


@pytest.fixture
def strip():
    hub = StripHub()
    strip = None
    try:
        strip = FakeStrip(hub.start(0, "127.0.0.1"))
        strip.hub = hub
        strip.say(hello())
        wait_until(lambda: hub.get("a") is not None)
        yield strip
    finally:
        if strip is not None:
            strip.socket.close()
        hub.stop()


@pytest.fixture
def bridge(broker, watch, strip):
    # The bridge corrects this only after its subscriptions are active, so it marks that it is ready.
    watcher = watch()
    watcher.client.publish(STALE, "online", retain=True).wait_for_publish(3)
    watcher.wait_for(STALE)
    bridge = MqttBridge(strip.hub, StripService(strip.hub), MqttSettings("127.0.0.1", broker.port))
    bridge.start()
    try:
        wait_until(lambda: watcher.messages.get(STALE, ("",))[0] == "offline")
        yield bridge
    finally:
        bridge.stop()


def assert_published(watcher):
    watcher.wait_for(*RETAINED)
    assert json.loads(watcher.messages[DISCOVERY][0])["device"]["identifiers"] == ["ledctl_a"]
    assert watcher.messages[SERVER][0] == "online"
    assert watcher.messages[AVAILABILITY][0] == "online"
    assert json.loads(watcher.messages[STATE][0])["state"] == "ON"


def test_a_late_subscriber_gets_the_retained_messages(bridge, watch):
    late = watch()
    assert_published(late)
    assert all(late.messages[topic][1] for topic in RETAINED)


def test_a_command_reaches_the_strip_once(bridge, watch, strip):
    watcher = watch()
    watcher.wait_for(*RETAINED)
    command = {"state": "ON", "color": {"r": 10, "g": 20, "b": 30}}
    watcher.client.publish("ledctl/a/set", json.dumps(command))

    received = strip.command()
    assert received["command"] == "start_effect"
    assert received["args"] == {"effect": "custom_color", "params": {"red": 10, "green": 20, "blue": 30}}
    strip.answer(received, rgb_color=[10, 20, 30])

    wait_until(lambda: json.loads(watcher.messages[STATE][0])["color"] == command["color"])
    with pytest.raises(TimeoutError):
        strip.socket.recv(timeout=0.5)


def test_a_restarted_broker_gets_everything_again(bridge, broker, watch):
    # Without persistence the new broker is empty.
    broker.stop()
    broker.start()
    assert_published(watch())
