"""Offline protocol and consumer tests, with no cloud or HA credentials."""

import asyncio
import json
from base64 import b64decode, b64encode
from copy import deepcopy
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, patch

from aiohttp import ClientSession, web

from custom_components.vietphuong_tuya_lock_monitor.model import MAX_SEEN, Reports
from custom_components.vietphuong_tuya_lock_monitor.protocol import (
    Decoder,
    RejectedFrame,
    websocket_parameters,
)
from custom_components.vietphuong_tuya_lock_monitor.transport import Transport

SECRET = "0123456789abcdef0123456789abcdef"
NOW = 1796829604300
FIXTURES = Path(__file__).parent / "fixtures"
SETTINGS = {
    "access_id": "fixture-project",
    "access_secret": SECRET,
    "environment": "test",
    "region": "western_america",
    "event_age_seconds": 60,
    "test_device_id": "fixture-switch",
    "devices": {
        "front": {"device_id": "fixture-lock", "name": "Front", "people": {"fingerprint:7": "Lan"}},
        "back": {"device_id": "fixture-lock-2", "name": "Back", "people": {}},
    },
}


def fixture(name):
    return json.loads((FIXTURES / name).read_text())


def wire():
    return fixture("synthetic-gcm-switch.json")


def change_ciphertext(frame):
    payload = json.loads(b64decode(frame["payload"]))
    ciphertext = bytearray(b64decode(payload["data"]))
    ciphertext[-1] ^= 1
    payload["data"] = b64encode(ciphertext).decode()
    frame["payload"] = b64encode(json.dumps(payload).encode()).decode()
    return frame


