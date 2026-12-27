"""Turn the readings of one source entity into rain totals."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from datetime import datetime, timedelta
from math import isfinite
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_OFF,
    STATE_ON,
    UnitOfLength,
)
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import DistanceConverter

from .const import (
    CONF_DRY_AFTER,
    CONF_FAST_PULSES,
    CONF_FAST_SECONDS,
    CONF_HEAVY_RAIN,
    CONF_HISTORY,
    CONF_MM_PER_PULSE,
    CONF_SLOW_PULSES,
    CONF_SOURCE,
    DEFAULT_DRY_AFTER,
    DEFAULT_MM_PER_PULSE,
    DOMAIN,
    RESET_BELOW,
)
from .history import async_import_history

SAVE_DELAY = 5
# A source that drops then climbs back this fast was only restarting.
GLITCH_WINDOW = timedelta(minutes=2)
HOUR = timedelta(hours=1)
# A forgotten test must not hide real rain for long.
TEST_TIMEOUT = timedelta(minutes=30)
PERIODS = ("day", "week", "month", "year")


def period_keys(when: datetime) -> dict[str, str]:
    """Name the local day, week, month and year a moment belongs to."""
    local = dt_util.as_local(when)
    iso = local.isocalendar()
    return {
        "day": local.date().isoformat(),
        "week": f"{iso.year}-{iso.week}",
        "month": f"{local.year}-{local.month}",
        "year": str(local.year),
    }


class HeavyRain:
    """Make up for the water lost while the bucket tips.

    The bucket misses what falls during a fixed time at each tip. Pouring the
    same water slowly then fast gives that time: the slow pour misses almost
    nothing, the fast one misses the difference.
    """

    def __init__(self, slow: float, fast: float, seconds: float) -> None:
        """Compute the lost time from the two pours."""
        self.max_factor = slow / fast
        self.lost_seconds = seconds / (fast - 1) * (1 - fast / slow)

    def factor(self, interval: float) -> float:
        """Correct a tip that came interval seconds after the previous one.

        Never beyond the difference that was measured.
        """
        if interval * (1 - 1 / self.max_factor) <= self.lost_seconds:
            return self.max_factor
        return interval / (interval - self.lost_seconds)


class RainGauge:
    """Accumulate rain and keep it across restarts."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Read the settings."""
        settings = {**entry.data, **entry.options}
        self.hass = hass
        self.entry = entry
        self.source: str = settings[CONF_SOURCE]
        self.mm_per_pulse: float = settings.get(CONF_MM_PER_PULSE, DEFAULT_MM_PER_PULSE)
        self.dry_after = timedelta(
            minutes=settings.get(CONF_DRY_AFTER, DEFAULT_DRY_AFTER)
        )
        self.history: str | None = settings.get(CONF_HISTORY)
        self.total_entity_id: str | None = None
        self.heavy_rain: HeavyRain | None = None
        if settings.get(CONF_HEAVY_RAIN):
            self.heavy_rain = HeavyRain(
                settings[CONF_SLOW_PULSES],
                settings[CONF_FAST_PULSES],
                settings[CONF_FAST_SECONDS],
            )
        self._last_pulse: datetime | None = None

        self.testing = False
        self.test_pulses = 0
        self._test_started: datetime | None = None
        self._test_first: datetime | None = None
        self._test_last: datetime | None = None

        self.total = 0.0
        self.sums = dict.fromkeys(PERIODS, 0.0)
        self.yesterday = 0.0
        self.last_rain: datetime | None = None
        self._keys = period_keys(dt_util.utcnow())
        self._recent: deque[tuple[datetime, float]] = deque()
        self._last_value: float | None = None
        self._last_source: str | None = None
        self._history_done = False
        self._importing = False
        # Value before a drop, value after it, and when it happened.
        self._drop: tuple[float, float, datetime] | None = None

        self._store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.{entry.entry_id}"
        )
        self._listeners: set[Callable[[], None]] = set()
        self._unsub: list[Callable[[], None]] = []

    # ---- Life cycle ----

    async def async_load(self) -> None:
        """Restore the saved totals."""
        if data := await self._store.async_load():
            self.total = data["total"]
            self.sums = data["sums"]
            self.yesterday = data["yesterday"]
            self._keys = data["keys"]
            self._last_value = data["last_value"]
            self._last_source = data["last_source"]
            self._history_done = data["history_done"]
            if data["last_rain"]:
                self.last_rain = dt_util.parse_datetime(data["last_rain"])
            for when, amount in data["recent"]:
                if parsed := dt_util.parse_datetime(when):
                    self._recent.append((parsed, amount))
        if self._last_source != self.source:
            # Another device: its first reading is only a starting point.
            self._last_value = None
            self._last_source = self.source
        self._roll(dt_util.utcnow())

    @callback
    def async_start(self) -> None:
        """Start following the source."""
        self._unsub = [
            async_track_state_change_event(
                self.hass, self.source, self._source_changed
            ),
            async_track_time_change(self.hass, self._tick, second=0),
        ]
        state = self.hass.states.get(self.source)
        if state and not self.source.startswith("binary_sensor."):
            self._read(state.state, state.attributes.get(ATTR_UNIT_OF_MEASUREMENT))
        self._save()

    async def async_stop(self) -> None:
        """Stop following the source and save."""
        for unsub in self._unsub:
            unsub()
        await self._store.async_save(self._data())

    async def async_remove(self) -> None:
        """Delete the saved totals."""
        await self._store.async_remove()

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call listener after each change."""
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    # ---- Values ----

    @property
    def last_hour(self) -> float:
        """Rain of the last 60 minutes."""
        since = dt_util.utcnow() - HOUR
        return sum(amount for when, amount in self._recent if when > since)

    @property
    def raining(self) -> bool:
        """Whether rain was measured recently."""
        return (
            self.last_rain is not None
            and dt_util.utcnow() - self.last_rain < self.dry_after
        )

    @property
    def available(self) -> bool:
        """Whether the source exists; past totals stay valid if it is offline."""
        return self.hass.states.get(self.source) is not None or self.total > 0

    @property
    def test_seconds(self) -> float:
        """Time between the first and the last pulse of the test."""
        if self._test_first is None or self._test_last is None:
            return 0.0
        return (self._test_last - self._test_first).total_seconds()

    # ---- Test ----

    @callback
    def set_testing(self, testing: bool) -> None:
        """Start or end a test, during which nothing counts as rain."""
        if testing and not self.testing:
            self.test_pulses = 0
            self._test_first = self._test_last = None
            self._test_started = dt_util.utcnow()
        self.testing = testing
        self._last_pulse = None
        self._notify()

    # ---- Readings ----

    @callback
    def _source_changed(self, event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None:
            return
        if self.source.startswith("binary_sensor."):
            # One tip opens and closes the contact once. A return from
            # "unavailable" is a reconnection, not rain.
            if old and old.state == STATE_OFF and new.state == STATE_ON:
                self._pulses(1)
            return
        self._read(new.state, new.attributes.get(ATTR_UNIT_OF_MEASUREMENT))

    @callback
    def _read(self, raw: str, unit: str | None) -> None:
        """Handle a reading of a counter or of an amount of rain."""
        try:
            value = float(raw)
        except ValueError:
            return
        if not isfinite(value):
            return
        if unit in DistanceConverter.VALID_UNITS:
            value = DistanceConverter.convert(value, unit, UnitOfLength.MILLIMETERS)
            count, one_step = self._add, 0.5
        else:
            count, one_step = self._pulses, 1.0

        now = dt_util.utcnow()
        previous = self._last_value
        if previous is not None and previous * RESET_BELOW <= value < previous:
            return  # A small correction: neither rain nor a reset.
        self._last_value = value
        if previous is None:
            self._save()
            return
        if value < previous:
            # Reset (midnight, new battery...): what it shows now is new rain.
            delta = value
            self._drop = (previous, value, now)
        else:
            delta = value - previous
            if self._drop:
                before, after, when = self._drop
                if now - when > GLITCH_WINDOW:
                    self._drop = None
                elif value >= before and value - previous > one_step:
                    delta = max(0.0, value - before - after)
                    self._drop = None
        if delta > 0:
            count(delta)
        else:
            self._save()

    @callback
    def _pulses(self, pulses: float) -> None:
        """Handle new tips of the bucket."""
        now = dt_util.utcnow()
        previous, self._last_pulse = self._last_pulse, now
        if self.testing:
            self.test_pulses += round(pulses)
            self._test_first = self._test_first or now
            self._test_last = now
        amount = pulses * self.mm_per_pulse
        if self.heavy_rain and previous:
            interval = (now - previous).total_seconds() / pulses
            amount *= self.heavy_rain.factor(interval)
        self._add(amount)

    @callback
    def _add(self, amount: float) -> None:
        if self.testing:
            self._changed()
            return
        now = dt_util.utcnow()
        self._roll(now)
        self.total += amount
        for period in PERIODS:
            self.sums[period] += amount
        self.last_rain = now
        self._recent.append((now, amount))
        self._changed()

    @callback
    def _roll(self, now: datetime) -> None:
        """Start again from zero the periods that ended."""
        keys = period_keys(now)
        if keys["day"] != self._keys["day"]:
            day_before = (dt_util.as_local(now).date() - timedelta(days=1)).isoformat()
            self.yesterday = (
                self.sums["day"] if self._keys["day"] == day_before else 0.0
            )
        for period in PERIODS:
            if keys[period] != self._keys[period]:
                self.sums[period] = 0.0
        self._keys = keys
        while self._recent and self._recent[0][0] <= now - HOUR:
            self._recent.popleft()

    @callback
    def _tick(self, now: datetime) -> None:
        """Every minute: end periods, end of rain, pending history."""
        self._roll(dt_util.utcnow())
        since = self._test_last or self._test_started
        if self.testing and since and dt_util.utcnow() - since >= TEST_TIMEOUT:
            self.set_testing(False)
        self._notify()
        if (
            self.history
            and not self._history_done
            and not self._importing
            and self.total_entity_id
        ):
            self._importing = True
            self.entry.async_create_background_task(
                self.hass, self._import(), "pluviometre history"
            )

    async def _import(self) -> None:
        """Take over the history of the former rain sensor, once."""
        assert self.history and self.total_entity_id
        try:
            increments = await async_import_history(
                self.hass, self.history, self.total_entity_id, self.entry.created_at
            )
        finally:
            self._importing = False
        if increments is None:
            return  # Home Assistant has no statistics for the new sensor yet.
        self._history_done = True
        now = dt_util.utcnow()
        self._roll(now)
        yesterday = period_keys(now - timedelta(days=1))["day"]
        for when, amount in increments:
            keys = period_keys(when)
            for period in PERIODS:
                if keys[period] == self._keys[period]:
                    self.sums[period] += amount
            if keys["day"] == yesterday:
                self.yesterday += amount
        self._changed()

    # ---- Saving ----

    @callback
    def _changed(self) -> None:
        self._notify()
        self._save()

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    @callback
    def _save(self) -> None:
        self._store.async_delay_save(self._data, SAVE_DELAY)

    @callback
    def _data(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "sums": dict(self.sums),
            "yesterday": self.yesterday,
            "keys": self._keys,
            "last_value": self._last_value,
            "last_source": self._last_source,
            "last_rain": self.last_rain.isoformat() if self.last_rain else None,
            "recent": [(when.isoformat(), amount) for when, amount in self._recent],
            "history_done": self._history_done,
        }
