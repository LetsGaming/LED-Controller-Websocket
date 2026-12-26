from flask import Blueprint, request
from werkzeug.exceptions import BadRequest

from service.mqtt_bridge import BridgeDisabled, MqttBridge
from service.strip_service import StripService


def _body() -> dict:
    # Requiring a JSON content type forces a CORS preflight on cross-site posts.
    if not request.is_json:
        raise BadRequest("The content type must be application/json")
    try:
        body = request.get_json(silent=True)
    except RecursionError:
        body = None
    if not isinstance(body, dict):
        raise BadRequest("The body must be a JSON object")
    return body


def create_led_blueprint(service: StripService, bridge: MqttBridge | None = None) -> Blueprint:
    led = Blueprint("led", __name__, url_prefix="/led")

    @led.get("/strips")
    def strips():
        return {"data": service.list(), "refused": service.refused()}

    @led.get("/strips/<strip_id>")
    def strip(strip_id: str):
        return {"data": service.get(strip_id)}

    @led.post("/strips/<strip_id>/power")
    def power(strip_id: str):
        return {"data": service.set_power(strip_id, _body().get("on"))}

    @led.post("/strips/<strip_id>/brightness")
    def brightness(strip_id: str):
        return {"data": service.set_brightness(strip_id, _body().get("brightness"))}

    @led.post("/strips/<strip_id>/effect")
    def effect(strip_id: str):
        body = _body()
        return {"data": service.start_effect(
            strip_id, body.get("effect"), body.get("params"), body.get("brightness")
        )}

    @led.post("/strips/<strip_id>/schedule")
    def schedule(strip_id: str):
        return {"data": service.set_schedule(strip_id, _body())}

    @led.post("/strips/<strip_id>/range")
    def set_range(strip_id: str):
        return {"data": service.set_range(strip_id, _body())}

    @led.delete("/strips/<strip_id>/home-assistant")
    def forget(strip_id: str):
        if bridge is None:
            raise BridgeDisabled
        bridge.forget(strip_id)
        return {"data": {"removed": True}}

    @led.get("/effects")
    def effects():
        return {"data": service.effects()}

    @led.post("/all/set_online_state")
    def all_power():
        return {"results": service.all_power(_body().get("online"), field="online")}

    @led.post("/all/set_brightness")
    def all_brightness():
        return {"results": service.all_brightness(_body().get("brightness"))}

    @led.post("/all/<name>")
    def all_effect(name: str):
        return {"results": service.all_effect(name, _body())}

    return led
