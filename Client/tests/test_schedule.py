import threading
import time
from datetime import date, datetime, timedelta

import pytest
import pytz
import requests

from led.catalogue import CatalogueError
from led.schedule import from_config
from led.state_store import load, save
from utils.sunset_provider import RETRY_SECONDS, SunsetProvider, latest_event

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


class Clock:
    def __init__(self, monkeypatch):
        self.now = 1000.0
        monkeypatch.setattr(time, "monotonic", lambda: self.now)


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
    clock = Clock(monkeypatch)
    device = Device(at(23, day=YESTERDAY).isoformat())
    provider = device.provider(SUNSET_CONFIG)
    provider.tick(at(17))
    assert device.calls == []
    serve(monkeypatch)
    clock.now += RETRY_SECONDS
    provider.tick(at(17, 15))
    assert device.calls == [True]


def test_failed_sunset_lookup_waits_before_the_next_request(monkeypatch):
    clock = Clock(monkeypatch)
    urls = record_requests(monkeypatch)
    provider = Device().provider(SUNSET_CONFIG)
    for minute in range(15):
        provider.tick(at(17, minute))
        clock.now += 60
    assert len(urls) == 1
    provider.tick(at(17, 15))
    assert len(urls) == 2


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


def settings(**changes):
    return {"enabled": True, "on_at_sunset": False, "on_time": "18:00", "sunset_offset": 0,
            "off_time": "23:00"} | changes


@pytest.mark.parametrize("offset,expected", [(0, at(16, 55)), (-30, at(16, 25)), (90, at(18, 25))])
def test_offset_moves_the_sunset_event(offset, expected, monkeypatch):
    serve(monkeypatch)
    device = Device()
    provider = device.provider(SUNSET_CONFIG)
    provider.apply(settings(on_at_sunset=True, on_time="", sunset_offset=offset, off_time=""))
    # Yesterday's event is in the past, so mark it as done.
    device.last_event_at = at(12).isoformat()
    provider.tick(expected - timedelta(minutes=1))
    assert device.calls == []
    provider.tick(expected)
    assert device.calls == [True]


def test_disabled_schedule_switches_nothing():
    device = Device()
    provider = device.provider(CONFIG | {"disable_provider": True})
    provider.tick(at(23, 30))
    assert device.calls == []


@pytest.mark.parametrize("config,expected", [
    (CONFIG, settings()),
    (SUNSET_CONFIG, settings(on_at_sunset=True, on_time="")),
    (CONFIG | {"disable_provider": True, "turn_on_time": "8:00 PM", "turn_off_time": ""},
     settings(enabled=False, on_time="20:00", off_time="")),
    (CONFIG | {"turn_on_time": "nonsense", "turn_off_time": None}, settings(on_time="", off_time="")),
])
def test_settings_from_the_config(config, expected):
    assert from_config(config) == expected


@pytest.fixture
def scheduled(make_controller, monkeypatch):
    monkeypatch.setattr(SunsetProvider, "run", lambda self: None)
    return lambda config=CONFIG: make_controller(config)


def clock(delta):
    return (datetime.now(ZONE) + delta).strftime("%H:%M")


def test_a_change_never_switches_at_once(scheduled):
    controller = scheduled(CONFIG | {"disable_provider": True})
    controller.set_schedule({"enabled": True, "on_time": clock(timedelta(hours=-1)), "off_time": ""})
    controller._provider.tick(datetime.now(ZONE))
    assert controller.state()["on"] is False


def test_the_next_scheduled_time_still_fires(scheduled):
    controller = scheduled()
    controller.set_schedule({"on_time": clock(timedelta(hours=1)), "off_time": ""})
    controller._provider.tick(datetime.now(ZONE) + timedelta(hours=1, minutes=1))
    assert controller.state()["on"] is True


@pytest.mark.parametrize("changes", [
    None, [], {}, {"nope": 1}, {"enabled": "yes"}, {"on_at_sunset": 1}, {"on_time": "25:00"},
    {"on_time": "7:00"}, {"off_time": None}, {"sunset_offset": 121}, {"sunset_offset": -121},
    {"sunset_offset": True}, {"sunset_offset": 1.5}, {"enabled": False, "on_time": "x"},
])
def test_bad_changes_change_nothing(scheduled, changes):
    controller = scheduled()
    with pytest.raises(CatalogueError):
        controller.set_schedule(changes)
    assert controller.state()["schedule"] == settings()
    assert controller.get_last_event_at() is None


def test_saved_schedule_beats_the_config(scheduled, state_path):
    scheduled().set_schedule({"off_time": "01:30"})
    assert load(state_path)["schedule"] == settings(off_time="01:30")
    assert scheduled().state()["schedule"] == settings(off_time="01:30")


def test_schedule_is_not_saved_before_the_first_change(scheduled, state_path):
    scheduled().set_power(True)
    assert load(state_path)["schedule"] is None


