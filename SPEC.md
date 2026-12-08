# Cuentas Claras · especificación

> Dividir la cuenta del restaurante y que cada quien pague su parte con CoDi.
> La cuenta se cierra sola en la caja cuando está completa.
> Proyecto para **Hackatón México 2026** (registro de proyecto: 10 dic 23:59 · entrega: 12 dic 23:59).

## 1. Problema y propuesta

Al final de una comida en grupo, dividir la cuenta es lento: unos pagan con tarjeta, otros transfieren
"ahorita", el mesero va y viene y la caja no sabe cuánto falta. **Cuentas Claras** hace que la caja abra la
cuenta de la mesa y muestre un QR; cada comensal lo escanea con su celular, paga **su parte** con CoDi
(sin comisión) y la caja ve en vivo quién ya pagó y cuánto falta. Cuando la suma llega al total, la cuenta
se cierra automáticamente.

Diferencia con una colecta (p. ej. regalos en grupo): aquí el destino es **la caja de un negocio**, el total
es fijo, hay reparto en partes iguales o por consumo, y el cierre es automático y conciliado contra el
total.

## 2. Alcance (lo que SÍ se construye)

1. **Login de caja** (sin registro): un usuario sembrado al arrancar desde variables de entorno.
2. **La caja abre una cuenta**: mesa, total, número de personas. Se genera un link/QR público de la mesa.
3. **El comensal entra sin cuenta**: ve total, pagado y faltante; elige
   - **"Pagar mi parte"** (partes iguales), o
   - **"Pagar otra cantidad"** (por consumo, hasta lo que falta por apartar),
   escribe su nombre y elige **cobro a celular** (push) o **QR**.
4. **Cobro CoDi real con Pey** por cada parte. La parte queda apartada 10 min.
5. **Webhook de Pey** verificado (Standard Webhooks) e **idempotente** → la parte pasa a pagada.
6. **Cierre automático** de la cuenta cuando lo pagado ≥ total.
7. **Tiempo real** (SSE): la pantalla de la caja y la de cada comensal se actualizan solas.
8. **"Pagos por revisar"** en la caja: pagos duplicados, tardíos, incompletos o sin parte asociada.
9. **Modo demo transparente** (ver §7) para cobrar $0.01 por parte con la cuenta de prueba de Pey.

**Fuera de alcance** (mencionarlo como "siguientes pasos" en la presentación): registro de restaurantes,
varios restaurantes, recuperación de contraseña, propinas, devoluciones automáticas, facturación.

## 3. Stack y arquitectura

- **Backend:** Python 3.12+, FastAPI, SQLAlchemy 2 async + asyncpg, PostgreSQL (Neon), httpx,
  `standardwebhooks`, `bcrypt`, `PyJWT`, pydantic-settings.
- **Frontend:** React + TypeScript + Vite, React Router, `qrcode.react` (QR del link de la mesa).
  Sin librería de estado global: `fetch` + `EventSource`. Mobile-first.
- **Un solo servicio en Render (plan Free)**: el Dockerfile hace un build multi-stage (Node compila React →
  imagen Python que sirve `/api/*` y los archivos estáticos de React con fallback a `index.html`).
  Motivo: Render da 750 h/mes gratis por workspace, alcanza para **un** servicio encendido todo el mes;
  además evita CORS.
- **Base de datos:** Neon (gratis, no expira). URL con `?sslmode=require&channel_binding=require` →
  hay que quitarle esos parámetros y pasar `ssl="require"` en `connect_args` (asyncpg no los entiende);
  si el host contiene `-pooler`, usar `statement_cache_size=0`.
- **Mantener despierto:** monitor de cron-job.org cada 10 min a `/health` (no debe tocar la base de datos,
  para que Neon pueda suspenderse).

