"""Cloud battery snapshots are read-only and cannot create lock events."""

import unittest

from aiohttp import ClientSession, web

from custom_components.vietphuong_tuya_lock_monitor.cloud import CloudStatus, get_headers
from custom_components.vietphuong_tuya_lock_monitor.model import Reports

NOW = 1796829604300
SETTINGS = {
    "access_id": "fixture",
    "access_secret": "0123456789abcdef0123456789abcdef",
    "region": "western_america",
    "environment": "test",
    "event_age_seconds": 60,
    "battery_mode": "percent",
    "devices": {"front": {"device_id": "lock", "name": "Front", "people": {}}},
}


def status(value):
    return [{"code": "residual_electricity", "value": value}]


class BatteryTests(unittest.TestCase):
    def test_snapshot_then_push_and_conflicting_snapshot(self):
        reports = Reports(SETTINGS, {}, NOW - 1000)
        reports.cloud_battery(
            "front", status(99) + [{"code": "unlock_fingerprint", "value": 7}], NOW
        )
        state = reports.states["front"]
        self.assertEqual(state["battery"], 99)
        self.assertEqual(state["battery_source"], "cloud_api")
        self.assertNotIn("unlock_ms", state)
        self.assertNotIn("last_received", state)
        report = {"devId": "lock", "status": [{"12": 95, "t": NOW - 1}]}
        self.assertEqual(reports.feed("push", 4, report, None, NOW), ("front", []))
        reports.cloud_battery("front", status(98), NOW + 1)
        self.assertEqual(state["battery"], 95)
        self.assertEqual(state["cloud_battery_result"], "older_or_unordered")
        restored = Reports(SETTINGS, reports.snapshot(), NOW + 2)
        self.assertEqual(restored.states["front"]["battery_ms"], NOW - 1)

    def test_types_limits_missing_and_scale(self):
        reports = Reports(SETTINGS, {}, NOW)
        for value in (True, -1, 101, 12.5, "low", None):
            reports.cloud_battery("front", status(value), NOW)
            self.assertNotIn("battery", reports.states["front"])
        reports.cloud_battery("front", status("0"), NOW)
        self.assertEqual(reports.states["front"]["battery"], 0)
        reports.cloud_battery("front", [], NOW + 1)
        self.assertEqual(reports.states["front"]["battery_ms"], NOW)
        scaled = SETTINGS | {
            "devices": {"front": SETTINGS["devices"]["front"] | {"battery_mode": "scale_1"}}
        }
        reports = Reports(scaled, {}, NOW)
        reports.cloud_battery("front", status("1000"), NOW)
        self.assertEqual(reports.states["front"]["battery"], 1000)
        reports.cloud_battery("front", status(1001), NOW + 1)
        self.assertEqual(reports.states["front"]["battery"], 1000)


class CloudTests(unittest.IsolatedAsyncioTestCase):
    async def test_read_only_paths_token_cache_and_expiry(self):
        calls = []
        tokens = 0

        async def receive(request):
            nonlocal tokens
            headers = request.headers
            token = headers.get("access_token", "")
            calls.append((request.method, request.path_qs, token))
            expected = get_headers(
                SETTINGS["access_id"],
                SETTINGS["access_secret"],
                request.path_qs,
                headers["t"],
                token,
            )
            self.assertEqual(headers["sign"], expected["sign"])
            if request.path == "/v1.0/token":
                tokens += 1
                return web.json_response(
                    {
                        "success": True,
                        "result": {"access_token": f"token{tokens}", "expire_time": 90},
                    }
                )
            if len(calls) == 3:
                return web.json_response({"success": False, "code": 1010})
            return web.json_response({"success": True, "result": status(100)})

        app = web.Application()
        app.router.add_get("/v1.0/token", receive)
        app.router.add_get("/v1.0/devices/lock/status", receive)
        runner = web.AppRunner(app)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        async with ClientSession() as session:
            client = CloudStatus(session, SETTINGS)
            client.base = f"http://127.0.0.1:{runner.addresses[0][1]}"
            for _ in range(3):
                self.assertEqual(await client.status("lock"), status(100))
        self.assertEqual(tokens, 2)
        self.assertEqual(
            [row[2] for row in calls], ["", "token1", "token1", "", "token2", "token2"]
        )
        self.assertTrue(all(row[0] == "GET" for row in calls))
