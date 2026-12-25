"""Read-only occupancy and vacation outputs for native HA automations."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import callback

from .presence import Presence


async def async_setup_entry(hass, entry, async_add_entities):
    runtime = entry.runtime_data
    known = set()

    @callback
    def refresh():
        new = [
            ProfileBinarySensor(runtime, entry.entry_id, p.id, p.name, kind)
            for p in runtime.profiles
            for kind in ("occupancy", "vacation")
            if (p.id, kind) not in known
        ]
        if new:
            known.update((e.profile_id, e.kind) for e in new)
            async_add_entities(new)

    runtime.callbacks.add(refresh)
    entry.async_on_unload(lambda: runtime.callbacks.discard(refresh))
    refresh()


class ProfileBinarySensor(BinarySensorEntity):
    _attr_should_poll = False

    def __init__(self, runtime, entry_id, profile_id, name, kind):
        self.runtime = runtime
        self.profile_id = profile_id
        self.kind = kind
        self._attr_unique_id = f"{entry_id}_{profile_id}_{kind}"
        self._attr_name = f"Away Control {name} {kind}"
        self._attr_device_class = (
            BinarySensorDeviceClass.OCCUPANCY if kind == "occupancy" else None
        )
        self._attr_icon = "mdi:beach" if kind == "vacation" else None

    @property
    def available(self):
        return any(p.id == self.profile_id and p.enabled for p in self.runtime.profiles)

    @property
    def is_on(self):
        if self.kind == "vacation":
            return self.runtime.vacation_status.get(self.profile_id)
        decision = self.runtime.decisions.get(self.profile_id)
        if decision is None or decision.presence == Presence.UNKNOWN:
            return None
        return decision.presence == Presence.HOME

    async def async_added_to_hass(self):
        self.runtime.callbacks.add(self.async_write_ha_state)
        self.async_on_remove(
            lambda: self.runtime.callbacks.discard(self.async_write_ha_state)
        )
