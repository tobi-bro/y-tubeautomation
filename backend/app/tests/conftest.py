"""Pytest configuration for the Phase 1 API tests.

Creates an isolated SQLite test database per test function, overrides the
``get_db`` dependency to use it (tightly scoped to the ``client`` fixture
lifetime so overrides never leak between tests), and provides a FastAPI
TestClient plus an authenticated client helper.
"""

from __future__ import annotations

import os
import tempfile
from typing import Generator

# Signal the app to skip prod DB seeding and the background job processor
# during tests (each test creates its own isolated SQLite database).
os.environ.setdefault("TESTING", "true")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.main import app
from app.database.session import Base, get_db
from app.models import base  # noqa: F401  register models

from app.core.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402


@pytest.fixture(autouse=True, scope="function")
def _reset_rate_limiters():
    """Reset in-memory rate limiters before every test so they don't leak."""
    api_rate_limiter.reset()
    auth_rate_limiter.reset()
    yield
    api_rate_limiter.reset()
    auth_rate_limiter.reset()


@pytest.fixture(scope="function")
def db_session() -> Generator[Session, None, None]:
    """Isolated SQLite database in a temp file for each test function."""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    test_db_url = f"sqlite:///{path}"

    test_engine = create_engine(
        test_db_url,
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()
        test_engine.dispose()
        try:
            os.remove(path)
        except OSError:
            pass


@pytest.fixture(scope="function")
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to the same test database as ``db_session``.

    The ``get_db`` dependency override is set for the lifetime of this fixture
    only and is always cleared in ``finally`` so it cannot leak into other
    tests.
    """
    test_engine = db_session.get_bind()
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def _get_test_db() -> Generator[Session, None, None]:
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_test_db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.pop(get_db, None)


def _auth_headers(client: TestClient, email: str, password: str) -> dict:
    """Register + log in a user and return Bearer auth headers."""
    client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "name": "Tester"},
    )
    res = client.post(
        "/api/auth/login",
        data={"username": email, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}
