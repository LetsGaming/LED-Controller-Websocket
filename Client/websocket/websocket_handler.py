import asyncio
import json
import websockets
from utils.logger import LOGGER
from led.catalogue import CatalogueError
from led.controller import LEDController, StripOff

from websocket.responses import *

class WebSocketHandlerClient:
    """
    Handles WebSocket communication for the LED controller client.
    """

    def __init__(self, client_name: str, server_address: str, server_port: str, led_controller: LEDController):
        """
        Initializes the WebSocketHandlerClient.

        Args:
            client_name (str): The name the client should conenct with.
            server_address (str): The address of the WebSocket server.
            server_port (str): The port of the WebSocket server.
            led_controller (LEDController): An instance of the LEDController.
            logger (Logger): Logger to log messages and other information.
        """
        self.client_name = client_name
        self.server_address = server_address
        self.server_port = server_port
        self.led_controller = led_controller
        
        # Map command names to handler methods
        self.handlers = {
            'set_online_state': self._set_online_state,
            'set_brightness': self._set_brightness,
            'start_static_animation': self._start_animation,
            'start_standard_animation': self._start_animation,
            'start_custom_animation': self._start_animation,
            'start_special_animation': self._start_animation
        }
        
    async def connect(self):
        """
        Establishes a WebSocket connection to the server.
        """
        while True:
            try:
                uri = f"ws://{self.server_address}:{self.server_port}"
                async with websockets.connect(uri, ping_interval=None) as websocket:
                    self.websocket = websocket
                    LOGGER.info(f"Connected to WebSocket server at {self.server_address}")
                    await self.send_message({'name': self.client_name})
                    await self.handle_messages()
            except Exception as e:
                LOGGER.error(f"Failed to connect to WebSocket server. Error: {e}")
                await asyncio.sleep(5) 

    async def send_message(self, message: dict):
        """
        Sends a JSON-formatted message to the WebSocket server.

        Args:
            message (dict): The message to be sent.
        """
        try:
            await self.websocket.send(json.dumps(message))
            LOGGER.info(f"Sent message to server: {message}")
        except Exception as e:
            LOGGER.error(f"Failed to send message to server: {message}. Error: {e}")

    async def handle_messages(self):
        """
        Continuously handles incoming messages from the WebSocket server.
        """
        while True:
            try:
                message = await self.websocket.recv()
                await self.handle_message(message)
                await asyncio.sleep(.1)
            except websockets.exceptions.ConnectionClosed:
                LOGGER.warning("WebSocket connection closed unexpectedly. Reconnecting...")
                await self.connect()

    async def handle_message(self, message):
        """
        Processes a received message from the WebSocket server.

        Args:
            message (str): The received message.
        """
        try:
            data = json.loads(message)
            LOGGER.info(f"Message recieved from server: {data}")
            event = data.get('event')
            if event == 'command':
                await self.handle_command(data)
            elif event == 'request':
                await self.handle_request(data)
        except json.JSONDecodeError:
            LOGGER.error(f"Failed to decode JSON message: {message}")

    async def handle_request(self, request_data):
        """
        Handles incoming requests from the server.

        Args:
            request_data (dict): The request data received from the server.
        """
        request_name = request_data.get('request_name')
        if not request_name:
            response = RequestResponses.create_error_response(Errors.MISSING_ARGUMENT, 'request_name')
            await self.send_message(response)
        else:
            response = self.dispatch_request(request_name)
            await self.send_message(response)

    async def handle_command(self, command_data):
        """
        Handles incoming commands from the server.

        Args:
            command_data (dict): The command data received from the server.
        """
        # Check if the command has the required keys
        command_name = command_data.get('command_name')
        args = command_data.get('data')

        if not command_name:
            response = CommandResponses.create_error_response(Errors.MISSING_ARGUMENT, "command_name")
        else:
            # Dispatch the command to the appropriate handler
            response = self.dispatch_command(command_name, args)

        await self.send_message(response)

    def dispatch_request(self, request_name):
        """
        Dispatches a request to the LED controller.

        Args:
            request_name (str): The name of the request.

        Returns:
            dict: The response from the LED controller.
        """
        handlers = {
            'get_online_state': self.led_controller.get_online_state,
            'get_brightness': self.led_controller.get_brightness
        }

        try:
            # Check if the request name is valid
            if request_name not in handlers:
                LOGGER.error('Unknown request: %s', request_name)
                return RequestResponses.create_error_response(Errors.UNKNOWN_REQUEST)

            # Call the appropriate handler and return its response
            strip_response = handlers[request_name]()
        except StripOff as e:
            LOGGER.error('Error: %s', e)
            return RequestResponses.create_error_response(Errors.GENERAL_ERROR, str(e))
        except Exception:
            LOGGER.exception('Request failed: %s', request_name)
            return RequestResponses.create_error_response(Errors.GENERAL_ERROR)

        LOGGER.info('Request completed successfully')
        return RequestResponses.create_success_response(Successes.REQUEST_SUCCESS, strip_response)

    def dispatch_command(self, command_name, args):
        """
        Dispatches a command to the LED controller.

        Args:
            command_name (str): The name of the command.
            args (dict): Arguments for the command.

        Returns:
            dict: The response from the LED controller.
        """
        try:
            # Check if the command name is valid
            if command_name not in self.handlers:
                LOGGER.error('Unknown command: %s', command_name)
                return CommandResponses.create_error_response(Errors.UNKNOWN_COMMAND)

            # Call the appropriate handler
            self.handlers[command_name](**args)
        except (CatalogueError, StripOff) as e:
            LOGGER.error('Error: %s', e)
            return CommandResponses.create_error_response(Errors.GENERAL_ERROR, str(e))
        except Exception:
            LOGGER.exception('Command failed: %s', command_name)
            return CommandResponses.create_error_response(Errors.GENERAL_ERROR)

        LOGGER.info('Request completed successfully')
        return CommandResponses.create_success_response(Successes.REQUEST_SUCCESS, True)

    def _set_online_state(self, value):
        self.led_controller.set_power(value)

    def _set_brightness(self, brightness):
        self.led_controller.set_brightness(brightness)

    def _start_animation(self, animation_name=None, args=None):
        self.led_controller.start_effect(animation_name, args)
