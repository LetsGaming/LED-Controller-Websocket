import asyncio
import inspect
import json
import threading
import time

import pytest
from websockets.asyncio.server import serve

from websocket import websocket_handler
from websocket.websocket_handler import WebSocketHandlerClient

WAIT = 5.0


@pytest.fixture
def controller(make_controller):
    return make_controller()


@pytest.fixture
def handler(controller):
    return WebSocketHandlerClient("strip-0", "desk", "ws://127.0.0.1:1", controller)


def command(name, args, request_id="r1"):
    return {"type": "command", "request_id": request_id, "command": name, "args": args}


def run_against(controller, session, name="desk", retry_seconds=0.05):
    """Runs the client against a server that hands each connection to session(socket, done)."""

    async def scenario():
        done = asyncio.get_running_loop().create_future()

        async def serve_one(socket):
            try:
                await session(socket, done)
            except Exception as error:
                if not done.done():
                    done.set_exception(error)

        async with serve(serve_one, "127.0.0.1", 0) as server:
            uri = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
            client = WebSocketHandlerClient("strip-0", name, uri, controller, retry_seconds=retry_seconds)
            task = asyncio.create_task(client.run())
            try:
                async with asyncio.timeout(WAIT * 2):
                    return await done
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    return asyncio.run(scenario())


async def receive(socket):
    async with asyncio.timeout(WAIT):
        return json.loads(await socket.recv())


async def receive_type(socket, kind):
    while True:
        message = await receive(socket)
        if message["type"] == kind:
            return message


@pytest.mark.parametrize("args,code", [
    ({"brightness": 999}, "invalid_args"),
    ({"brightness": "x"}, "invalid_args"),
    ({}, "invalid_args"),
])
def test_bad_brightness_is_an_error(handler, args, code):
    result = handler.execute(command("set_brightness", args))
    assert (result["type"], result["request_id"], result["ok"]) == ("result", "r1", False)
    assert result["error"]["code"] == code
    assert result["state"] == handler.controller.state()


def test_zero_and_false_are_kept(handler):
    result = handler.execute(command("set_brightness", {"brightness": 0}))
    assert (result["ok"], result["error"], result["state"]["brightness"]) == (True, None, 0)
    result = handler.execute(command("set_power", {"on": False}))
    assert result["ok"] is True
    assert result["state"]["on"] is False


def test_start_effect(handler):
    result = handler.execute(command("start_effect", {"effect": "blink", "params": {"speed": 3}}))
    assert result["ok"] is True
    assert (result["state"]["effect"], result["state"]["params"]["speed"]) == ("blink", 3)


def test_start_effect_with_brightness(handler):
    result = handler.execute(command("start_effect", {"effect": "blink", "params": {}, "brightness": 7}))
    assert (result["ok"], result["state"]["brightness"]) == (True, 7)


@pytest.mark.parametrize("name", ["nope", None, ["set_power"]])
def test_unknown_command(handler, name):
    assert handler.execute(command(name, {}))["error"]["code"] == "unknown_command"


@pytest.mark.parametrize("message", [
    command("set_power", None),
    command("set_power", [True]),
    command("set_power", {"on": None}),
    command("start_effect", {}),
    command("start_effect", {"effect": "blink", "params": [1]}),
])
def test_bad_arguments_are_an_error(handler, message):
    assert handler.execute(message)["error"]["code"] == "invalid_args"


def test_error_message_is_bounded(handler):
    result = handler.execute(command("start_effect", {"effect": "x" * 100_000}))
    assert len(result["error"]["message"]) <= 200


def test_unexpected_failure_is_an_error(handler, monkeypatch):
    def broken(value):
        raise RuntimeError("boom")

    # Undone before the controller fixture turns the strip off.
    with monkeypatch.context() as patch:
        patch.setattr(handler.controller, "set_power", broken)
        assert handler.execute(command("set_power", {"on": True}))["error"]["code"] == "failed"


def test_hello_and_command(controller):
    async def session(socket, done):
        hello = await receive(socket)
        for junk in ("{", "[]", '{"type":"other"}', '{"type":"command"}', "[" * 50_000):
            await socket.send(junk)
        await socket.send(json.dumps(command("set_brightness", {"brightness": 7})))
        done.set_result((hello, await receive_type(socket, "result")))

    expected_state = controller.state()
    hello, result = run_against(controller, session)
    assert hello == {"type": "hello", "protocol": 2, "id": "strip-0", "name": "desk", "state": expected_state}
    assert (result["request_id"], result["ok"], result["state"]["brightness"]) == ("r1", True, 7)


def test_long_name_is_truncated(controller):
    async def session(socket, done):
        done.set_result(await receive(socket))

    assert run_against(controller, session, name="n" * 200)["name"] == "n" * 128


