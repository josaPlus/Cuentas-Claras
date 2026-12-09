"""Levanta la app contra la base de PRUEBAS con un usuario de caja de prueba.

Uso (desde backend/): python scripts/dev_preview.py
Lee TEST_DATABASE_URL de backend/.env; nunca usa la base real. Simula Pey (PEY_DRY_RUN).
Usuario de caja: demo@local.test / demo12345 (solo existe en la base de pruebas).
"""

import os
import sys
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
env = dotenv_values(ROOT / ".env")
test_db = os.environ.get("TEST_DATABASE_URL") or env.get("TEST_DATABASE_URL")
if not test_db:
    sys.exit("Falta TEST_DATABASE_URL en backend/.env")

os.environ.update(
    DATABASE_URL=test_db,
    ADMIN_EMAIL="demo@local.test",
    ADMIN_PASSWORD="demo12345",
    ADMIN_NAME="Caja demo",
    PEY_DRY_RUN="true",
    DEMO_MODE="true",
    PUBLIC_BASE_URL=os.environ.get("PUBLIC_BASE_URL", "http://localhost:8000"),
)
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

import uvicorn  # noqa: E402

uvicorn.run("app.main:app", port=int(os.environ.get("PORT", "8000")))
