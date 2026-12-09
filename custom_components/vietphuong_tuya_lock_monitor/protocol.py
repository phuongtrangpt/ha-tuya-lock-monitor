"""Read the Tuya Pulsar WebSocket envelope and authenticated AES-GCM v2 payload."""

import json
import re
from base64 import b64decode
from binascii import Error as Base64Error
from hashlib import md5
from hmac import compare_digest

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .const import REGIONS, TOPICS

MAX_FRAME = 256 * 1024
IDENTIFIER = re.compile(r"[a-zA-Z0-9_-]{1,128}")
MESSAGE_ID = re.compile(r"[a-zA-Z0-9+/=_:-]{1,192}")


class RejectedFrame(ValueError):
    """An invalid or unsupported broker frame with a non-sensitive reason."""


def md5_hex(text):
    """Tuya legacy signature and handshake digest."""
    return md5(text.encode(), usedforsecurity=False).hexdigest()


def websocket_parameters(access_id, secret, region, environment):
    if not IDENTIFIER.fullmatch(access_id):
        raise ValueError("invalid_access_id")
    topic = TOPICS[environment]
    host = REGIONS[region]
    url = f"wss://{host}:8285/ws/v2/consumer/persistent/{access_id}/out/{topic}/{access_id}-sub"
    return url, {
        "params": {"ackTimeoutMillis": "3000", "subscriptionType": "Failover"},
        "headers": {"username": access_id, "password": md5_hex(access_id + md5_hex(secret))[8:24]},
        "heartbeat": 30,
        "max_msg_size": MAX_FRAME,
    }


def object_json(raw):
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("expected_object")
    return value


def message_id(frame):
    value = frame.get("messageId")
    return value if isinstance(value, str) and MESSAGE_ID.fullmatch(value) else None


class Decoder:
    """Authenticate frames before exposing any device data."""

    def __init__(self, secret):
        key = secret[8:24].encode()
        if len(key) != 16:
            raise ValueError("invalid_secret")
        self.secret = secret
        self.cipher = AESGCM(key)

    def decode(self, frame):
        properties = frame.get("properties")
        if not isinstance(properties, dict) or properties.get("em") != "aes_gcm":
            raise RejectedFrame("unsupported_encryption")
        try:
            payload = object_json(b64decode(frame["payload"], validate=True))
            if payload.get("encryptVersion") != "v2" or payload.get("pv") != "2.0":
                raise RejectedFrame("unsupported_version")
            signature = payload.get("sign")
            fields = []
            for key, value in sorted(payload.items()):
                if key == "sign" or value is None or value == "":
                    continue
                if type(value) not in (str, int):
                    raise RejectedFrame("invalid_signature_fields")
                fields.append(f"{key}={value}")
            expected = md5_hex("||".join([*fields, self.secret]))
            if (
                not isinstance(signature, str)
                or not re.fullmatch(r"[0-9a-fA-F]{32}", signature)
                or not compare_digest(signature.lower(), expected)
            ):
                raise RejectedFrame("invalid_signature")
            encrypted = b64decode(payload["data"], validate=True)
            if len(encrypted) <= 28:
                raise RejectedFrame("truncated_ciphertext")
            data = object_json(self.cipher.decrypt(encrypted[:12], encrypted[12:], None))
        except RejectedFrame:
            raise
        except InvalidTag:
            raise RejectedFrame("invalid_tag") from None
        except (ValueError, Base64Error, TypeError, KeyError, RecursionError):
            raise RejectedFrame("malformed_payload") from None
        return payload.get("protocol"), data