```
backend/
  app/
    main.py          # FastAPI, monta /api, /webhooks, /health y el frontend compilado
    config.py        # Settings (env)
    db.py            # engine (normalización de URL de Neon), sesión, Base
    models.py        # User, Bill, Share, Payment
    auth.py          # bcrypt, JWT en cookie httpOnly, dependencia current_user
    pey.py           # cliente Pey (QR y push)
    services.py      # reglas de negocio: crear cuenta, apartar parte, aplicar pago, expirar
    events.py        # pub/sub en memoria para SSE (canal por cuenta + canal de caja)
    routes/          # auth.py, caja.py, public.py, webhooks.py
  tests/             # pytest contra PostgreSQL real
frontend/
  src/pages/         # Login, Caja, CuentaDetalle, Mesa, PagoParte
  src/api.ts         # cliente fetch tipado
Dockerfile, render.yaml, .env.example, README.md
```

## 4. API de Pey (verificado en docs.pey.mx)

> Fuente de verdad: https://docs.pey.mx y https://docs.pey.mx/openapi.json — revisar antes de codificar.

- Base: `https://api.pey.mx` · Auth: `Authorization: Bearer <PEY_API_KEY>`.
- **Crear QR:** `POST /codi/qr`
  - `amount` (number, MXN, requerido), `concept` (≤ 40 caracteres), `expiration` (segundos; 0 = sin
    expiración; **mínimo 360**), `numRef` (**solo dígitos, 1–7**), `generateImage` (bool → regresa
    `qrImage` en base64 PNG), `bankAccountId` (opcional), `metadata` (≤ 50 pares, valores escalares,
    **se regresan como string**).
  - Respuesta 201: `id` (IDC de Banxico), `qrString`, `qrImage`.
- **Crear cobro push:** `POST /codi/pn` — mismo cuerpo + `phoneNumber` (exactamente 10 dígitos),
  `amount` > 0. Respuesta con `transactionId` (y `codiId`).
  - Falla si el celular **no está dado de alta en CoDi** en su banco → hacer **respaldo automático a QR**
    y avisar al comensal.
- **Webhook** (uno por API key): eventos `codi.qr.payment_received` y `codi.pn.payment_received`, con
  `amount`, `transactionId`, `codiQrId`, `numRef`, `concept`, `datePaid`, `metadata`, `type`.
  - Firmado con **Standard Webhooks** (headers `webhook-id`, `webhook-timestamp`, `webhook-signature`);
    verificar con el **cuerpo crudo** y `PEY_WEBHOOK_SECRET` (`whsec_...`). Firma inválida → 401.
  - `webhook-id` es la clave de idempotencia de la entrega; `transactionId` la del pago.
- **Un mismo QR se puede pagar varias veces** antes de expirar → cada pago trae otro `transactionId`.
- No hay sandbox: se prueba en producción con montos pequeños. **Cuenta de prueba** (activa al instante;
  lo pagado no se devuelve): CLABE `012180015826225713`, titular "Ramón Orraca Lascurain".

## 5. Modelo de datos

```
users     id, email (unique), password_hash, name, created_at

bills     id, public_token (unique, urlsafe), table_label, total NUMERIC(10,2), parts INT,
          status: open | paid | cancelled, created_by → users, created_at, closed_at

shares    id, token (unique), bill_id → bills, payer_name, phone (10 díg., nullable), method: pn | qr,
          mode: equal | custom,
          amount NUMERIC(10,2)          -- lo que le toca a la persona
          charge_amount NUMERIC(10,2)   -- lo que realmente se cobra por CoDi (= amount, o 0.01 en DEMO_MODE)
          status: pending | paid | expired | failed,
          num_ref VARCHAR(7), codi_qr_id, pey_transaction_id, qr_string, qr_image, error,
          created_at, expires_at, paid_at

payments  transaction_id PK, webhook_id, share_id → shares (nullable), bill_id (nullable),
          event_type, amount, outcome, payload JSONB, received_at
          outcome: applied | revived | duplicate | late | underpaid | unmatched
```

Reglas de integridad:
- **Apartado:** `sum(amount)` de partes `paid` + `pending` (no vencidas) de una cuenta **nunca supera**
  `total`. Al crear una parte: `SELECT ... FOR UPDATE` sobre la fila de la cuenta, recalcular y validar
  dentro de la misma transacción.
- `num_ref = str(share.id % 10_000_000)`; `metadata = {"shareId": id, "billId": bill_id}`.

## 6. Reglas de negocio

