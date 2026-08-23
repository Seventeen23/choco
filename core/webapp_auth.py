"""Telegram WebApp (Mini App) authentication.

initData from the Telegram client is verified with HMAC-SHA256 per
https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
and exchanged for a short-lived signed session token used on API calls.
"""
import base64
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from core.config import TELEGRAM_BOT_TOKEN

_SESSION_TTL = 7 * 86400
_INITDATA_MAX_AGE = 86400


def _session_secret() -> bytes:
    return hmac.new(b"choco-session", TELEGRAM_BOT_TOKEN.encode(), hashlib.sha256).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def verify_init_data(init_data: str) -> dict | None:
    """Return {'tid': int, 'name': str} when initData is authentic and fresh."""
    try:
        pairs = dict(parse_qsl(init_data))
        received_hash = pairs.pop("hash", "")
        if not received_hash or "user" not in pairs:
            return None
        check_string = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
        secret = hmac.new(b"WebAppData", TELEGRAM_BOT_TOKEN.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received_hash):
            return None
        auth_date = int(pairs.get("auth_date", "0"))
        if auth_date < time.time() - _INITDATA_MAX_AGE:
            return None
        tg_user = json.loads(pairs["user"])
        return {"tid": int(tg_user["id"]), "name": tg_user.get("first_name") or ""}
    except (ValueError, KeyError, TypeError):
        return None


def issue_session(tid: int) -> str:
    payload = json.dumps({"tid": tid, "exp": int(time.time()) + _SESSION_TTL})
    body = _b64(payload.encode())
    sig = _b64(hmac.new(_session_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_session(token: str) -> int | None:
    """Return the telegram_id for a valid token, else None."""
    try:
        body, sig = token.split(".", 1)
        expected = _b64(hmac.new(_session_secret(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(expected, sig):
            return None
        data = json.loads(_unb64(body))
        if data.get("exp", 0) < time.time():
            return None
        return int(data["tid"])
    except (ValueError, KeyError, TypeError):
        return None
