# Local database

The application uses SQLite only. Its default database file is `backend/nids.db`; the backend creates it when needed and runs the additive schema migration as FastAPI starts. Existing rows are preserved.

No `.env` file, cloud account, or remote database URL is needed. A `DATABASE_URL` environment variable is used only when it names SQLite (useful for isolated tests). PostgreSQL and other non-SQLite URLs are ignored so this application cannot accidentally write to the remote account configured in an older environment.

## Start and verify

From the repository root, start FastAPI:

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

The frontend's Vite development server proxies `/api/*` to `http://127.0.0.1:8000` by default. If the backend uses another address, set `VITE_API_URL` before starting Vite.

Check the backend at <http://127.0.0.1:8000/api/health>. A working response includes `status: healthy` and a `database` object with `backend: sqlite`, `state: connected`, and the database path. `/api/model` reports the active model contract. A healthy database response does not prove that a physical Laptop B test was captured.

## Schema and backups

`backend/app/db/migrations.py` applies additive schema version 1 before the API accepts requests. It reconciles missing nullable columns and creates missing tables/indexes without deleting records. The standalone initializer is also available:

```powershell
$env:PYTHONPATH = 'backend'
.\backend\.venv\Scripts\python.exe -m app.init_db
```

Stop FastAPI before copying `backend/nids.db` for a backup. Keep capture PCAPs and logs separately; they are not stored inside SQLite.

## Useful read-only checks

Open the database with any SQLite viewer or Python's standard `sqlite3` module. For example:

```sql
SELECT flow_id, predicted_class, confidence, model_version, provenance, created_at
FROM network_events ORDER BY id DESC LIMIT 50;

SELECT flow_id, COUNT(*) FROM network_events
GROUP BY flow_id HAVING COUNT(*) > 1;

SELECT run_id, data FROM verification_runs ORDER BY updated_at DESC LIMIT 10;
```

If `/api/health` reports `schema_mismatch`, restart from the current checkout so startup migration runs, or run the initializer above. API errors sanitize database details and do not return connection strings or SQL parameters.
