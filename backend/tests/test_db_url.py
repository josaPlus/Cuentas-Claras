from app.db import normalize_database_url


def test_neon_url_pooler():
    url, args = normalize_database_url(
        "postgresql://u:p@ep-x-pooler.us-east-2.aws.neon.tech/db?sslmode=require&channel_binding=require"
    )
    assert url == "postgresql+asyncpg://u:p@ep-x-pooler.us-east-2.aws.neon.tech/db"
    assert args == {"ssl": "require", "statement_cache_size": 0}


def test_local_url():
    url, args = normalize_database_url("postgresql+asyncpg://u:p@localhost:5432/db")
    assert url == "postgresql+asyncpg://u:p@localhost:5432/db"
    assert args == {}