**Partes iguales:** `por_parte = round(total / parts, 2)`. Si es la última parte libre
(`parts - partes_activas == 1`), su monto es exactamente lo que falta (absorbe los centavos de redondeo).
Si ya no hay partes libres o lo que falta es menor que `por_parte`, ofrecer solo "pagar lo que falta".

**Otra cantidad:** `0 < amount ≤ faltante_sin_apartar`. Cuenta como una parte más.

**Apartar parte:** crear `share` `pending` con `expires_at = now + HOLD_SECONDS + GRACE_SECONDS`
(600 + 60), luego llamar a Pey con `expiration = HOLD_SECONDS`. Si Pey falla → `failed` (libera el monto).

**Aplicar pago (webhook)**, dentro de una transacción e idempotente:
1. Evento no es de pago → ignorar (200). `transactionId` ya existe en `payments` → `already_processed` (200).
2. Buscar la parte por `metadata.shareId`; respaldo por `codiQrId` / `pey_transaction_id`.
   Bloquear la parte y la cuenta (`FOR UPDATE`).
3. Sin parte → `unmatched`. Parte ya pagada → `duplicate` (por revisar / devolver).
   `amount < charge_amount` → `underpaid`. Parte `pending` → `paid` (`applied`).
   Parte `expired`/`failed` → si la cuenta sigue abierta y hay cupo → `paid` (`revived`); si no → `late`.
4. Registrar `payments`. Si lo pagado ≥ total → cuenta `paid`, `closed_at = now`.
5. Publicar eventos SSE (canal de la cuenta y canal de caja).

**Expirar:** ciclo en segundo plano cada 15 s **y** al consultar una cuenta (Render free se duerme y el
ciclo se detiene): `pending` con `expires_at < now` → `expired`, publicar evento.

**Cancelar cuenta (caja):** solo si no tiene pagos; partes `pending` → `expired`.

## 7. Modo demo (honesto)

Con la cuenta de prueba de Pey el dinero no se recupera, así que `DEMO_MODE=true` hace que
`charge_amount = 0.01` para cada parte **y lo muestra en pantalla**: banda visible
"Modo demo: cada parte se cobra $0.01 por CoDi" en la mesa y en la caja, y en cada parte
"Tu parte: $120.00 · se cobra $0.01 (demo)". La conciliación compara contra `charge_amount`,
y el avance de la cuenta suma `amount` de las partes pagadas. Nunca ocultar que es demo.

## 8. Endpoints

```
GET  /health                                → {"ok": true}   (sin base de datos)

POST /api/auth/login   {email, password}    → cookie httpOnly (JWT, 12 h) + {user}
POST /api/auth/logout
GET  /api/auth/me

# Caja (requiere sesión)
POST /api/bills        {table_label, total, parts}  → bill + public_url
GET  /api/bills?status=open|paid|all
GET  /api/bills/{id}                         → bill + shares + totales (pagado, apartado, faltante)
POST /api/bills/{id}/cancel
GET  /api/bills/{id}/events                  → SSE
GET  /api/caja/events                        → SSE (todas las cuentas)
GET  /api/review                             → pagos con outcome duplicate|late|underpaid|unmatched

# Público (comensal, sin sesión)
GET  /api/public/bills/{public_token}        → mesa, total, pagado, faltante, por_parte, partes (nombre, monto, estado), demo
POST /api/public/bills/{public_token}/shares {payer_name, phone?, method: pn|qr, mode: equal|custom, amount?}
                                             → {share_token}   (409 si ya no hay cupo; 422 validación)
GET  /api/public/shares/{share_token}        → estado, monto, qr_image, expires_at, aviso de respaldo a QR
GET  /api/public/bills/{public_token}/events → SSE

POST /webhooks/pey                           → verificación Standard Webhooks + aplicar pago
```

Errores con cuerpo `{"detail": "mensaje en español"}`. Validar teléfono `^[0-9]{10}$`, montos con 2 decimales.

## 9. Pantallas (español, mobile-first)

**Caja**
- `/login` — correo y contraseña.
- `/caja` — botón "Nueva cuenta" (mesa, total, personas); lista de cuentas abiertas con barra de avance;
  sección "Pagos por revisar".
