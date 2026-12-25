import time
from collections.abc import Callable
from datetime import date, datetime, timedelta

import pytz
import requests

from led.schedule import from_config, parse_time
from utils.logger import LOGGER

TICK_SECONDS = 60
REQUEST_TIMEOUT = 10
# After a failed lookup. Without it every tick would ask again, twice.
RETRY_SECONDS = 15 * 60
CLOCK_TOLERANCE = timedelta(days=1)
LOCATION_URL = "https://ipinfo.io/json"
SUNSET_URL = "https://api.sunrise-sunset.org/json?lat={}&lng={}&date={}&formatted=0"


def latest_event(
    now: datetime,
    on_at: Callable[[date], datetime | None],
    off_at: Callable[[date], datetime | None],
) -> tuple[datetime, bool] | None:
    """Return the newest event of today or yesterday at or before now, as (time, power on)."""
    events = [
        (moment, on)
        for day in (now.date(), now.date() - timedelta(days=1))
        for moment, on in ((off_at(day), False), (on_at(day), True))
        if moment is not None and moment <= now
    ]
    return max(events, key=lambda event: event[0], default=None)


class SunsetProvider:
    """Switches the strip once for each scheduled on and off time."""

    def __init__(
        self,
        sunset_config: dict,
        set_power: Callable[[bool], None],
        get_last_event_at: Callable[[], str | None],
        set_last_event_at: Callable[[str], None],
    ):
        self._set_power = set_power
        self._get_last_event_at = get_last_event_at
        self._set_last_event_at = set_last_event_at
        self._time_zone = pytz.timezone(sunset_config["time_zone"])
        self._static_location = sunset_config["static_location"] if sunset_config.get("use_static") else None
        allow_lookups = sunset_config.get("allow_lookups", True)
        if type(allow_lookups) is not bool:
            LOGGER.error("allow_lookups must be true or false, keeping the location lookup off")
        self._allow_lookups = allow_lookups is True
        self._location = None
        self._sunsets: dict[date, datetime] = {}
        self._failed_at = None

        self.apply(from_config(sunset_config))

    @property
    def can_find_sunset(self) -> bool:
        """False when the strip has no location and may not look it up. It then asks no service."""
        return self._static_location is not None or self._allow_lookups

    def apply(self, settings: dict) -> None:
        self._enabled = settings["enabled"]
        self._on_at_sunset = settings["on_at_sunset"]
        self._offset = timedelta(minutes=settings["sunset_offset"])
        self._on_time = parse_time(settings["on_time"])
        self._off_time = parse_time(settings["off_time"])

    def run(self) -> None:
        while True:
            try:
                self.tick(datetime.now(self._time_zone))
            except Exception:
                LOGGER.exception("The schedule failed")
            time.sleep(TICK_SECONDS)

    def tick(self, now: datetime, lookup: bool = True) -> None:
        """Without lookup, a sunset that is not known yet is not asked for, so the call cannot block."""
        if not self._enabled:
            return
        event = latest_event(now.astimezone(self._time_zone), lambda day: self._on_at(day, lookup), self._off_at)
        if event is None:
            return
        moment, on = event
        # Only a newer event counts: without a sunset lookup the newest known event can be an old one.
        stored = self._get_last_event_at()
        applied = _parse_timestamp(stored)
        if applied is not None and applied - now > CLOCK_TOLERANCE:
            LOGGER.warning("Ignoring the last schedule event, it is in the future: %s", applied.isoformat())
        elif applied is not None and moment <= applied:
            return
        LOGGER.info("Schedule: power %s for %s", "on" if on else "off", moment.isoformat())
        self._set_power(on)
        # A schedule change during the switch set a newer marker, which must stay.
        if self._get_last_event_at() == stored:
            self._set_last_event_at(moment.isoformat())

    def _on_at(self, day: date, lookup: bool) -> datetime | None:
        if not self._on_at_sunset:
            return self._local(day, self._on_time)
        if not self.can_find_sunset:
            return None
        sunset = self._sunset(day) if lookup else self._sunsets.get(day)
        if sunset is None:
            return None
        moment = sunset + self._offset
        # An offset that carries the turn-on past the turn-off would leave the strip on for a day.
        days = (sunset.date(), sunset.date() + timedelta(days=1))
        next_off = min((off for off in map(self._off_at, days) if off is not None and off > sunset), default=None)
        return None if next_off is not None and next_off <= moment else moment

    def _off_at(self, day: date) -> datetime | None:
        return self._local(day, self._off_time)

    def _local(self, day: date, clock) -> datetime | None:
        # localize() picks the offset of that date; a pytz zone passed as tzinfo does not.
        return None if clock is None else self._time_zone.localize(datetime.combine(day, clock))

    def _sunset(self, day: date) -> datetime | None:
        if day not in self._sunsets:
            if self._failed_at is not None and time.monotonic() - self._failed_at < RETRY_SECONDS:
                return None
            try:
                latitude, longitude = self._locate()
                url = SUNSET_URL.format(latitude, longitude, day.isoformat())
                answer = requests.get(url, timeout=REQUEST_TIMEOUT).json()
                sunset = datetime.fromisoformat(answer["results"]["sunset"]).astimezone(self._time_zone)
            except (requests.RequestException, ValueError, KeyError, TypeError) as error:
                LOGGER.warning("Could not get the sunset time for %s: %s", day, error)
                self._failed_at = time.monotonic()
                return None
            self._failed_at = None
            self._sunsets = {d: s for d, s in self._sunsets.items() if d >= day - timedelta(days=1)}
            self._sunsets[day] = sunset
            LOGGER.info("Sunset on %s: %s", day, sunset.strftime("%H:%M"))
        return self._sunsets[day]

    def _locate(self) -> tuple[float, float]:
        if self._location is None:
            parts = self._static_location
            if parts is None:
                parts = requests.get(LOCATION_URL, timeout=REQUEST_TIMEOUT).json()["loc"].split(",")
            latitude, longitude = map(float, parts)
            self._location = latitude, longitude
        return self._location


def _parse_timestamp(value: str | None) -> datetime | None:
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return None if moment.tzinfo is None else moment
