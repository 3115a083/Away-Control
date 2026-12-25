"""Disposable real Home Assistant core tests; no configured physical devices."""

import asyncio
import pytest
from homeassistant.core import HomeAssistant, callback

from custom_components.away_control.runtime import Runtime
from custom_components.away_control.engine import Mode


def config(**kwargs):
    return {
        "id": "test",
        "name": "Test",
        "people": ["person.a"],
        "absence_delay": 0,
        "return_delay": 0,
        "away_actions": [{"entity_id": "light.test", "service": "turn_off"}],
        **kwargs,
    }


@pytest.mark.asyncio
async def test_real_ha_state_events_and_dry_run(tmp_path):
    hass = HomeAssistant(str(tmp_path))
    hass.config.time_zone = "UTC"
    calls = []

    @callback
    def off(call):
        calls.append(call.data["entity_id"])
        hass.states.async_set("light.test", "off", context=call.context)

    hass.services.async_register("light", "turn_off", off)
    hass.states.async_set("person.a", "home")
    hass.states.async_set("light.test", "on")
    runtime = Runtime(hass, "test")
    try:
        await runtime.configure([config()], True, 0)
        assert runtime.modes["test"] == Mode.HOME
        hass.states.async_set("person.a", "not_home")
        await hass.async_block_till_done()
        assert runtime.modes["test"] == Mode.AWAY
        assert not calls
        assert any(e["reason"] == "dry_run" for e in runtime.log)
        hass.states.async_set("person.a", "home")
        await hass.async_block_till_done()
        await runtime.configure([config()], False, 1)
        hass.states.async_set("person.a", "not_home")
        await hass.async_block_till_done()
        assert calls == ["light.test"]
        await runtime.close()
        hass.states.async_set("person.a", "home")
        hass.states.async_set("person.a", "not_home")
        await hass.async_block_till_done()
        assert calls == ["light.test"]
    finally:
        await runtime.close()
        await hass.async_stop(force=True)


@pytest.mark.asyncio
async def test_unknown_cancels_delay_and_stale_config(tmp_path):
    hass = HomeAssistant(str(tmp_path))
    hass.config.time_zone = "UTC"
    hass.states.async_set("person.a", "home")
    hass.states.async_set("light.test", "on")
    calls = []

    @callback
    def off(call):
        calls.append(call)

    hass.services.async_register("light", "turn_off", off)
    runtime = Runtime(hass, "test")
    try:
        await runtime.configure(
            [
                config(
                    away_actions=[
                        {"entity_id": "light.test", "service": "turn_off", "delay": 1}
                    ]
                )
            ],
            False,
            0,
        )
        hass.states.async_set("person.a", "not_home")
        await asyncio.sleep(0)
        hass.states.async_set("person.a", "unavailable")
        await asyncio.sleep(0)
        await hass.async_block_till_done()
        assert not calls
        assert runtime.modes["test"] == Mode.UNKNOWN
        with pytest.raises(ValueError):
            await runtime.configure([], True, 0)
        assert len(runtime.profiles) == 1
    finally:
        await runtime.close()
        await hass.async_stop(force=True)


@pytest.mark.asyncio
async def test_overlap_guest_and_restart(tmp_path):
    hass = HomeAssistant(str(tmp_path))
    hass.config.time_zone = "UTC"
    calls = []

    @callback
    def off(call):
        calls.append(call.data["entity_id"])
        hass.states.async_set("light.test", "off", context=call.context)

    hass.services.async_register("light", "turn_off", off)
    hass.states.async_set("person.a", "home")
    hass.states.async_set("person.b", "home")
    hass.states.async_set("device_tracker.guest", "not_home")
    hass.states.async_set("light.test", "on")
    a = config(guests=["device_tracker.guest"])
    b = config(id="second", people=["person.b"])
    runtime = Runtime(hass, "test")
    try:
        await runtime.configure([a, b], False, 0)
        hass.states.async_set("person.a", "not_home")
        await hass.async_block_till_done()
        assert calls == []
        hass.states.async_set("device_tracker.guest", "home")
        hass.states.async_set("person.b", "not_home")
        await hass.async_block_till_done()
        assert calls == []
        hass.states.async_set("device_tracker.guest", "not_home")
        await hass.async_block_till_done()
        assert calls == ["light.test"]
        await runtime.close()
        runtime = Runtime(hass, "test")
        await runtime.load()
        await hass.async_block_till_done()
        assert calls == ["light.test"]  # no replay on reload
    finally:
        await runtime.close()
        await hass.async_stop(force=True)


