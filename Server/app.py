import mimetypes
import os
import re
import sys
from functools import partial
from pathlib import Path

from flask import Flask, request, send_file, send_from_directory
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from api.catalogue import CatalogueError
from api.led import create_led_blueprint
from service.strip_service import ERROR_CODES, StripService, error_message
from utils.logger import LOGGER
from utils.utils import ROOT_DIR, load_config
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


def create_app(service: StripService, allowed_origins: list[str], web_dir: str | None = None) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_BODY_BYTES
    CORS(app, origins=allowed_origins)
    app.register_blueprint(create_led_blueprint(service))
    app.add_url_rule("/favicon.ico", view_func=_favicon)
    app.register_error_handler(CatalogueError, _invalid_args)
    for error_type in ERROR_CODES:
        app.register_error_handler(error_type, _strip_failure)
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


def main() -> None:
    config = load_config()
    api = _section(config, "api")
    hub = StripHub()
    try:
        hub.start(_port(_section(config, "websocket"), DEFAULT_WEBSOCKET_PORT))
    except OSError:
        LOGGER.exception("Could not start the strip hub")
        sys.exit(1)
    try:
        app = create_app(StripService(hub), _allowed_origins(api), os.path.join(ROOT_DIR, "web"))
        app.run(host="0.0.0.0", port=_port(api, DEFAULT_API_PORT))
    finally:
        hub.stop()


if __name__ == "__main__":
    main()
