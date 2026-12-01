"""Local dashboard control for the real packet-to-prediction worker."""
import atexit
import json
import time
import subprocess
import threading
import os
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.demo import ROOT, FLOW_PYTHON, local_control, options

router = APIRouter(prefix="/api/capture", tags=["Live capture"])
lock = threading.RLock()
worker = None
started_at = 0
adapter = None
stop_file = None
stop_requested_at = None
STOP_DRAIN_TIMEOUT = 45
log_file = ROOT / "runtime" / "live-monitor.log"


def _force_stop_after_deadline(process, marker):
    """Bound graceful drain time; terminate only this capture worker and its children."""
    while process.poll() is None:
        with lock:
            if worker is not process or stop_file != marker or not marker.exists():
                return
            elapsed = time.monotonic() - (stop_requested_at or time.monotonic())
        if elapsed >= STOP_DRAIN_TIMEOUT:
            if os.name == "nt":
                try:
                    killed = subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                             capture_output=True, check=False, timeout=10)
                    if killed.returncode == 0:
                        return
                except (OSError, subprocess.TimeoutExpired):
                    pass
                if process.poll() is None:
                    process.kill()
            else:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
            return
        time.sleep(1)


@router.get("")
def status(request: Request):
    local_control(request)
    with lock:
        running = worker is not None and worker.poll() is None
        folders = sorted((ROOT / "runtime/live").glob("live-*"), key=lambda p:p.stat().st_mtime)
        folders = [p for p in folders if p.stat().st_mtime >= started_at] if worker else []
        reports = []
        for path in (list(folders[-1].glob("*.done.json"))+list(folders[-1].glob("*.error.json")) if folders else []):
            if path.name.endswith(".error.json") and path.with_name(path.name.replace(".error.json", ".done.json")).exists():
                continue
            try:
                reports.append(json.loads(path.read_text()))
            except (OSError, ValueError):
                pass
        return {"state": "DRAINING" if running and stop_file.exists() else "DEGRADED" if running and any(r.get("state") in ("failed", "retry_pending") for r in reports) else "CAPTURING" if running and any(r.get("packet_count",0) > 0 for r in reports) else "STARTING" if running else "FAILED" if worker and worker.poll() else "STOPPED",
                "windows": reports, "persisted_predictions": sum(r.get("persisted_predictions",0) for r in reports),
                "pending_windows": sum(r.get("state") in ("failed","retry_pending") for r in reports),
                "running": running, "stopping": running and stop_file.exists(),
                "interface": adapter, "worker_pid": worker.pid if worker else None,
                "exit_code": worker.poll() if worker else None,
                "log": log_file.read_text(encoding="utf-8", errors="replace")[-4000:] if log_file.exists() else ""}


class Setup(BaseModel):
    interface: int = Field(ge=1)


@router.post("/start")
def start(setup: Setup, request: Request):
    global worker, adapter, stop_file, started_at, stop_requested_at
    local_control(request)
    with lock:
        if worker is not None and worker.poll() is None:
            return status(request)
        if stop_file is not None:
            stop_file.unlink(missing_ok=True)
        stop_requested_at = None
        available = options(request)["interfaces"]
        selected = next((line for line in available if line.startswith(f"{setup.interface}.")), None)
        if selected is None:
            raise HTTPException(400, "Choose an available capture adapter.")
        if not FLOW_PYTHON.is_file():
            raise HTTPException(503, "Capture environment .venv-flow is missing.")
        log_file.parent.mkdir(parents=True, exist_ok=True)
        stop_file = log_file.parent / f"stop-{uuid4().hex}"
        started_at = time.time()
        adapter = selected.split(". ", 1)[1].split(" (", 1)[0]
        # Connect to the API instance serving this dashboard, including its port.
        port = request.url.port or 80
        with log_file.open("w", encoding="utf-8") as output:
            worker = subprocess.Popen(
                [str(FLOW_PYTHON), "-u", str(ROOT / "tools/live_monitor.py"),
                 "--interface", str(adapter), "--api-url", f"http://127.0.0.1:{port}/api/predict",
                 "--stop-file", str(stop_file)], cwd=ROOT, stdout=output, stderr=output,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return status(request)


@router.post("/stop")
def stop(request: Request):
    global stop_requested_at
    local_control(request)
    with lock:
        if worker is not None and worker.poll() is None:
            stop_file.touch()
            if stop_requested_at is None:
                stop_requested_at = time.monotonic()
                threading.Thread(target=_force_stop_after_deadline,
                                 args=(worker, stop_file), daemon=True).start()
        return status(request)


@atexit.register
def shutdown():
    if worker is not None and worker.poll() is None:
        stop_file.touch()


from fastapi import Depends
from app.api.events import get_db
from app.db.models import CaptureWindow
from sqlalchemy.orm import Session
class WindowReport(BaseModel):
    window_id: str = Field(min_length=1, max_length=150)
    data: dict

@router.post("/windows")
def store_window(body: WindowReport, request: Request, db: Session = Depends(get_db)):
    local_control(request)
    db.merge(CaptureWindow(window_id=body.window_id, data=body.data))
    db.commit()
    return {"window_id": body.window_id}
