"""Set up a broker subscription and edit a bounded device allowlist."""

import json
from uuid import uuid4

import voluptuous as vol
from aiohttp import ClientError, WSServerHandshakeError
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .const import DOMAIN, REGIONS, TOPICS
from .model import METHODS
from .protocol import IDENTIFIER
from .transport import Transport


def valid_id(value):
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None


def validate_devices(text):
    if len(text) > 24_000:
        raise ValueError
    devices = json.loads(text)
    if not isinstance(devices, dict) or len(devices) > 16:
        raise ValueError
    ids = set()
    for slot, row in devices.items():
        if (
            slot == "project"
            or not valid_id(slot)
            or not isinstance(row, dict)
            or not {"device_id", "name", "people"} <= set(row)
            or set(row) - {"device_id", "name", "people", "battery_mode"}
            or row.get("battery_mode", "raw") not in ("raw", "percent", "scale_1")
        ):
            raise ValueError
        device = row["device_id"]
        name = row["name"]
        people = row["people"]
        if (
            not valid_id(device)
            or device in ids
            or not isinstance(name, str)
            or not 1 <= len(name.strip()) <= 80
            or not isinstance(people, dict)
            or len(people) > 100
        ):
            raise ValueError
        ids.add(device)
        for key, person in people.items():
            method, _, number = key.partition(":")
            if (
                method not in METHODS.values()
                or len(number) > 3
                or not number.isascii()
                or not number.isdecimal()
                or str(int(number)) != number
                or not isinstance(person, str)
                or not 1 <= len(person.strip()) <= 80
            ):
                raise ValueError
    return devices, ids


class TuyaLockConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Home Assistant config flow."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return LockOptions()

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            data = dict(user_input)
            device = data.pop("device_id", "")
            name = data.pop("device_name", "Khóa Tuya")
            test = data.get("test_device_id", "")
            if (
                (device and not valid_id(device))
                or (test and not valid_id(test))
                or (device and not 1 <= len(name.strip()) <= 80)
                or (test and (data["environment"] != "test" or test == device))
                or not (device or test)
            ):
                errors["base"] = "invalid_devices"
            else:
                await self.async_set_unique_id(f"{data['access_id']}:{data['environment']}")
                self._abort_if_unique_id_configured()
                try:
                    transport = Transport(async_get_clientsession(self.hass), data, None, None)
                    await transport.probe()
                except (ValueError, KeyError):
                    errors["base"] = "invalid_credentials"
                except WSServerHandshakeError as err:
                    errors["base"] = (
                        "invalid_auth" if err.status in (401, 403, 404) else "cannot_connect"
                    )
                except (ClientError, OSError, TimeoutError):
                    errors["base"] = "cannot_connect"
                else:
                    data.update(devices={}, battery_mode="raw", event_age_seconds=60)
                    if device:
                        data["devices"][uuid4().hex] = {
                            "device_id": device,
                            "name": name,
                            "people": {},
                        }
                    return self.async_create_entry(
                        title=f"VietPhuong Tuya ({data['environment']})", data=data
                    )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required("access_id"): str,
                    vol.Required("access_secret"): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    ),
                    vol.Required("region", default="western_america"): vol.In(REGIONS),
                    vol.Required("environment", default="test"): vol.In(TOPICS),
                    vol.Optional("test_device_id"): str,
                    vol.Optional("device_id"): str,
                    vol.Optional("device_name", default="Khóa Tuya"): str,
                }
            ),
            errors=errors,
        )


class LockOptions(config_entries.OptionsFlow):
    """Keep stable slot keys when a device is re-paired."""

    async def async_step_init(self, user_input=None):
        current = self.config_entry.data | self.config_entry.options
        errors = {}
        if user_input is not None:
            try:
                devices, ids = validate_devices(user_input["devices"])
                test = user_input.get("test_device_id", "")
                if test and (not valid_id(test) or test in ids or current["environment"] != "test"):
                    raise ValueError
                if not (devices or test):
                    raise ValueError
            except (ValueError, RecursionError):
                errors["base"] = "invalid_devices"
            else:
                changed = any(
                    slot in devices and devices[slot]["device_id"] != row["device_id"]
                    for slot, row in current["devices"].items()
                )
                if changed and not user_input["confirm_migration"]:
                    errors["base"] = "confirm_migration"
                else:
                    return self.async_create_entry(
                        title="",
                        data={
                            "devices": devices,
                            "cloud_battery_enabled": user_input.get("cloud_battery_enabled", True),
                            "cloud_battery_minutes": user_input.get("cloud_battery_minutes", 30),
                            "test_device_id": test,
                            "battery_mode": user_input["battery_mode"],
                            "event_age_seconds": user_input["event_age_seconds"],
                        },
                    )
        defaults = user_input or {
            **current,
            "devices": json.dumps(current["devices"], indent=2, ensure_ascii=False),
        }
        return self.async_show_form(
            step_id="init",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required("devices", default=defaults["devices"]): TextSelector(
                        TextSelectorConfig(multiline=True)
                    ),
                    vol.Optional(
                        "test_device_id",
                        description={"suggested_value": defaults.get("test_device_id", "")},
                    ): str,
                    vol.Required("battery_mode", default=defaults["battery_mode"]): vol.In(
                        ["raw", "percent", "scale_1"]
                    ),
                    vol.Required(
                        "event_age_seconds", default=defaults["event_age_seconds"]
                    ): vol.All(vol.Coerce(int), vol.Range(min=5, max=300)),
                    vol.Required(
                        "cloud_battery_enabled", default=defaults.get("cloud_battery_enabled", True)
                    ): bool,
                    vol.Required(
                        "cloud_battery_minutes", default=defaults.get("cloud_battery_minutes", 30)
                    ): vol.All(vol.Coerce(int), vol.Range(min=5, max=1440)),
                    vol.Required("confirm_migration", default=False): bool,
                }
            ),
        )
