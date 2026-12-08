# Cuentas Claras

Dividir la cuenta del restaurante y que cada quien pague su parte con **CoDi** vía **Pey**.
La caja abre la cuenta de la mesa, los comensales escanean un QR, pagan su parte y la cuenta se
cierra sola cuando se completa. Especificación completa en [SPEC.md](SPEC.md).

## Correr en local

```bash
# 1) Configuración
cp .env.example backend/.env          # y llena DATABASE_URL, TEST_DATABASE_URL, etc.

# 2) Backend
cd backend
python -m venv .venv && source .venv/Scripts/activate   # Linux/mac: .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m uvicorn app.main:app --reload                 # http://localhost:8000
python -m pytest -q                                     # requiere TEST_DATABASE_URL (PostgreSQL real)

# 3) Frontend
cd frontend && npm install && npm run dev               # http://localhost:5173 (proxy a :8000)
npm run build                                           # genera frontend/dist, lo sirve FastAPI
```

## Despliegue

Un solo servicio Docker en Render (`render.yaml`): el Dockerfile compila React y la imagen de Python
sirve `/api/*`, `/webhooks/*`, `/health` y el frontend. Base de datos en Neon.
