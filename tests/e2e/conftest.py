import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Server"))

from app import create_app  # noqa: E402
from service.strip_service import StripService  # noqa: E402
from utils.logger import LOGGER  # noqa: E402
from websocket.strip_hub import StripHub  # noqa: E402

STRIP_NAME = "e2e"
TIMEOUT = 20
LOG_TAIL = 3000


class Stack:
    """The hub and the HTTP API run in the test process; the client is the real process."""

    def __init__(self, tmp_path, keys=None):
        self.keys = keys or {"server": "", "client": ""}
        self.client_dir = tmp_path / "Client"
        ignore = shutil.ignore_patterns("config.json", "saved_animation.json", "logs", "__pycache__")
        shutil.copytree(ROOT / "Client", self.client_dir, ignore=ignore)
        self.server_log = tmp_path / "server.log"
        self.client_log = tmp_path / "client.log"
        self.hub = StripHub(key=self.keys["server"])
        self.client = None
        self._api = None
        self._log_handler = None

    def start(self):
        self._log_handler = logging.FileHandler(self.server_log)
        LOGGER.addHandler(self._log_handler)
        port = self.hub.start(0, "127.0.0.1")
        self._api = make_server("127.0.0.1", 0, create_app(StripService(self.hub), []), threaded=True)
        threading.Thread(target=self._api.serve_forever, daemon=True).start()

        config = json.loads((self.client_dir / "config_structure.json").read_text())
        config["websocket"] |= {"server_address": "127.0.0.1", "server_port": str(port), "key": self.keys["client"]}
        config["sunset_provider"] = {"disable_provider": True}
        # One watt-hour per second, so that a test sees the counted energy grow.
        config["power"] = {"idle_watts": 3600, "white_watts": 7200}
        (self.client_dir / "config.json").write_text(json.dumps(config))
        self._start_client()

    def restart_client(self):
        self._kill_client()
        self._wait(lambda: not self.hub.strips(), "old strip is still listed")
        self._start_client()

    def terminate_client(self):
        """Stops the client as systemd does and returns its exit code."""
        self.client.terminate()
        code = self.client.wait(timeout=TIMEOUT)
        self.client = None
        return code

    def request(self, method, path, body=None):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self._api.server_port}{path}",
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method=method,
        )
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.load(response)

    def stop(self):
        try:
            self._kill_client()
        finally:
            if self._api is not None:
                self._api.shutdown()
                self._api.server_close()
            self.hub.stop()
            if self._log_handler is not None:
                LOGGER.removeHandler(self._log_handler)
                self._log_handler.close()

    def print_logs(self):
        for path in (self.server_log, self.client_log):
            if path.exists():
                print(f"--- {path.name} ---\n{path.read_text(errors='replace')[-LOG_TAIL:]}")

    def _start_client(self):
        env = {**os.environ, "PYTHONPATH": str(ROOT / "tests" / "fakes")}
        with open(self.client_log, "ab") as log:
            self.client = subprocess.Popen(
                [sys.executable, "main.py", "--name", STRIP_NAME],
                cwd=self.client_dir, env=env, stdout=log, stderr=subprocess.STDOUT,
            )
        if self.keys["server"] in ("", self.keys["client"]):
            self._wait(self.hub.strips, "strip was not listed")

    def _kill_client(self):
        if self.client is not None:
            self.client.kill()
            self.client.wait(timeout=TIMEOUT)
            self.client = None

    def _wait(self, condition, message):
        deadline = time.monotonic() + TIMEOUT
        while not condition():
            exited = self.client is not None and self.client.poll() is not None
            if exited or time.monotonic() > deadline:
                pytest.fail(message)
            time.sleep(0.1)


@pytest.fixture
def stack(tmp_path, request):
    stack = Stack(tmp_path, getattr(request, "param", None))
    try:
        stack.start()
        yield stack
    finally:
        try:
            stack.stop()
        finally:
            stack.print_logs()
