"""Allowlisted device reports and bounded replay protection."""

import json
from collections import OrderedDict
from datetime import UTC, datetime
from hashlib import blake2s

from .protocol import MESSAGE_ID

METHODS = {
    "unlock_fingerprint": "fingerprint",
    "unlock_password": "password",
    "unlock_temporary": "temporary",
    "unlock_card": "card",
    "unlock_face": "face",
    "unlock_key": "key",
    "unlock_app": "app",
    "open_inside": "inside",
    "unlock_hand": "hand",
}
METHOD_LABELS = {
    "app": "Ứng dụng",
    "card": "Thẻ từ",
    "face": "Nhận diện khuôn mặt",
    "fingerprint": "Vân tay",
    "hand": "Bàn tay",
    "inside": "Mở từ bên trong",
    "key": "Chìa cơ",
    "password": "Mã PIN",
    "temporary": "Mật khẩu tạm thời",
}
DP_CODES = dict(
    zip(
        ("1", "2", "3", "5", "6", "7", "8", "12", "15", "17", "19", "23"),
        (
            "unlock_fingerprint",
            "unlock_password",
            "unlock_temporary",
            "unlock_card",
            "unlock_face",
            "unlock_key",
            "alarm_lock",
            "residual_electricity",
            "unlock_app",
            "open_inside",
            "doorbell",
            "unlock_hand",
        ),
        strict=True,
    )
)
ALARM_TYPES = frozenset(
    (
        "wrong_finger wrong_password wrong_card wrong_face tongue_bad too_hot "
        "unclosed_time tongue_not_out pry key_in low_battery power_off shock defense "
        "stay_alarm doorbell Inside_door_handle_unlocking Inside_door_handle_locking"
    ).split()
)
FUTURE_MS = 5_000
MAX_SEEN = 2048
MAX_HISTORY = 100


def metadata_id(item):
    value = item.get("event_id")
    return value if isinstance(value, str) and MESSAGE_ID.fullmatch(value) else None


def person_name(value):
    if isinstance(value, str):
        value = value.strip()
        if 1 <= len(value) <= 80 and value.isprintable() and any(c.isalpha() for c in value):
            return value
    return None


def valid_ms(value, received):
    return type(value) is int and 1_000_000_000_000 <= value <= received + FUTURE_MS


def publish_ms(value):
    if isinstance(value, str) and len(value) <= 40:
        try:
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is not None:
                return int(parsed.timestamp() * 1000)
        except (ValueError, OverflowError):
            pass
    return None


def integer(value):
    if type(value) is int:
        return value
    if isinstance(value, str) and len(value) <= 3 and value.isascii() and value.isdecimal():
        return int(value)
    return None


def as_bool(value):
    if type(value) is bool:
        return value
    return {"true": True, "false": False}.get(value) if isinstance(value, str) else None


def reported_dp(item):
    reported = item.get("code")
    numeric_keys = [k for k in item if len(k) <= 3 and k.isascii() and k.isdecimal()]
    if numeric_keys:
        if len(numeric_keys) != 1:
            return None, None
        key = numeric_keys[0]
        code = DP_CODES.get(key)
        if reported is not None and reported != code:
            return None, None
        return code, item.get("value", item[key])
    code = reported if isinstance(reported, str) and reported in DP_CODES.values() else None
    return code, item.get("value")


def latency(occurred, published, received):
    return {
        "cloud_latency": published - occurred
        if published is not None and occurred <= published <= received + FUTURE_MS
        else None,
        "ha_latency": received - published
        if published is not None and occurred <= published <= received
        else None,
    }


