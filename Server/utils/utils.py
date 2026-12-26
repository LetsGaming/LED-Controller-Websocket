import os
import json
from utils.logger import LOGGER

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_config = None  # internal cache
_unreadable = False


def config_unreadable() -> bool:
    """True when config.json is there but cannot be used."""
    return _unreadable

def load_config():
    """
    Loads and caches the configuration from config.json.
    Returns an empty dict if not found or invalid.
    """
    global _config, _unreadable
    if _config is not None:
        return _config

    config_path = os.path.join(ROOT_DIR, "config.json")

    try:
        # utf-8-sig, because Windows editors can add a byte order mark.
        with open(config_path, "r", encoding="utf-8-sig") as config_file:
            config = json.load(config_file)
        if not isinstance(config, dict):
            raise ValueError("the top level must be an object")
    except (OSError, ValueError, RecursionError) as e:
        LOGGER.warning(f"Could not load config.json: {e}")
        _unreadable = not isinstance(e, FileNotFoundError)
        config = {}
    _config = config
    return _config
