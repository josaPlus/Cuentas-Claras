"""Pruebas.

Las que tocan la base usan el fixture `db` (o `client`, que depende de él) y corren contra
PostgreSQL real en TEST_DATABASE_URL: una base dedicada, porque se borran sus tablas.
Sin TEST_DATABASE_URL esas pruebas se saltan; las de reglas puras corren igual.
"""

import os
from pathlib import Path

from dotenv import dotenv_values

TEST_DB = os.environ.get("TEST_DATABASE_URL") or dotenv_values(
    Path(__file__).resolve().parents[1] / ".env"
).get("TEST_DATABASE_URL")
if TEST_DB and "PEGA_TU_PASSWORD" in TEST_DB:
    TEST_DB = None

# Nunca dejar que las pruebas apunten a la base real de .env.
os.environ["DATABASE_URL"] = TEST_DB or "postgresql+asyncpg://sin-base-de-pruebas@localhost:1/x"
os.environ["ADMIN_EMAIL"] = "caja@test.mx"
os.environ["ADMIN_PASSWORD"] = "secreta123"
os.environ["JWT_SECRET"] = "test-secret-de-32-bytes-o-mas-para-hs256"
os.environ["PEY_WEBHOOK_SECRET"] = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw"
os.environ["PEY_API_KEY"] = "test-key"
os.environ["PEY_DRY_RUN"] = "true"
os.environ["DEMO_MODE"] = "false"
os.environ["PUBLIC_BASE_URL"] = "https://cuentas.test"

import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app, startup  # noqa: E402

_schema_ready = False


@pytest_asyncio.fixture
async def db():
    global _schema_ready
    if not TEST_DB:
        pytest.skip("Define TEST_DATABASE_URL (PostgreSQL de pruebas) para correr esta prueba.")
    if not _schema_ready:
        from app import models  # noqa: F401

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await startup()
        _schema_ready = True
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE payments, shares, bills RESTART IDENTITY CASCADE"))
    yield


@pytest_asyncio.fixture
async def session(db):
    async with SessionLocal() as s:
        yield s


@pytest_asyncio.fixture
async def client(db):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as c:
        yield c


@pytest_asyncio.fixture
async def anon(db):
    """Cliente sin sesión (comensal)."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as c:
        yield c


@pytest_asyncio.fixture
async def caja(client):
    r = await client.post(
        "/api/auth/login", json={"email": "caja@test.mx", "password": "secreta123"}
    )
    assert r.status_code == 200, r.text
    return client


@pytest_asyncio.fixture
async def make_bill(caja):
    async def _make(total="100.00", parts=3, table_label="Mesa 4") -> dict:
        r = await caja.post(
            "/api/bills", json={"table_label": table_label, "total": total, "parts": parts}
        )
        assert r.status_code == 201, r.text
        return r.json()["bill"]

    return _make
