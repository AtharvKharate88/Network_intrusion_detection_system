"""Bounded diagnostics, restricted to the local administrative dashboard."""
from pathlib import Path
import shutil
import subprocess
from fastapi import APIRouter, Request
from app.api.demo import local_control, ROOT, TSHARK, FLOW_PYTHON
from app.db.database import database_health
from app.services.predictor import model_info
router = APIRouter(prefix="/api/diagnostics", tags=["Diagnostics"])

@router.get("")
def diagnostics(request: Request):
    local_control(request)
    interfaces, error = [], None
    try:
        result = subprocess.run([TSHARK, "-D"], capture_output=True, text=True, timeout=8,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        interfaces = result.stdout.strip().splitlines()
        if result.returncode:
            error = "Adapter discovery failed; check Npcap and capture permissions."
    except (OSError, subprocess.TimeoutExpired):
        error = "TShark unavailable or timed out."
    from app.api.capture import status
    return {"backend": "responding", "database": database_health(), "model": model_info(),
            "capture": status(request), "interfaces": interfaces, "capture_error": error,
            "tshark": Path(TSHARK).is_file(), "java": bool(shutil.which("java")),
            "cicflowmeter_built": any((ROOT / "tools/CICFlowMeter-master/target").glob("CICFlowMeterV3-*.jar")),
            "sensor_environment": FLOW_PYTHON.is_file(),
            "physical_verification": "Requires a distinct Laptop B and matching packets on the selected physical adapter"}
