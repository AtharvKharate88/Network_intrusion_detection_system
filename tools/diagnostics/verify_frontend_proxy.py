"""Smoke-test the Vite /api proxy against an isolated SQLite FastAPI process."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / "backend" / ".venv" / "Scripts" / "python.exe"
VITE = ROOT / "frontend" / "node_modules" / "vite" / "bin" / "vite.js"


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def get_json(url):
    with urlopen(url, timeout=3) as response:
        return json.loads(response.read().decode("utf-8"))


def wait_for(url, process, label):
    deadline = time.monotonic() + 25
    last_error = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{label} exited early with code {process.returncode}")
        try:
            return get_json(url)
        except (OSError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
            time.sleep(0.25)
    raise RuntimeError(f"{label} did not become ready: {last_error}")


def main():
    backend_port, frontend_port = free_port(), free_port()
    base_env = os.environ.copy()
    base_env["PYTHONPATH"] = str(ROOT / "backend")
    base_env["DATABASE_URL"] = "sqlite://"
    base_env["NIDS_MODEL_VERSION"] = "v2"
    backend_log = tempfile.TemporaryFile()
    frontend_log = tempfile.TemporaryFile()
    backend = frontend = None
    try:
        backend = subprocess.Popen(
            [str(PYTHON), "-m", "uvicorn", "app.main:app", "--app-dir", "backend",
             "--host", "127.0.0.1", "--port", str(backend_port)],
            cwd=ROOT, env=base_env, stdout=backend_log, stderr=backend_log,
        )
        health = wait_for(f"http://127.0.0.1:{backend_port}/api/health", backend, "FastAPI")
        if health.get("database", {}).get("backend") != "sqlite":
            raise RuntimeError(f"FastAPI did not select SQLite: {health}")

        frontend_env = base_env.copy()
        frontend_env["NIDS_API_PROXY_TARGET"] = f"http://127.0.0.1:{backend_port}"
        frontend = subprocess.Popen(
            ["node", str(VITE), "--host", "127.0.0.1", "--port", str(frontend_port), "--strictPort"],
            cwd=ROOT / "frontend", env=frontend_env, stdout=frontend_log, stderr=frontend_log,
        )
        proxy_base = f"http://127.0.0.1:{frontend_port}"
        proxied_health = wait_for(f"{proxy_base}/api/health", frontend, "Vite proxy")
        model = get_json(f"{proxy_base}/api/model")
        live = get_json(f"{proxy_base}/api/events/live")
        with urlopen(proxy_base, timeout=3) as response:
            page = response.read().decode("utf-8")
        if proxied_health.get("database", {}).get("backend") != "sqlite":
            raise RuntimeError("Vite /api proxy did not return the SQLite backend health.")
        if model.get("class_count") != 12 or model.get("feature_count") != 36:
            raise RuntimeError(f"Unexpected active model contract: {model}")
        if not isinstance(live.get("events"), list):
            raise RuntimeError("Live feed endpoint did not return an events list.")
        if "NIDS Dashboard" not in page:
            raise RuntimeError("Vite did not serve the dashboard document.")
        print("Vite /api proxy -> FastAPI -> SQLite: OK")
        print(f"Health: {proxied_health['status']} · {proxied_health['database']['backend']}")
        print(f"Model contract: {model['feature_count']} features · {model['class_count']} classes")
        print(f"Live feed shape: {len(live['events'])} current event rows")
    finally:
        for process in (frontend, backend):
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
        backend_log.close()
        frontend_log.close()


if __name__ == "__main__":
    main()
