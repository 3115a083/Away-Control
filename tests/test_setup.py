"""Real Home Assistant bootstrap, config flow, permissions and unload smoke."""

import shutil
from pathlib import Path

import pytest
from homeassistant import bootstrap, loader
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType


@pytest.mark.asyncio
async def test_setup_flow_and_unload(tmp_path, monkeypatch):
    shutil.copytree(
        Path(__file__).parents[1] / "custom_components", tmp_path / "custom_components"
    )
    hass = HomeAssistant(str(tmp_path))
    # Network-interface enumeration is unavailable in the test sandbox.
    monkeypatch.setattr("ifaddr.get_adapters", lambda: [])
    loader.async_setup(hass)
    hass.config.skip_pip = True
    try:
        result = await bootstrap.async_from_config_dict(
            {
                "homeassistant": {
                    "name": "Test",
                    "latitude": 0,
                    "longitude": 0,
                    "elevation": 0,
                    "time_zone": "UTC",
                    "unit_system": "metric",
                    "country": "DE",
                },
                "http": {"server_host": "127.0.0.1", "server_port": 8123},
                "frontend": {},
                "away_control": {},
            },
            hass,
        )
        assert result is hass
        flow = await hass.config_entries.flow.async_init(
            "away_control", context={"source": "user"}
        )
        assert flow["type"] == FlowResultType.FORM
        result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
        assert result["type"] == FlowResultType.CREATE_ENTRY
        entry = result["result"]
        await hass.async_block_till_done()
        assert entry.state.value == "loaded"
        assert hass.data["away_control"] is entry.runtime_data
        assert hass.services.has_service("away_control", "set_mode")
        assert await hass.config_entries.async_unload(entry.entry_id)
        assert "away_control" not in hass.data
        assert await hass.config_entries.async_setup(entry.entry_id)
        assert await hass.config_entries.async_unload(entry.entry_id)
    finally:
        await hass.async_stop(force=True)


def test_websocket_admin_boundary():
    from types import SimpleNamespace
    from homeassistant.exceptions import Unauthorized
    from custom_components.away_control import (
        ws_get,
        ws_save,
        ws_trigger,
        ws_subscribe,
        ws_import_preview,
    )

    for command in (ws_get, ws_save, ws_trigger, ws_subscribe, ws_import_preview):
        for user in (None, SimpleNamespace(is_admin=False)):
            with pytest.raises(Unauthorized):
                command(None, SimpleNamespace(user=user), {"id": 1})
