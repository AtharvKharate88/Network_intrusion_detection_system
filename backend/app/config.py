"""Application configuration for the local SQLite-only NIDS service."""
from dataclasses import dataclass
from pathlib import Path
import os
from sqlalchemy.engine import make_url, URL

BACKEND_DIR = Path(__file__).resolve().parents[1]
SQLITE_PATH = BACKEND_DIR / "nids.db"


@dataclass(frozen=True)
class Settings:
    database_url: URL
    model_version: str

    @classmethod
    def load(cls):
        raw = os.getenv("DATABASE_URL", "").strip()
        url = None
        if raw:
            try:
                candidate = make_url(raw)
                if candidate.get_backend_name() == "sqlite":
                    url = candidate
            except Exception:
                # Ignore stale or remote DATABASE_URL values: this application
                # never connects to a non-SQLite database.
                pass
        if url is None:
            url = URL.create("sqlite", database=str(SQLITE_PATH))

        return cls(url, os.getenv("NIDS_MODEL_VERSION", "v2").strip().lower())


settings = Settings.load()
