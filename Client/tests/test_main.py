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


@pytest.mark.parametrize(
    "argv, env, expected",
    [
        ([], None, None),
        ([], "from env", "from env"),
        (["--name=-lamp"], "from env", "-lamp"),
    ],
)
def test_name_comes_from_the_option_then_the_environment(monkeypatch, argv, env, expected):
    seen = []

    def capture(coroutine):
        seen.append(coroutine.cr_frame.f_locals["name"])
        coroutine.close()

    monkeypatch.setattr(asyncio, "run", capture)
    monkeypatch.setattr(sys, "argv", [str(MAIN), *argv])
    if env is None:
        monkeypatch.delenv("LED_NAME", raising=False)
    else:
        monkeypatch.setenv("LED_NAME", env)

    runpy.run_path(str(MAIN), run_name="__main__")

    assert seen == [expected]
