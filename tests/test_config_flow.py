"""Settings screens."""

from homeassistant.data_entry_flow import FlowResultType


async def test_flow(hass):
    """Set up from the interface, then change a setting."""
    hass.states.async_set("counter.pluie", "3")
    hass.states.async_set("sensor.debit", "3", {"unit_of_measurement": "mm/h"})
    flow = hass.config_entries.flow
    result = await flow.async_init("pluviometre", context={"source": "user"})
    result = await flow.async_configure(
        result["flow_id"],
        {"name": "Pluie", "source": "sensor.debit", "history": "sensor.inconnu"},
    )
    assert result["errors"] == {"source": "intensity", "history": "no_history"}
    result = await flow.async_configure(
        result["flow_id"], {"name": "Pluie", "source": "counter.pluie"}
    )
    assert result["step_id"] == "settings"
    result = await flow.async_configure(
        result["flow_id"], {"mm_per_pulse": 0.28, "dry_after": 15}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.runtime_data.mm_per_pulse == 0.28

    options = hass.config_entries.options
    result = await options.async_init(entry.entry_id)
    result = await options.async_configure(
        result["flow_id"],
        {
            "source": "counter.pluie",
            "mm_per_pulse": 0.3,
            "dry_after": 15,
            "heavy_rain": False,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.mm_per_pulse == 0.3

    hass.states.async_set("sensor.mm", "3", {"unit_of_measurement": "mm"})
    form = {"mm_per_pulse": 0.3, "dry_after": 15, "heavy_rain": True}
    pours = {"slow_pulses": 60, "fast_pulses": 51, "fast_seconds": 50}
    result = await options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    result = await options.async_configure(flow_id, {"source": "sensor.mm", **form})
    assert result["errors"] == {"heavy_rain": "already_mm"}
    result = await options.async_configure(flow_id, {"source": "counter.pluie", **form})
    assert result["step_id"] == "heavy_rain"
    for fast, error in ((60, "no_loss"), (20, "too_much_loss")):
        result = await options.async_configure(flow_id, {**pours, "fast_pulses": fast})
        assert result["errors"] == {"base": error}
    result = await options.async_configure(flow_id, pours)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.heavy_rain
