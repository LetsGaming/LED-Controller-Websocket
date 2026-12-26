import asyncio
import concurrent.futures
import copy
import hmac
import json
import threading
import time
import uuid
from collections.abc import Callable
from http import HTTPStatus

from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed
from websockets.frames import CloseCode
from websockets.http11 import Request, Response

from api.schedule import is_complete
from utils.logger import LOGGER

PROTOCOL = 2
MAX_MESSAGE_BYTES = 65536
MAX_IDENTITY_LENGTH = 128
MAX_NAME_LENGTH = 64
# Far above a home, so that a faulty or hostile device cannot fill the memory and Home Assistant with strips.
MAX_STRIPS = 64
# One Pi drives two strips. The limit keeps one device from taking every place.
MAX_STRIPS_PER_HOST = 8
WRONG_KEY = "wrong or missing strip key"
# A refused strip tries again every few seconds, so one that stopped trying drops out of the count soon.
REFUSAL_SECONDS = 60
MAX_PARAMS = 16
MAX_PARAM_VALUE = 1_000_000
MAX_READING = 10**12
READINGS = ("watts", "energy_wh")
MAX_COLORS = 8


class UnknownStrip(Exception):
    pass


class StripTimeout(Exception):
    pass


class StripError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _disconnected() -> StripError:
    return StripError("disconnected", "The strip disconnected before it replied")


class _BadMessage(Exception):
    pass


def _parse(raw: str | bytes) -> dict:
    try:
        message = json.loads(raw)
    except (ValueError, RecursionError):
        raise _BadMessage("invalid message") from None
    if not isinstance(message, dict):
        raise _BadMessage("invalid message")
    return message


