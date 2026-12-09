# Cuentas Claras

**Divide la cuenta del restaurante y que cada quien pague su parte con CoDi.**
La caja abre la mesa y muestra un QR; cada comensal lo escanea, paga su parte con CoDi vía
[Pey](https://pey.mx) y la caja ve en vivo quién ya pagó. Cuando se completa el total, la cuenta se
cierra sola.

- **Demo:** https://cuentas-claras-67ix.onrender.com (caja en `/login`; credenciales de prueba en la entrega)
- **Hackatón México 2026** · Descripción del uso de Pey: [DESCRIPCION.md](DESCRIPCION.md) ·
  Componentes previos y de terceros: [DECLARACION.md](DECLARACION.md)

> **Modo demo:** la app corre con `DEMO_MODE=true`: cada parte se cobra **$0.01** por CoDi y así se
> indica en pantalla ("Tu parte: $100.00 · se cobra $0.01 (demo)"). El avance de la cuenta usa el
> monto real de cada parte. Los cobros y la conciliación con Pey son reales.

## Cómo funciona

1. **Caja** (`/caja`): abre una cuenta con mesa, total y número de personas → QR del link de la mesa.
2. **Comensal** (`/m/:mesa`): ve total, pagado y faltante; elige **"Pagar mi parte"** (partes iguales;
   la última absorbe los centavos) o **"Pagar otra cantidad"** (por consumo, nunca más de lo que falta).
3. Elige **cobro a celular** (push CoDi) o **QR**. Si el push falla (p. ej. el banco no tiene CoDi),
   se genera un **QR de respaldo** automáticamente y se le avisa.
4. La parte queda **apartada 10 min**; si no se paga, se libera.
5. Pey avisa del pago por **webhook firmado**; la parte pasa a pagada, la caja y la mesa se actualizan
   en vivo (SSE) y, al llegar al total, **la cuenta se cierra sola**.
6. **Pagos por revisar:** duplicados, tardíos, incompletos o sin parte asociada quedan marcados en la caja.

## Garantías de dinero

- Montos con `Decimal`; todas las reglas en [`backend/app/services.py`](backend/app/services.py), con pruebas.
- **Nadie paga de más:** apartar una parte bloquea la cuenta (`SELECT … FOR UPDATE`) y valida dentro de
  la misma transacción; probado con solicitudes concurrentes.
- **Webhook idempotente** por `transactionId` (llave primaria de `payments`); reentregas simultáneas
  se aplican una sola vez. Firma Standard Webhooks verificada sobre el cuerpo crudo (inválida → 401).
- Cada pago se concilia contra lo cobrado: `applied`, `revived` (parte vencida que aún cabía),
  `duplicate`, `late`, `underpaid`, `unmatched`.

## Stack

FastAPI · SQLAlchemy 2 async + asyncpg · PostgreSQL (Neon) · React + TypeScript + Vite ·
`standardwebhooks` · un solo servicio Docker en Render (FastAPI sirve la API y el build de React).

```
backend/app/   main.py, config.py, db.py, models.py, auth.py, pey.py, services.py, events.py, routes/
backend/tests/ 45 pruebas con pytest contra PostgreSQL real
frontend/src/  pages/ (Login, Caja, CuentaDetalle, Mesa, PagoParte), api.ts, ui.tsx
```

## Correr en local

```bash
cp .env.example backend/.env          # llena DATABASE_URL, TEST_DATABASE_URL, Pey, etc.

cd backend
python -m venv .venv && source .venv/Scripts/activate   # Linux/mac: .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q                                     # requiere TEST_DATABASE_URL (PostgreSQL real)
python scripts/dev_preview.py                           # app en :8000 contra la base de pruebas, Pey simulado

cd ../frontend && npm install && npm run build          # o `npm run dev` (proxy a :8000)
```

`PEY_DRY_RUN=true` solo sirve en local: no llama a Pey y habilita un botón para simular el pago.
En producción está apagado y el simulador responde 404.

## Despliegue

`render.yaml` (plan Free, región Ohio junto a Neon). Variables en [`.env.example`](.env.example).
Webhook de Pey: `https://<servicio>.onrender.com/webhooks/pey`. Un monitor de cron-job.org llama a
`/health` (no toca la base) cada 10 min para que el servicio no se duerma.

## Siguientes pasos

Alta de restaurantes en autoservicio (cada uno registra su CLABE con `POST /bank-account` y sus cobros
van directo a su cuenta con `bankAccountId`), propinas, devoluciones de pagos duplicados, facturación.
