"""Native HA status entity; no polling and no private source attributes."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback

from .engine import Mode


async def async_setup_entry(hass, entry, async_add_entities):
    runtime = entry.runtime_data
    known = set()

    @callback
    def refresh():
        new = [
            ProfileSensor(runtime, entry.entry_id, p.id, p.name)
            for p in runtime.profiles
            if p.id not in known
        ]
        if new:
            known.update(e.profile_id for e in new)
            async_add_entities(new)

    runtime.callbacks.add(refresh)
    entry.async_on_unload(lambda: runtime.callbacks.discard(refresh))
    refresh()


class ProfileSensor(SensorEntity):
    _attr_should_poll = False
    _attr_icon = "mdi:home-account"

    def __init__(self, runtime, entry_id, profile_id, name):
        self.runtime = runtime
        self.profile_id = profile_id
        self._attr_unique_id = f"{entry_id}_{profile_id}"
        self._attr_name = f"Away Control {name}"

    @property
    def available(self):
        return any(p.id == self.profile_id for p in self.runtime.profiles)

    @property
    def native_value(self):
        return self.runtime.modes.get(self.profile_id, Mode.UNKNOWN)

    @property
    def extra_state_attributes(self):
        decision = self.runtime.decisions.get(self.profile_id)
        return {"reason": decision.reason if decision else "initializing"}

    async def async_added_to_hass(self):
        self.runtime.callbacks.add(self.async_write_ha_state)
        self.async_on_remove(
            lambda: self.runtime.callbacks.discard(self.async_write_ha_state)
        )
