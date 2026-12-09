"""Shared dispatcher subscriptions and device identity."""

from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN


class MonitorEntity:
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, monitor, slot, key, name):
        self.monitor = monitor
        self.slot = slot
        self.key = key
        self._attr_name = name
        self._attr_unique_id = f"{monitor.entry.entry_id}_{slot}_{key}"
        device = monitor.settings["devices"].get(slot)
        self._attr_device_info = {
            "identifiers": {(DOMAIN, f"{monitor.entry.entry_id}:{slot}")},
            "name": device["name"] if device else monitor.entry.title,
            "manufacturer": "Tuya",
        }

    @property
    def reported(self):
        return self.monitor.reports.states[self.slot]

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self.monitor.signal(self.slot), self.refresh)
        )

    @callback
    def refresh(self):
        self.async_write_ha_state()
