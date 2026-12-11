"""Export counters and fixed error labels only."""


async def async_get_config_entry_diagnostics(hass, entry):
    monitor = entry.runtime_data
    return {
        "cloud_battery_enabled": monitor.cloud_polling,
        "cloud_status_results": list(monitor.cloud_errors.values()),
        "region": monitor.settings["region"],
        "environment": monitor.settings["environment"],
        "lock_count": len(monitor.settings["devices"]),
        "test_configured": bool(monitor.settings.get("test_device_id")),
        "connected": monitor.transport.connected,
        "last_error": monitor.transport.error,
        "transport": dict(monitor.transport.stats),
        "last_processing_ms": monitor.transport.last_processing_ms,
        "peak_processing_ms": monitor.transport.peak_processing_ms,
        "reports": dict(monitor.reports.stats),
    }
