"""Publishes the strips to Home Assistant over MQTT and runs the commands that come back."""
import json
import sys
import threading
from collections import deque
from dataclasses import dataclass, field

import paho.mqtt.client as mqtt

from api.catalogue import CatalogueError
from service.ha_mapping import (
    SERVER_TOPIC_ID,
    command_call,
    discovery_payload,
    params_payload,
    state_payload,
    topic_id,
)
from service.strip_service import ERROR_CODES, StripService
from utils.logger import LOGGER
from websocket.strip_hub import StripHub, StripTimeout

ONLINE = "online"
OFFLINE = "offline"
# Enough for automations that paint many ranges at once. A disconnect drops them all.
MAX_PENDING_COMMANDS = 100
MAX_LOGGED_ERROR = 200
MAX_FORGOTTEN = 1000
# Home Assistant keeps a device for every strip that was ever published, also after it disconnected.
MAX_KNOWN_STRIPS = 64


class StripConnected(Exception):
    pass


class BridgeDisabled(Exception):
    pass


@dataclass(frozen=True)
class MqttSettings:
    host: str
    port: int = 1883
    username: str = ""
    password: str = field(default="", repr=False)
    base_topic: str = "ledctl"
    discovery_prefix: str = "homeassistant"


class MqttBridge:
    def __init__(
        self, hub: StripHub, service: StripService, settings: MqttSettings, version: str = "dev", client=None
    ):
        self._hub = hub
        self._service = service
        self._settings = settings
        self._version = version
        self._client = client or mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        # Held from reading the hub to publishing, so that an older state cannot overwrite a newer one.
        # The hub thread takes it too, so nothing under it may block.
        self._lock = threading.Lock()
        self._stopped = False
        # A strip has an entry while its worker thread runs. One worker per strip keeps its commands in
        # order and a slow strip from delaying the others.
        self._pending: dict[str, deque[bytes]] = {}
        self._overflowed: set[str] = set()
        # The hub notifies a disconnect after it dropped the strip, so a forget can come between the two.
        # Insertion order lets the oldest entry go first.
        self._forgotten: dict[str, None] = {}
        # The topic IDs of the strips that the broker holds. Only forget() removes one.
        self._known: set[str] = set()
        self._full_logged = False
        self._server_topic = f"{settings.base_topic}/{SERVER_TOPIC_ID}/availability"
        self._status_topic = f"{settings.discovery_prefix}/status"

    def start(self) -> None:
        client = self._client
        client.on_connect = self._on_connect
        client.on_connect_fail = self._on_connect_fail
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        client.will_set(self._server_topic, OFFLINE, retain=True)
        if self._settings.username:
            client.username_pw_set(self._settings.username, self._settings.password)
        client.reconnect_delay_set(1, 30)
        # Before the connect, so that no strip can appear between the first publish and the subscription.
        self._hub.subscribe(self._on_strip_event)
        client.connect_async(self._settings.host, self._settings.port)
        client.loop_start()

    def stop(self) -> None:
        with self._lock:
            if self._stopped:
                return
            self._stopped = True
            self._client.publish(self._server_topic, OFFLINE, retain=True)
            for commands in self._pending.values():
                commands.clear()
        # Outside the lock: loop_stop joins the paho thread, which may be waiting for it in a callback.
        self._client.disconnect()
        self._client.loop_stop()

    def forget(self, strip_id: str) -> None:
        # Under the lock, so that a connecting strip cannot be published and then cleared.
        with self._lock:
            if self._stopped:
                raise BridgeDisabled
            if self._hub.get(strip_id) is not None:
                raise StripConnected(strip_id)
            for topic in (
                self._discovery_topic(strip_id),
                self._topic(strip_id, "availability"),
                self._topic(strip_id, "state"),
                self._topic(strip_id, "params"),
                self._topic(strip_id, "power"),
                self._topic(strip_id, "schedule"),
            ):
                self._client.publish(topic, b"", qos=1, retain=True)
            self._known.discard(topic_id(strip_id))
            self._full_logged = False
            self._forgotten.pop(strip_id, None)
            self._forgotten[strip_id] = None
            while len(self._forgotten) > MAX_FORGOTTEN:
                del self._forgotten[next(iter(self._forgotten))]

    def _admit(self, strip_id: str) -> bool:
        safe_id = topic_id(strip_id)
        if safe_id in self._known:
            return True
        if len(self._known) >= MAX_KNOWN_STRIPS:
            if not self._full_logged:
                self._full_logged = True
                LOGGER.warning(
                    "The broker holds %s strips, not publishing more. "
                    "Remove old ones with DELETE /led/strips/<id>/home-assistant",
                    MAX_KNOWN_STRIPS,
                )
            return False
        self._known.add(safe_id)
        return True

    def _discovery_topic(self, strip_id: str) -> str:
        return f"{self._settings.discovery_prefix}/device/ledctl_{topic_id(strip_id)}/config"

    def _publish(self, topic: str, payload: str) -> None:
        if not self._stopped:
            self._client.publish(topic, payload, retain=True)

    def _topic(self, strip_id: str, kind: str) -> str:
        return f"{self._settings.base_topic}/{topic_id(strip_id)}/{kind}"

    def _publish_state(self, strip: dict) -> None:
        self._publish(self._topic(strip["id"], "state"), json.dumps(state_payload(strip["state"])))
        self._publish(self._topic(strip["id"], "params"), json.dumps(params_payload(strip["state"])))
        if "power" in strip["state"]:
            self._publish(self._topic(strip["id"], "power"), json.dumps(strip["state"]["power"]))
        if "schedule" in strip["state"]:
            self._publish(self._topic(strip["id"], "schedule"), json.dumps(strip["state"]["schedule"]))

    def _publish_strip(self, strip: dict) -> None:
        config = discovery_payload(strip, self._settings.base_topic, self._version)
        self._publish(self._discovery_topic(strip["id"]), json.dumps(config))
        self._publish(self._topic(strip["id"], "availability"), ONLINE)
        self._publish_state(strip)

    def _publish_all(self) -> None:
        with self._lock:
            self._publish(self._server_topic, ONLINE)
            for strip in self._hub.strips():
                if self._admit(strip["id"]):
                    self._publish_strip(strip)

    def _on_strip_event(self, event: str, strip: dict) -> None:
        # The hub thread is the only writer of strip states, so the given strip is the latest one.
        with self._lock:
            if event == "connected":
                self._forgotten.pop(strip["id"], None)
                if self._admit(strip["id"]):
                    self._publish_strip(strip)
            elif event == "changed":
                if self._admit(strip["id"]):
                    self._publish_state(strip)
            else:
                if strip["id"] in self._pending:
                    self._pending[strip["id"]].clear()
                if strip["id"] in self._forgotten:
                    del self._forgotten[strip["id"]]
                # A disconnect admits nothing: it can follow a forget, which took the strip out.
                elif topic_id(strip["id"]) in self._known:
                    self._publish(self._topic(strip["id"], "availability"), OFFLINE)

    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            LOGGER.warning("The MQTT broker refused the connection: %s", reason_code)
            return
        if self._stopped:
            return
        LOGGER.info("Connected to the MQTT broker")
        # paho ends its network thread on an exception from a callback.
        try:
            self._publish_all()
            base = self._settings.base_topic
            client.subscribe([(f"{base}/+/set", 0), (f"{base}/+/availability", 0), (self._status_topic, 0)])
        except Exception:
            LOGGER.exception("Could not publish to the MQTT broker")

    def _on_connect_fail(self, client, userdata) -> None:
        # paho passes no reason, but calls this while it handles the OSError.
        LOGGER.warning(
            "Connection to the MQTT broker %s:%s failed: %s",
            self._settings.host, self._settings.port, sys.exception(),
        )

    def _on_disconnect(self, client, userdata, flags, reason_code, properties) -> None:
        if not self._stopped:
            LOGGER.warning("Disconnected from the MQTT broker: %s", reason_code)

    def _on_message(self, client, userdata, message) -> None:
        try:
            self._receive(message.topic, message.payload, message.retain)
        except Exception:
            LOGGER.exception("Could not handle an MQTT message")

    def _receive(self, topic: str, payload: bytes, retained: bool) -> None:
        if topic == self._status_topic:
            if payload == ONLINE.encode():
                self._publish_all()
            return
        safe_id, _, kind = topic.removeprefix(f"{self._settings.base_topic}/").partition("/")
        with self._lock:
            strip_id = next((s["id"] for s in self._hub.strips() if topic_id(s["id"]) == safe_id), None)
            if kind == "availability":
                # Repairs what a crashed server or a lost connection left on the broker.
                stale = strip_id is None and safe_id != SERVER_TOPIC_ID
                if stale and retained and payload == ONLINE.encode():
                    self._publish(topic, OFFLINE)
                # Also above the limit, so that the count is what the broker really holds.
                if retained and payload and safe_id != SERVER_TOPIC_ID:
                    self._known.add(safe_id)
            elif kind == "set" and strip_id is not None and not retained and not self._stopped:
                self._queue_command(strip_id, payload)

    def _queue_command(self, strip_id: str, payload: bytes) -> None:
        commands = self._pending.get(strip_id)
        if commands is None:
            commands = self._pending[strip_id] = deque([payload], MAX_PENDING_COMMANDS)
            threading.Thread(target=self._work, args=(strip_id, commands), daemon=True).start()
            return
        if len(commands) == MAX_PENDING_COMMANDS and strip_id not in self._overflowed:
            self._overflowed.add(strip_id)
            LOGGER.warning("Strip %r is too slow for its MQTT commands, dropping the oldest", strip_id)
        commands.append(payload)

    def _work(self, strip_id: str, commands: deque[bytes]) -> None:
        while True:
            with self._lock:
                if not commands:
                    del self._pending[strip_id]
                    self._overflowed.discard(strip_id)
                    return
                payload = commands.popleft()
            # An escaping exception would leave the entry without a worker.
            try:
                self._run_command(strip_id, payload)
            except Exception:
                LOGGER.exception("MQTT command to strip %r failed", strip_id)

    def _run_command(self, strip_id: str, payload: bytes) -> None:
        timed_out = False
        try:
            command = json.loads(payload)
            method, args = command_call(command, self._service.get(strip_id)["state"])
            getattr(self._service, method)(strip_id, *args)
            return
        except (ValueError, RecursionError, CatalogueError, *ERROR_CODES) as error:
            LOGGER.warning("MQTT command to strip %r failed: %r", strip_id, str(error)[:MAX_LOGGED_ERROR])
            timed_out = isinstance(error, StripTimeout)
        except Exception:
            LOGGER.exception("MQTT command to strip %r failed", strip_id)
        with self._lock:
            # Each waiting command would take a full timeout too, and delay a new one for minutes.
            waiting = self._pending.get(strip_id)
            if timed_out and waiting:
                LOGGER.warning("Strip %r does not answer, dropping %s waiting MQTT commands", strip_id, len(waiting))
                waiting.clear()
            # Home Assistant then shows what the strip really does.
            strip = self._hub.get(strip_id)
            if strip is not None and self._admit(strip_id):
                self._publish_state(strip)