- `/caja/cuentas/:id` — QR grande del link de la mesa (para mostrar en una tablet o imprimir), total,
  pagado, faltante, barra de avance, lista de partes en vivo (nombre · monto · Esperando pago/Pagado/Venció),
  estado "Cuenta cerrada ✓" con animación al completarse.

**Comensal**
- `/m/:publicToken` — mesa, total, barra de avance, quién ya pagó; botones "Pagar mi parte ($X)" y
  "Pagar otra cantidad"; nombre, celular, método (cobro a celular por defecto / QR).
- `/m/:publicToken/p/:shareToken` — QR CoDi o "revisa la app de tu banco", cuenta regresiva, cambia sola a
  "¡Pagado! Gracias, {nombre}" y muestra cómo va la cuenta. Aviso si hubo respaldo de push a QR.

## 10. Variables de entorno

```
DATABASE_URL, PEY_API_BASE=https://api.pey.mx, PEY_API_KEY, PEY_WEBHOOK_SECRET, PEY_BANK_ACCOUNT_ID (opcional),
PEY_DRY_RUN=false   # solo local: no llama a Pey y habilita POST /api/dev/simulate-payment/{share_token}
DEMO_MODE=true      # cobra $0.01 por parte, visible en pantalla
RESTAURANT_NAME="Taquería La Salle"
ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_NAME   # usuario de caja sembrado al arrancar si no existe
JWT_SECRET, HOLD_SECONDS=600 (≥ 360), GRACE_SECONDS=60, PUBLIC_BASE_URL
```

## 11. Pruebas mínimas (pytest contra PostgreSQL real)

- Login correcto/incorrecto; rutas de caja sin sesión → 401.
- Partes iguales: 3 partes de $100.00 → 33.33, 33.33, 33.34; no se puede apartar una cuarta.
- Otra cantidad: no puede exceder lo que falta por apartar; concurrencia no sobre-aparta.
- Webhook firmado aplica una vez; reentrega del mismo `transactionId` → `already_processed`.
- Firma inválida → 401, sin cambios.
- Segundo pago de la misma parte → `duplicate`, aparece en "por revisar", no altera el total.
- Parte vencida pagada con cupo → `revived`; sin cupo → `late`.
- Pago menor a `charge_amount` → `underpaid`.
- Al completar el total la cuenta pasa a `paid` y no acepta más partes.
- Push rechazado por Pey → respaldo a QR.
- `DEMO_MODE` cobra 0.01 pero el avance usa `amount`.

## 12. Plan por día

| Día | Meta |
|---|---|
| Lun 7 (noche) | Repo, estructura, Docker, Neon, login sembrado, modelos. **Registrar proyecto en el portal.** |
| Mar 8 | Servicios: crear cuenta, apartar partes (iguales/otra cantidad), expiración + pruebas. |
| Mié 9 | Pey (QR y push con respaldo), webhook verificado e idempotente, cierre automático + pruebas. Deploy en Render. |
| Jue 10 | Frontend: caja y mesa con SSE. Prueba real con dinero. **Último día para registrar el proyecto (23:59).** |
| Vie 11 | Pulir UI, "por revisar", README, grabar video con 2–3 personas pagando desde **sus** bancos. |
| Sáb 12 | Margen. Entrega antes de las 23:59. |

## 13. Demo (≤ 3 min)

Problema (20 s) → la caja abre la mesa de 3 personas (20 s) → tres celulares escanean y pagan su parte;
la caja se llena en vivo y se cierra sola (90 s) → robustez: pago doble a "por revisar", nadie puede pagar
de más (30 s) → cierre (20 s). **Conseguir desde antes a 2–3 personas cuyos bancos permitan pagar CoDi.**

## 14. Entrega (reglas del hackatón)

Integración real con Pey en producción (no simulada); demo público con credenciales de prueba de la caja;
video ≤ 3 min con el flujo de pago completo; descripción ≤ 500 palabras explicando el uso de la API de Pey;
declaración de componentes previos y de terceros. Calificación: CoDi/Pey 30 %, impacto 25 %,
ejecución técnica 15 %, experiencia y diseño 15 %, originalidad 15 %.
