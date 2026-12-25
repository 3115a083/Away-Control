"""Away Control config-entry lifecycle and administrator-only API."""

from __future__ import annotations

from pathlib import Path
from datetime import datetime, UTC

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.exceptions import HomeAssistantError

from homeassistant.loader import async_get_integration

from .const import DOMAIN
from .targets import resolve_targets
from .presence import Presence
from .engine import vacation_keys
from .runtime import Runtime


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    version = (await async_get_integration(hass, DOMAIN)).version
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                f"/away_control/{version}/panel.js",
                str(Path(__file__).parent / "panel.js"),
                False,
            ),
            StaticPathConfig(
                f"/away_control/{version}/icon.png",
                str(Path(__file__).parent / "brand" / "icon.png"),
                False,
            ),
            StaticPathConfig(
                f"/away_control/{version}/dark_icon.png",
                str(Path(__file__).parent / "brand" / "dark_icon.png"),
                False,
            ),
        ]
    )
    for command in (ws_get, ws_save, ws_trigger, ws_subscribe, ws_targets):
        websocket_api.async_register_command(hass, command)

    async def service_handler(call):
        runtime = get_runtime(hass)
        profile = (
            next((p for p in runtime.profiles if p.id == call.data["profile"]), None)
            if runtime
            else None
        )
        if profile is None:
            raise HomeAssistantError("Profile not found")
        await trigger(runtime, profile, call.data["mode"])

    async_register_admin_service(
        hass,
        DOMAIN,
        "set_mode",
        service_handler,
        vol.Schema(
            {
                vol.Required("profile"): str,
                vol.Required("mode"): vol.In(
                    ["home", "away", "auto", "vacation", "end_vacation"]
                ),
            }
        ),
    )
    return True


def get_runtime(hass: HomeAssistant) -> Runtime | None:
    return hass.data.get(DOMAIN)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if get_runtime(hass) is not None:
        return False
    version = (await async_get_integration(hass, DOMAIN)).version
    runtime = Runtime(hass, entry.entry_id)
    runtime.version = version
    try:
        await runtime.load()
        entry.runtime_data = runtime
        hass.data[DOMAIN] = runtime
        await hass.config_entries.async_forward_entry_setups(
            entry, ["sensor", "binary_sensor"]
        )
        await panel_custom.async_register_panel(
            hass,
            DOMAIN,
            f"away-control-panel-{version.replace('.', '-')}",
            sidebar_title="Away Control",
            sidebar_icon="mdi:home-export-outline",
            module_url=f"/away_control/{version}/panel.js",
            require_admin=True,
        )
    except Exception:
        await runtime.close()
        hass.data.pop(DOMAIN, None)
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(
        entry, ["sensor", "binary_sensor"]
    ):
        return False
    await entry.runtime_data.close()
    frontend.async_remove_panel(hass, DOMAIN)
    hass.data.pop(DOMAIN, None)
    return True


@websocket_api.websocket_command({vol.Required("type"): "away_control/get"})
@websocket_api.require_admin
@callback
def ws_get(hass, connection, msg):
    runtime = get_runtime(hass)
    if runtime is None:
        connection.send_error(msg["id"], "not_loaded", "Away Control is not loaded")
        return
    connection.send_result(msg["id"], runtime.snapshot())


@websocket_api.websocket_command(
    {
        vol.Required("type"): "away_control/save",
        vol.Required("profiles"): list,
        vol.Required("dry_run"): bool,
        vol.Required("revision"): int,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save(hass, connection, msg):
    runtime = get_runtime(hass)
    if runtime is None:
        connection.send_error(msg["id"], "not_loaded", "Away Control is not loaded")
        return
    try:
        await runtime.configure(msg["profiles"], msg["dry_run"], msg["revision"])
    except ValueError as exc:
        connection.send_error(msg["id"], "invalid_config", str(exc))
        return
    connection.send_result(msg["id"], runtime.snapshot())


@websocket_api.websocket_command(
    {
        vol.Required("type"): "away_control/trigger",
        vol.Required("profile"): str,
        vol.Required("mode"): vol.In(
            ["home", "away", "auto", "vacation", "end_vacation"]
        ),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_trigger(hass, connection, msg):
    runtime = get_runtime(hass)
    profile = (
        next((p for p in runtime.profiles if p.id == msg["profile"]), None)
        if runtime
        else None
    )
    if not profile:
        connection.send_error(msg["id"], "not_found", "Profile not found")
        return
    await trigger(runtime, profile, msg["mode"])
    connection.send_result(msg["id"], runtime.snapshot())


async def trigger(runtime, profile, mode):
    if mode == "vacation":
        runtime.manual_vacation.add(profile.id)
    elif mode == "end_vacation":
        runtime.manual_vacation.discard(profile.id)
        runtime.ended_periods[profile.id].update(
            vacation_keys(profile, datetime.now(UTC))
        )
        if profile.calendar:
            runtime.calendar_cancelled.add(profile.id)
    elif mode == "auto":
        runtime.external.pop(profile.id, None)
    else:
        runtime.external[profile.id] = Presence(mode)
    runtime.evaluate(profile)
    await runtime.persist()


@websocket_api.websocket_command({vol.Required("type"): "away_control/subscribe"})
@websocket_api.require_admin
@callback
def ws_subscribe(hass, connection, msg):
    runtime = get_runtime(hass)
    if runtime is None:
        connection.send_error(msg["id"], "not_loaded", "Away Control is not loaded")
        return

    @callback
    def update():
        connection.send_event(msg["id"], runtime.snapshot())

    runtime.callbacks.add(update)
    connection.subscriptions[msg["id"]] = lambda: runtime.callbacks.discard(update)
    connection.send_result(msg["id"])
    update()


@websocket_api.websocket_command(
    {
        vol.Required("type"): "away_control/targets",
        vol.Required("domain"): str,
        vol.Required("selection"): dict,
    }
)
@websocket_api.require_admin
@callback
def ws_targets(hass, connection, msg):
    if get_runtime(hass) is None:
        connection.send_error(msg["id"], "not_loaded", "Away Control is not loaded")
        return
    try:
        targets = resolve_targets(hass, msg["domain"], msg["selection"])
    except ValueError as exc:
        connection.send_error(msg["id"], "invalid_target", str(exc))
        return
    connection.send_result(msg["id"], targets)
