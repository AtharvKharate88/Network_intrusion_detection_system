from pathlib import Path
import os

from sqlalchemy import URL, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[2]
DATABASE_PATH = BACKEND_DIR / "nids.db"
configured_url = os.getenv("DATABASE_URL", "").strip()
# A local SQLite URL can be supplied by isolated test runs. Remote URLs are
# deliberately ignored: this application stores data in SQLite only.
DATABASE_URL = (
    configured_url
    if configured_url.lower().startswith("sqlite:")
    else URL.create("sqlite", database=str(DATABASE_PATH))
)
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


def initialize_database(base):
    """Create the application schema in the local SQLite database."""
    base.metadata.create_all(bind=engine)


class Base(DeclarativeBase):
    pass
