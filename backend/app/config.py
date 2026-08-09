"""Process-level configuration.

Deliberately tiny: only things that must be known *before* the database is open
live here. Everything else (timezone, reminder times, notification channel, …)
is household configuration and lives in the `settings` table, editable from the
admin UI — so a user never has to edit a compose file to change how the app
behaves.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PAWGRESS_", extra="ignore")

    #: Directory holding the SQLite database. Mounted as a volume in Docker.
    data_dir: Path = Path("/data")
    port: int = 8080
    log_level: str = "INFO"

    #: Overrides the SQLite path entirely. Mostly useful for tests.
    database_url: str | None = None

    #: Extra origins allowed by CORS. The SPA is served same-origin in
    #: production, so this is only needed when running Vite's dev server.
    dev_cors_origins: list[str] = []

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite+pysqlite:///{self.data_dir / 'pawgress.db'}"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"


@lru_cache
def get_config() -> AppConfig:
    return AppConfig()
