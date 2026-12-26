import json
import logging
import socket
from dataclasses import asdict

import pytest

import app as server_app
from api.catalogue import EFFECTS
from service.mqtt_bridge import BridgeDisabled, StripConnected
from service.strip_service import StripService
from utils import utils
from websocket.strip_hub import StripError, StripTimeout, UnknownStrip

ORIGIN = "http://gui.local"
STATE = {"on": True, "brightness": 128, "rgb_color": None, "effect": None, "params": {}}


class FakeHub:
    def __init__(self):
        self.ids = ["a", "b"]
        self.sent = []
        self.failure = None
        self.refusals = 0

    def refused(self):
        return self.refusals

    def strips(self):
        return [self._strip(strip_id) for strip_id in self.ids]

    def get(self, strip_id):
        return self._strip(strip_id) if strip_id in self.ids else None

    def send(self, strip_id, command, args):
        if strip_id not in self.ids:
            raise UnknownStrip(strip_id)
        self.sent.append((strip_id, command, args))
        if self.failure:
            raise self.failure
        return self._strip(strip_id)

    def _strip(self, strip_id):
        return {"id": strip_id, "name": f"Strip {strip_id}", "state": dict(STATE)}


@pytest.fixture
def hub():
    return FakeHub()


@pytest.fixture
def client(hub):
    return server_app.create_app(StripService(hub), [ORIGIN]).test_client()


class FakeBridge:
    def __init__(self, failure=None):
        self.failure = failure
        self.forgotten = []

    def forget(self, strip_id):
        if self.failure:
            raise self.failure
        self.forgotten.append(strip_id)


def forget_client(hub, bridge):
    return server_app.create_app(StripService(hub), [ORIGIN], bridge=bridge).test_client()


def test_forget_route_clears_a_strip(hub):
    bridge = FakeBridge()

    response = forget_client(hub, bridge).delete("/led/strips/gone/home-assistant")

    assert response.status_code == 200
    assert response.json == {"data": {"removed": True}}
    assert bridge.forgotten == ["gone"]


def test_forget_route_refuses_a_connected_strip(hub):
    response = forget_client(hub, FakeBridge(StripConnected("a"))).delete("/led/strips/a/home-assistant")

    assert_error(response, 409, "strip_connected")


def test_forget_route_without_a_bridge(hub):
    assert_error(forget_client(hub, None).delete("/led/strips/a/home-assistant"), 503, "mqtt_disabled")


def test_forget_route_after_the_bridge_stopped(hub):
    response = forget_client(hub, FakeBridge(BridgeDisabled())).delete("/led/strips/a/home-assistant")

    assert_error(response, 503, "mqtt_disabled")


def strip(strip_id):
    return {"id": strip_id, "name": f"Strip {strip_id}", "state": STATE}


def assert_error(response, status, code):
    assert response.status_code == status
    assert response.is_json
    assert list(response.json) == ["error"]
    assert response.json["error"]["code"] == code
    assert response.json["error"]["message"]


def assert_all_ok(response):
    assert response.status_code == 200
    assert response.json == {
        "results": [{"id": i, "name": f"Strip {i}", "ok": True, "error": None} for i in "ab"]
    }


def test_list_strips(client):
    response = client.get("/led/strips")
    assert (response.status_code, response.json) == (200, {"data": [strip("a"), strip("b")], "refused": 0})


def test_list_reports_refused_strips(client, hub):
    hub.refusals = 2
    assert client.get("/led/strips").json["refused"] == 2


@pytest.mark.parametrize("section, expected", [
    ({}, ""), ({"key": ""}, ""), ({"key": "abc"}, "abc"),
])
def test_strip_key_is_read_from_the_config(section, expected):
    assert server_app._strip_key({"websocket": section}) == expected


def test_an_unusable_strip_key_refuses_every_strip_and_is_not_logged(caplog):
    key = server_app._strip_key({"websocket": {"key": 12345}})
    assert len(key) >= 32
    assert "12345" not in caplog.text


def test_a_config_that_cannot_be_read_refuses_every_strip(tmp_path, monkeypatch, caplog):
    (tmp_path / "config.json").write_text('{"websocket": {"key": "abc"}', encoding="utf-8")
    monkeypatch.setattr(utils, "ROOT_DIR", str(tmp_path))
    monkeypatch.setattr(utils, "_config", None)
    monkeypatch.setattr(utils, "_unreadable", False)
    assert len(server_app._strip_key(utils.load_config())) >= 32
    assert "abc" not in caplog.text


