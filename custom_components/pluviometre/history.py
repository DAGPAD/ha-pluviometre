"""Take over the statistics of a former rain sensor."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_import_statistics,
    get_metadata,
    statistics_during_period,
)
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import DistanceConverter

from .const import RESET_BELOW

MM = UnitOfLength.MILLIMETERS
UNITS = {DistanceConverter.UNIT_CLASS: MM}


async def async_can_import(hass: HomeAssistant, statistic_id: str) -> bool:
    """Whether a sensor has statistics that are an amount of rain."""
    found = await get_instance(hass).async_add_executor_job(
        lambda: get_metadata(hass, statistic_ids={statistic_id})
    )
    return (
        statistic_id in found
        and found[statistic_id][1]["unit_of_measurement"]
        in DistanceConverter.VALID_UNITS
    )


def rain_between_rows(rows: Iterable[dict]) -> list[tuple[datetime, float]]:
    """Compute the rain of each row, whatever way the sensor was reset."""
    result = []
    previous: float | None = None
    previous_sum: float | None = None
    for row in rows:
        value = row.get("state")
        if value is None:
            value = row.get("max")
        if value is None:
            continue
        total = row.get("sum")
        if previous is None:
            # Without a sum, nothing tells when the first value fell.
            amount = 0.0 if total is None else total
        elif total is not None and previous_sum is not None and total >= previous_sum:
            amount = total - previous_sum
        else:
            amount = value if value < previous * RESET_BELOW else value - previous
        previous, previous_sum = value, total
        result.append((dt_util.utc_from_timestamp(row["start"]), max(0.0, amount)))
    return result


async def async_import_history(
    hass: HomeAssistant, source: str, target: str, created_at: datetime
) -> list[tuple[datetime, float]] | None:
    """Put the rain measured by source before target existed in front of it.

    Returns the imported rain, or None while target has no statistics yet.
    """
    recorder = get_instance(hass)

    def read(entity: str, start: datetime, end: datetime | None, period: str) -> list:
        return statistics_during_period(
            hass, start, end, {entity}, period, UNITS, {"state", "sum", "max"}
        ).get(entity, [])

    window = created_at.replace(
        minute=created_at.minute - created_at.minute % 5, second=0, microsecond=0
    )
    own = await recorder.async_add_executor_job(read, target, window, None, "5minute")
    if not own:
        return None
    first = dt_util.utc_from_timestamp(own[0]["start"])
    hour = first.replace(minute=0)
    epoch = datetime(1970, 1, 1, tzinfo=UTC)

    hourly = await recorder.async_add_executor_job(read, source, epoch, hour, "hour")
    recent = []
    if first > hour:
        recent = await recorder.async_add_executor_job(
            read, source, hour, first, "5minute"
        )
    increments = rain_between_rows([*hourly, *recent])

    already = await recorder.async_add_executor_job(read, target, epoch, hour, "hour")
    if already or not increments:
        return increments

    total = 0.0
    rows: list[StatisticData] = []
    for when, amount in increments:
        total += amount
        if when < hour:
            rows.append(StatisticData(start=when, state=total, sum=total))
    if rows:
        async_import_statistics(
            hass,
            StatisticMetaData(
                mean_type=StatisticMeanType.NONE,
                has_sum=True,
                name=None,
                source="recorder",
                statistic_id=target,
                unit_class=DistanceConverter.UNIT_CLASS,
                unit_of_measurement=MM,
            ),
            rows,
        )
    # Lift the new sensor's own rows so that they follow the imported ones.
    recorder.async_adjust_statistics(target, first, total, MM)
    return increments
