"""SQLite engine, schema checks and sanitized local database errors."""
from pathlib import Path
import time
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool
from app.config import settings, SQLITE_PATH
DATABASE_URL = settings.database_url
DATABASE_PATH = Path(DATABASE_URL.database).resolve() if DATABASE_URL.database not in (None, "", ":memory:") else SQLITE_PATH
options = {"pool_pre_ping": True, "hide_parameters": True,
           "connect_args": {"check_same_thread": False, "timeout": 10}}
if DATABASE_URL.database in (None, "", ":memory:"):
    options["poolclass"] = StaticPool
engine = create_engine(DATABASE_URL, **options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

def database_error(exc):
    original = getattr(exc, "orig", exc)
    code = getattr(original, "sqlstate", None)
    message = str(original).lower()
    if code in ("42P01", "42703") or "no such table" in message or "no such column" in message:
        return {"state": "schema_mismatch", "message": "Run the SQLite schema initializer from the backend folder."}
    return {"state": "temporarily_unavailable", "message": "The local SQLite database could not be opened. Check that the backend folder is writable."}

def database_health():
    for attempt in range(2):
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
                inspector = inspect(connection)
                for table in Base.metadata.sorted_tables:
                    if not inspector.has_table(table.name):
                        return {"state": "schema_mismatch", "message": "Run python -m app.init_db."}
                    columns = {c["name"] for c in inspector.get_columns(table.name)}
                    if set(table.columns.keys()) - columns:
                        return {"state": "schema_mismatch", "message": "Run python -m app.init_db."}
            return {"state": "connected", "backend": "sqlite",
                    "path": str(DATABASE_PATH) if DATABASE_URL.database not in (None, "", ":memory:") else ":memory:"}
        except Exception as exc:
            result = database_error(exc)
            if result["state"] != "temporarily_unavailable" or attempt:
                return result
            time.sleep(.1)

def initialize_database(base):
    from app.db.migrations import upgrade
    upgrade(engine, base.metadata)
