"""Read-only telemetry and diagnostic sensors."""

from datetime import UTC, datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory

from .entity import MonitorEntity

LOCK_SENSORS = {
    "battery": "Battery report",
    "method": "Last unlock method",
    "credential": "Last credential ID",
    "person": "Last person",
    "unlock_ms": "Last unlock",
    "last_received": "Last report received",
    "cloud_latency": "Cloud publish delay",
    "ha_latency": "Publish to HA delay",
}
PROJECT_SENSORS = {
    "reconnects": "Pulsar reconnects",
    "frames": "Pulsar frames",
    "decoded": "Verified frames",
    "rejected": "Rejected frames",
    "duplicates": "Duplicate reports",
    "stale": "Stale events",
    "test_reports": "Switch test reports",
    "test_last_received": "Last switch test report",
    "test_cloud_latency": "Switch cloud publish delay",
    "test_ha_latency": "Switch publish to HA delay",
}
TIMESTAMPS = {"unlock_ms", "last_received", "test_last_received"}


async def async_setup_entry(hass, entry, async_add_entities):
    monitor = entry.runtime_data
    async_add_entities(
        [
            *(
                Telemetry(monitor, slot, key, name)
                for slot in monitor.settings["devices"]
                for key, name in LOCK_SENSORS.items()
            ),
            *(
                Telemetry(monitor, "project", key, name)
                for key, name in PROJECT_SENSORS.items()
                if not key.startswith("test_")
                or (
                    monitor.settings["environment"] == "test"
                    and monitor.settings.get("test_device_id")
                )
            ),
        ]
    )


class Telemetry(MonitorEntity, SensorEntity):
    def __init__(self, monitor, slot, key, name):
        super().__init__(monitor, slot, key, name)
        if key in TIMESTAMPS:
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        if key.endswith("_latency"):
            self._attr_native_unit_of_measurement = "ms"
            self._attr_device_class = SensorDeviceClass.DURATION
            self._attr_state_class = SensorStateClass.MEASUREMENT
        if slot == "project" or key.endswith("_latency"):
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if key == "battery" and monitor.reports.battery_mode(slot) != "raw":
            self._attr_native_unit_of_measurement = "%"
            self._attr_device_class = SensorDeviceClass.BATTERY
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def extra_state_attributes(self):
        if self.key != "battery":
            return None
        state = self.reported
        attributes = {}
        for key, label in (
            ("battery_ms", "last_battery_update"),
            ("cloud_status_ms", "last_cloud_status"),
        ):
            if timestamp := state.get(key):
                attributes[label] = datetime.fromtimestamp(timestamp / 1000, UTC).isoformat()
        if "battery" in state:
            attributes["source"] = state.get("battery_source", "push")
        if "cloud_battery_result" in state:
            attributes["cloud_battery_result"] = state["cloud_battery_result"]
        if error := self.monitor.cloud_errors.get(self.slot):
            attributes["cloud_error"] = error
        return attributes

    @property
    def native_value(self):
        if self.slot != "project":
            value = self.reported.get(self.key)
        elif self.key.startswith("test_") and self.key != "test_reports":
            value = self.monitor.reports.test.get(self.key.removeprefix("test_"))
        elif self.key in self.monitor.transport.stats:
            value = self.monitor.transport.stats[self.key]
        else:
            value = self.monitor.reports.stats.get(self.key)
        if value is not None and self.key in TIMESTAMPS:
            return datetime.fromtimestamp(value / 1000, UTC)
        if (
            value is not None
            and self.key == "battery"
            and self.monitor.reports.battery_mode(self.slot) == "scale_1"
        ):
            return value / 10
        return value
