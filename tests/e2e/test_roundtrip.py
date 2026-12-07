import json
import urllib.error
import urllib.request

# A system proxy must not capture loopback requests.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def get(url):
    with OPENER.open(url, timeout=20) as response:
        return json.loads(response.read())


def post(url, body):
    request = urllib.request.Request(
        url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    try:
        with OPENER.open(request, timeout=20) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def test_set_brightness_round_trip(stack):
    strips = get(f"{stack.url}/led/connected_controller")["data"]
    sid = strips[0]["id"]
    assert post(f"{stack.url}/led/set_online_state/{sid}", {"online": True})[0] == 200
    assert post(f"{stack.url}/led/set_brightness/{sid}", {"brightness": 100})[0] == 200
    assert get(f"{stack.url}/led/get_brightness/{sid}")["message"]["data"] == 100
