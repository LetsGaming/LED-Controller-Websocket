import importlib.util
import sys
from dataclasses import asdict
from pathlib import Path

from api import catalogue

ROOT = Path(__file__).resolve().parents[2]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    # dataclass() looks up the defining module in sys.modules.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_matches_client_catalogue():
    client = load_module("client_catalogue", ROOT / "Client/led/catalogue.py")
    assert {k: asdict(v) for k, v in catalogue.EFFECTS.items()} == {k: asdict(v) for k, v in client.EFFECTS.items()}
    for name in catalogue.EFFECTS:
        assert catalogue.validate_args(name, {}) == client.validate_args(name, {})


def test_schedule_validation_matches_the_client():
    from api import schedule

    # The client module cannot be imported here: its packages have the same names as the server's.
    source = (ROOT / "Client/led/schedule.py").read_text(encoding="utf-8")
    for name in schedule.FIELDS:
        assert f'"{name}": _is_' in source
    assert f"MAX_OFFSET_MINUTES = {schedule.MAX_OFFSET_MINUTES}" in source
    assert schedule.CLOCK.pattern in source
