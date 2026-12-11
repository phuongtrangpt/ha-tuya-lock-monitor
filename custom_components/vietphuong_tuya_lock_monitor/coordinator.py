"""Bridge accepted reports into Home Assistant."""

from asyncio import get_running_loop, sleep
from random import uniform
from time import monotonic, time
from zoneinfo import ZoneInfo

from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from .cloud import CloudError, CloudStatus
from .const import DOMAIN
from .history import display_unlock
from .model import Reports
from .transport import Transport


class Monitor:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.settings = dict(entry.data) | dict(entry.options)
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}", private=True)
        session = async_get_clientsession(hass)
        self.transport = Transport(session, self.settings, self.on_data, self.on_update)
        self.cloud_polling = bool(
            self.settings.get("cloud_battery_enabled", True) and self.settings["devices"]
        )
        self.cloud_task = None
        self.cloud_errors = {}
        self.cloud = CloudStatus(session, self.settings) if self.cloud_polling else None
        self.dirty = False
        self.save_pending = False
        self.project_timer = None
        self.was_connected = False

    def signal(self, *parts):
        return ".".join((DOMAIN, self.entry.entry_id, *parts))

    async def load(self):
        now = int(time() * 1000)
        self.reports = Reports(self.settings, await self.store.async_load() or {}, now)

    def start(self):
        self.task = self.entry.async_create_background_task(
            self.hass, self.transport.run(), "Tuya Pulsar monitor"
        )
        if self.cloud is not None:
            self.cloud_task = self.entry.async_create_background_task(
                self.hass, self.poll_battery(), "Tuya Cloud battery sync"
            )

    async def poll_battery(self):
        interval = self.settings.get("cloud_battery_minutes", 30) * 60
        due = dict.fromkeys(self.settings["devices"], 0.0)
        failures = dict.fromkeys(due, 0)
        while True:
            for slot, device in self.settings["devices"].items():
                if due[slot] > monotonic():
                    continue
                try:
                    status = await self.cloud.status(device["device_id"])
                except CloudError as error:
                    self.cloud_errors[slot] = error.category
                    async_dispatcher_send(self.hass, self.signal(slot))
                    failures[slot] += 1
                    delay = min(interval, 60 * 2 ** min(failures[slot] - 1, 10) * uniform(1, 1.1))
                    if error.category == "rate_limited":
                        due = {
                            key: max(deadline, monotonic() + 60) for key, deadline in due.items()
                        }
                else:
                    self.cloud_errors[slot] = None
                    failures[slot] = 0
                    delay = interval
                    self.reports.cloud_battery(slot, status, int(time() * 1000))
                    self.persist(slot)
                due[slot] = monotonic() + delay
            await sleep(max(0, min(due.values()) - monotonic()))

    def on_update(self):
        connected = self.transport.connected
        if connected != self.was_connected:
            self.was_connected = connected
            if not connected:
                for slot, state in self.reports.states.items():
                    if state.pop("online", None) is not None:
                        async_dispatcher_send(self.hass, self.signal(slot))
            self.publish_project()
        elif self.project_timer is None:
            self.project_timer = get_running_loop().call_later(1, self.publish_project)

    def publish_project(self):
        if self.project_timer is not None:
            self.project_timer.cancel()
            self.project_timer = None
        async_dispatcher_send(self.hass, self.signal("project"))

    def on_data(self, ack_id, protocol, data, published, received):
        slot, events = self.reports.feed(ack_id, protocol, data, published, received)
        if slot is None:
            return
        self.persist(slot)
        for kind, attributes in events:
            if kind == "unlock":
                attributes = display_unlock(attributes, ZoneInfo(self.hass.config.time_zone))
            async_dispatcher_send(self.hass, self.signal(slot, kind), attributes)

    def persist(self, slot):
        self.dirty = True
        if not self.save_pending:
            self.save_pending = True
            self.store.async_delay_save(self.delayed_snapshot, 10)
        async_dispatcher_send(self.hass, self.signal(slot))

    def snapshot(self):
        return self.reports.snapshot()

    def delayed_snapshot(self):
        self.save_pending = False
        return self.snapshot()

    async def flush(self):
        if self.project_timer is not None:
            self.project_timer.cancel()
            self.project_timer = None
        if self.dirty:
            await self.store.async_save(self.snapshot())
