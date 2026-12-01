"""Versioned additive SQLite migration; existing records are preserved."""
from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateColumn
VERSION = 1

def upgrade(engine, metadata):
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE IF NOT EXISTS nids_schema_version (version INTEGER PRIMARY KEY)"))
        current = connection.scalar(text("SELECT MAX(version) FROM nids_schema_version")) or 0
        if current > VERSION:
            raise RuntimeError("Database schema is newer than this application.")
        # Reconcile the additive schema even when an interrupted deployment wrote
        # the version marker early. Existing rows and non-null data are preserved.
        metadata.create_all(connection)
        for table in metadata.sorted_tables:
            existing = {c["name"] for c in inspect(connection).get_columns(table.name)}
            for column in table.columns:
                if column.name not in existing:
                    if not column.nullable:
                        raise RuntimeError("Migration requires a nullable additive column.")
                    ddl = str(CreateColumn(column).compile(dialect=engine.dialect))
                    connection.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN {ddl}'))
            for index in table.indexes:
                index.create(connection, checkfirst=True)
        if current < VERSION:
            connection.execute(text("INSERT INTO nids_schema_version (version) VALUES (:version)"), {"version": VERSION})
