"""Read-only monitoring of Tuya lock reports."""

import asyncio
from contextlib import suppress

from .const import DOMAIN, PLATFORMS


async def async_setup(hass, config):
    from .history import register_history

    register_history(hass)
    return True


async def async_setup_entry(hass, entry):
    from .coordinator import Monitor

    monitor = Monitor(hass, entry)
    await monitor.load()
    entry.runtime_data = monitor
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    monitor.start()
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    monitor = entry.runtime_data
    tasks = [task for task in (monitor.task, monitor.cloud_task) if task is not None]
    for task in tasks:
        task.cancel()
    for task in tasks:
        with suppress(asyncio.CancelledError):
            await task
    await monitor.flush()
    return True


async def async_remove_entry(hass, entry):
    from homeassistant.helpers.storage import Store

    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}", private=True).async_remove()
