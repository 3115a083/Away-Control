"""Resolve a selection once, without dispatching a service or storing a wildcard."""

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, entity_registry as er

from .model import ACTIONS, MAX_ENTITIES, entity, obj, require, seq


@callback
def resolve_targets(hass: HomeAssistant, domain: str, selection: dict) -> list[str]:
    """Preview fixed individual targets. Group membership may cross areas."""
    require(isinstance(domain, str) and domain in ACTIONS, "domain")
    obj(selection, {"area_id", "device_id", "entity_id", "all_lights"}, "selection")
    registry = er.async_get(hass)
    areas = ar.async_get(hass)

    def values(key):
        raw = selection.get(key, [])
        items = seq([raw] if isinstance(raw, str) else raw, MAX_ENTITIES, key)
        require(all(isinstance(x, str) and 0 < len(x) <= 255 for x in items), key)
        return set(items)

    rooms, devices, direct = values("area_id"), values("device_id"), values("entity_id")
    every = selection.get("all_lights", False)
    require(
        type(every) is bool
        and (not every or (domain == "light" and not (rooms or devices or direct))),
        "all lights",
    )
    require(all(areas.async_get_area(x) is not None for x in rooms), "area")
    targets: set[str] = set()
    expanded: set[str] = set()

    def add(key, ancestors):
        entity(key, frozenset({domain, "group"}), "target")
        require(key not in ancestors and len(ancestors) < 10, "recursive group")
        if key in expanded:
            return
        expanded.add(key)
        require(len(expanded) <= 256, "group size")
        state = hass.states.get(key)
        entry = registry.async_get(key)
        require(state is not None and not (entry and entry.disabled), "missing target")
        members = state.attributes.get("entity_id")
        if members is not None:
            require(
                isinstance(members, (list, tuple)) and 0 < len(members) <= 256, "group"
            )
            for child in members:
                require(isinstance(child, str), "group member")
                if child.startswith((domain + ".", "group.")):
                    add(child, ancestors | {key})
            return
        require(
            not key.startswith("group.") and not (entry and entry.platform == "group"),
            "unresolved group",
        )
        targets.add(key)
        require(len(targets) <= MAX_ENTITIES, "target count")

    for key in sorted(direct):
        size = len(targets)
        add(key, set())
        require(size or targets, "empty group")
    if rooms or devices or every:
        matched_rooms, matched_devices = set(), set()
        for state in hass.states.async_all(domain):
            key = state.entity_id
            entry = registry.async_get(key)
            # Never include room-external members just because a group is in a room.
            if "entity_id" in state.attributes or (
                entry and (entry.disabled or entry.platform == "group")
            ):
                continue
            room = er.async_get_effective_area_id(hass, entry) if entry else None
            device = entry.device_id if entry else None
            if room in rooms:
                matched_rooms.add(room)
            if device in devices:
                matched_devices.add(device)
            if every or room in rooms or device in devices:
                add(key, set())
        require(
            rooms == matched_rooms and devices == matched_devices,
            "empty area or device",
        )
    require(bool(targets), "empty selection")
    return sorted(targets)
