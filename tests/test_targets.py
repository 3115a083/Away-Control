"""Bulk preview and individual dispatch regression tests on isolated HA."""

import pytest
import pytest_asyncio
from homeassistant.core import HomeAssistant, callback
from homeassistant.config_entries import ConfigEntries
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import area_registry as ar, entity_registry as er

from custom_components.away_control.targets import resolve_targets
from custom_components.away_control.model import actions, parse_profiles
from custom_components.away_control.runtime import Runtime


@pytest_asyncio.fixture
async def house(tmp_path):
    hass = HomeAssistant(str(tmp_path))
    hass.config.time_zone = "UTC"
    try:
        hass.config_entries = ConfigEntries(hass, {})
        await hass.config_entries.async_initialize()
        dr.async_setup(hass)
        await dr.async_load(hass, load_empty=True)
        await ar.async_load(hass, load_empty=True)
        await er.async_load(hass, load_empty=True)
        room = ar.async_get(hass).async_get_or_create("Kitchen")
        registry = er.async_get(hass)
        for key in ["light.a", "light.b", "light.outside", "switch.oven", "light.room"]:
            domain, name = key.split(".")
            entry = registry.async_get_or_create(
                domain, "demo", name, suggested_object_id=name
            )
            if name != "outside":
                registry.async_update_entity(entry.entity_id, area_id=room.id)
            hass.states.async_set(key, "on")
        hass.states.async_set(
            "light.room", "on", {"entity_id": ["light.a", "light.outside"]}
        )
        hass.states.async_set(
            "group.mixed", "on", {"entity_id": ["light.b", "switch.oven", "light.room"]}
        )
        yield hass, room.id
    finally:
        await hass.async_stop(force=True)


@pytest.mark.asyncio
async def test_area_filters_groups_and_avoids_cross_room_targets(house):
    hass, room = house
    assert resolve_targets(
        hass, "light", {"area_id": [room], "entity_id": ["light.a"]}
    ) == ["light.a", "light.b"]
    assert resolve_targets(hass, "switch", {"area_id": room}) == ["switch.oven"]
    assert resolve_targets(hass, "light", {"entity_id": "group.mixed"}) == [
        "light.a",
        "light.b",
        "light.outside",
    ]
    assert resolve_targets(hass, "light", {"all_lights": True}) == [
        "light.a",
        "light.b",
        "light.outside",
    ]


@pytest.mark.parametrize(
    "domain,selection",
    [
        ("lock", {"area_id": "kitchen"}),
        ("light", {}),
        ("light", {"entity_id": "all"}),
        ("light", {"entity_id": "light.all"}),
        ("light", {"area_id": "missing"}),
        ("switch", {"all_lights": True}),
        ("light", {"entity_id": "switch.oven"}),
        ("light", {"entity_id": "group.loop"}),
        ("light", {"floor_id": "downstairs"}),
        ("light", {"area_id": ["kitchen"], "all_lights": True}),
        ("light", {"entity_id": "light.missing"}),
        ("light", {"entity_id": ["light.a"] * 65}),
        ("light", {"device_id": "missing"}),
    ],
)
@pytest.mark.asyncio
async def test_invalid_selection_fails_closed(house, domain, selection):
    hass, _ = house
    hass.states.async_set("group.loop", "on", {"entity_id": ["group.loop"]})
    with pytest.raises(ValueError):
        resolve_targets(hass, domain, selection)


def test_validate_expanded_targets_and_single_delay():
    template = {"service": "turn_off", "delay": 10, "restore": True}
    result = actions([{**template, "entity_id": ["light.a", "light.b"]}])
    assert [a.delay for a in result] == [10, 0]
    assert all(a.restore for a in result)
    for targets in [
        [],
        ["light.a", "switch.a"],
        ["light.a", "light.a"],
        ["light.all"],
        ["light.a", "lock.door"],
    ]:
        with pytest.raises(ValueError):
            actions([{**template, "entity_id": targets}])
    with pytest.raises(ValueError):
        parse_profiles(
            [
                {
                    "name": "Guest",
                    "id": "guest",
                    "guards": ["input_boolean.guest"],
                    "away_actions": [
                        {
                            **template,
                            "entity_id": ["input_boolean.other", "input_boolean.guest"],
                        }
                    ],
                }
            ]
        )


@pytest.mark.asyncio
async def test_fixed_targets_individual_restore_and_disabled_append(house):
    hass, room = house
    runtime = Runtime(hass, "test")
    calls = []

    @callback
    def handle(call):
        key = call.data["entity_id"]
        calls.append((key, call.service))
        hass.states.async_set(
            key, call.service.removeprefix("turn_"), context=call.context
        )

    for op in ("turn_off", "turn_on"):
        hass.services.async_register("light", op, handle)
    hass.states.async_set("person.a", "home")
    targets = resolve_targets(hass, "light", {"area_id": room})
    p = {
        "id": "home",
        "name": "Home",
        "people": ["person.a"],
        "absence_delay": 0,
        "away_actions": [
            {"entity_id": targets, "service": "turn_off", "restore": True}
        ],
    }
    try:
        await runtime.configure([p], False, 0)
        hass.states.async_set("person.a", "not_home")
        await hass.async_block_till_done()
        assert calls == [("light.a", "turn_off"), ("light.b", "turn_off")]
        await runtime.configure(
            [p, {"id": "second", "name": "Second", "enabled": False}], False, 1
        )
        hass.states.async_set("light.a", "on")
        await hass.async_block_till_done()
        hass.states.async_set("person.a", "home")
        await hass.async_block_till_done()
        assert calls[2:] == [("light.b", "turn_on")]
    finally:
        await runtime.close()