class Reports:
    def __init__(self, settings, saved, started_ms):
        self.settings = settings
        self.started_ms = started_ms
        self.slots = {obj["device_id"]: slot for slot, obj in settings["devices"].items()}
        self.states = {
            slot: self.restore(saved.get("states", {}).get(slot, {}), row["device_id"])
            for slot, row in settings["devices"].items()
        }
        self.seen = OrderedDict.fromkeys(saved.get("seen", [])[-MAX_SEEN:])
        self.history = {
            slot: OrderedDict(
                (row["event_id"], row)
                for row in saved.get("history", {}).get(slot, [])[-MAX_HISTORY:]
            )
            if saved.get("states", {}).get(slot, {}).get("device_id") == state["device_id"]
            else OrderedDict()
            for slot, state in self.states.items()
        }
        self.history_ids = {event_id for rows in self.history.values() for event_id in rows}
        self.stats = dict(duplicates=0, stale=0, filtered=0, accepted=0, test_reports=0)
        self.test = {}
        self.event_age_ms = settings["event_age_seconds"] * 1000

    @staticmethod
    def restore(state, device_id):
        if state.get("device_id") != device_id:
            return {"device_id": device_id}
        return {key: value for key, value in state.items() if key not in ("online", "online_ms")}

    def snapshot(self):
        return {
            "states": {slot: state.copy() for slot, state in self.states.items()},
            "seen": list(self.seen),
            "history": {slot: list(rows.values()) for slot, rows in self.history.items()},
        }

    def remember(self, device, identity, index, code, event_id=None):
        parts = ["event_id", event_id] if event_id else [device, identity, index, code]
        key = blake2s(json.dumps(parts).encode(), digest_size=16).hexdigest()
        if key in self.seen or key in self.history_ids:
            self.stats["duplicates"] += 1
            return None
        self.seen[key] = None
        if len(self.seen) > MAX_SEEN:
            self.seen.popitem(last=False)
        return key

    def record_unlock(self, slot, attributes):
        rows = self.history[slot]
        event_id = attributes["event_id"]
        rows[event_id] = attributes.copy()
        self.history_ids.add(event_id)
        if len(rows) > MAX_HISTORY:
            oldest, _ = rows.popitem(last=False)
            self.history_ids.remove(oldest)

    def battery_mode(self, slot):
        return self.settings["devices"][slot].get(
            "battery_mode", self.settings.get("battery_mode", "raw")
        )

    def battery_value(self, slot, value):
        raw = 1000 if value == "1000" else integer(value)
        maximum = 1000 if self.battery_mode(slot) == "scale_1" else 100
        return raw if raw is not None and 0 <= raw <= maximum else None

    def cloud_battery(self, slot, status, received):
        """Merge an untimestamped snapshot without touching the event stream."""
        state = self.states[slot]
        state["cloud_status_ms"] = received
        values = [
            item.get("value")
            for item in status
            if isinstance(item, dict) and item.get("code") == "residual_electricity"
        ]
        raw = self.battery_value(slot, values[0]) if len(values) == 1 else None
        if raw is None:
            state["cloud_battery_result"] = "missing_or_invalid"
            return
        state["cloud_battery_result"] = "valid"
        if state.get("battery_ms") and state.get("battery_source") != "cloud_api":
            # The status endpoint gives no measurement timestamp. Never use its
            # retrieval time as evidence that it supersedes a timed push.
            if state["battery"] != raw:
                state["cloud_battery_result"] = "older_or_unordered"
            return
        state.update(battery=raw, battery_ms=received, battery_source="cloud_api")

    def feed(self, ack_id, protocol, data, publish_time, received):
        """Return changed slot and transient events, without retaining payloads."""
        device = data.get("devId")
        if not isinstance(device, str):
            return None, []
        slot = self.slots.get(device)
        test_device = self.settings.get("test_device_id")
        is_test = self.settings["environment"] == "test" and device == test_device
        if slot is None and not is_test:
            self.stats["filtered"] += 1
            return None, []
        identity = data.get("dataId")
        if not isinstance(identity, str) or not 1 <= len(identity) <= 128:
            identity = ack_id
        published = publish_ms(publish_time)
        if is_test:
            self.test_report(protocol, data, received, published, device, identity)
            return None, []
        state = self.states[slot]
        events = []
        if protocol == 20:
            biz = data.get("bizCode")
            biz_data = data.get("bizData")
            occurred = biz_data.get("time") if isinstance(biz_data, dict) else None
            if not valid_ms(occurred, received):
                occurred = data.get("ts")
            if (
                biz in ("online", "offline")
                and valid_ms(occurred, received)
                and self.started_ms <= occurred <= received
                and received - occurred <= self.event_age_ms
                and occurred >= state.get("online_ms", 0)
                and self.remember(device, identity, 0, biz)
            ):
                state.update(online=biz == "online", online_ms=occurred)
                return self.received(slot, received), events
            return None, []
        items = data.get("status")
        if protocol != 4 or not isinstance(items, list):
            return None, []
        accepted = False
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            code, value = reported_dp(item)
            occurred = item.get("t")
            if code is None or not valid_ms(occurred, received):
                continue
            report = self.interpret(code, value, slot)
            if report is None:
                continue
            kind, detail = report
            explicit_id = None
            if kind == "unlock":
                explicit_id = metadata_id(item)
                if explicit_id is None and len(items) == 1:
                    explicit_id = metadata_id(data)
            event_id = self.remember(device, identity, index, code, explicit_id)
            if event_id is None:
                continue
            accepted = True
            fresh = (
                self.started_ms <= occurred <= received and received - occurred <= self.event_age_ms
            )
            if kind == "battery":
                if (
                    fresh
                    if state.get("battery_source") == "cloud_api"
                    else occurred >= state.get("battery_ms", 0)
                ):
                    state.update(battery=detail, battery_ms=occurred, battery_source="push")
            attributes = {
                "event_id": event_id,
                "source": "push",
                "code": code,
                "timestamp": datetime.fromtimestamp(occurred / 1000, UTC).isoformat(),
            }
            if kind == "unlock":
                method, credential = detail
                name_key = f"{method}:{credential}"
                person = person_name(item.get("person_name"))
                if person is None and len(items) == 1:
                    person = person_name(data.get("person_name"))
                if person is None and credential is not None:
                    person = self.settings["devices"][slot]["people"].get(name_key)
                attributes.update(method=method, credential_id=credential, person_name=person)
                if fresh:
                    self.record_unlock(slot, attributes)
                if occurred >= state.get("unlock_ms", 0):
                    state.update(
                        unlock_ms=occurred, method=method, credential=credential, person=person
                    )
            if kind != "battery" and fresh:
                events.append(
                    (kind, attributes | {"detail": detail} if kind == "alarm" else attributes)
                )
            elif kind != "battery":
                self.stats["stale"] += 1
            if occurred >= state.get("latency_ms", 0):
                state.update(latency(occurred, published, received), latency_ms=occurred)
        return (self.received(slot, received) if accepted else None), events

    def received(self, slot, received):
        self.stats["accepted"] += 1
        self.states[slot]["last_received"] = received
        return slot

    def interpret(self, code, value, slot):
        if code == "residual_electricity":
            raw = self.battery_value(slot, value)
            if raw is not None:
                return "battery", raw
        elif code == "alarm_lock" and isinstance(value, str) and value in ALARM_TYPES:
            return "alarm", value
        elif code == "doorbell" and as_bool(value) is True:
            return "doorbell", None
        elif code == "open_inside" and as_bool(value) is not None:
            return "unlock", ("inside", None)
        elif (code == "unlock_key" and integer(value) == 1) or (
            code == "unlock_app" and integer(value) is not None
        ):
            return "unlock", (METHODS[code], None)
        elif code in METHODS and code not in ("unlock_key", "unlock_app", "open_inside"):
            credential = integer(value)
            if credential is not None and 0 <= credential <= 999:
                return "unlock", (METHODS[code], credential)
        return None

    def test_report(self, protocol, data, received, published, device, identity):
        items = data.get("status")
        if protocol != 4 or not isinstance(items, list):
            return
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            code = item.get("code")
            occurred = item.get("t")
            if code not in ("switch", "switch_led", "switch_1", "switch_2", "switch_3"):
                continue
            if valid_ms(occurred, received) and self.remember(device, identity, index, code):
                self.stats["test_reports"] += 1
                self.test = {"last_received": received, **latency(occurred, published, received)}
