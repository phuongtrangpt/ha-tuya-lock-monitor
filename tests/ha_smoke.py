"""Exercise the real HA Core config flow, entities, reload and unload."""

import asyncio
import json
import logging
import shutil
import tempfile
from pathlib import Path
from time import time
from unittest.mock import patch

from aiohttp import ClientSession
from homeassistant import config_entries, loader
from homeassistant.bootstrap import async_load_base_functionality
from homeassistant.core import HomeAssistant

from custom_components.vietphuong_tuya_lock_monitor.const import DOMAIN

SOURCE = Path(__file__).resolve().parents[1] / "custom_components" / DOMAIN
TRANSPORT = f"custom_components.{DOMAIN}.transport.Transport"


async def idle(self):
    self.connected = True
    self.on_update()
    await asyncio.Future()


async def smoke(directory):
    path = Path(directory)
    shutil.copytree(SOURCE, path / "custom_components" / DOMAIN)
    hass = HomeAssistant(directory)
    loader.async_setup(hass)
    hass.config_entries = config_entries.ConfigEntries(hass, {})
    hass.config.skip_pip = True
    hass.config.time_zone = "Asia/Bangkok"
    await loader.async_get_custom_components(hass)
    await async_load_base_functionality(hass)
    await hass.async_start()
    session = ClientSession()
    try:
        with (
            patch(
                f"custom_components.{DOMAIN}.config_flow.async_get_clientsession",
                return_value=session,
            ),
            patch(
                f"custom_components.{DOMAIN}.coordinator.async_get_clientsession",
                return_value=session,
            ),
            patch(f"{TRANSPORT}.probe", autospec=True) as probe,
            patch(f"{TRANSPORT}.run", idle),
            patch(
                f"custom_components.{DOMAIN}.cloud.CloudStatus.status",
                return_value=[{"code": "residual_electricity", "value": 75}],
            ),
        ):
            flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
            assert flow["type"] == "form", flow
            view = await hass.config_entries.flow.async_configure(
                flow["flow_id"],
                {
                    "access_id": "smoke",
                    "access_secret": "abcdefghijklmnopqrstuvwxyz123456",
                    "region": "western_america",
                    "environment": "test",
                    "device_id": "smoke-lock",
                    "device_name": "Front",
                    "test_device_id": "smoke-switch",
                },
            )
            assert view["type"] == "create_entry", view
            probe.assert_awaited_once()
            await hass.async_block_till_done()
            entry = view["result"]
            monitor = entry.runtime_data
            assert monitor.transport.connected
            entity_id = "event.front_unlock"
            battery_id = "sensor.front_battery_report"
            assert hass.states.get(entity_id).state == "unknown"
            assert hass.states.get(battery_id).state == "75"
            assert hass.states.get(battery_id).attributes["source"] == "cloud_api"
            cloud_task = monitor.cloud_task
            now = int(time() * 1000)
            previous = None
            for identifier in ("event1", "event2"):
                monitor.on_data(
                    identifier,
                    4,
                    {
                        "devId": "smoke-lock",
                        "status": [
                            {"1": "7", "t": now, "value": 7},
                            {"12": "82", "t": now, "value": 82},
                        ],
                    },
                    None,
                    now,
                )
                current = hass.states.get(entity_id)
                assert current.attributes["credential_id"] == 7
                assert current.attributes["event_type"] == current.attributes["method"]
                assert current.attributes["timestamp_local"].endswith("+07:00")
                assert current.attributes["timestamp"].endswith("+00:00")
                assert current.attributes["event_id"] != previous
                previous = current.attributes["event_id"]
            assert hass.states.get(battery_id).state == "82"
            assert hass.states.get(battery_id).attributes.get("unit_of_measurement") is None
            options = await hass.config_entries.options.async_init(entry.entry_id)
            devices_text = options["data_schema"].schema
            devices = next(key.default() for key in devices_text if key.schema == "devices")
            result = await hass.config_entries.options.async_configure(
                options["flow_id"],
                {
                    "devices": devices,
                    "test_device_id": "smoke-switch",
                    "battery_mode": "scale_1",
                    "event_age_seconds": 60,
                    "confirm_migration": False,
                },
            )
            assert result["type"] == "create_entry", result
            await hass.async_block_till_done()
            assert monitor.task.cancelled()
            assert cloud_task.cancelled()
            assert hass.states.get(entity_id).state == "unknown"
            assert hass.states.get(battery_id).state == "8.2"
            assert hass.states.get(battery_id).attributes["unit_of_measurement"] == "%"
            history = await hass.services.async_call(
                DOMAIN, "get_unlock_history", {"limit": 1}, blocking=True, return_response=True
            )
            latest = history["locks"][0]["events"]
            assert len(latest) == 1
            assert latest[0]["event_id"] == previous
            assert latest[0]["method_label"] == "Vân tay"
            assert latest[0]["timestamp_local"].endswith("+07:00")
            options = await hass.config_entries.options.async_init(entry.entry_id)
            migration = json.loads(devices)
            next(iter(migration.values()))["device_id"] = "new-smoke-lock"
            new_options = {
                "devices": json.dumps(migration),
                "test_device_id": "smoke-switch",
                "battery_mode": "percent",
                "cloud_battery_enabled": False,
                "event_age_seconds": 60,
                "confirm_migration": False,
            }
            result = await hass.config_entries.options.async_configure(
                options["flow_id"], new_options
            )
            assert result["errors"]["base"] == "confirm_migration", result
            new_options["confirm_migration"] = True
            result = await hass.config_entries.options.async_configure(
                options["flow_id"], new_options
            )
            assert result["type"] == "create_entry", result
            await hass.async_block_till_done()
            assert hass.states.get(entity_id).state == "unknown"
            assert hass.states.get(battery_id).state == "unknown"
            assert not entry.runtime_data.reports.history[next(iter(migration))]
            active = entry.runtime_data
            assert await hass.config_entries.async_unload(entry.entry_id)
            assert active.task.cancelled()
    finally:
        await session.close()
        await hass.async_stop(force=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    with tempfile.TemporaryDirectory() as directory:
        asyncio.run(smoke(directory))
    print("HA Core smoke passed")
