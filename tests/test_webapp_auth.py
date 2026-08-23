"""Mini App auth: initData HMAC validation and session token round-trips."""
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest

from core import webapp_auth as wa


def _sign_init_data(payload: dict, secret: bytes, hash_key: str = "hash") -> str:
    check = "\n".join(f"{k}={payload[k]}" for k in sorted(payload))
    payload = dict(payload, **{hash_key: hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()})
    return urlencode(payload)


@pytest.fixture
def tg_secret(monkeypatch):
    return b"WebAppData-test-secret"


@pytest.fixture
def bot_token(monkeypatch):
    monkeypatch.setattr(wa, "TELEGRAM_BOT_TOKEN", "12345:token")
    return "12345:token"


def test_verify_accepts_valid_init_data(bot_token):
    user = {"id": 42, "first_name": "Matt"}
    payload = {"auth_date": str(int(time.time())), "user": json.dumps(user), "query_id": "AAA"}
    signed = _sign_init_data(
        payload,
        hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest(),
    )
    out = wa.verify_init_data(signed)
    assert out == {"tid": 42, "name": "Matt"}


def test_verify_rejects_tampered_hash(bot_token):
    payload = {"auth_date": str(int(time.time())), "user": '{"id": 1}'}
    signed = _sign_init_data(payload, b"wrong-secret-key")
    assert wa.verify_init_data(signed) is None


def test_verify_rejects_stale_auth_date(bot_token):
    payload = {"auth_date": str(int(time.time()) - 3 * 86400), "user": '{"id": 1}'}
    signed = _sign_init_data(
        payload,
        hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest(),
    )
    assert wa.verify_init_data(signed) is None


def test_verify_rejects_garbage():
    assert wa.verify_init_data("") is None
    assert wa.verify_init_data("user={not json}&hash=deadbeef") is None


def test_session_round_trip(bot_token):
    token = wa.issue_session(777)
    assert wa.verify_session(token) == 777


def test_session_rejects_forged_signature(bot_token):
    body = wa._b64(json.dumps({"tid": 777, "exp": int(time.time()) + 60}).encode())
    forged = f"{body}.{wa._b64(b'not-the-real-sig')}"
    assert wa.verify_session(forged) is None
    assert wa.verify_session("garbage") is None