def test_a_missing_config_has_no_key(tmp_path, monkeypatch):
    monkeypatch.setattr(utils, "ROOT_DIR", str(tmp_path))
    monkeypatch.setattr(utils, "_config", None)
    monkeypatch.setattr(utils, "_unreadable", False)
    assert server_app._strip_key(utils.load_config()) == ""


def test_a_websocket_section_that_is_not_an_object_refuses_every_strip():
    assert len(server_app._strip_key({"websocket": "abc"})) >= 32


def test_list_without_strips_is_200(client, hub):
    hub.ids = []
    response = client.get("/led/strips")
    assert (response.status_code, response.json) == (200, {"data": [], "refused": 0})


def test_get_strip(client):
    response = client.get("/led/strips/a")
    assert (response.status_code, response.json) == (200, {"data": strip("a")})


@pytest.mark.parametrize("path, body, command, args", [
    ("power", {"on": False}, "set_power", {"on": False}),
    ("brightness", {"brightness": 0}, "set_brightness", {"brightness": 0}),
    ("effect", {"effect": "white"}, "start_effect", {"effect": "white", "params": {}}),
    ("effect", {"effect": "blink", "params": {"red": 1}}, "start_effect",
     {"effect": "blink", "params": {"red": 1}}),
    ("effect", {"effect": "blink", "brightness": 5}, "start_effect",
     {"effect": "blink", "params": {}, "brightness": 5}),
])
def test_strip_commands(client, hub, path, body, command, args):
    response = client.post(f"/led/strips/a/{path}", json=body)

    assert (response.status_code, response.json) == (200, {"data": strip("a")})
    assert hub.sent == [("a", command, args)]


def test_effects(client):
    response = client.get("/led/effects")

    assert response.status_code == 200
    assert response.json == {"data": json.loads(json.dumps([asdict(effect) for effect in EFFECTS.values()]))}


@pytest.mark.parametrize("path, body, command, args", [
    ("set_online_state", {"online": False}, "set_power", {"on": False}),
    ("set_brightness", {"brightness": 7}, "set_brightness", {"brightness": 7}),
    ("white", {}, "start_effect", {"effect": "white", "params": {}}),
    ("blink", {"red": 1}, "start_effect", {"effect": "blink", "params": {"red": 1}}),
])
def test_all_commands(client, hub, path, body, command, args):
    assert_all_ok(client.post(f"/led/all/{path}", json=body))
    assert sorted(hub.sent) == [("a", command, args), ("b", command, args)]


def test_all_reports_failures_with_200(client, hub):
    hub.failure = StripTimeout("No reply")

    response = client.post("/led/all/white", json={})

    assert response.status_code == 200
    assert [result["error"]["code"] for result in response.json["results"]] == ["strip_timeout"] * 2


@pytest.mark.parametrize("path", ["set_online_state", "set_brightness", "white"])
def test_get_on_all_is_405_json(client, hub, path):
    response = client.get(f"/led/all/{path}")

    assert_error(response, 405, "method_not_allowed")
    assert "POST" in response.headers["Allow"]
    assert hub.sent == []


@pytest.mark.parametrize("content_type", [None, "text/plain", "application/x-www-form-urlencoded"])
@pytest.mark.parametrize("path", [
    "/led/strips/a/power", "/led/strips/a/brightness", "/led/strips/a/effect",
    "/led/all/set_online_state", "/led/all/set_brightness", "/led/all/white",
])
def test_post_without_json_content_type_is_400(client, hub, path, content_type):
    body = '{"on": true, "online": true, "brightness": 1, "effect": "white"}' if path != "/led/all/white" else "{}"

    assert_error(client.post(path, data=body, content_type=content_type), 400, "invalid_body")
    assert hub.sent == []


@pytest.mark.parametrize("body", ["[1]", "null", '"x"', "{", "", "[" * 60_000])
@pytest.mark.parametrize("path", ["/led/strips/a/power", "/led/all/white"])
def test_post_with_json_array_is_400(client, hub, path, body):
    assert_error(client.post(path, data=body, content_type="application/json"), 400, "invalid_body")
    assert hub.sent == []


