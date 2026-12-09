"""Transient lock reports. Restoring sensors never triggers these events."""

from homeassistant.components.event import EventEntity
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .entity import MonitorEntity
from .model import ALARM_TYPES, METHODS

EVENTS = {
    "unlock": ("Unlock", sorted(set(METHODS.values()))),
    "alarm": ("Alarm", sorted(ALARM_TYPES)),
    "doorbell": ("Doorbell", ["ring"]),
}


async def async_setup_entry(hass, entry, async_add_entities):
    monitor = entry.runtime_data
    async_add_entities(
        LockEvent(monitor, slot, kind, name, types)
        for slot in monitor.settings["devices"]
        for kind, (name, types) in EVENTS.items()
    )


class LockEvent(MonitorEntity, EventEntity):
    def __init__(self, monitor, slot, kind, name, types):
        super().__init__(monitor, slot, kind, name)
        self._attr_event_types = types

    async def async_added_to_hass(self):
        await EventEntity.async_added_to_hass(self)
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self.monitor.signal(self.slot, self.key), self.receive
            )
        )

    async def async_get_last_event_data(self):
        """Start with unknown state on reload to avoid synthetic state triggers."""
        return None

    @callback
    def receive(self, attributes):
        event_type = attributes.get("detail") or attributes.get("method") or "ring"
        self._trigger_event(event_type, attributes)
        self.async_write_ha_state()
