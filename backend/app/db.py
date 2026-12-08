from collections.abc import AsyncIterator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from .config import get_settings

# asyncpg no entiende estos parámetros de la URL de Neon.
_DROP_PARAMS = {"sslmode", "channel_binding"}


def normalize_database_url(url: str) -> tuple[str, dict]:
    """Convierte una URL de Postgres (p. ej. de Neon) a una URL + connect_args para asyncpg."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]

    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    connect_args: dict = {}
    sslmode = query.get("sslmode")
    if sslmode and sslmode != "disable":
        connect_args["ssl"] = "require"
    query = {k: v for k, v in query.items() if k not in _DROP_PARAMS}
    if "-pooler" in (parts.hostname or ""):
        # PgBouncer en modo transacción no soporta prepared statements cacheados.
        connect_args["statement_cache_size"] = 0
    url = urlunsplit(parts._replace(query=urlencode(query)))
    return url, connect_args


class Base(DeclarativeBase):
    pass


_url, _connect_args = normalize_database_url(get_settings().database_url)
engine = create_async_engine(_url, connect_args=_connect_args, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def create_all() -> None:
    from . import models  # noqa: F401  (registra las tablas)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