@pytest.mark.parametrize("broken", [
    "x", {}, {"enabled": True}, settings(on_time="99:99"), settings() | {"extra": 1},
])
def test_broken_saved_schedule_uses_the_config(broken, scheduled, state_path):
    save(state_path, {"version": 2, "on": False, "brightness": 90, "effect": None, "args": {},
                      "last_event_at": None, "memory": {}, "schedule": broken})
    controller = scheduled()
    assert controller.state()["schedule"] == settings()
    assert controller.get_brightness() == 90


@pytest.mark.parametrize("config", [{"disable_provider": True}, CONFIG | {"time_zone": "Mars/Base"}])
def test_without_a_time_zone_there_is_no_schedule(config, scheduled):
    controller = scheduled(config)
    assert "schedule" not in controller.state()
    with pytest.raises(CatalogueError):
        controller.set_schedule({"enabled": True})


def test_a_change_during_a_switch_keeps_its_marker():
    device = Device()
    provider = SunsetProvider(
        CONFIG,
        lambda on: device.store(at(23, 30).isoformat()),
        lambda: device.last_event_at,
        device.store,
    )
    provider.tick(at(23, 30))
    assert device.last_event_at == at(23, 30).isoformat()


def test_saving_unchanged_values_does_not_skip_a_due_time(scheduled):
    controller = scheduled()
    controller.set_schedule({"on_time": "18:00", "enabled": True})
    assert controller.get_last_event_at() is None


JUNE = date(2026, 6, 21)


def summer(monkeypatch, sunset_utc, offset, off_time):
    serve(monkeypatch, sunset_utc)
    device = Device(at(12, day=JUNE).isoformat())
    provider = device.provider(SUNSET_CONFIG)
    provider.apply(settings(on_at_sunset=True, on_time="", sunset_offset=offset, off_time=off_time))
    return device, provider


def test_an_offset_past_the_turn_off_time_does_not_turn_on(monkeypatch):
    # Sunset at 21:33, so the turn-on would come at 23:33.
    device, provider = summer(monkeypatch, "19:33:00", 120, "23:00")
    provider.tick(at(23, 0, day=JUNE))
    provider.tick(at(23, 40, day=JUNE))
    assert device.calls == [False]


def test_an_offset_past_midnight_does_not_turn_on_after_the_turn_off(monkeypatch):
    # Sunset at 22:30, so the turn-on would come at 00:30 of the next day.
    device, provider = summer(monkeypatch, "20:30:00", 120, "00:00")
    provider.tick(at(0, 40, day=JUNE + timedelta(days=1)))
    assert device.calls == [False]


def test_an_offset_before_the_turn_off_time_turns_on(monkeypatch):
    device, provider = summer(monkeypatch, "19:33:00", 60, "00:00")
    provider.tick(at(22, 40, day=JUNE))
    assert device.calls == [True]


def test_a_time_due_in_this_minute_still_fires_after_a_change(scheduled):
    controller = scheduled(CONFIG | {"turn_on_time": clock(timedelta()), "turn_off_time": ""})
    controller.set_schedule({"off_time": "01:23"})
    assert controller.state()["on"] is True


def record_requests(monkeypatch):
    urls = []

    def get(url, **kwargs):
        urls.append(url)
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(requests, "get", get)
    return urls


NO_LOCATION = SUNSET_CONFIG | {"use_static": False, "allow_lookups": False}


@pytest.mark.parametrize("allow_lookups", [False, "false", 0, None])
def test_a_forbidden_lookup_asks_no_service(allow_lookups, monkeypatch):
    urls = record_requests(monkeypatch)
    device = Device()
    provider = device.provider(NO_LOCATION | {"allow_lookups": allow_lookups})
    provider.tick(at(20))
    provider.tick(at(23))
    assert urls == []
    assert True not in device.calls


def test_a_forbidden_lookup_still_uses_a_static_location(monkeypatch):
    urls = serve(monkeypatch)
    device = Device()
    device.provider(SUNSET_CONFIG | {"allow_lookups": False}).tick(at(20))
    assert device.calls == [True]
    assert urls and not any("ipinfo" in url for url in urls)


def test_lookups_are_allowed_without_the_setting(monkeypatch):
    urls = serve(monkeypatch)
    Device().provider(SUNSET_CONFIG | {"use_static": False}).tick(at(20))
    assert any("ipinfo" in url for url in urls)


def test_sunset_cannot_be_turned_on_without_a_location(scheduled, monkeypatch):
    urls = record_requests(monkeypatch)
    controller = scheduled(NO_LOCATION | {"turn_on_time": "18:00"})
    with pytest.raises(CatalogueError):
        controller.set_schedule({"on_at_sunset": True})
    assert controller.state()["schedule"]["on_at_sunset"] is False
    controller.set_schedule({"off_time": "22:00"})
    assert urls == []


def test_sunset_can_be_turned_on_with_a_static_location(scheduled):
    controller = scheduled(CONFIG | {"allow_lookups": False})
    controller.set_schedule({"on_at_sunset": True})
    assert controller.state()["schedule"]["on_at_sunset"] is True


def test_a_change_does_not_wait_for_the_network(scheduled, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network access")

    controller = scheduled(SUNSET_CONFIG)
    monkeypatch.setattr(requests, "get", forbidden)
    controller.set_schedule({"sunset_offset": 30})
