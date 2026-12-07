import asyncio
import runpy
import sys
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parents[1] / "main.py"


def test_ctrl_c_exits_without_a_traceback(monkeypatch, capsys, caplog):
    def interrupted(coroutine):
        coroutine.close()
        raise KeyboardInterrupt

    monkeypatch.setattr(asyncio, "run", interrupted)
    monkeypatch.setattr(sys, "argv", [str(MAIN)])

    try:
        runpy.run_path(str(MAIN), run_name="__main__")
    except KeyboardInterrupt:
        pytest.fail("KeyboardInterrupt escaped main.py")

    assert "Traceback" not in capsys.readouterr().err + caplog.text
