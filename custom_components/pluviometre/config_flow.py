"""Settings screens."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.util.unit_conversion import DistanceConverter, SpeedConverter

from .const import (
    CONF_DRY_AFTER,
    CONF_HISTORY,
    CONF_MM_PER_PULSE,
    CONF_SOURCE,
    DEFAULT_DRY_AFTER,
    DEFAULT_MM_PER_PULSE,
    DEFAULT_NAME,
    DOMAIN,
)
from .history import async_can_import

SOURCE_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(
        domain=["counter", "sensor", "binary_sensor", "input_number"]
    )
)


def _settings_schema(ask_pulse: bool, current: dict[str, Any]) -> dict[Any, Any]:
    """Settings shared by the first setup and the options."""
    schema: dict[Any, Any] = {}
    if ask_pulse:
        schema[
            vol.Required(
                CONF_MM_PER_PULSE,
                default=current.get(CONF_MM_PER_PULSE, DEFAULT_MM_PER_PULSE),
            )
        ] = selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0.0001,
                max=20,
                step="any",
                unit_of_measurement="mm",
                mode=selector.NumberSelectorMode.BOX,
            )
        )
    schema[
        vol.Required(
            CONF_DRY_AFTER, default=current.get(CONF_DRY_AFTER, DEFAULT_DRY_AFTER)
        )
    ] = selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=1,
            max=720,
            step=1,
            unit_of_measurement="min",
            mode=selector.NumberSelectorMode.BOX,
        )
    )
    return schema


def _unit(hass: HomeAssistant, entity_id: str) -> str | None:
    state = hass.states.get(entity_id)
    return state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) if state else None


def _counts_pulses(hass: HomeAssistant, entity_id: str) -> bool:
    """Whether the source counts tips instead of giving an amount of rain."""
    return _unit(hass, entity_id) not in DistanceConverter.VALID_UNITS


class PluviometreConfigFlow(ConfigFlow, domain=DOMAIN):
    """First setup."""

    def __init__(self) -> None:
        """Start empty."""
        self._data: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Open the options."""
        return PluviometreOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the source and the former sensor."""
        errors: dict[str, str] = {}
        if user_input is not None:
            history = user_input.get(CONF_HISTORY)
            if _unit(self.hass, user_input[CONF_SOURCE]) in SpeedConverter.VALID_UNITS:
                errors[CONF_SOURCE] = "intensity"
            if history and not await async_can_import(self.hass, history):
                errors[CONF_HISTORY] = "no_history"
            if not errors:
                self._async_abort_entries_match({CONF_SOURCE: user_input[CONF_SOURCE]})
                self._data = user_input
                return await self.async_step_settings()
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=DEFAULT_NAME): selector.TextSelector(),
                vol.Required(CONF_SOURCE): SOURCE_SELECTOR,
                vol.Optional(CONF_HISTORY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the settings."""
        if user_input is not None:
            data = dict(self._data)
            return self.async_create_entry(
                title=data.pop(CONF_NAME), data=data, options=user_input
            )
        return self.async_show_form(
            step_id="settings",
            data_schema=vol.Schema(
                _settings_schema(_counts_pulses(self.hass, self._data[CONF_SOURCE]), {})
            ),
        )


class PluviometreOptionsFlow(OptionsFlow):
    """Later changes."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the source or the settings."""
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            if _unit(self.hass, user_input[CONF_SOURCE]) in SpeedConverter.VALID_UNITS:
                errors[CONF_SOURCE] = "intensity"
            else:
                return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SOURCE, default=current[CONF_SOURCE]
                    ): SOURCE_SELECTOR,
                    # Always shown: the new source may count tips.
                    **_settings_schema(True, current),
                }
            ),
            errors=errors,
        )
