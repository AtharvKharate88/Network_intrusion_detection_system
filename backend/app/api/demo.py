"""Dashboard-controlled HTTP test page and filtered packet observer."""
import atexit
import csv
import ipaddress
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
from collections import deque
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.services.predictor import CLASS_NAMES, FEATURES
from app.api.predict import predict
from app.schemas.prediction import PredictionRequest
from app.db.database import SessionLocal

ROOT = Path(__file__).resolve().parents[3]
CAPTURES = ROOT / "tests/fixtures/captures"
CASES = {path.stem: path for path in sorted(CAPTURES.glob("*.pcapng"))}
FLOW_FIXTURE = ROOT / "tests/fixtures/flows/demo-attack-flows.csv"
PAGE_STYLES = Path(__file__).with_name("demo.css").read_text(encoding="utf-8")
FLOW_GROUPS = {
    "Availability": ("DDoS", "DoS slowloris", "DoS Slowhttptest", "DoS Hulk", "DoS GoldenEye"),
    "Credential attacks": ("FTP-brute force", "SSH-brute force", "Web Attack - Brute Force"),
    "Web attacks": ("Web Attack - XSS", "Web Attack - Sql Injection"),
}
CASE_TITLES = {
    "test-traffic": "Normal traffic",
    "portscan-test": "Port scan trial",
    "portscan-traffic": "Port scan capture",
    "portscan-traffic-v2": "Port scan capture v2",
    "FTP-brute force": "FTP brute force",
    "SSH-brute force": "SSH brute force",
    "Web Attack - Brute Force": "Web login brute force",
    "Web Attack - XSS": "Cross-site scripting (XSS)",
    "Web Attack - Sql Injection": "SQL injection",
    "DoS slowloris": "Slowloris",
    "DoS Slowhttptest": "SlowHTTPTest",
    "DoS Hulk": "Hulk",
    "DoS GoldenEye": "GoldenEye",
}
FLOW_CASES = {}
if FLOW_FIXTURE.is_file():
    with FLOW_FIXTURE.open(encoding="utf-8", newline="") as fixture:
        FLOW_CASES = {f"flow-{index}": row for index, row in enumerate(csv.DictReader(fixture), 1)}
TSHARK = shutil.which("tshark") or str(Path(os.environ.get("ProgramFiles", "")) / "Wireshark/tshark.exe")
FLOW_PYTHON = ROOT / ".venv-flow/Scripts/python.exe"
DASHBOARD_ORIGINS = [
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1")
    for port in (5173, 5174)
]
router = APIRouter(prefix="/api/demo")
lock = threading.RLock()
busy = threading.Lock()
rows = deque(maxlen=50)
server = capture = None
packets = 0


def local_control(request: Request):
    host = request.headers.get("host", "").split(":")[0]
    origin = request.headers.get("origin")
    if host not in ("localhost", "127.0.0.1") or (origin is not None and origin not in DASHBOARD_ORIGINS):
        raise HTTPException(403, "Open the dashboard on A using localhost.")


def addresses():
    return sorted({ip for ip in socket.gethostbyname_ex(socket.gethostname())[2]
                   if ipaddress.ip_address(ip).is_private and not ip.startswith("169.254.")} | {"127.0.0.1"})


