"""Read-only access to recent unlock reports, restricted to HA administrators."""

from datetime import datetime
from zoneinfo import ZoneInfo

import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.helpers.service import async_register_admin_service

from .const import DOMAIN
from .model import MAX_HISTORY, METHOD_LABELS


def display_unlock(attributes, timezone):
    """Keep the UTC timestamp and add a view in Home Assistant's configured zone."""
    return {
        **attributes,
        "timestamp_local": datetime.fromisoformat(attributes["timestamp"])
        .astimezone(timezone)
        .isoformat(),
        "method_label": METHOD_LABELS[attributes["method"]],
    }


def register_history(hass):
    async def get_history(call):
        timezone = ZoneInfo(hass.config.time_zone)
        return {
            "locks": [
                {
                    "entry_id": entry.entry_id,
                    "slot": slot,
                    "name": monitor.settings["devices"][slot]["name"],
                    "events": [
                        display_unlock(row, timezone)
                        for row in list(reversed(rows.values()))[: call.data["limit"]]
                    ],
                }
                for entry in hass.config_entries.async_loaded_entries(DOMAIN)
                if (monitor := entry.runtime_data) is not None
                for slot, rows in monitor.reports.history.items()
            ]
        }

    async_register_admin_service(
        hass,
        DOMAIN,
        "get_unlock_history",
        get_history,
        schema=vol.Schema(
            {
                vol.Optional("limit", default=20): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=MAX_HISTORY)
                )
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )
