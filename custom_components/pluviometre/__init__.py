"""Rain history from a single rain gauge entity."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import DOMAIN
from .gauge import RainGauge

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.SWITCH]
CARD_URL = f"/{DOMAIN}/pluviometre-card.js"

type RainConfigEntry = ConfigEntry[RainGauge]


async def _async_register_card(hass: HomeAssistant) -> None:
    """Serve the dashboard card and load it on every page."""
    path = Path(__file__).parent / "frontend" / "pluviometre-card.js"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(path), False)]
    )
    integration = await async_get_integration(hass, DOMAIN)
    add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the dashboard card."""
    await _async_register_card(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RainConfigEntry) -> bool:
    """Set up a rain gauge."""
    gauge = RainGauge(hass, entry)
    await gauge.async_load()
    entry.runtime_data = gauge
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    gauge.async_start()
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: RainConfigEntry) -> None:
    """Reload after an options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: RainConfigEntry) -> bool:
    """Unload a rain gauge."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: RainConfigEntry) -> None:
    """Delete the saved totals."""
    await RainGauge(hass, entry).async_remove()
