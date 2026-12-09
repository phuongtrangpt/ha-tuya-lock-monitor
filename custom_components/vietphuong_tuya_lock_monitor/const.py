"""Shared integration settings."""

DOMAIN = "vietphuong_tuya_lock_monitor"
PLATFORMS = ("binary_sensor", "sensor", "event")
REGIONS = {
    "western_america": "mqe.tuyaus.com",
    "central_europe": "mqe.tuyaeu.com",
    "china": "mqe.tuyacn.com",
    "india": "mqe.tuyain.com",
    "singapore": "mqe-sg.iotbing.com",
}
TOPICS = {"test": "event-test", "production": "event"}
