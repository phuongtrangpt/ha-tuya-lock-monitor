"""Read-only Tuya status snapshots with a cached project token."""

import asyncio
import json
from hashlib import sha256
from hmac import digest
from time import monotonic, time
from urllib.parse import quote

from aiohttp import ClientError

HOSTS = {
    "western_america": "openapi.tuyaus.com",
    "central_europe": "openapi.tuyaeu.com",
    "china": "openapi.tuyacn.com",
    "india": "openapi.tuyain.com",
    "singapore": "openapi-sg.iotbing.com",
}
TOKEN_PATH = "/v1.0/token?grant_type=1"
MAX_BODY = 256 * 1024


class CloudError(Exception):
    """Safe error category for diagnostics."""

    def __init__(self, category):
        super().__init__(category)
        self.category = category


def get_headers(client, secret, path, stamp, token=""):
    canonical = f"GET\n{sha256(b'').hexdigest()}\n\n{path}"
    message = f"{client}{token}{stamp}{canonical}"
    headers = {
        "client_id": client,
        "t": stamp,
        "sign_method": "HMAC-SHA256",
        "sign": digest(secret.encode(), message.encode(), "sha256").hex().upper(),
    }
    if token:
        headers["access_token"] = token
    return headers


class CloudStatus:
    def __init__(self, session, settings):
        self.session = session
        self.base = f"https://{HOSTS[settings['region']]}"
        self.client = settings["access_id"]
        self.secret = settings["access_secret"]
        self.token = ""
        self.expires = 0
        self.token_retry_after = 0
        self.token_error = None

    async def _get(self, path, token=""):
        stamp = str(int(time() * 1000))
        headers = get_headers(self.client, self.secret, path, stamp, token)
        try:
            async with (
                asyncio.timeout(10),
                self.session.get(
                    self.base + path, headers=headers, allow_redirects=False
                ) as response,
            ):
                if response.status == 401 and token:
                    raise CloudError("expired_token")
                if response.status == 429:
                    raise CloudError("rate_limited")
                if response.status != 200:
                    raise CloudError("http_error")
                body = bytearray()
                async for chunk in response.content.iter_chunked(8192):
                    body.extend(chunk)
                    if len(body) > MAX_BODY:
                        raise CloudError("invalid_response")
            payload = json.loads(body)
        except (ClientError, TimeoutError):
            raise CloudError("network") from None
        except (ValueError, RecursionError):
            raise CloudError("invalid_response") from None
        if not isinstance(payload, dict):
            raise CloudError("invalid_response")
        if payload.get("success") is not True:
            if token and str(payload.get("code")) in ("1010", "1011"):
                raise CloudError("expired_token")
            raise CloudError("api_rejected")
        return payload.get("result")

    async def _get_token(self):
        if self.token_error and monotonic() < self.token_retry_after:
            raise CloudError(self.token_error)
        try:
            return await self._renew_token()
        except CloudError as error:
            self.token_error = error.category
            self.token_retry_after = monotonic() + 60
            raise

    async def _renew_token(self):
        if self.token and monotonic() < self.expires:
            return self.token
        token = await self._get(TOKEN_PATH)
        if not isinstance(token, dict):
            raise CloudError("invalid_token")
        access = token.get("access_token")
        ttl = token.get("expire_time")
        if not isinstance(access, str) or not access or type(ttl) is not int or ttl <= 0:
            raise CloudError("invalid_token")
        self.token = access
        self.expires = monotonic() + ttl - min(60, ttl // 2)
        return access

    async def status(self, device_id):
        path = f"/v1.0/devices/{quote(device_id, safe='')}/status"
        for attempt in range(2):
            try:
                result = await self._get(path, await self._get_token())
            except CloudError as error:
                if error.category != "expired_token" or attempt:
                    raise
                self.token = ""
            else:
                if not isinstance(result, list):
                    raise CloudError("invalid_response")
                return result
