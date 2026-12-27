"""Rain sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfPrecipitationDepth, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RainConfigEntry
from .entity import RainEntity
from .gauge import RainGauge


@dataclass(frozen=True, kw_only=True)
class RainSensorDescription(SensorEntityDescription):
    """A value read from the rain gauge."""

    value: Callable[[RainGauge], float | int | datetime | None]
    device_class: SensorDeviceClass | None = SensorDeviceClass.PRECIPITATION


# Only the total keeps long-term statistics: every period is computed from it.
SENSORS = (
    RainSensorDescription(
        key="total",
        value=lambda gauge: gauge.total,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    RainSensorDescription(key="last_hour", value=lambda gauge: gauge.last_hour),
    RainSensorDescription(key="today", value=lambda gauge: gauge.sums["day"]),
    RainSensorDescription(key="yesterday", value=lambda gauge: gauge.yesterday),
    RainSensorDescription(key="week", value=lambda gauge: gauge.sums["week"]),
    RainSensorDescription(key="month", value=lambda gauge: gauge.sums["month"]),
    RainSensorDescription(key="year", value=lambda gauge: gauge.sums["year"]),
    RainSensorDescription(
        key="last_rain",
        value=lambda gauge: gauge.last_rain,
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    RainSensorDescription(
        key="test_pulses",
        value=lambda gauge: gauge.test_pulses,
        device_class=None,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    RainSensorDescription(
        key="test_seconds",
        value=lambda gauge: gauge.test_seconds,
        device_class=None,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RainConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the rain sensors."""
    async_add_entities(
        RainSensor(entry.runtime_data, description) for description in SENSORS
    )


class RainSensor(RainEntity, SensorEntity):
    """One rain value."""

    entity_description: RainSensorDescription

    def __init__(self, gauge: RainGauge, description: RainSensorDescription) -> None:
        """Set the unit of rain amounts."""
        super().__init__(gauge, description.key)
        self.entity_description = description
        if description.device_class is SensorDeviceClass.PRECIPITATION:
            self._attr_native_unit_of_measurement = UnitOfPrecipitationDepth.MILLIMETERS
            self._attr_suggested_display_precision = 1

    @property
    def native_value(self) -> float | int | datetime | None:
        """Read the value."""
        value = self.entity_description.value(self.gauge)
        return round(value, 3) if isinstance(value, float) else value

    async def async_added_to_hass(self) -> None:
        """Tell the rain gauge which sensor holds the statistics."""
        await super().async_added_to_hass()
        if self.entity_description.key == "total":
            self.gauge.total_entity_id = self.entity_id