def test_reconnect_waits_and_does_not_recurse(controller, monkeypatch):
    depths, hellos = [], []
    connect = websocket_handler.connect

    def recording_connect(uri, **kwargs):
        depths.append(len(inspect.stack(0)))
        return connect(uri, **kwargs)

    monkeypatch.setattr(websocket_handler, "connect", recording_connect)

    async def session(socket, done):
        await receive(socket)
        hellos.append(time.perf_counter())
        await socket.close()
        if len(hellos) == 20:
            done.set_result(None)

    run_against(controller, session)
    assert min(later - earlier for earlier, later in zip(hellos, hellos[1:])) >= 0.05
    assert len(set(depths)) == 1


def test_local_change_is_pushed(controller):
    async def session(socket, done):
        await receive(socket)
        threading.Thread(target=controller.set_power, args=(True,)).start()
        done.set_result(await receive(socket))

    assert run_against(controller, session) == {"type": "state", "state": controller.state()}


def test_change_after_reconnect_is_pushed(controller):
    connections = []

    async def session(socket, done):
        await receive(socket)
        connections.append(socket)
        if len(connections) == 1:
            await socket.close()
            return
        await asyncio.to_thread(controller.set_power, True)
        done.set_result(await receive(socket))

    assert run_against(controller, session)["state"]["on"] is True


def test_system_proxy_is_not_used(controller, monkeypatch):
    for variable in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(variable, raising=False)
    for variable in ("ws_proxy", "http_proxy"):
        monkeypatch.setenv(variable, "http://127.0.0.1:1")

    async def session(socket, done):
        done.set_result((await receive(socket))["type"])

    assert run_against(controller, session) == "hello"


def test_state_is_pushed_after_a_result(controller, monkeypatch):
    execute = WebSocketHandlerClient.execute

    def change_before_the_result_is_sent(self, message):
        result = execute(self, message)
        controller.set_power(True)
        time.sleep(0.2)
        return result

    monkeypatch.setattr(WebSocketHandlerClient, "execute", change_before_the_result_is_sent)

    async def session(socket, done):
        await receive(socket)
        await socket.send(json.dumps(command("set_power", {"on": False})))
        await receive_type(socket, "result")
        done.set_result(await receive(socket))

    assert run_against(controller, session)["state"]["on"] is True


@pytest.mark.parametrize("key, sent", [("s3cret", "s3cret"), ("", None)])
def test_hello_carries_the_key_only_when_one_is_set(controller, key, sent):
    async def scenario():
        hellos = asyncio.get_running_loop().create_future()

        async def serve_one(socket):
            hellos.set_result(await receive(socket))

        async with serve(serve_one, "127.0.0.1", 0) as server:
            uri = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
            task = asyncio.create_task(WebSocketHandlerClient("strip-0", "desk", uri, controller, key=key).run())
            try:
                async with asyncio.timeout(WAIT):
                    return await hellos
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    assert asyncio.run(scenario()).get("key") == sent


def test_a_refused_key_says_what_to_do_and_is_not_logged(controller, caplog):
    async def session(socket, done):
        await receive(socket)
        await socket.close(1008, "wrong or missing strip key")
        await asyncio.sleep(0.2)
        done.set_result(None)

    async def scenario():
        done = asyncio.get_running_loop().create_future()

        async def serve_one(socket):
            await session(socket, done)

        async with serve(serve_one, "127.0.0.1", 0) as server:
            uri = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
            client = WebSocketHandlerClient("strip-0", "desk", uri, controller, retry_seconds=5, key="s3cret")
            task = asyncio.create_task(client.run())
            try:
                async with asyncio.timeout(WAIT):
                    await done
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())
    assert "led-update --strip-command" in caplog.text
    assert "s3cret" not in caplog.text


def test_reconnect_after_policy_violation_waits(controller):
    times = []

    async def session(socket, done):
        await receive(socket)
        times.append(time.perf_counter())
        if len(times) == 2:
            done.set_result(None)
        else:
            await socket.close(1008, "invalid hello")

    run_against(controller, session, retry_seconds=0.3)
    # Windows timers can fire one clock tick early.
    assert times[1] - times[0] >= 0.28


def test_change_during_the_retry_wait_is_in_the_next_hello(controller):
    hellos = []

    async def session(socket, done):
        hellos.append(await receive(socket))
        if len(hellos) == 2:
            done.set_result(None)
            return
        await socket.close()
        await asyncio.sleep(0.1)
        assert len(hellos) == 1
        await asyncio.to_thread(controller.set_brightness, 11)

    run_against(controller, session, retry_seconds=0.5)
    assert [hello["state"]["brightness"] == 11 for hello in hellos] == [False, True]


def test_set_schedule_without_a_schedule_is_refused(handler):
    result = handler.execute(command("set_schedule", {"enabled": True}))
    assert (result["ok"], result["error"]["code"]) == (False, "invalid_args")


def test_set_range(handler):
    result = handler.execute(command("set_range", {"first": 1, "last": 2, "color": [1, 2, 3]}))
    assert (result["ok"], result["state"]["effect"]) == (True, "ranges")