@pytest.mark.parametrize("path, body", [
    ("/led/strips/a/power", {}),
    ("/led/strips/a/brightness", {"brightness": 256}),
    ("/led/strips/a/effect", {}),
    ("/led/strips/a/effect", {"effect": "blink", "params": []}),
    ("/led/all/set_online_state", {"on": True}),
    ("/led/all/set_brightness", {"brightness": "1"}),
    ("/led/all/blink", {"speed": 0}),
])
def test_invalid_args_are_400_and_nothing_is_sent(client, hub, path, body):
    assert_error(client.post(path, json=body), 400, "invalid_args")
    assert hub.sent == []


def test_all_unknown_name_is_400(client, hub):
    assert_error(client.post("/led/all/nope", json={}), 400, "invalid_args")
    assert hub.sent == []


def test_unknown_strip_is_404_json(client, caplog):
    assert_error(client.get("/led/strips/x"), 404, "unknown_strip")
    assert_error(client.post("/led/strips/x/power", json={"on": True}), 404, "unknown_strip")
    assert [record.levelno for record in caplog.records] == [logging.WARNING] * 2


def test_unknown_url_is_404_json(client, caplog):
    assert_error(client.get("/nope"), 404, "not_found")
    assert [record.levelno for record in caplog.records] == [logging.WARNING]


@pytest.mark.parametrize("failure, status, code", [
    (StripTimeout("No reply"), 504, "strip_timeout"),
    (StripError("hardware", "LED write failed"), 502, "strip_error"),
])
def test_timeout_is_504(client, hub, caplog, failure, status, code):
    hub.failure = failure

    assert_error(client.post("/led/strips/a/power", json={"on": True}), status, code)
    assert [record.levelno for record in caplog.records] == [logging.WARNING]


def test_unhandled_error_is_json_500_and_logged(client, hub, caplog):
    hub.failure = RuntimeError("secret detail")

    response = client.post("/led/strips/a/power", json={"on": True})

    assert_error(response, 500, "internal")
    assert "secret detail" not in response.text
    [record] = caplog.records
    assert record.exc_info[1] is hub.failure


def test_cors_allows_only_configured_origins(client):
    allowed = client.get("/led/strips", headers={"Origin": ORIGIN})
    denied = client.get("/led/strips", headers={"Origin": "http://evil.example"})

    assert allowed.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert "Access-Control-Allow-Origin" not in denied.headers


def test_cors_with_no_origins_allows_none(hub):
    client = server_app.create_app(StripService(hub), []).test_client()

    response = client.get("/led/strips", headers={"Origin": ORIGIN})

    assert "Access-Control-Allow-Origin" not in response.headers


def test_favicon(client):
    with client.get("/favicon.ico") as response:
        assert response.status_code == 200


class Recorder:
    def __init__(self, monkeypatch, tmp_path, config):
        self.calls = []
        if config is not None:
            (tmp_path / "config.json").write_bytes(config)
        monkeypatch.setattr(utils, "ROOT_DIR", str(tmp_path))
        monkeypatch.setattr(utils, "_config", None)
        monkeypatch.setattr(server_app.StripHub, "start", lambda hub, port: self.calls.append(("hub", port)))
        monkeypatch.setattr(server_app.StripHub, "stop", lambda hub: self.calls.append(("stop",)))
        monkeypatch.setattr(
            server_app.Flask, "run", lambda app, host, port: self.calls.append(("api", port))
        )


@pytest.mark.parametrize("config", [
    None,
    b"{",
    b"[]",
    b"\xff\xfe\x00",
    b'{"api": [], "websocket": 1}',
    b'{"api": {"port": "x", "allowed_origins": "*"}, "websocket": {"port": 70000}}',
    b'{"api": {"port": null, "allowed_origins": [1]}, "websocket": {"port": true}}',
])
def test_main_uses_defaults_for_a_missing_or_broken_config(monkeypatch, tmp_path, config):
    recorder = Recorder(monkeypatch, tmp_path, config)

    server_app.main()

    assert recorder.calls == [("hub", 8888), ("api", 5000), ("stop",)]


