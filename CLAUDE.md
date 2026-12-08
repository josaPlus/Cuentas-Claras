# Instrucciones para Claude Code

Proyecto: **Cuentas Claras** — dividir la cuenta del restaurante y pagar cada parte con CoDi vía Pey.
Hackatón México 2026, entrega el **12 de diciembre a las 23:59**. La especificación completa está en
`SPEC.md`; léela antes de empezar y síguela. Si algo de la spec choca con la realidad (docs de Pey,
librerías), avisa y propón el ajuste en lugar de improvisar.

## Reglas de trabajo

- Idioma: código, nombres y comentarios en inglés o español de forma consistente; **todo texto visible
  para el usuario en español de México**.
- Trabaja por hitos del plan (SPEC §12). Al terminar cada hito: corre las pruebas, haz commit con un
  mensaje claro y resume qué quedó y qué falta.
- **Prioridad de calidad:** la integración con Pey y la conciliación de pagos valen más que la UI.
  Nunca simules la integración en lo que se entrega; `PEY_DRY_RUN` es solo para desarrollo local.
- Toda regla de dinero vive en `backend/app/services.py` y tiene prueba. Montos con `Decimal`,
  nunca `float` (salvo al serializar para Pey).
- Concurrencia: apartar partes y aplicar pagos siempre en transacción con `SELECT ... FOR UPDATE`.
- Idempotencia del webhook por `transactionId` (PK de `payments`); verifica la firma con el cuerpo crudo.
- No subas secretos: `.env` y `.venv/` en `.gitignore`. Usa `.env.example`.
- Pruebas con `pytest` contra PostgreSQL real (no SQLite: se usan índices parciales y `FOR UPDATE`).
- Mantén el despliegue como **un solo servicio** en Render (FastAPI sirve el build de React).
- `/health` no debe consultar la base de datos.

## Comandos

```bash
# backend (Windows/Git Bash: python -m ... si pip da "Permission denied")
cd backend && python -m venv .venv && source .venv/Scripts/activate   # Linux/mac: .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m uvicorn app.main:app --reload
python -m pytest -q

# frontend
cd frontend && npm install && npm run dev      # Vite con proxy de /api y /webhooks a :8000
npm run build                                  # genera frontend/dist, que sirve FastAPI
```

## Referencias

- Docs de Pey: https://docs.pey.mx · OpenAPI: https://docs.pey.mx/openapi.json
- Standard Webhooks (Python): paquete `standardwebhooks`
- Proyecto previo con el mismo patrón (FastAPI + Pey + webhook idempotente + SSE): repo `Aparta`.
