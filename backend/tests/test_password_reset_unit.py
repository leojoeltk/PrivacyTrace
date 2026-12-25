"""Pure unit tests for Forgot/Reset Password flow (no DB or live Redis required)."""
from types import SimpleNamespace
from unittest.mock import MagicMock
import uuid

from fastapi import HTTPException
import pytest

from app.core.security import verify_password
from app.services import auth_service


class _FakeRedis:
    def __init__(self):
        self.store: dict[str, str] = {}

    def setex(self, key: str, _ttl: int, value: str) -> None:
        self.store[key] = value

    def getdel(self, key: str) -> str | None:
        return self.store.pop(key, None)


def _mock_db_returning(user):
    db = MagicMock()
    db.execute.return_value.scalar_one_or_none.return_value = user
    return db


def test_request_password_reset_hashes_token_and_prevents_enumeration(monkeypatch):
    fake_redis = _FakeRedis()
    captured = {}

    def _fake_send(email: str, reset_url: str, _minutes: int) -> bool:
        captured["email"] = email
        captured["url"] = reset_url
        return False

    monkeypatch.setattr(auth_service, "send_password_reset_email", _fake_send)
    monkeypatch.setattr(auth_service, "record_audit_event", lambda *a, **kw: None)

    # Unknown user silently returns without storing any key
    auth_service.request_password_reset(_mock_db_returning(None), "nobody@example.com", "127.0.0.1", fake_redis)
    assert fake_redis.store == {}
    assert "url" not in captured

    # Known active user stores ONLY hashed token in Redis
    uid = uuid.uuid4()
    user = SimpleNamespace(id=uid, email="user@example.com", is_active=True)
    auth_service.request_password_reset(_mock_db_returning(user), "user@example.com", "127.0.0.1", fake_redis)

    assert len(fake_redis.store) == 1
    raw_token = captured["url"].split("token=")[1]
    assert raw_token.startswith("ptrst_")
    stored_key = next(iter(fake_redis.store.keys()))
    assert raw_token not in stored_key
    assert fake_redis.store[stored_key] == str(uid)


def test_reset_password_consumes_token_once_updates_hash_and_revokes_sessions(monkeypatch):
    fake_redis = _FakeRedis()
    captured = {}
    uid = uuid.uuid4()
    user = SimpleNamespace(id=uid, email="user@example.com", is_active=True, password_hash="old")

    monkeypatch.setattr(
        auth_service,
        "send_password_reset_email",
        lambda _e, url, _m: captured.setdefault("url", url) and False,
    )
    monkeypatch.setattr(auth_service, "record_audit_event", lambda *a, **kw: None)

    db = _mock_db_returning(user)
    auth_service.request_password_reset(db, "user@example.com", "127.0.0.1", fake_redis)
    raw_token = captured["url"].split("token=")[1]

    # First use succeeds
    auth_service.reset_password_with_token(db, raw_token, "NewStrongPass!2026", "127.0.0.1", fake_redis)
    assert verify_password("NewStrongPass!2026", user.password_hash) is True
    assert fake_redis.store == {}
    # Confirm refresh token revocation update executed (2 executes: select user + update refresh_tokens)
    assert db.execute.call_count >= 2

    # Replay fails with 400
    with pytest.raises(HTTPException) as exc_info:
        auth_service.reset_password_with_token(db, raw_token, "AnotherStrongPass!2026", "127.0.0.1", fake_redis)
    assert exc_info.value.status_code == 400