class ProtocolTests(TestCase):
    def test_node_gcm_vector(self):
        protocol, data = Decoder(SECRET).decode(wire())
        self.assertEqual(protocol, 4)
        self.assertEqual(data, fixture("switch.json")["payload"]["data"])

    def test_modified_tag_is_rejected(self):
        with self.assertRaisesRegex(RejectedFrame, "^invalid_tag$"):
            Decoder(SECRET).decode(change_ciphertext(wire()))

    def test_valid_gcm_with_different_or_missing_legacy_signature(self):
        for signature in ("0" * 32, None):
            with self.subTest(signature=signature):
                frame = wire()
                payload = json.loads(b64decode(frame["payload"]))
                if signature is None:
                    payload.pop("sign", None)
                else:
                    payload["sign"] = signature
                frame["payload"] = b64encode(json.dumps(payload).encode()).decode()
                protocol, data = Decoder(SECRET).decode(frame)
                self.assertEqual(protocol, 4)
                self.assertEqual(data, fixture("switch.json")["payload"]["data"])

    def test_malformed_and_ecb(self):
        for frame, reason in (
            (wire() | {"payload": "!"}, "malformed_payload"),
            (wire() | {"properties": {"em": "aes_ecb"}}, "unsupported_encryption"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(RejectedFrame, reason):
                Decoder(SECRET).decode(frame)

    def test_websocket_parameters(self):
        url, kwargs = websocket_parameters("fixture-project", SECRET, "western_america", "test")
        self.assertEqual(
            url,
            "wss://mqe.tuyaus.com:8285/ws/v2/consumer/persistent/"
            "fixture-project/out/event-test/fixture-project-sub",
        )
        self.assertEqual(kwargs["params"]["subscriptionType"], "Failover")
        self.assertEqual(kwargs["headers"]["password"], "6da092473cdac4ef")
        self.assertNotIn("ssl", kwargs)
        self.assertIn(
            "/out/event/",
            websocket_parameters("fixture-project", SECRET, "western_america", "production")[0],
        )

    def test_singapore_websocket_parameters(self):
        url, _ = websocket_parameters("fixture-project", SECRET, "singapore", "test")
        self.assertEqual(
            url,
            "wss://mqe-sg.iotbing.com:8285/ws/v2/consumer/persistent/"
            "fixture-project/out/event-test/fixture-project-sub",
        )


class ReportTests(TestCase):
    def setUp(self):
        self.model = Reports(SETTINGS, {}, NOW - 1000)
        self.lock = fixture("synthetic-lock.json")
        self.switch = fixture("switch.json")

    def test_switch_is_diagnostic_only(self):
        result = self.model.feed(
            self.switch["messageId"],
            4,
            self.switch["payload"]["data"],
            self.switch["publishTime"],
            NOW,
        )
        self.assertEqual(result, (None, []))
        self.assertEqual(self.model.stats["test_reports"], 1)
        self.assertEqual(self.model.test["cloud_latency"], 141)
        self.assertEqual(self.model.test["ha_latency"], 69)
        prod = Reports(SETTINGS | {"environment": "production"}, {}, NOW - 1000)
        self.assertEqual(prod.feed("id", 4, self.switch["payload"]["data"], None, NOW), (None, []))
        self.assertEqual(prod.stats["test_reports"], 0)

    def test_many_dp_same_user_and_raw_filtered(self):
        slot, events = self.model.feed("id1", 4, self.lock, None, NOW)
        self.assertEqual(slot, "front")
        self.assertEqual([kind for kind, _ in events], ["unlock", "unlock", "doorbell", "alarm"])
        self.assertEqual(events[0][1]["person_name"], "Lan")
        self.assertEqual(events[1][1]["method"], "inside")
        self.assertEqual(self.model.states["front"]["battery"], 86)
        self.assertNotIn("sensitive-sample", json.dumps(self.model.snapshot()))
        self.assertEqual(self.model.feed("redelivery", 4, self.lock, None, NOW), (None, []))
        second = self.lock | {"dataId": "genuine-second-open"}
        _, repeated = self.model.feed("id2", 4, second, None, NOW)
        self.assertEqual(repeated[0][1]["person_name"], "Lan")
        self.assertNotEqual(repeated[0][1]["event_id"], events[0][1]["event_id"])
        back = second | {"devId": "fixture-lock-2"}
        self.assertEqual(self.model.feed("id3", 4, back, None, NOW)[0], "back")

    def test_backlog_restart_and_bad_timestamps(self):
        self.model.feed("id", 4, self.lock, None, NOW)
        restarted = Reports(SETTINGS, self.model.snapshot(), NOW + 100)
        self.assertEqual(restarted.feed("id", 4, self.lock, None, NOW + 100), (None, []))
        self.assertEqual(restarted.states["front"]["battery"], 86)
        novel = self.lock | {"dataId": "unseen-backlog"}
        self.assertEqual(restarted.feed("id2", 4, novel, None, NOW + 100)[1], [])
        for invalid_t in (True, NOW * 1000, NOW + 5001, None):
            novel["status"] = [{"code": "unlock_fingerprint", "value": 7, "t": invalid_t}]
            self.assertEqual(restarted.feed("id3", 4, novel, None, NOW), (None, []))

    def test_event_age_and_battery_watermark(self):
        stale = deepcopy(self.lock)
        for status in stale["status"]:
            status["t"] -= 120_000
        long_running = Reports(SETTINGS, {}, NOW - 200_000)
        self.assertEqual(long_running.feed("id", 4, stale, None, NOW)[1], [])
        self.assertEqual(long_running.states["front"]["battery"], 86)
        stale["status"][1].update(t=NOW - 122_000, value=1)
        long_running.feed("id2", 4, stale | {"dataId": "older"}, None, NOW)
        self.assertEqual(long_running.states["front"]["battery"], 86)

    def test_online_and_migration(self):
        self.model.feed(
            "online",
            20,
            {
                "devId": "fixture-lock",
                "bizCode": "online",
                "bizData": {"time": NOW - 10},
            },
            None,
            NOW,
        )
        self.assertTrue(self.model.states["front"]["online"])
        self.model.feed(
            "offline",
            20,
            {
                "devId": "fixture-lock",
                "bizCode": "offline",
                "ts": NOW,
            },
            None,
            NOW,
        )
        self.assertFalse(self.model.states["front"]["online"])
        self.model.feed("id", 4, self.lock, None, NOW)
        restored = Reports(SETTINGS, self.model.snapshot(), NOW)
        self.assertNotIn("online", restored.states["front"])
        changed = deepcopy(SETTINGS)
        changed["devices"]["front"]["device_id"] = "new-lock-id"
        migrated = Reports(changed, restored.snapshot(), NOW)
        self.assertNotIn("battery", migrated.states["front"])

    def test_bounded_dedupe_and_message_id_fallback(self):
        for index in range(MAX_SEEN + 9):
            self.model.remember("dev", str(index), 0, "a")
        self.assertEqual(len(self.model.seen), MAX_SEEN)
        without_id = {k: v for k, v in self.lock.items() if k != "dataId"}
        self.assertTrue(self.model.feed("same", 4, without_id, None, NOW)[1])
        self.assertFalse(self.model.feed("same", 4, without_id, None, NOW)[1])
        self.assertTrue(self.model.feed("different", 4, without_id, None, NOW)[1])


class TransportTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.acks = []
        self.processed = []
        self.handshakes = 0
        self.kinds = []
        app = web.Application()
        app.router.add_get("/ws", self.broker)
        app.router.add_get("/forbidden", self.forbidden)
        runner = web.AppRunner(app)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        self.url = f"http://127.0.0.1:{runner.addresses[0][1]}"
        self.session = ClientSession()
        self.addAsyncCleanup(self.session.close)

    async def forbidden(self, request):
        raise web.HTTPForbidden()

    async def broker(self, request):
        self.handshakes += 1
        self.kinds.append(request.query.get("subscriptionType"))
        socket = web.WebSocketResponse()
        await socket.prepare(request)
        if self.handshakes == 1:
            for frame in (wire(), change_ciphertext(wire())):
                await socket.send_json(frame)
                self.acks.append(await socket.receive_json())
            await socket.close()
        else:
            await socket.receive()
        return socket

    async def test_websocket_ack_reconnect_unload(self):
        transport = Transport(
            self.session, SETTINGS, lambda *args: self.processed.append(args), lambda: None
        )
        transport.url = self.url + "/ws"
        with patch(
            "custom_components.vietphuong_tuya_lock_monitor.transport.random.uniform",
            return_value=0,
        ):
            task = asyncio.create_task(transport.run())
            try:
                async with asyncio.timeout(5):
                    while transport.stats["reconnects"] < 1:
                        await asyncio.sleep(0.01)
                self.assertEqual(len(self.processed), 1)
                self.assertEqual(self.acks, [{"messageId": wire()["messageId"]}] * 2)
                self.assertEqual(self.kinds, ["Failover", "Failover"])
                self.assertEqual(transport.stats["rejected"], 1)
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
        self.assertFalse(transport.connected)

    async def test_auth_and_no_ack_on_unusable_id(self):
        transport = Transport(self.session, SETTINGS, self.fail, lambda: None)
        transport.url = self.url + "/forbidden"
        with self.assertRaisesRegex(Exception, "403"):
            await transport.probe()
        socket = AsyncMock()
        await transport.handle(socket, "{", NOW)
        await transport.handle(socket, '{"messageId":{}}', NOW)
        socket.send_json.assert_not_awaited()
        self.assertEqual(transport.stats["rejected"], 2)
