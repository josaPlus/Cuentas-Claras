"""Pruebas contra PostgreSQL real.

Usa TEST_DATABASE_URL (una base dedicada: se borran y recrean las tablas). Ejemplo:
    TEST_DATABASE_URL=postgresql+asyncpg://postgres:TU_PASS@localhost:5432/cuentas_claras_test
"""

import os

import pytest

from pathlib import Path

from dotenv import dotenv_values

TEST_DB = os.environ.get("TEST_DATABASE_URL") or dotenv_values(
    Path(__file__).resolve().parents[1] / ".env"
).get("TEST_DATABASE_URL")
if not TEST_DB:
    pytest.exit("Define TEST_DATABASE_URL con una base de PostgreSQL de pruebas.", returncode=2)

os.environ["DATABASE_URL"] = TEST_DB
os.environ.setdefault("ADMIN_EMAIL", "caja@test.mx")
os.environ.setdefault("ADMIN_PASSWORD", "secreta123")
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("PEY_WEBHOOK_SECRET", "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw")
os.environ.setdefault("PEY_DRY_RUN", "true")
os.environ.setdefault("DEMO_MODE", "false")

import httpx  # noqa: E402
import pytest_asyncio  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app, startup  # noqa: E402


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _schema():
    from app import models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await startup()
    yield
    await engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def _clean():
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE payments, shares, bills RESTART IDENTITY CASCADE"))
    yield


@pytest_asyncio.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def caja(client):
    r = await client.post(
        "/api/auth/login", json={"email": "caja@test.mx", "password": "secreta123"}
    )
    assert r.status_code == 200, r.text
    return client