def test_main_uses_the_configured_ports(monkeypatch, tmp_path):
    config = b'\xef\xbb\xbf{"api": {"port": "5001"}, "websocket": {"port": 8889}}'
    recorder = Recorder(monkeypatch, tmp_path, config)

    server_app.main()

    assert recorder.calls == [("hub", 8889), ("api", 5001), ("stop",)]


def test_main_exits_if_the_websocket_port_is_busy(monkeypatch, tmp_path, caplog):
    with socket.socket() as busy:
        busy.bind(("0.0.0.0", 0))
        busy.listen()
        monkeypatch.setattr(utils, "_config", {"websocket": {"port": busy.getsockname()[1]}})
        monkeypatch.setattr(server_app.Flask, "run", lambda *args, **kwargs: pytest.fail("API started"))

        with pytest.raises(SystemExit) as exit_info:
            server_app.main()

    assert exit_info.value.code == 1
    assert any(record.levelno == logging.ERROR for record in caplog.records)


@pytest.mark.parametrize("path, body, field", [
    ("/led/all/set_online_state", {"online": "yes"}, "online"),
    ("/led/strips/a/power", {"on": "yes"}, "on"),
])
def test_bad_power_value_names_the_field(client, path, body, field):
    response = client.post(path, json=body)

    assert response.json["error"]["message"] == f"{field} must be a boolean"


@pytest.mark.parametrize("method, path, body", [
    ("GET", "/led/strips/x%0Aforged", None),
    ("POST", "/led/strips/x%0Aforged/power", {"on": True}),
])
def test_strip_id_cannot_add_a_log_line(client, caplog, method, path, body):
    response = client.open(path, method=method, json=body)

    assert response.json["error"]["message"] == r"Unknown strip: 'x\nforged'"
    [record] = caplog.records
    assert "\n" not in record.getMessage()


def test_invalid_origin_pattern_is_dropped(monkeypatch, tmp_path, caplog):
    config = json.dumps({"api": {"allowed_origins": ["http://[bad", ORIGIN]}}).encode()
    Recorder(monkeypatch, tmp_path, config)
    apps = []
    monkeypatch.setattr(server_app.Flask, "run", lambda app, host, port: apps.append(app))

    server_app.main()

    response = apps[0].test_client().get("/led/strips", headers={"Origin": ORIGIN})
    assert response.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert any(r.levelno == logging.WARNING and "http://[bad" in r.getMessage() for r in caplog.records)


def test_wildcard_origin_allows_every_origin(hub):
    origins = server_app._allowed_origins({"allowed_origins": ["*"]})
    client = server_app.create_app(StripService(hub), origins).test_client()

    response = client.get("/led/strips", headers={"Origin": "http://any.example"})

    assert "Access-Control-Allow-Origin" in response.headers


def test_oversized_body_is_a_json_error(client, hub):
    body = json.dumps({"on": True, "padding": "x" * 64 * 1024})

    response = client.post("/led/strips/a/power", data=body, content_type="application/json")

    assert_error(response, 413, "invalid_body")
    assert hub.sent == []


def test_preflight_from_an_unlisted_origin_is_not_allowed(client):
    def preflight(origin):
        headers = {"Origin": origin, "Access-Control-Request-Method": "POST",
                   "Access-Control-Request-Headers": "content-type"}
        return client.options("/led/all/set_brightness", headers=headers)

    assert preflight(ORIGIN).headers["Access-Control-Allow-Origin"] == ORIGIN
    assert "Access-Control-Allow-Origin" not in preflight("http://evil.example").headers


INDEX = b"<!doctype html><title>gui</title>"


@pytest.fixture
def web_dir(tmp_path):
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_bytes(INDEX)
    (web / "assets" / "app.js").write_bytes(b"export {}")
    (tmp_path / "secret.txt").write_bytes(b"secret")
    return web


@pytest.fixture
def web_client(hub, web_dir):
    return server_app.create_app(StripService(hub), [ORIGIN], str(web_dir)).test_client()


@pytest.mark.parametrize("path, content", [
    ("/", INDEX),
    ("/index.html", INDEX),
    ("/assets/app.js", b"export {}"),
])
def test_web_files_are_served(web_client, path, content):
    with web_client.get(path) as response:
        assert (response.status_code, response.data) == (200, content)


