"""Consumer connectivity and explicitly reported device online status."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

from .entity import MonitorEntity


async def async_setup_entry(hass, entry, async_add_entities):
    monitor = entry.runtime_data
    async_add_entities(
        [
            Connectivity(monitor, "project", "connected", "Pulsar connected"),
            *(
                Connectivity(monitor, slot, "cloud_status", "Cloud status API")
                for slot in monitor.settings["devices"]
                if monitor.cloud_polling
            ),
            *(
                Connectivity(monitor, slot, "online", "Reported online")
                for slot in monitor.settings["devices"]
            ),
        ]
    )


class Connectivity(MonitorEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self):
        if self.key == "cloud_status":
            errors = self.monitor.cloud_errors
            return (errors[self.slot] is None) if self.slot in errors else None
        connected = self.monitor.transport.connected
        if self.slot == "project":
            return connected
        return self.reported.get("online") if connected else None
