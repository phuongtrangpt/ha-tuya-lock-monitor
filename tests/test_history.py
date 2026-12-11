"""Unlock normalization, replay protection, and storage compatibility."""

import json
from copy import deepcopy
from unittest import TestCase

from test_monitor import NOW, SETTINGS

from custom_components.vietphuong_tuya_lock_monitor.model import MAX_HISTORY, MAX_SEEN, Reports


class UnlockHistoryTests(TestCase):
    def setUp(self):
        self.settings = deepcopy(SETTINGS)
        self.settings["devices"]["front"]["people"]["password:12"] = "Người dùng A"
        self.reports = Reports(self.settings, {}, NOW - 1000)

    def push(self, code="unlock_password", value="12", broker_id="broker", **fields):
        item = {"t": NOW, "code": code, "value": value, **fields}
        return self.reports.feed(
            broker_id, 4, {"devId": "fixture-lock", "status": [item]}, None, NOW
        )[1]

    def test_payload_name_then_exact_credential_mapping(self):
        self.assertEqual(self.push()[0][1]["person_name"], "Người dùng A")
        self.assertEqual(
            self.push(broker_id="next", person_name="  Khách  ")[0][1]["person_name"], "Khách"
        )
        self.assertEqual(
            self.push(broker_id="number-name", person_name="123456")[0][1]["person_name"],
            "Người dùng A",
        )
        self.assertIsNone(self.push("unlock_card", "12", "card")[0][1]["person_name"])
        self.assertIsNone(self.push(value="13", broker_id="different")[0][1]["person_name"])
        self.assertEqual(self.push("unlock_fingerprint", 7, "finger")[0][1]["person_name"], "Lan")
        self.assertEqual(self.push(value="123456", broker_id="pin"), [])
        self.assertNotIn("123456", json.dumps(self.reports.snapshot()))

    def test_nine_methods(self):
        for code, value, method in (
            ("unlock_app", 1, "app"),
            ("unlock_card", 3, "card"),
            ("unlock_face", 4, "face"),
            ("unlock_fingerprint", 7, "fingerprint"),
            ("unlock_hand", 5, "hand"),
            ("open_inside", True, "inside"),
            ("unlock_key", 1, "key"),
            ("unlock_password", 12, "password"),
            ("unlock_temporary", 6, "temporary"),
        ):
            with self.subTest(code=code):
                kind, attributes = self.push(code, value, broker_id=code)[0]
                self.assertEqual(kind, "unlock")
                self.assertEqual(attributes["method"], method)

    def test_explicit_ids_and_storage_survive_replay_cache_eviction_and_restart(self):
        first = self.push(event_id="explicit-a")[0][1]
        self.assertEqual(self.push(broker_id="replayed", event_id="explicit-a"), [])
        second = self.push(event_id="explicit-b")[0][1]
        self.assertNotEqual(first["event_id"], second["event_id"])
        self.assertEqual(first["timestamp"], second["timestamp"])
        for index in range(MAX_SEEN):
            self.reports.remember("fixture-lock", f"other-{index}", 0, "other")
        self.assertNotIn(first["event_id"], self.reports.seen)
        self.reports = Reports(
            self.settings, json.loads(json.dumps(self.reports.snapshot())), NOW + 1
        )
        self.assertEqual(list(self.reports.history["front"].values()), [first, second])
        self.assertEqual(self.push(event_id="explicit-a"), [])
        self.assertEqual(self.push(event_id="unseen-before-startup"), [])
        self.assertEqual(len(self.reports.history["front"]), 2)

    def test_history_bound_legacy_storage_and_device_replacement(self):
        self.reports = Reports(
            self.settings,
            {"states": {"front": {"device_id": "fixture-lock", "battery": 88}}, "seen": []},
            NOW,
        )
        self.assertFalse(self.reports.history["front"])
        self.assertEqual(self.reports.states["front"]["battery"], 88)
        for index in range(MAX_HISTORY + 1):
            event = self.push(event_id=f"event-{index}")[0][1]
            if index == 0:
                first_id = event["event_id"]
        self.assertEqual(len(self.reports.history["front"]), MAX_HISTORY)
        self.assertNotIn(first_id, self.reports.history["front"])
        self.settings["devices"]["front"]["device_id"] = "replacement"
        migrated = Reports(self.settings, self.reports.snapshot(), NOW)
        self.assertFalse(migrated.history["front"])
        self.assertNotIn("battery", migrated.states["front"])
