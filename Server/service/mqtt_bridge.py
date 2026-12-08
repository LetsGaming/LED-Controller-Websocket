"""Publishes the strips to Home Assistant over MQTT and runs the commands that come back."""
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import paho.mqtt.client as mqtt

from api.catalogue import CatalogueError
from service.ha_mapping import SERVER_TOPIC_ID, command_call, discovery_payload, state_payload, topic_id
from service.strip_service import ERROR_CODES, StripService
from utils.logger import LOGGER
from websocket.strip_hub import StripHub

ONLINE = "online"
OFFLINE = "offline"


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
        # One worker per strip keeps its commands in order and a slow strip from delaying the others.
        self._workers: dict[str, ThreadPoolExecutor] = {}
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
            workers = list(self._workers.values())
        # Outside the lock: loop_stop joins the paho thread, which may be waiting for it in a callback.
        self._client.disconnect()
        self._client.loop_stop()
        for worker in workers:
            worker.shutdown(wait=False, cancel_futures=True)

    def _publish(self, topic: str, payload: str) -> None:
        if not self._stopped:
            self._client.publish(topic, payload, retain=True)

    def _topic(self, strip_id: str, kind: str) -> str:
        return f"{self._settings.base_topic}/{topic_id(strip_id)}/{kind}"

    def _publish_state(self, strip: dict) -> None:
        self._publish(self._topic(strip["id"], "state"), json.dumps(state_payload(strip["state"])))

    def _publish_strip(self, strip: dict) -> None:
        config = discovery_payload(strip, self._settings.base_topic, self._version)
        self._publish(
            f"{self._settings.discovery_prefix}/device/ledctl_{topic_id(strip['id'])}/config", json.dumps(config)
        )
        self._publish(self._topic(strip["id"], "availability"), ONLINE)
        self._publish_state(strip)

    def _publish_all(self) -> None:
        with self._lock:
            self._publish(self._server_topic, ONLINE)
            for strip in self._hub.strips():
                self._publish_strip(strip)

    def _on_strip_event(self, event: str, strip: dict) -> None:
        # The hub thread is the only writer of strip states, so the given strip is the latest one.
        with self._lock:
            if event == "connected":
                self._publish_strip(strip)
            elif event == "changed":
                self._publish_state(strip)
            else:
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
            elif kind == "set" and strip_id is not None and not retained and not self._stopped:
                worker = self._workers.get(strip_id)
                if worker is None:
                    worker = self._workers[strip_id] = ThreadPoolExecutor(max_workers=1)
                worker.submit(self._run_command, strip_id, payload)

    def _run_command(self, strip_id: str, payload: bytes) -> None:
        try:
            command = json.loads(payload)
            method, args = command_call(command, self._service.get(strip_id)["state"])
            getattr(self._service, method)(strip_id, *args)
            return
        except (ValueError, RecursionError, CatalogueError, *ERROR_CODES) as error:
            LOGGER.warning("MQTT command to strip %r failed: %r", strip_id, str(error))
        except Exception:
            LOGGER.exception("MQTT command to strip %r failed", strip_id)
        # Home Assistant then shows what the strip really does.
        with self._lock:
            strip = self._hub.get(strip_id)
            if strip is not None:
                self._publish_state(strip)
