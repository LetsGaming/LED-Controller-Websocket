import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STRIP_NAME = "e2e"
TIMEOUT = 20
# A system proxy must not capture loopback requests.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def free_ports(count):
    sockets = [socket.socket() for _ in range(count)]
    try:
        for s in sockets:
            s.bind(("0.0.0.0", 0))
        return [s.getsockname()[1] for s in sockets]
    finally:
        for s in sockets:
            s.close()


def copy_app(name, target):
    ignore = shutil.ignore_patterns("config.json", "saved_animation.json", "logs", "__pycache__")
    shutil.copytree(ROOT / name, target, ignore=ignore)


class Stack:
    def __init__(self, tmp_path):
        self.server_dir = tmp_path / "Server"
        self.client_dir = tmp_path / "Client"
        copy_app("Server", self.server_dir)
        copy_app("Client", self.client_dir)

        api_port, ws_port = free_ports(2)
        self.url = f"http://127.0.0.1:{api_port}"

        server_config = {"api": {"port": api_port}, "websocket": {"port": ws_port}}
        (self.server_dir / "config.json").write_text(json.dumps(server_config))

        client_config = json.loads((self.client_dir / "config_structure.json").read_text())
        client_config["websocket"] = {"server_address": "127.0.0.1", "server_port": str(ws_port)}
        client_config["sunset_provider"] = {"disable_provider": True}
        (self.client_dir / "config.json").write_text(json.dumps(client_config))

        self.server = None
        self.client = None

    def start(self):
        self.server = self._spawn(self.server_dir, ["app.py"])
        # The client waits 5 s before a retry, so the server must listen first.
        self._wait(lambda: self._strips() is not None, "server did not answer")
        self._start_client()

    def restart_client(self):
        self._kill(self.client)
        self.client = None
        self._wait(lambda: not self._has_strip(), "old strip is still listed")
        self._start_client()

    def stop(self):
        for process in (self.client, self.server):
            self._kill(process)

    def _start_client(self):
        env = {"PYTHONPATH": str(ROOT / "tests" / "fakes")}
        self.client = self._spawn(self.client_dir, ["main.py", "--name", STRIP_NAME], env)
        self._wait(self._has_strip, "strip was not listed")

    def _spawn(self, cwd, args, extra_env=None):
        env = {**os.environ, **(extra_env or {})}
        with open(cwd / "output.log", "ab") as log:
            return subprocess.Popen([sys.executable, *args], cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)

    def _kill(self, process):
        if process is not None:
            process.kill()
            process.wait(timeout=TIMEOUT)

    def _strips(self):
        try:
            with OPENER.open(f"{self.url}/led/connected_controller", timeout=5) as response:
                return json.loads(response.read())["data"] if response.status == 200 else []
        except OSError:
            return None

    def _has_strip(self):
        return any(strip["name"] == STRIP_NAME for strip in self._strips() or [])

    def _wait(self, condition, message):
        deadline = time.monotonic() + TIMEOUT
        while not condition():
            exited = any(p is not None and p.poll() is not None for p in (self.server, self.client))
            if exited or time.monotonic() > deadline:
                logs = "".join(
                    f"\n--- {d.name} ---\n{(d / 'output.log').read_text(errors='replace')[-3000:]}"
                    for d in (self.server_dir, self.client_dir)
                    if (d / "output.log").exists()
                )
                pytest.fail(message + logs)
            time.sleep(0.1)


@pytest.fixture
def stack(tmp_path):
    stack = Stack(tmp_path)
    try:
        stack.start()
        yield stack
    finally:
        stack.stop()
