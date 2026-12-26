import os
import json
import asyncio
import argparse
import signal
import socket
import sys
from led.controller import LEDController
from websocket.websocket_handler import WebSocketHandlerClient

from utils.logger import LOGGER
from utils.strip_id import get_strip_id

SAVE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "saved_animation.json")

def load_config():
    """
    Load configuration from the 'config.json' file located in the same directory as this script.
    """
    script_dir = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(script_dir, "config.json")

    with open(config_path, 'r') as file:
        return json.load(file)

async def main(name=None):
    """
    Main function to initialize and run the LED controller and WebSocket handler.
    """
    config = load_config()

    strip_config = config["strip"]
    sunset_config = config["sunset_provider"]
    wbs_config = config["websocket"]
    strip_id = get_strip_id(strip_config["LED_CHANNEL"], wbs_config.get("strip_id"))
    led_controller = LEDController(strip_config, sunset_config, SAVE_PATH, config.get("power"))
    uri = f"ws://{wbs_config['server_address']}:{wbs_config['server_port']}"
    wbs_handler = WebSocketHandlerClient(
        strip_id, name or socket.gethostname(), uri, led_controller, key=str(wbs_config.get("key", ""))
    )
    try:
        await wbs_handler.run()
    finally:
        led_controller.close()

# Run the main function if this script is executed directly
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="LED Controller with WebSocket Handler")
    parser.add_argument("--name", help="Specify a name for the WebSocket handler")

    args = parser.parse_args()
    # systemd stops the service with SIGTERM. Exiting this way saves the counted energy.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    # Create an event loop and run the main coroutine, passing the 'name' argument
    try:
        asyncio.run(main(name=args.name or os.environ.get("LED_NAME")))
    except KeyboardInterrupt:
        LOGGER.info("Stopped")
    except Exception:
        LOGGER.exception("Fatal error")
        sys.exit(1)
