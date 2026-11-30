from sqlalchemy import text

from app.db.database import DATABASE_PATH, engine

with engine.connect() as connection:
    result = connection.execute(text("SELECT 1"))
    print(f"SQLite connection successful ({DATABASE_PATH}):", result.scalar_one())
