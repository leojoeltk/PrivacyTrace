from collections.abc import Generator
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text

from app.core.database import SessionLocal, engine
from app.main import app


@pytest.fixture(scope="session")
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def unique_email() -> str:
    return f"pt-test-{uuid.uuid4().hex[:10]}@example.com"


def _cleanup_user(email: str) -> None:
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM users WHERE email = :email"), {"email": email})
        db.commit()
    finally:
        db.close()


@pytest.fixture()
def register_and_login(client: TestClient):
    created_emails: list[str] = []

    def _create(email: str | None = None, password: str = "StrongTestPass!2026"):
        user_email = email or f"pt-test-{uuid.uuid4().hex[:10]}@example.com"
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": user_email, "password": password, "full_name": "Test User"},
        )
        assert reg.status_code == 201, reg.text
        created_emails.append(user_email)

        login = client.post(
            "/api/v1/auth/login",
            json={"email": user_email, "password": password},
        )
        assert login.status_code == 200, login.text
        tokens = login.json()
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        return {"email": user_email, "password": password, "user": reg.json(), "tokens": tokens, "headers": headers}

    yield _create

    for e in created_emails:
        _cleanup_user(e)


@pytest.fixture(scope="session")
def db_tables() -> set[str]:
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        ).scalars().all()
    return set(rows)
