"""Test mode."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RainConfigEntry
from .entity import RainEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RainConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the test switch."""
    async_add_entities([TestSwitch(entry.runtime_data, "test")])


class TestSwitch(RainEntity, SwitchEntity):
    """On while water is poured by hand."""

    _attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool:
        """Read the value."""
        return self.gauge.testing

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start a test."""
        self.gauge.set_testing(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """End the test."""
        self.gauge.set_testing(False)
