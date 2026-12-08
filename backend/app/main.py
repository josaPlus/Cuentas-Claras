from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .auth import seed_admin
from .db import SessionLocal, create_all
from .routes import auth as auth_routes

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


async def startup() -> None:
    await create_all()
    async with SessionLocal() as session:
        await seed_admin(session)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await startup()
    yield


app = FastAPI(title="Cuentas Claras", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def _validation_error(_, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(p) for p in first.get("loc", [])[1:])
    msg = f"Revisa el campo «{field}»." if field else "Datos inválidos."
    return JSONResponse(status_code=422, content={"detail": msg, "errors": exc.errors()})


@app.get("/health")
async def health():
    # No toca la base de datos para que Neon pueda suspenderse.
    return {"ok": True}


app.include_router(auth_routes.router)


# --- Frontend compilado (React) con fallback a index.html -------------------
if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
async def spa(full_path: str):
    if full_path.startswith(("api/", "webhooks/")):
        raise HTTPException(404, "No encontrado.")
    candidate = (FRONTEND_DIST / full_path).resolve()
    if full_path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
        return FileResponse(candidate)
    index = FRONTEND_DIST / "index.html"
    if index.is_file():
        return FileResponse(index)
    raise HTTPException(404, "El frontend no está compilado (corre `npm run build`).")