def test_web_leaves_the_api_unchanged(web_client, hub):
    assert web_client.get("/led/strips").json == {"data": [strip("a"), strip("b")], "refused": 0}
    assert_error(web_client.get("/led/all/white"), 405, "method_not_allowed")
    assert_error(web_client.get("/led/nope"), 404, "not_found")
    with web_client.get("/favicon.ico") as response:
        assert response.mimetype == "image/vnd.microsoft.icon"
    assert hub.sent == []


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("path", ["/nope", "/assets", "/assets/nope.js"])
def test_web_unknown_path_is_404_json(web_client, method, path):
    assert_error(web_client.open(path, method=method), 404, "not_found")


@pytest.mark.parametrize("path", ["/", "/assets/app.js"])
def test_post_to_a_web_file_is_405_json(web_client, path):
    response = web_client.post(path)

    assert_error(response, 405, "method_not_allowed")
    assert "GET" in response.headers["Allow"]


@pytest.mark.parametrize("path", [
    "/../secret.txt",
    "/assets/../../secret.txt",
    "/%2e%2e/secret.txt",
    "/%2e%2e%2fsecret.txt",
    "/assets/%2e%2e/%2e%2e/secret.txt",
    "/..%5csecret.txt",
    "/assets%5c..%5c..%5csecret.txt",
    "/..\\secret.txt",
    "/%252e%252e%252fsecret.txt",
])
def test_web_paths_cannot_escape(web_client, path):
    assert_error(web_client.get(path), 404, "not_found")


@pytest.mark.parametrize("web_dir_name", [None, "missing"])
def test_without_a_web_dir_there_is_no_web_route(hub, tmp_path, web_dir_name):
    web = web_dir_name and str(tmp_path / web_dir_name)
    client = server_app.create_app(StripService(hub), [], web).test_client()

    assert_error(client.get("/"), 404, "not_found")
    assert_error(client.post("/"), 404, "not_found")


@pytest.mark.parametrize("built, status", [(True, 200), (False, 404)])
def test_main_serves_web_next_to_the_server_if_present(monkeypatch, tmp_path, built, status):
    if built:
        (tmp_path / "web").mkdir()
        (tmp_path / "web" / "index.html").write_bytes(INDEX)
    Recorder(monkeypatch, tmp_path, None)
    monkeypatch.setattr(server_app, "ROOT_DIR", str(tmp_path))
    apps = []
    monkeypatch.setattr(server_app.Flask, "run", lambda app, host, port: apps.append(app))

    server_app.main()

    with apps[0].test_client().get("/") as response:
        assert response.status_code == status


@pytest.mark.parametrize("config", [
    {}, {"mqtt": {}}, {"mqtt": []}, {"mqtt": {"host": ""}}, {"mqtt": {"host": 5}},
])
def test_mqtt_is_off_without_a_host(config):
    assert server_app._mqtt_settings(config) is None


def test_mqtt_settings_and_hidden_password():
    settings = server_app._mqtt_settings({"mqtt": {
        "host": "broker", "port": "x", "username": "u", "password": "hunter2", "base_topic": "home/leds",
    }})

    assert (settings.host, settings.port, settings.username) == ("broker", 1883, "u")
    assert (settings.base_topic, settings.discovery_prefix) == ("home/leds", "homeassistant")
    assert settings.password == "hunter2" and "hunter2" not in repr(settings)


