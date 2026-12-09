# Declaración de componentes previos y de terceros

## Desarrollado durante el hackatón

Todo el código de este repositorio se escribió entre el 7 y el 12 de diciembre de 2026 para
Hackatón México 2026: backend (FastAPI), frontend (React), modelo de datos, reglas de reparto y
conciliación, integración con Pey, pruebas y despliegue.

## Trabajo previo

- **Patrón de arquitectura del proyecto "Aparta"** (FastAPI + Pey + webhook idempotente + SSE). Se
  tomó como referencia de diseño; no se copió código de ese repositorio.

## Asistencia de IA

- El código se escribió con ayuda de **Claude Code** (Anthropic), a partir de la especificación del
  equipo (`SPEC.md`). El equipo revisó, probó y desplegó el resultado.

## Servicios de terceros

| Servicio | Uso |
|---|---|
| **Pey** (api.pey.mx) | Cobros CoDi (`/codi/qr`, `/codi/pn`) y webhooks de pago |
| **CoDi / Banxico** | Red de pagos (a través de Pey) |
| **Neon** | PostgreSQL administrado |
| **Render** | Hospedaje del servicio (Docker) |
| **cron-job.org** | Monitor de `/health` para mantener el servicio activo |

## Bibliotecas de código abierto

**Backend (Python)**

| Paquete | Versión | Licencia |
|---|---|---|
| FastAPI | 0.165 | MIT |
| Uvicorn | 0.56 | BSD-3-Clause |
| SQLAlchemy | 2.1 | MIT |
| asyncpg | 0.32 | Apache-2.0 |
| httpx | 0.29 | BSD-3-Clause |
| standardwebhooks | 1.4 | MIT |
| bcrypt | 5.1 | Apache-2.0 |
| PyJWT | 2.15 | MIT |
| pydantic / pydantic-settings | 2.14 / 2.16 | MIT |
| email-validator | 2.4 | Unlicense |
| pytest / pytest-asyncio (pruebas) | 9.2 / 1.5 | MIT / Apache-2.0 |

**Frontend (JavaScript)**

| Paquete | Versión | Licencia |
|---|---|---|
| React / React DOM | 19.3 | MIT |
| React Router | 7.18 | MIT |
| qrcode.react | 4.2 | ISC |
| Vite / @vitejs/plugin-react | 7.3 / 5.2 | MIT |
| TypeScript | 5.9 | Apache-2.0 |

**Recursos de diseño**

| Recurso | Uso | Licencia |
|---|---|---|
| Fuente **Archivo** (Google Fonts) | Tipografía de toda la interfaz | SIL Open Font License 1.1 |

No se usaron plantillas de UI ni imágenes de terceros; los íconos son SVG propios.
