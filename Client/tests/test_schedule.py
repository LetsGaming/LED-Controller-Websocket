import threading
from datetime import date, datetime, timedelta

import pytest
import pytz
import requests

from led.state_store import load
from utils.sunset_provider import SunsetProvider, latest_event

ZONE = pytz.timezone("Europe/Berlin")
TODAY = date(2026, 12, 7)
YESTERDAY = TODAY - timedelta(days=1)
CONFIG = {
    "disable_provider": False,
    "time_zone": "Europe/Berlin",
    "use_static": True,
    "static_location": [52.5, 13.4],
    "turn_on_time": "18:00",
    "turn_off_time": "23:00",
}
SUNSET_CONFIG = CONFIG | {"turn_on_time": "sunset"}


def at(hour, minute=0, second=0, day=TODAY):
    return ZONE.localize(datetime(day.year, day.month, day.day, hour, minute, second))


class Device:
    def __init__(self, last_event_at=None):
        self.calls = []
        self.last_event_at = last_event_at

    def provider(self, config=CONFIG):
        return SunsetProvider(config, self.calls.append, lambda: self.last_event_at, self.store)

    def store(self, value):
        self.last_event_at = value


class Response:
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


@pytest.fixture(autouse=True)
def network(monkeypatch):
    """Offline unless a test replaces the answer."""
    def offline(url, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(requests, "get", offline)


def serve(monkeypatch, sunset_utc="15:55:00"):
    urls = []

    def get(url, **kwargs):
        assert kwargs["timeout"] == 10
        urls.append(url)
        if "ipinfo" in url:
            return Response({"loc": "52.5,13.4"})
        day = url.split("date=")[1].split("&")[0]
        return Response({"results": {"sunset": f"{day}T{sunset_utc}+00:00"}})

    monkeypatch.setattr(requests, "get", get)
    return urls


def test_latest_event_looks_at_yesterday():
    event = latest_event(at(2), lambda d: at(18, day=d), lambda d: at(23, day=d))
    assert event == (at(23, day=YESTERDAY), False)


def test_latest_event_without_times_is_none():
    assert latest_event(at(2), lambda d: None, lambda d: None) is None


def test_off_stays_off_after_off_time():
    device = Device()
    provider = device.provider()
    provider.tick(at(23))
    provider.tick(at(23, 1))
    assert device.calls == [False]


def test_manual_off_is_not_undone():
    device = Device()
    provider = device.provider()
    provider.tick(at(18))
    provider.tick(at(18, 1))
    assert device.calls == [True]


def test_missed_off_applies_after_restart():
    device = Device(at(18, day=YESTERDAY).isoformat())
    device.provider().tick(at(2))
    assert device.calls == [False]


def test_applied_event_is_not_repeated_after_restart():
    device = Device()
    device.provider().tick(at(18))
    device.provider().tick(at(19))
    assert device.calls == [True]


def test_skipped_minute_still_fires():
    device = Device(at(18).isoformat())
    provider = device.provider()
    provider.tick(at(22, 59, 30))
    provider.tick(at(23, 1, 10))
    assert device.calls == [False]


def test_older_event_is_not_applied_when_sunset_is_unknown():
    device = Device(at(16, 55).isoformat())
    device.provider(SUNSET_CONFIG).tick(at(20))
    assert device.calls == []


@pytest.mark.parametrize("stored", ["x", "2026-12-07T18:00:00"])
def test_unusable_stored_time_is_ignored(stored):
    device = Device(stored)
    device.provider().tick(at(23))
    assert device.calls == [False]


def test_failed_switch_is_retried():
    device = Device()
    failures = [RuntimeError("boom")]

    def set_power(on):
        if failures:
            raise failures.pop()
        device.calls.append(on)

    provider = SunsetProvider(CONFIG, set_power, lambda: device.last_event_at, device.store)
    with pytest.raises(RuntimeError):
        provider.tick(at(18))
    provider.tick(at(18, 1))
    assert device.calls == [True]


def test_times_use_the_summer_offset():
    device = Device()
    device.provider().tick(at(18, day=date(2026, 7, 1)))
    assert device.last_event_at == "2026-07-01T18:00:00+02:00"


@pytest.mark.parametrize("value", ["2300", "11:00 PM"])
def test_other_time_formats(value):
    device = Device()
    device.provider(CONFIG | {"turn_off_time": value}).tick(at(23))
    assert device.calls == [False]


def test_sunset_turns_on_and_is_cached(monkeypatch):
    urls = serve(monkeypatch)
    device = Device()
    provider = device.provider(SUNSET_CONFIG | {"use_static": False})
    provider.tick(at(17))
    provider.tick(at(17, 1))
    assert device.calls == [True]
    assert device.last_event_at == at(16, 55).isoformat()
    assert len(urls) == 3


def test_failed_sunset_lookup_is_retried(monkeypatch):
    device = Device(at(23, day=YESTERDAY).isoformat())
    provider = device.provider(SUNSET_CONFIG)
    provider.tick(at(17))
    assert device.calls == []
    serve(monkeypatch)
    provider.tick(at(17, 1))
    assert device.calls == [True]


@pytest.mark.parametrize("answer", [{"results": "", "status": "INVALID_DATE"}, {}, []])
def test_bad_sunset_answer_keeps_off_time_working(monkeypatch, answer):
    monkeypatch.setattr(requests, "get", lambda url, **kwargs: Response(answer))
    device = Device()
    device.provider(SUNSET_CONFIG).tick(at(23))
    assert device.calls == [False]


def test_offline_sunset_keeps_off_time_working():
    device = Device()
    device.provider(SUNSET_CONFIG | {"use_static": False}).tick(at(23))
    assert device.calls == [False]


def test_constructor_does_not_touch_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network access")

    monkeypatch.setattr(requests, "get", forbidden)
    Device().provider(SUNSET_CONFIG | {"use_static": False})


def test_run_survives_a_failing_tick(monkeypatch):
    class Stop(BaseException):
        pass

    ticks, sleeps = [], []

    def tick(now):
        ticks.append(now)
        raise RuntimeError("boom")

    def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 2:
            raise Stop

    provider = Device().provider()
    monkeypatch.setattr(provider, "tick", tick)
    monkeypatch.setattr("time.sleep", sleep)
    with pytest.raises(Stop):
        provider.run()
    assert sleeps == [60, 60] and len(ticks) == 2


def test_disabled_provider_starts_no_thread(make_controller):
    assert make_controller().sunset_activation_thread is None


def test_enabled_provider_runs_in_a_daemon_thread(make_controller, monkeypatch):
    ran = threading.Event()
    monkeypatch.setattr(SunsetProvider, "run", lambda self: ran.set())
    thread = make_controller(CONFIG).sunset_activation_thread
    thread.join(timeout=5)
    assert ran.is_set() and thread.daemon and not thread.is_alive()


def test_last_event_at_is_persisted(make_controller, state_path):
    first = make_controller()
    assert first.get_last_event_at() is None
    first.set_last_event_at(at(23).isoformat())
    assert load(state_path)["last_event_at"] == at(23).isoformat()
    assert make_controller().get_last_event_at() == at(23).isoformat()


def test_stored_time_far_in_the_future_is_ignored(caplog):
    device = Device(at(23, 1, day=TODAY + timedelta(days=1)).isoformat())
    device.provider().tick(at(23))
    assert device.calls == [False]
    assert device.last_event_at == at(23).isoformat()
    assert [r for r in caplog.records if r.levelname == "WARNING"]


def test_small_backward_clock_step_applies_nothing():
    device = Device(at(23).isoformat())
    device.provider().tick(at(22, 59))
    assert device.calls == []


def test_failed_power_on_is_retried_by_the_next_tick(make_controller, monkeypatch):
    def fail(thread):
        raise RuntimeError("can't start new thread")

    controller = make_controller()
    controller.set_power(True)
    controller.start_effect("rainbow_cycle", None)
    controller.set_power(False)
    provider = SunsetProvider(
        CONFIG, controller.set_power, controller.get_last_event_at, controller.set_last_event_at
    )
    with monkeypatch.context() as patch:
        patch.setattr(threading.Thread, "start", fail)
        with pytest.raises(RuntimeError):
            provider.tick(at(18))
    assert controller.get_online_state() is False
    provider.tick(at(18, 1))
    assert controller.get_online_state() is True
    assert controller.animation_thread.is_alive()


@pytest.mark.parametrize("config", [
    CONFIG | {"time_zone": "Mars/Olympus"},
    CONFIG | {"time_zone": 5},
    {key: value for key, value in CONFIG.items() if key != "time_zone"},
    {key: value for key, value in CONFIG.items() if key != "static_location"},
])
def test_bad_config_runs_without_the_schedule(config, make_controller, caplog):
    assert make_controller(config).sunset_activation_thread is None
    assert [r for r in caplog.records if r.levelname == "ERROR"]


@pytest.mark.parametrize("key", ["turn_on_time", "turn_off_time"])
def test_numeric_time_is_logged_and_skipped(key, caplog):
    Device().provider(CONFIG | {key: 2300})
    assert "Invalid time format: 2300" in caplog.text
