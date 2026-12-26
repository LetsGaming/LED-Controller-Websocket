import mimetypes
import os
import re
import secrets
import sys
from functools import partial
from pathlib import Path

from flask import Flask, request, send_file, send_from_directory
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from api.catalogue import CatalogueError
from api.led import create_led_blueprint
from service.mqtt_bridge import BridgeDisabled, MqttBridge, MqttSettings, StripConnected
from service.strip_service import ERROR_CODES, StripService, error_message
from utils.logger import LOGGER
from utils.utils import ROOT_DIR, config_unreadable, load_config
from websocket.strip_hub import StripHub

DEFAULT_API_PORT = 5000
DEFAULT_WEBSOCKET_PORT = 8888
MAX_PORT = 65535
MAX_BODY_BYTES = 64 * 1024
STRIP_STATUS = {"unknown_strip": 404, "strip_timeout": 504, "strip_error": 502}
HTTP_CODES = {400: "invalid_body", 404: "not_found", 405: "method_not_allowed"}

# The Windows registry can map .js to text/plain, and browsers then refuse the module script.
mimetypes.add_type("text/javascript", ".js")


def _error(status: int, code: str, message: str):
    LOGGER.warning("%s %r: %s %s: %r", request.method, request.path, status, code, message)
    return {"error": {"code": code, "message": message}}, status


def _invalid_args(error: CatalogueError):
    return _error(400, "invalid_args", str(error))


def _strip_failure(error: Exception):
    code = ERROR_CODES[type(error)]
    return _error(STRIP_STATUS[code], code, error_message(error))


def _strip_connected(error: StripConnected):
    return _error(409, "strip_connected", "The strip is connected and would publish itself again")


def _bridge_disabled(error: BridgeDisabled):
    return _error(503, "mqtt_disabled", "MQTT is not running")


def _http_failure(error: HTTPException):
    body, status = _error(error.code, HTTP_CODES.get(error.code, "invalid_body"), error.description)
    # The exception's own headers carry Allow for a 405.
    headers = [(name, value) for name, value in error.get_headers() if name != "Content-Type"]
    return body, status, headers


def _unexpected(error: Exception):
    LOGGER.exception("%s %r failed", request.method, request.path)
    return {"error": {"code": "internal", "message": "Internal error"}}, 500


def _favicon():
    return send_file(os.path.join(ROOT_DIR, "favicon.ico"), mimetype="image/vnd.microsoft.icon")


def _add_web_routes(app: Flask, web_dir: str) -> None:
    # One rule per file: a catch-all rule would turn the 405 of a POST-only API route into a 404.
    root = Path(web_dir).resolve()
    for file in root.rglob("*"):
        if file.is_file():
            name = file.relative_to(root).as_posix()
            view = partial(send_from_directory, root, name)
            app.add_url_rule(f"/{name}", endpoint=f"web:{name}", view_func=view)
            if name == "index.html":
                app.add_url_rule("/", endpoint="web:", view_func=view)


def _host_name(host: str) -> str:
    if host.startswith("["):
        return host[1:].partition("]")[0].lower()
    return host.partition(":")[0].rstrip(".").lower()


def create_app(
    service: StripService,
    allowed_origins: list[str],
    web_dir: str | None = None,
    bridge: MqttBridge | None = None,
    allowed_hosts: list[str] | None = None,
) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_BODY_BYTES
    if allowed_hosts:
        # Against DNS rebinding: a hostile page reaches the server under its own host name.
        @app.before_request
        def _check_host():
            if _host_name(request.host) not in allowed_hosts:
                return _error(403, "forbidden_host", "This host name is not in allowed_hosts")
    CORS(app, origins=allowed_origins)
    app.register_blueprint(create_led_blueprint(service, bridge))
    app.add_url_rule("/favicon.ico", view_func=_favicon)
    app.register_error_handler(CatalogueError, _invalid_args)
    for error_type in ERROR_CODES:
        app.register_error_handler(error_type, _strip_failure)
    app.register_error_handler(StripConnected, _strip_connected)
    app.register_error_handler(BridgeDisabled, _bridge_disabled)
    app.register_error_handler(HTTPException, _http_failure)
    app.register_error_handler(Exception, _unexpected)
    if web_dir and os.path.isdir(web_dir):
        _add_web_routes(app, web_dir)
    return app


def _section(config: dict, name: str) -> dict:
    section = config.get(name, {})
    if isinstance(section, dict):
        return section
    LOGGER.warning("Ignoring %r in config.json: it must be an object", name)
    return {}