@pytest.mark.asyncio
async def test_manual_change_blocks_pending_action(tmp_path):
    hass = HomeAssistant(str(tmp_path))
    hass.config.time_zone = "UTC"
    hass.states.async_set("person.a", "home")
    hass.states.async_set("light.test", "on")
    calls = []

    @callback
    def off(call):
        calls.append(call)

    hass.services.async_register("light", "turn_off", off)
    runtime = Runtime(hass, "test")
    try:
        await runtime.configure(
            [
                config(
                    away_actions=[
                        {"entity_id": "light.test", "service": "turn_off", "delay": 1}
                    ]
                )
            ],
            False,
            0,
        )
        hass.states.async_set("person.a", "not_home")
        await asyncio.sleep(0.05)
        hass.states.async_set("light.test", "off")
        await asyncio.sleep(1.05)
        assert not calls
    finally:
        await runtime.close()
        await hass.async_stop(force=True)


@pytest.mark.asyncio
async def test_timed_actions_independent(tmp_path):
    hass = HomeAssistant(str(tmp_path))
    hass.config.time_zone = "UTC"
    hass.states.async_set("person.a", "not_home")
    hass.states.async_set("light.one", "on")
    hass.states.async_set("light.two", "on")
    calls = []

    @callback
    def off(call):
        calls.append(call.data["entity_id"])
        hass.states.async_set(call.data["entity_id"], "off", context=call.context)

    hass.services.async_register("light", "turn_off", off)
    timed = [
        {"duration": 1, "end_actions": [{"entity_id": key, "service": "turn_off"}]}
        for key in ("light.one", "light.two")
    ]
    rt = Runtime(hass, "test")
    try:
        await rt.configure([config(away_actions=[], timed_actions=timed)], False, 0)
        hass.states.async_set("person.a", "home")
        await asyncio.sleep(0.2)
        assert len(rt.followups) == 2
        await asyncio.sleep(1.0)
        assert set(calls) == {"light.one", "light.two"}
        assert not rt.followups
    finally:
        await rt.close()
        await hass.async_stop(force=True)


@pytest.mark.asyncio
async def test_calendar_vacation_and_cancel(tmp_path):
    hass = HomeAssistant(str(tmp_path))
    hass.config.time_zone = "UTC"
    hass.states.async_set("person.a", "home")
    hass.states.async_set("calendar.vacation", "off")
    rt = Runtime(hass, "test")
    try:
        await rt.configure([config(calendar="calendar.vacation")], True, 0)
        hass.states.async_set("calendar.vacation", "on")
        await hass.async_block_till_done()
        assert rt.modes["test"] == Mode.HOME
        hass.states.async_set("person.a", "not_home")
        await hass.async_block_till_done()
        assert rt.modes["test"] == Mode.VACATION
        hass.states.async_set("calendar.vacation", "off")
        await hass.async_block_till_done()
        assert rt.modes["test"] == Mode.AWAY
    finally:
        await rt.close()
        await hass.async_stop(force=True)


@pytest.mark.asyncio
async def test_planned_vacation_separate_from_presence_and_early_return(tmp_path):
    from datetime import UTC, datetime, timedelta

    hass = HomeAssistant(str(tmp_path))
    hass.config.time_zone = "UTC"
    hass.states.async_set("person.a", "home")
    rt = Runtime(hass, "test")
    now = datetime.now(UTC)
    period = {
        "start": (now - timedelta(minutes=1)).isoformat(),
        "end": (now + timedelta(days=1)).isoformat(),
        "departure": False,
        "early_return": True,
    }
    try:
        await rt.configure([config(vacations=[period])], True, 0)
        assert rt.vacation_status["test"] is True
        assert rt.modes["test"] == Mode.HOME
        rt.evaluate(rt.profiles[0])
        assert rt.vacation_status["test"] is True
        hass.states.async_set("person.a", "not_home")
        await hass.async_block_till_done()
        assert rt.modes["test"] == Mode.VACATION
        hass.states.async_set("person.a", "home")
        await hass.async_block_till_done()
        assert not rt.vacation_status["test"]
        await rt.close()
        rt = Runtime(hass, "test")
        await rt.load()
        assert not rt.vacation_status["test"]
    finally:
        await rt.close()
        await hass.async_stop(force=True)
