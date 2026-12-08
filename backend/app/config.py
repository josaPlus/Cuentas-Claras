from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/cuentas_claras"

    pey_api_base: str = "https://api.pey.mx"
    pey_api_key: str = ""
    pey_webhook_secret: str = ""
    pey_bank_account_id: str | None = None
    # Solo para desarrollo local: no llama a Pey y habilita el simulador de pagos.
    pey_dry_run: bool = False

    demo_mode: bool = True
    restaurant_name: str = "Taquería La Fuente"

    admin_email: str = "caja@cuentasclaras.mx"
    admin_password: str = "cambia-esto"
    admin_name: str = "Caja"

    jwt_secret: str = "dev-secret-cambia-esto"
    jwt_hours: int = 12
    hold_seconds: int = Field(default=600, ge=360)
    grace_seconds: int = 60
    public_base_url: str = "http://localhost:5173"

    @field_validator("pey_bank_account_id", mode="before")
    @classmethod
    def _empty_to_none(cls, v):
        return v or None

    @property
    def secure_cookies(self) -> bool:
        return self.public_base_url.startswith("https://")


@lru_cache
def get_settings() -> Settings:
    return Settings()