class DemoPage(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="text/plain"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path != "/":
            return self.reply(404, "Unknown page")
        self.page()

    def page(self, result=""):
        def case_button(key, title):
            return (
                f'<button class="case" name="case" value="{escape(key)}">'
                f'<span>{escape(title)}</span><span aria-hidden="true">→</span></button>'
            )

        packet_buttons = "".join(
            case_button(key, f"Replay {CASE_TITLES.get(key, key)}") for key in CASES
        )
        flow_groups = {name: [] for name in (*FLOW_GROUPS, "Other recorded attacks")}
        for key, row in FLOW_CASES.items():
            label = row["sample_label"]
            group = next((name for name, labels in FLOW_GROUPS.items() if label in labels), "Other recorded attacks")
            flow_groups[group].append(case_button(key, CASE_TITLES.get(label, label)))
        flow_cards = "".join(
            f'<section class="flow-card"><h3>{escape(group)}</h3><div class="case-list">'
            f'{"".join(buttons)}</div></section>'
            for group, buttons in flow_groups.items() if buttons
        )
        supported = "".join(
            f'<li>{escape(name)}</li>' for name in CLASS_NAMES if name != "Normal"
        )
        message = (
            f'<aside class="result" role="status"><h2>Latest result</h2><p>{escape(result)}</p></aside>'
            if result else ""
        )
        self.reply(200, f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>NIDS Network Lab</title>
  <style>{PAGE_STYLES}</style>
</head>
<body>
  <main class="shell">
    <header class="hero">
      <p class="eyebrow"><span aria-hidden="true"></span>Laptop B · NIDS demo</p>
      <h1>Network detection lab</h1>
      <p>Verify the live connection to laptop A, replay saved packets, or see how the model classifies a recorded attack flow.</p>
    </header>
    {message}
    <form method="post">
      <div class="overview">
        <section class="panel live">
          <h2>Live HTTP</h2>
          <p>Send one HTTP request to A and watch the live packet count on its dashboard.</p>
          {case_button("http", "Test live HTTP")}
        </section>
        <section class="panel packets">
          <h2>Recorded packets</h2>
          <p>Run A’s behavioral detector against a saved packet capture.</p>
          <div class="packet-grid">{packet_buttons}</div>
        </section>
      </div>
      <section class="panel flows">
        <h2>Recorded flows</h2>
        <p>Compare the recording’s dataset label with A’s model prediction and confidence.</p>
        <div class="flow-grid">{flow_cards or '<p>No recorded flow samples are installed.</p>'}</div>
      </section>
    </form>
    <details class="model">
      <summary>Attack classes in A’s model</summary>
      <ul>{supported}</ul>
    </details>
  </main>
</body>
</html>""", "text/html")

    def do_POST(self):
        if self.path != "/" or self.headers.get("Origin") != f"http://{self.server.server_address[0]}:{self.server.server_port}":
            return self.reply(403, "Open the test page on A to run a case.")
        size = self.headers.get("Content-Length", "")
        if not size.isdecimal() or not 0 < int(size) <= 128:
            return self.reply(400, "Invalid form")
        case = parse_qs(self.rfile.read(int(size)).decode("ascii", "replace")).get("case", [""])[0]
        if case != "http" and case not in CASES and case not in FLOW_CASES:
            return self.reply(400, "Unknown test")
        if not busy.acquire(False):
            return self.reply(409, "Another test is running.")
        try:
            label = case
            if case == "http":
                result = "HTTP request received"
            elif case in FLOW_CASES:
                row = FLOW_CASES[case]
                label = row["sample_label"]
                if any(feature not in row for feature in FEATURES):
                    result = f"{label} sample requires the bundled v2 model."
                else:
                    payload = {feature: float(row[feature]) for feature in FEATURES}
                    payload["flow_id"] = f"dataset-{case}-{uuid4().hex}"
                    with SessionLocal() as db:
                        prediction = predict(PredictionRequest(**payload), db).model_dump()
                    result = (
                        f"{label} sample. Model predicted {prediction['predicted_class']} "
                        f"({prediction['confidence']:.1%} confidence)."
                    )
            else:
                run = subprocess.run([str(FLOW_PYTHON if FLOW_PYTHON.exists() else sys.executable), "-c",
                    "import json,sys; from tools.scan_detector import PortScanDetector; print(json.dumps(PortScanDetector().process_pcap(sys.argv[1])))",
                    str(CASES[case])], cwd=ROOT, capture_output=True, text=True, timeout=30, check=True)
                alerts = json.loads(run.stdout)
                result = ", ".join(f"{a['type']} ({a['distinct_ports']} ports)" for a in alerts) or "No behavioral alert"
        except (ValueError, OSError, RuntimeError, subprocess.SubprocessError):
            result = "The detector could not process this sample."
        finally:
            busy.release()
        with lock:
            if self.server is server:
                rows.appendleft(dict(client=self.client_address[0], case=case, label=label, result=result))
        self.page(result)


def observe(proc):
    global packets
    for line in proc.stdout:
        if line.strip().isdigit():
            with lock:
                if proc is capture:
                    packets += 1


@router.get("/options")
def options(request: Request):
    local_control(request)
    try:
        output = subprocess.check_output([TSHARK, "-D"], text=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, "TShark could not list interfaces. Check Wireshark and Npcap.") from exc
    return dict(addresses=addresses(), interfaces=[s for s in output.splitlines() if s.partition(".")[0].isdigit()])


@router.get("")
def status(request: Request):
    local_control(request)
    with lock:
        return dict(url=f"http://{server.server_address[0]}:{server.server_port}/" if server else None,
                    capturing=capture is not None and capture.poll() is None, packets=packets, results=list(rows))


class Setup(BaseModel):
    address: str
    interface: int


@router.post("/start")
def start(setup: Setup, request: Request):
    global server, capture, packets
    local_control(request)
    if setup.address not in addresses() or setup.interface < 1:
        raise HTTPException(400, "Select a local address and capture adapter.")
    with lock:
        if server:
            return status(request)
        try:
            site = ThreadingHTTPServer((setup.address, 0), DemoPage)
            try:
                proc = subprocess.Popen([TSHARK, "-n", "-l", "-i", str(setup.interface), "-f",
                    f"host {setup.address} and tcp port {site.server_port}", "-T", "fields", "-e", "frame.number"],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            except OSError:
                site.server_close()
                raise
        except OSError as exc:
            raise HTTPException(503, f"Could not start the demo: {exc}") from exc
        server, capture, packets = site, proc, 0
        rows.clear()
        threading.Thread(target=site.serve_forever, daemon=True).start()
        threading.Thread(target=observe, args=(proc,), daemon=True).start()
        return status(request)


@atexit.register
def shutdown():
    global server, capture
    with lock:
        if server:
            server.shutdown()
            server.server_close()
            server = None
        if capture:
            capture.terminate()
            capture.wait(timeout=5)
            capture = None


@router.post("/stop")
def stop(request: Request):
    local_control(request)
    shutdown()
    return status(request)