def _is_int(value, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def _is_rgb(value) -> bool:
    return isinstance(value, list) and len(value) == 3 and all(_is_int(part, 0, 255) for part in value)


def _is_param(key: str, value) -> bool:
    if len(key) > MAX_NAME_LENGTH:
        return False
    if _is_int(value, -MAX_PARAM_VALUE, MAX_PARAM_VALUE):
        return True
    return key == "colors" and isinstance(value, list) and len(value) <= MAX_COLORS and all(map(_is_rgb, value))


def _is_power(value) -> bool:
    # The range check also rejects NaN and infinity.
    return isinstance(value, dict) and all(
        type(value.get(key)) in (int, float) and 0 <= value[key] <= MAX_READING for key in READINGS
    )


def _parse_state(value) -> dict:
    """Rejects everything outside the contract, so that copying and serialising a cached state cannot fail."""
    if not isinstance(value, dict):
        raise _BadMessage("invalid state")
    try:
        on, brightness, rgb, effect, params = (
            value[key] for key in ("on", "brightness", "rgb_color", "effect", "params")
        )
    except KeyError:
        raise _BadMessage("invalid state") from None
    valid = (
        type(on) is bool
        and _is_int(brightness, 0, 255)
        and (rgb is None or _is_rgb(rgb))
        and (effect is None or (isinstance(effect, str) and len(effect) <= MAX_NAME_LENGTH))
        and isinstance(params, dict)
        and len(params) <= MAX_PARAMS
        and all(_is_param(key, param) for key, param in params.items())
        and ("power" not in value or _is_power(value["power"]))
        and ("schedule" not in value or is_complete(value["schedule"]))
    )
    if not valid:
        raise _BadMessage("invalid state")
    state = {"on": on, "brightness": brightness, "rgb_color": rgb, "effect": effect, "params": params}
    # Older strips send no power readings.
    if "power" in value:
        state["power"] = {key: value["power"][key] for key in READINGS}
    if "schedule" in value:
        state["schedule"] = value["schedule"]
    return state


def _reject_browsers(socket: ServerConnection, request: Request) -> Response | None:
    # Browsers always send Origin and strips never do. Any web page could otherwise register as a strip.
    if "Origin" not in request.headers:
        return None
    LOGGER.warning("Rejecting a browser connection from %s", socket.remote_address)
    return socket.respond(HTTPStatus.FORBIDDEN, "Browser connections are not allowed\n")


def _host(socket: ServerConnection) -> str | None:
    address = socket.remote_address
    return address[0] if address else None


class _Connection:
    def __init__(self, socket: ServerConnection, strip_id: str, name: str, state: dict):
        self.socket = socket
        self.host = _host(socket)
        self.id = strip_id
        self.name = name
        self.state = state
        # A reply of None means that no result can arrive any more.
        self.pending: dict[str, asyncio.Future] = {}

    def strip(self, state: dict | None = None) -> dict:
        return {"id": self.id, "name": self.name, "state": copy.deepcopy(state or self.state)}

    def receive(self, raw: str | bytes) -> bool:
        """Returns whether the message set the state."""
        message = _parse(raw)
        kind = message.get("type")
        if kind == "state":
            self.state = _parse_state(message.get("state"))
            return True
        if kind == "result":
            return self._receive_result(message)
        raise _BadMessage("unknown message type")

    def _receive_result(self, message: dict) -> bool:
        request_id, ok, error = message.get("request_id"), message.get("ok"), message.get("error")
        state = _parse_state(message.get("state"))
        if not isinstance(request_id, str) or type(ok) is not bool:
            raise _BadMessage("invalid result")
        if not ok and not (
            isinstance(error, dict)
            and isinstance(error.get("code"), str)
            and isinstance(error.get("message"), str)
        ):
            raise _BadMessage("invalid result")
        reply = self.pending.get(request_id)
        if reply is None or reply.done():
            return False
        self.state = state
        reply.set_result((ok, error, state))
        return True

    def fail_pending(self) -> None:
        for reply in self.pending.values():
            if not reply.done():
                reply.set_result(None)


class StripHub:
    """Owns the strip connections on a private event loop. All public methods are thread-safe."""

    def __init__(self, hello_timeout: float = 10.0, key: str = ""):
        """With a key, only strips that send it are accepted."""
        self._hello_timeout = hello_timeout
        self._key = key.encode("utf-8", "surrogatepass")
        # The time of the last refusal for each address. Protected by the lock.
        self._refused: dict[str | None, float] = {}
        self._lifecycle = threading.Lock()
        # Only the loop thread writes the connections. The lock protects readers on other threads.
        self._lock = threading.Lock()
        self._connections: dict[str, _Connection] = {}
        self._closing: set[asyncio.Task] = set()
        self._listeners: list[Callable[[str, dict], None]] = []
        self._thread = None
        self._loop = None
        self._stopping = None

    def start(self, port: int, host: str = "0.0.0.0") -> int:
        with self._lifecycle:
            if self._thread is not None:
                raise RuntimeError("The strip hub is already running")
            ready = concurrent.futures.Future()
            thread = threading.Thread(target=lambda: asyncio.run(self._serve(host, port, ready)), daemon=True)
            thread.start()
            bound_port = ready.result()
            self._thread = thread
        LOGGER.info("Strip hub listening on %s port %s", host, bound_port)
        return bound_port

    def stop(self) -> None:
        with self._lifecycle:
            if self._thread is None:
                return
            loop, self._loop = self._loop, None
            loop.call_soon_threadsafe(self._stopping.set)
            self._thread.join()
            self._thread = None

    def subscribe(self, listener: Callable[[str, dict], None]) -> None:
        """Calls listener(event, strip) on the hub thread, so it must not block."""
        self._listeners.append(listener)

    def strips(self) -> list[dict]:
        with self._lock:
            strips = [connection.strip() for connection in self._connections.values()]
        return sorted(strips, key=lambda strip: (strip["name"], strip["id"]))

    def refused(self) -> int:
        """The number of addresses that were refused for their key a short time ago."""
        with self._lock:
            oldest = time.monotonic() - REFUSAL_SECONDS
            self._refused = {host: at for host, at in self._refused.items() if at > oldest}
            return len(self._refused)

    def _accepts(self, key: object) -> bool:
        if not self._key:
            return True
        return isinstance(key, str) and hmac.compare_digest(key.encode("utf-8", "surrogatepass"), self._key)

    def get(self, strip_id: str) -> dict | None:
        with self._lock:
            connection = self._connections.get(strip_id)
            return None if connection is None else connection.strip()

    def send(self, strip_id: str, command: str, args: dict, timeout: float = 5.0) -> dict:
        loop = self._loop
        if loop is None:
            raise UnknownStrip(strip_id)
        request = self._send(strip_id, command, args, timeout)
        try:
            future = asyncio.run_coroutine_threadsafe(request, loop)
        except RuntimeError:
            request.close()
            raise _disconnected() from None
        try:
            # The margin only matters if stop() ends the loop before it runs the request.
            return future.result(timeout + 1)
        except concurrent.futures.CancelledError:
            raise _disconnected() from None
        except TimeoutError:
            future.cancel()
            raise StripTimeout(f"No reply from strip {strip_id!r} within {timeout} s") from None

    async def _send(self, strip_id: str, command: str, args: dict, timeout: float) -> dict:
        connection = self._connections.get(strip_id)
        if connection is None:
            raise UnknownStrip(strip_id)
        request_id = uuid.uuid4().hex
        message = json.dumps({"type": "command", "request_id": request_id, "command": command, "args": args})
        reply = asyncio.get_running_loop().create_future()
        connection.pending[request_id] = reply
        try:
            async with asyncio.timeout(timeout):
                await connection.socket.send(message)
                result = await reply
        except TimeoutError:
            raise StripTimeout(f"No reply from strip {strip_id!r} within {timeout} s") from None
        except ConnectionClosed:
            raise _disconnected() from None
        finally:
            del connection.pending[request_id]
        if result is None:
            raise _disconnected()
        ok, error, state = result
        if not ok:
            raise StripError(error["code"], error["message"])
        return connection.strip(state)

    async def _serve(self, host: str, port: int, ready: concurrent.futures.Future) -> None:
        try:
            server = await serve(
                self._handle, host, port, max_size=MAX_MESSAGE_BYTES, process_request=_reject_browsers
            )
        except BaseException as error:
            ready.set_exception(error)
            return
        self._loop = asyncio.get_running_loop()
        self._stopping = asyncio.Event()
        ready.set_result(server.sockets[0].getsockname()[1])
        await self._stopping.wait()
        server.close()
        await server.wait_closed()

    async def _handle(self, socket: ServerConnection) -> None:
        try:
            try:
                async with asyncio.timeout(self._hello_timeout):
                    hello = await socket.recv()
            except TimeoutError:
                raise _BadMessage("hello timeout") from None
            connection = self._register(socket, hello)
            try:
                async for message in socket:
                    # A replaced connection can still deliver messages until it closes.
                    if connection.receive(message) and self._connections.get(connection.id) is connection:
                        self._notify("changed", connection)
            finally:
                # Runs before the close handshake, which a dead peer can delay.
                self._unregister(connection)
        except _BadMessage as error:
            LOGGER.warning("Closing %s: %s", socket.remote_address, error)
            await socket.close(CloseCode.POLICY_VIOLATION, str(error))
        except ConnectionClosed:
            pass

    def _register(self, socket: ServerConnection, raw: str | bytes) -> _Connection:
        try:
            hello = _parse(raw)
        except _BadMessage:
            hello = {}
        if hello.get("protocol") != PROTOCOL:
            raise _BadMessage(f"protocol {PROTOCOL} required")
        if not self._accepts(hello.get("key")):
            with self._lock:
                if len(self._refused) < MAX_STRIPS:
                    self._refused[_host(socket)] = time.monotonic()
            raise _BadMessage(WRONG_KEY)
        strip_id, name = hello.get("id"), hello.get("name")
        identity_fits = all(
            isinstance(value, str) and len(value) <= MAX_IDENTITY_LENGTH for value in (strip_id, name)
        )
        if hello.get("type") != "hello" or not identity_fits or not strip_id:
            raise _BadMessage("invalid hello")
        # The API addresses a strip by its ID as one URL path segment.
        if "/" in strip_id or strip_id in (".", ".."):
            raise _BadMessage("invalid strip id")
        others = [other for other in self._connections.values() if other.id != strip_id]
        if len(others) >= MAX_STRIPS:
            raise _BadMessage("too many strips")
        if sum(other.host == _host(socket) for other in others) >= MAX_STRIPS_PER_HOST:
            raise _BadMessage("too many strips from this address")
        connection = _Connection(socket, strip_id, name, _parse_state(hello.get("state")))
        with self._lock:
            replaced = self._connections.get(strip_id)
            self._connections[strip_id] = connection
        LOGGER.info("Strip %r (%r) connected", strip_id, name)
        if replaced is not None:
            replaced.fail_pending()
            task = asyncio.create_task(replaced.socket.close(reason="replaced"))
            self._closing.add(task)
            task.add_done_callback(self._closing.discard)
        self._notify("connected", connection)
        return connection

    def _unregister(self, connection: _Connection) -> None:
        with self._lock:
            current = self._connections.get(connection.id) is connection
            if current:
                del self._connections[connection.id]
        connection.fail_pending()
        if current:
            LOGGER.info("Strip %r (%r) disconnected", connection.id, connection.name)
            self._notify("disconnected", connection)

    def _notify(self, event: str, connection: _Connection) -> None:
        for listener in self._listeners:
            try:
                listener(event, connection.strip())
            except Exception:
                LOGGER.exception("Listener failed on %r of strip %r", event, connection.id)
