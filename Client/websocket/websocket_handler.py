import asyncio
import json

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed

from led.catalogue import CatalogueError
from led.controller import LEDController
from utils.logger import LOGGER

PROTOCOL = 2
# The server closes the connection on a longer name or a frame over 64 KiB.
MAX_NAME_LENGTH = 128
MAX_ERROR_LENGTH = 200
# The server's close reason for a key that does not match.
WRONG_KEY = "wrong or missing strip key"


class _UnknownCommand(Exception):
    pass


class WebSocketHandlerClient:
    def __init__(
        self,
        strip_id: str,
        name: str,
        uri: str,
        controller: LEDController,
        retry_seconds: float = 5.0,
        key: str = "",
    ):
        self.key = key
        self.strip_id = strip_id
        self.name = name[:MAX_NAME_LENGTH]
        self.uri = uri
        self.controller = controller
        self.retry_seconds = retry_seconds

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        changed = asyncio.Event()
        self.controller.on_change = lambda: loop.call_soon_threadsafe(changed.set)
        try:
            while True:
                try:
                    async with connect(self.uri, proxy=None) as socket:
                        await self._serve(socket, changed)
                    LOGGER.warning("Connection closed: %s %s", socket.close_code, socket.close_reason)
                except Exception as error:
                    LOGGER.error("Connection to %s failed: %s", self.uri, error)
                    if isinstance(error, ConnectionClosed) and error.rcvd and error.rcvd.reason == WRONG_KEY:
                        LOGGER.error(
                            "The server refused this strip. Run `sudo led-update --strip-command` on the server, "
                            "then run the command it prints on this Pi."
                        )
                await asyncio.sleep(self.retry_seconds)
        finally:
            self.controller.on_change = None

    def execute(self, message: dict) -> dict:
        error = None
        try:
            self._apply(message.get("command"), message.get("args"))
        except _UnknownCommand:
            error = ("unknown_command", "Unknown command")
        except CatalogueError as exception:
            error = ("invalid_args", str(exception))
        except Exception:
            LOGGER.exception("Command failed")
            error = ("failed", "The command failed")
        if error is not None:
            code, text = error
            error = {"code": code, "message": text[:MAX_ERROR_LENGTH]}
            LOGGER.error("Command rejected: %s", error)
        return {
            "type": "result",
            "request_id": message.get("request_id"),
            "ok": error is None,
            "error": error,
            "state": self.controller.state(),
        }

    def _apply(self, command: object, args: object) -> None:
        if command not in ("set_power", "set_brightness", "start_effect", "set_schedule", "set_range"):
            raise _UnknownCommand
        if not isinstance(args, dict):
            raise CatalogueError("Arguments must be an object")
        if command == "set_power":
            self.controller.set_power(args.get("on"))
        elif command == "set_brightness":
            self.controller.set_brightness(args.get("brightness"))
        elif command == "set_schedule":
            self.controller.set_schedule(args)
        elif command == "set_range":
            self.controller.set_range(args)
        else:
            self.controller.start_effect(args.get("effect"), args.get("params"), args.get("brightness"))

    async def _serve(self, socket: ClientConnection, changed: asyncio.Event) -> None:
        # Cleared before the state is read, so a later change is still pushed.
        changed.clear()
        hello = {
            "type": "hello",
            "protocol": PROTOCOL,
            "id": self.strip_id,
            "name": self.name,
            "state": await asyncio.to_thread(self.controller.state),
        }
        if self.key:
            hello["key"] = self.key
        await self._send(socket, hello)
        LOGGER.info("Connected to %s as %s", self.uri, self.strip_id)
        pusher = asyncio.create_task(self._push_changes(socket, changed))
        try:
            async for raw in socket:
                message = _parse_command(raw)
                if message is None:
                    LOGGER.warning("Ignoring an invalid message from the server")
                    continue
                await self._send(socket, await asyncio.to_thread(self.execute, message))
                # The result can hold a state that is older than one already pushed.
                changed.set()
        finally:
            pusher.cancel()
            await asyncio.gather(pusher, return_exceptions=True)

    async def _push_changes(self, socket: ClientConnection, changed: asyncio.Event) -> None:
        try:
            while True:
                await changed.wait()
                changed.clear()
                # Read now: notifications can arrive out of order.
                state = await asyncio.to_thread(self.controller.state)
                await self._send(socket, {"type": "state", "state": state})
        except ConnectionClosed:
            pass
        except Exception:
            LOGGER.exception("Could not push the state")
            # A new hello is the only other way to bring the server up to date.
            await socket.close()

    async def _send(self, socket: ClientConnection, message: dict) -> None:
        await socket.send(json.dumps(message))


def _parse_command(raw: str | bytes) -> dict | None:
    try:
        message = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not (
        isinstance(message, dict)
        and message.get("type") == "command"
        and isinstance(message.get("request_id"), str)
    ):
        return None
    return message
