"""Rain detection."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RainConfigEntry
from .entity import RainEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RainConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the rain detector."""
    async_add_entities([RainingSensor(entry.runtime_data, "raining")])


class RainingSensor(RainEntity, BinarySensorEntity):
    """On while rain is being measured."""

    _attr_device_class = BinarySensorDeviceClass.MOISTURE

    @property
    def is_on(self) -> bool:
        """Read the value."""
        return self.gauge.raining
