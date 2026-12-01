import os
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PYTHON = BACKEND / ".venv" / "Scripts" / "python.exe"


class SqliteConfigTests(unittest.TestCase):
    def test_remote_database_url_never_selects_non_sqlite(self):
        env = os.environ.copy()
        env["DATABASE_URL"] = "postgresql+psycopg://user:pass@example.invalid/nids"
        env["PYTHONPATH"] = str(BACKEND)
        code = "from app.config import settings; print(settings.database_url.get_backend_name()); print(settings.database_url.database)"
        result = subprocess.run(
            [str(PYTHON), "-c", code], cwd=ROOT, env=env,
            capture_output=True, text=True, timeout=15, check=True,
        )
        self.assertEqual(result.stdout.splitlines()[0], "sqlite")
        self.assertTrue(result.stdout.splitlines()[1].replace("\\", "/").endswith("backend/nids.db"))


if __name__ == "__main__":
    unittest.main()
