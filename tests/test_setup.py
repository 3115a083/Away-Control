"""Real Home Assistant bootstrap, config flow, permissions and unload smoke."""

from collections import deque
from io import BytesIO
from zipfile import ZipFile
from pathlib import Path

import pytest
from homeassistant import bootstrap, loader
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType


@pytest.mark.asyncio
async def test_setup_flow_and_unload(tmp_path, monkeypatch):
    from homeassistant.components.marketplace.repositories.base import RepositoryArchive
    from homeassistant.components.brands import (
        BrandsIntegrationView,
        BrandsMarketplaceView,
    )
    from homeassistant.components.brands.const import ALLOWED_IMAGES
    from homeassistant.components.http import KEY_AUTHENTICATED
    from aiohttp.test_utils import make_mocked_request

    # Exercise Core's actual Marketplace archive extractor with GitHub-style paths.
    source = Path(__file__).parents[1]
    archive = BytesIO()
    with ZipFile(archive, "w") as package:
        for path in (source / "custom_components" / "away_control").rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                package.write(
                    path, "Away-Control-release/" + str(path.relative_to(source))
                )
    destination = tmp_path / "custom_components" / "away_control"
    RepositoryArchive(archive.getvalue()).extract_directory(
        "custom_components/away_control", str(destination)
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
        integration = (await loader.async_get_custom_components(hass))["away_control"]
        assert integration.has_branding
        # Both authentic HA brands endpoints must return the actual installed
        # asset, not a placeholder or CDN image. No external calls required.
        hass.data.setdefault("brands", deque(["test-token"]))
        request = make_mocked_request("GET", "/?placeholder=no")
        request[KEY_AUTHENTICATED] = True
        for view in (BrandsIntegrationView(hass), BrandsMarketplaceView(hass)):
            for name in ALLOWED_IMAGES:
                response = await view.get(request, "away_control", name)
                assert response.status == 200
                assert response.content_type == "image/png"
                assert response.body == (destination / "brand" / name).read_bytes()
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
        from homeassistant.components.frontend import DATA_PANELS

        panel = hass.data[DATA_PANELS]["away_control"].config["_panel_custom"]
        version = integration.version
        assert entry.runtime_data.snapshot()["version"] == version
        assert panel["module_url"] == f"/away_control/{version}/panel.js"
        assert panel["name"] == "away-control-panel-" + version.replace(".", "-")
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
        ws_targets,
    )

    for command in (ws_get, ws_save, ws_trigger, ws_subscribe, ws_targets):
        for user in (None, SimpleNamespace(is_admin=False)):
            with pytest.raises(Unauthorized):
                command(None, SimpleNamespace(user=user), {"id": 1})


def test_marketplace_update_from_public_betas():
    from homeassistant.components.marketplace.utils.version import is_newer_version
    import json

    version = json.loads(
        (
            Path(__file__).parents[1] / "custom_components/away_control/manifest.json"
        ).read_text()
    )["version"]

    for prior in ("v0.1.0-beta", "v0.1.0-beta.1", "v0.1.1-beta", "v0.1.2-beta"):
        assert is_newer_version("v" + version, prior) is True
