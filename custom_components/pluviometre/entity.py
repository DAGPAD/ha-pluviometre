"""Base entity."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .gauge import RainGauge


class RainEntity(Entity):
    """An entity fed by the rain gauge."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, gauge: RainGauge, key: str) -> None:
        """Attach the entity to its rain gauge."""
        self.gauge = gauge
        self._attr_translation_key = key
        self._attr_unique_id = f"{gauge.entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, gauge.entry.entry_id)},
            name=gauge.entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def available(self) -> bool:
        """Follow the rain gauge."""
        return self.gauge.available

    async def async_added_to_hass(self) -> None:
        """Listen to the rain gauge."""
        self.async_on_remove(self.gauge.async_add_listener(self.async_write_ha_state))