@pytest.mark.parametrize("key", ["base_topic", "discovery_prefix"])
@pytest.mark.parametrize("topic", [1, "", "a+", "#", "/a", "a/"])
def test_mqtt_bad_topic_falls_back(caplog, key, topic):
    settings = server_app._mqtt_settings({"mqtt": {"host": "broker", key: topic}})

    assert getattr(settings, key) == {"base_topic": "ledctl", "discovery_prefix": "homeassistant"}[key]
    assert any(r.levelno == logging.WARNING and key in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("fails", [False, True])
def test_main_runs_the_bridge_inside_the_hub(monkeypatch, tmp_path, caplog, fails):
    recorder = Recorder(monkeypatch, tmp_path, b'{"mqtt": {"host": "127.0.0.1"}}')
    (tmp_path / "VERSION").write_text("v9\n")
    monkeypatch.setattr(server_app, "ROOT_DIR", str(tmp_path))

    class Bridge:
        def __init__(self, hub, service, settings, version):
            self.version = version

        def start(self):
            recorder.calls.append(("bridge", self.version))
            if fails:
                raise ValueError("broken")

        def stop(self):
            recorder.calls.append(("bridge stop",))

    monkeypatch.setattr(server_app, "MqttBridge", Bridge)

    server_app.main()

    stopped = [] if fails else [("bridge stop",)]
    assert recorder.calls == [("hub", 8888), ("bridge", "v9"), ("api", 5000), *stopped, ("stop",)]
    assert any(r.levelno == logging.ERROR for r in caplog.records) == fails


@pytest.mark.parametrize("host", ["a..b", "x" * 64])
def test_mqtt_is_off_for_an_unusable_host(caplog, host):
    assert server_app._mqtt_settings({"mqtt": {"host": host}}) is None
    assert any(r.levelno == logging.WARNING and "host" in r.getMessage() for r in caplog.records)


def test_schedule_changes_are_forwarded(client, hub):
    response = client.post("/led/strips/a/schedule", json={"enabled": False, "off_time": "01:30"})
    assert response.status_code == 200
    assert hub.sent == [("a", "set_schedule", {"enabled": False, "off_time": "01:30"})]


@pytest.mark.parametrize("body", [{}, {"nope": 1}, {"on_time": "24:00"}, {"sunset_offset": 121}])
def test_bad_schedule_changes_are_not_sent(client, hub, body):
    response = client.post("/led/strips/a/schedule", json=body)
    assert (response.status_code, response.get_json()["error"]["code"]) == (400, "invalid_args")
    assert hub.sent == []


def test_range_is_forwarded(client, hub):
    response = client.post("/led/strips/a/range", json={"first": 1, "last": 5, "color": [255, 0, 0]})
    assert response.status_code == 200
    assert hub.sent == [("a", "set_range", {"first": 1, "last": 5, "color": [255, 0, 0], "clear": False})]


@pytest.mark.parametrize("body", [
    {}, {"first": 0, "last": 5, "color": [1, 2, 3]}, {"first": 5, "last": 4, "color": [1, 2, 3]},
    {"first": 1, "last": 10001, "color": [1, 2, 3]}, {"first": 1, "last": 2, "color": [1, 2]},
    {"first": 1, "last": 2, "color": [1, 2, 3], "clear": 1}, {"first": 1, "last": 2, "color": [1, 2, 3], "x": 1},
])
def test_bad_range_is_not_sent(client, hub, body):
    response = client.post("/led/strips/a/range", json=body)
    assert (response.status_code, response.get_json()["error"]["code"]) == (400, "invalid_args")
    assert hub.sent == []


def test_every_host_name_is_accepted_by_default(client):
    assert client.get("/led/strips", headers={"Host": "evil.example"}).status_code == 200


@pytest.fixture
def guarded(hub):
    hosts = server_app._allowed_hosts({"allowed_hosts": ["LED.local", "192.168.2.10", "::1"]})
    return server_app.create_app(StripService(hub), [], allowed_hosts=hosts).test_client()


@pytest.mark.parametrize("host", ["led.local", "Led.Local:5000", "led.local.", "192.168.2.10:5000", "[::1]:5000"])
def test_a_listed_host_name_is_accepted(guarded, host):
    assert guarded.get("/led/strips", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("host", ["evil.example", "led.local.evil.example", "192.168.2.11", "[::2]:5000"])
def test_an_unlisted_host_name_is_refused(guarded, host):
    response = guarded.post("/led/strips/a/power", json={"on": True}, headers={"Host": host})
    assert response.status_code == 403
    assert response.get_json()["error"]["code"] == "forbidden_host"


@pytest.mark.parametrize("value", ["led.local", [1], [""], None])
def test_invalid_allowed_hosts_turn_the_check_off(value, caplog):
    assert server_app._allowed_hosts({"allowed_hosts": value}) == []
    assert "allowed_hosts" in caplog.text


def test_main_passes_the_allowed_hosts(monkeypatch, tmp_path):
    Recorder(monkeypatch, tmp_path, b'{"api": {"allowed_hosts": ["led.local"]}}')
    created = []
    create = server_app.create_app
    monkeypatch.setattr(
        server_app, "create_app", lambda *args, **kwargs: created.append(kwargs) or create(*args, **kwargs)
    )
    server_app.main()
    assert created[0]["allowed_hosts"] == ["led.local"]
