"""Bridge accepted reports into Home Assistant."""

from asyncio import get_running_loop
from time import monotonic, time

from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .model import Reports
from .transport import Transport


class Monitor:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.settings = dict(entry.data) | dict(entry.options)
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}", private=True)
        self.transport = Transport(
            async_get_clientsession(hass), self.settings, self.on_data, self.on_update
        )
        self.dirty = False
        self.last_save_scheduled = -10.0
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
        self.dirty = True
        now = monotonic()
        if now - self.last_save_scheduled >= 10:
            self.last_save_scheduled = now
            self.store.async_delay_save(self.snapshot, 10)
        async_dispatcher_send(self.hass, self.signal(slot))
        for kind, attributes in events:
            async_dispatcher_send(self.hass, self.signal(slot, kind), attributes)

    def snapshot(self):
        return self.reports.snapshot()

    async def flush(self):
        if self.project_timer is not None:
            self.project_timer.cancel()
            self.project_timer = None
        if self.dirty:
            await self.store.async_save(self.snapshot())
