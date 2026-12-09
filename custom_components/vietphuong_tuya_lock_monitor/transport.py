"""Async WebSocket consumer. The only application message sent is an ACK."""

import asyncio
import random
from time import monotonic, perf_counter, time

from aiohttp import ClientError, WSMsgType, WSServerHandshakeError

from .protocol import Decoder, RejectedFrame, message_id, object_json, websocket_parameters


class Transport:
    def __init__(self, session, settings, on_data, on_update):
        self.session = session
        self.url, self.kwargs = websocket_parameters(
            settings["access_id"],
            settings["access_secret"],
            settings["region"],
            settings["environment"],
        )
        self.decoder = Decoder(settings["access_secret"])
        self.on_data = on_data
        self.on_update = on_update
        self.connected = False
        self.error = None
        self.last_processing_ms = None
        self.peak_processing_ms = None
        self.stats = dict(connections=0, reconnects=0, frames=0, decoded=0, rejected=0, acked=0)

    async def probe(self):
        """Validate a broker handshake without consuming or acknowledging messages."""
        async with asyncio.timeout(12):
            async with self.session.ws_connect(self.url, **self.kwargs):
                pass

    async def consume(self, socket):
        async for frame in socket:
            if frame.type not in (WSMsgType.TEXT, WSMsgType.BINARY):
                if frame.type == WSMsgType.ERROR:
                    break
                continue
            await self.handle(socket, frame.data, int(time() * 1000))

    async def handle(self, socket, raw, received_ms):
        started = perf_counter()
        self.stats["frames"] += 1
        try:
            frame = object_json(raw)
        except (ValueError, RecursionError):
            self.stats["rejected"] += 1
            self.error = "malformed_frame"
            self.on_update()
            return
        ack_id = message_id(frame)
        if ack_id is None:
            self.stats["rejected"] += 1
            self.error = "missing_message_id"
            self.on_update()
            return
        try:
            protocol, data = self.decoder.decode(frame)
        except RejectedFrame as err:
            self.stats["rejected"] += 1
            self.error = str(err)
        else:
            self.stats["decoded"] += 1
            self.error = None
            self.on_data(ack_id, protocol, data, frame.get("publishTime"), received_ms)
        duration = (perf_counter() - started) * 1000
        self.last_processing_ms = round(duration, 3)
        self.peak_processing_ms = max(self.peak_processing_ms or 0, self.last_processing_ms)
        # Drop permanently invalid frames with a usable ID so they cannot loop.
        await socket.send_json({"messageId": ack_id})
        self.stats["acked"] += 1
        self.on_update()

    async def run(self):
        delay = 1
        while True:
            started = None
            try:
                async with asyncio.timeout(12):
                    socket = await self.session.ws_connect(self.url, **self.kwargs)
                async with socket:
                    started = monotonic()
                    self.connected = True
                    self.error = None
                    self.stats["connections"] += 1
                    self.stats["reconnects"] = self.stats["connections"] - 1
                    self.on_update()
                    await self.consume(socket)
                    self.error = "disconnected"
            except WSServerHandshakeError as err:
                self.error = (
                    "auth_or_subscription" if err.status in (401, 403, 404) else "handshake"
                )
                if self.error == "auth_or_subscription":
                    delay = max(delay, 30)
            except (ClientError, OSError, TimeoutError):
                self.error = "network"
            finally:
                self.connected = False
                self.on_update()
            if started is not None and monotonic() - started >= 60:
                delay = 1
            await asyncio.sleep(delay * random.uniform(0.8, 1.2))
            delay = min(delay * 2, 300)