def _port(section: dict, default: int) -> int:
    value = section.get("port", default)
    try:
        port = int(str(value))
    except ValueError:
        port = 0
    if 0 < port <= MAX_PORT:
        return port
    LOGGER.warning("Invalid port %r in config.json, defaulting to %s", value, default)
    return default


def _is_pattern(origin: str) -> bool:
    # flask-cors reads an entry with regex characters as a pattern and compiles it at startup.
    # flask-cors treats "*" as allow all, although it is not a valid pattern.
    if origin == "*":
        return True
    try:
        re.compile(origin)
    except re.error:
        LOGGER.warning("Dropping %r from allowed_origins: not a valid regular expression", origin)
        return False
    return True


def _allowed_origins(api: dict) -> list[str]:
    origins = api.get("allowed_origins", [])
    if isinstance(origins, list) and all(isinstance(origin, str) for origin in origins):
        return [origin for origin in origins if _is_pattern(origin)]
    LOGGER.warning("Invalid allowed_origins in config.json, allowing none")
    return []


def _allowed_hosts(api: dict) -> list[str]:
    hosts = api.get("allowed_hosts", [])
    if isinstance(hosts, list) and all(isinstance(host, str) and host for host in hosts):
        return [host.strip("[]").rstrip(".").lower() for host in hosts]
    LOGGER.warning("Invalid allowed_hosts in config.json, the Host check is off")
    return []


def _mqtt_text(section: dict, name: str, default: str) -> str:
    value = section.get(name, default)
    if isinstance(value, str):
        return value
    # The value is not logged, because it can be the password.
    LOGGER.warning("Ignoring mqtt %s in config.json: it must be a string", name)
    return default


def _mqtt_topic(section: dict, name: str, default: str) -> str:
    value = section.get(name, default)
    valid = (
        isinstance(value, str)
        and value != ""
        and not {"+", "#"} & set(value)
        and value.strip("/") == value
    )
    if valid:
        return value
    LOGGER.warning("Invalid mqtt %s %r in config.json, defaulting to %r", name, value, default)
    return default


def _mqtt_settings(config: dict) -> MqttSettings | None:
    section = _section(config, "mqtt")
    host = _mqtt_text(section, "host", "")
    if not host:
        return None
    try:
        # paho's network thread ends for good on a host name that cannot be encoded.
        host.encode("idna")
    except UnicodeError:
        LOGGER.warning("Invalid mqtt host %r in config.json, MQTT is off", host)
        return None
    return MqttSettings(
        host=host,
        port=_port(section, MqttSettings.port),
        username=_mqtt_text(section, "username", ""),
        password=_mqtt_text(section, "password", ""),
        base_topic=_mqtt_topic(section, "base_topic", MqttSettings.base_topic),
        discovery_prefix=_mqtt_topic(section, "discovery_prefix", MqttSettings.discovery_prefix),
    )


def _strip_key(config: dict) -> str:
    section = config.get("websocket", {})
    key = section.get("key", "") if isinstance(section, dict) else None
    if isinstance(key, str) and not config_unreadable():
        return key
    # Accepting every strip would undo what the owner wanted. The value is not logged.
    LOGGER.error("The strip key cannot be read from config.json. Every strip is refused until it is repaired")
    return secrets.token_hex()


def _version() -> str:
    try:
        return Path(ROOT_DIR, "VERSION").read_text(encoding="utf-8").strip() or "dev"
    except (OSError, ValueError):
        return "dev"


def _start_bridge(config: dict, hub: StripHub, service: StripService) -> MqttBridge | None:
    settings = _mqtt_settings(config)
    if settings is None:
        return None
    try:
        bridge = MqttBridge(hub, service, settings, _version())
        bridge.start()
    except Exception:
        LOGGER.exception("Could not start the MQTT bridge")
        return None
    return bridge


def main() -> None:
    config = load_config()
    api = _section(config, "api")
    key = _strip_key(config)
    if not key:
        LOGGER.warning("No strip key is set: every device on the network can register a strip")
    hub = StripHub(key=key)
    try:
        hub.start(_port(_section(config, "websocket"), DEFAULT_WEBSOCKET_PORT))
    except OSError:
        LOGGER.exception("Could not start the strip hub")
        sys.exit(1)
    bridge = None
    try:
        service = StripService(hub)
        bridge = _start_bridge(config, hub, service)
        app = create_app(
            service, _allowed_origins(api), os.path.join(ROOT_DIR, "web"), bridge, allowed_hosts=_allowed_hosts(api)
        )
        app.run(host="0.0.0.0", port=_port(api, DEFAULT_API_PORT))
    finally:
        if bridge is not None:
            bridge.stop()
        hub.stop()


if __name__ == "__main__":
    main()
