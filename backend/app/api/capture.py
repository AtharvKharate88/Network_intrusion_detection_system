"""Local dashboard control for the real packet-to-prediction worker."""
import atexit
import subprocess
import threading
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.demo import ROOT, FLOW_PYTHON, local_control, options

router = APIRouter(prefix="/api/capture", tags=["Live capture"])
lock = threading.RLock()
worker = None
adapter = None
stop_file = None
log_file = ROOT / "runtime" / "live-monitor.log"


@router.get("")
def status(request: Request):
    local_control(request)
    with lock:
        running = worker is not None and worker.poll() is None
        return {"running": running, "stopping": running and stop_file.exists(),
                "interface": adapter, "exit_code": worker.poll() if worker else None,
                "log": log_file.read_text(encoding="utf-8", errors="replace")[-4000:] if log_file.exists() else ""}


class Setup(BaseModel):
    interface: int = Field(ge=1)


@router.post("/start")
def start(setup: Setup, request: Request):
    global worker, adapter, stop_file
    local_control(request)
    with lock:
        if worker is not None and worker.poll() is None:
            return status(request)
        available = options(request)["interfaces"]
        if not any(line.startswith(f"{setup.interface}.") for line in available):
            raise HTTPException(400, "Choose an available capture adapter.")
        if not FLOW_PYTHON.is_file():
            raise HTTPException(503, "Capture environment .venv-flow is missing.")
        log_file.parent.mkdir(parents=True, exist_ok=True)
        stop_file = log_file.parent / f"stop-{uuid4().hex}"
        adapter = setup.interface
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
    local_control(request)
    with lock:
        if worker is not None and worker.poll() is None:
            stop_file.touch()
        return status(request)


@atexit.register
def shutdown():
    if worker is not None and worker.poll() is None:
        stop_file.touch()
