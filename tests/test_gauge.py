"""Readings, resets, restarts and history."""

from datetime import timedelta

import pytest
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import (
    async_import_statistics,
    statistics_during_period,
)
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
    do_adhoc_statistics,
)

from custom_components.pluviometre.gauge import HeavyRain
from custom_components.pluviometre.history import rain_between_rows

SOURCE = "counter.pulses"


async def _add(hass: HomeAssistant, source=SOURCE, value="100", unit=None, **data):
    hass.states.async_set(source, value, {"unit_of_measurement": unit} if unit else {})
    entry = MockConfigEntry(
        domain="pluviometre",
        title="Pluie",
        data={"source": source, **data},
        options={"mm_per_pulse": 0.5, "dry_after": 30},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _set(hass, *values, source=SOURCE, unit=None):
    for value in values:
        hass.states.async_set(
            source, value, {"unit_of_measurement": unit} if unit else {}
        )
        await hass.async_block_till_done()


async def test_counter_and_reset(hass):
    """The first value is a baseline and a reset loses nothing."""
    gauge = (await _add(hass)).runtime_data
    assert gauge.total == 0
    await _set(hass, "102", "unavailable", "unknown", "103")
    assert gauge.total == 1.5
    await _set(hass, "0", "1", "2")
    assert gauge.total == 2.5
    assert gauge.raining
    assert gauge.sums == dict.fromkeys(("day", "week", "month", "year"), 2.5)


async def test_brief_return_to_zero(hass):
    """A source that shows 0 while starting is not counted twice."""
    gauge = (await _add(hass)).runtime_data
    await _set(hass, "0", "101")
    assert gauge.total == 0.5


async def test_small_correction(hass):
    """Lowering the counter by one is not a reset."""
    gauge = (await _add(hass)).runtime_data
    await _set(hass, "99", "100", "101")
    assert gauge.total == 0.5


async def test_restart(hass):
    """Totals survive, and rain counted meanwhile is added."""
    entry = await _add(hass)
    await _set(hass, "110")
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.states.async_set(SOURCE, "114")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.total == 7


async def test_contact(hass):
    """Each closing counts once and a reconnection does not."""
    source = "binary_sensor.rain"
    gauge = (await _add(hass, source, "off")).runtime_data
    await _set(hass, "on", "off", "on", "unavailable", "on", "off", source=source)
    assert gauge.total == 1


async def test_amount(hass):
    """A sensor in mm or inches ignores the pulse setting."""
    source = "sensor.rain_today"
    gauge = (await _add(hass, source, "3", "mm")).runtime_data
    await _set(hass, "4.2", "0", "0.6", source=source, unit="mm")
    assert gauge.total == pytest.approx(1.8)


async def test_heavy_rain(hass, freezer):
    """Close tips count more, up to the measured difference."""
    # 60 slow tips; 51 fast ones, one per second: 0.15 s lost at each tip.
    correction = HeavyRain(60, 51, 50)
    assert correction.lost_seconds == pytest.approx(0.15)
    assert 51 * correction.factor(1) == pytest.approx(60)
    assert correction.factor(0.1) == pytest.approx(60 / 51)
    assert correction.factor(3600) == pytest.approx(1, abs=0.001)

    entry = await _add(hass)
    hass.config_entries.async_update_entry(
        entry,
        options={
            **entry.options,
            "heavy_rain": True,
            "slow_pulses": 60,
            "fast_pulses": 51,
            "fast_seconds": 50,
        },
    )
    await hass.async_block_till_done()
    gauge = entry.runtime_data
    await _set(hass, "101")
    assert gauge.total == 0.5
    freezer.tick(2)
    await _set(hass, "103")
    assert gauge.total == pytest.approx(0.5 + 60 / 51)


async def test_mode(hass, freezer):
    """Poured water is counted apart, and a forgotten test ends."""
    gauge = (await _add(hass)).runtime_data
    test = {"entity_id": "switch.pluie_test_mode"}
    await hass.services.async_call("switch", "turn_on", test, blocking=True)
    await _set(hass, "101")
    freezer.tick(20)
    await _set(hass, "103")
    assert hass.states.get("sensor.pluie_test_pulses").state == "3"
    assert float(hass.states.get("sensor.pluie_test_duration").state) == 20
    assert gauge.total == 0
    freezer.tick(timedelta(minutes=31))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert hass.states.get("switch.pluie_test_mode").state == "off"
    await _set(hass, "104")
    assert gauge.total == 0.5


async def test_periods(hass, freezer):
    """Each period ends at local midnight."""
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to("2026-12-31 22:50:00+00:00")
    gauge = (await _add(hass)).runtime_data
    await _set(hass, "104")
    freezer.move_to("2026-12-31 23:00:00+00:00")
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert gauge.sums == {"day": 0, "week": 2, "month": 0, "year": 0}
    assert gauge.yesterday == 2
    assert gauge.last_hour == 2
    freezer.move_to("2027-01-02 12:00:00+00:00")
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert gauge.yesterday == gauge.last_hour == 0
    assert not gauge.raining


def test_former_sensor_resets():
    """Rain is right for sums, bad sums and plain measurements."""
    rows = [(2, 2), (5, 5), (0, 0), (1, 1)]
    amounts = lambda rows: [a for _, a in rain_between_rows(rows)]  # noqa: E731
    assert amounts([{"start": 0, "state": s, "sum": t} for s, t in rows]) == [
        2,
        3,
        0,
        1,
    ]
    assert amounts([{"start": 0, "max": s} for s, _ in rows]) == [0, 3, 0, 1]


async def test_history(hass, freezer):
    """The former sensor's past continues into the new total."""
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to("2026-12-27 12:21:00+00:00")
    old = "sensor.rain_today"
    hour = dt_util.utcnow().replace(minute=0, second=0)
    async_import_statistics(
        hass,
        {
            "mean_type": StatisticMeanType.NONE,
            "has_sum": True,
            "name": None,
            "source": "recorder",
            "statistic_id": old,
            "unit_class": "distance",
            "unit_of_measurement": "mm",
        },
        [
            {"start": hour - timedelta(hours=48 - i), "state": i, "sum": i}
            for i in range(48)
        ],
    )
    await async_wait_recording_done(hass)
    entry = await _add(hass, history=old)
    gauge = entry.runtime_data
    await _set(hass, "102")
    await async_wait_recording_done(hass)
    do_adhoc_statistics(hass, start=hour + timedelta(minutes=20))
    await async_wait_recording_done(hass)
    freezer.move_to("2026-12-27 12:26:00+00:00")
    for _ in range(2):  # The second pass must not import again.
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done(wait_background_tasks=True)
        await async_wait_recording_done(hass)
    assert gauge.sums["year"] == 48
    assert gauge.sums["day"] == 14
    assert gauge.yesterday == 24
    do_adhoc_statistics(hass, start=hour + timedelta(minutes=55))
    await async_wait_recording_done(hass)
    rows = statistics_during_period(
        hass,
        hour - timedelta(days=3),
        None,
        {gauge.total_entity_id},
        "hour",
        None,
        {"change"},
    )[gauge.total_entity_id]
    assert [row["change"] for row in rows] == [0] + [1] * 48
