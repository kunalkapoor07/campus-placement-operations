"""Runtime configuration. Every secret comes from the environment."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    environment: Literal["local", "test", "production"] = "local"
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://placement:placement@localhost:5432/placement"
    )
    # "demo" pins "now" to the seeded reference time so the public demo never goes stale.
    # "live" uses the wall clock.
    clock_mode: Literal["demo", "live"] = "demo"
    session_ttl_hours: int = 12
    static_dir: Path | None = None
    git_commit: str = Field(
        default="unknown", validation_alias=AliasChoices("VERCEL_GIT_COMMIT_SHA", "GIT_COMMIT")
    )

    # Optional staff accounts, created by `python -m app.cli staff`. Left unset on the public demo.
    staff_coordinator_username: str | None = None
    staff_coordinator_password: SecretStr | None = None
    staff_reviewer_username: str | None = None
    staff_reviewer_password: SecretStr | None = None

    @field_validator("database_url", mode="after")
    @classmethod
    def use_psycopg3(cls, value: SecretStr) -> SecretStr:
        """Hosted providers hand out postgres:// URLs; SQLAlchemy needs the driver name."""
        url = value.get_secret_value()
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return SecretStr("postgresql+psycopg://" + url.removeprefix(prefix))
        return value

    @property
    def cookie_secure(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
