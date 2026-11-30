"""Capture or process PCAP traffic, extract CICFlowMeter flows, and predict them."""

import argparse
import csv
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime, timezone

import requests
from scapy.utils import RawPcapReader, RawPcapWriter
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
FLOWMETER_DIR = ROOT / "tools" / "CICFlowMeter-master"
DEFAULT_OUTPUT_DIR = ROOT / "runtime" / "captures"
sys.path.insert(0, str(ROOT))
from tools.flow_adapter import adapt_flow
from tools.scan_detector import PortScanDetector
from tools.context_assessment import assess_scan


def find_tshark(explicit_path: str | None) -> str:
    candidates = []
    if explicit_path:
        candidates.append(Path(explicit_path))
    candidates.extend(
        [
            Path(shutil.which("tshark") or ""),
            Path(os.environ.get("ProgramFiles", "")) / "Wireshark" / "tshark.exe",
            Path(os.environ.get("ProgramFiles(x86)", "")) / "Wireshark" / "tshark.exe",
        ]
    )
    for candidate in candidates:
        if str(candidate) and candidate.is_file():
            return str(candidate)
    raise FileNotFoundError(
        "TShark was not found. Install Wireshark with TShark, add its folder "
        "to PATH, or pass --tshark C:\\path\\to\\tshark.exe."
    )


def capture_pcap(
    tshark: str,
    interface: str,
    duration: int,
    output: Path,
    capture_filter: str | None = None,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        tshark,
        "-i",
        interface,
        "-a",
        f"duration:{duration}",
        "-w",
        str(output),
    ]
    if capture_filter:
        command[3:3] = ["-f", capture_filter]
    print(f"Starting TShark capture on interface {interface} for {duration}s...")
    result = subprocess.run(command, check=False)
    if result.returncode != 0:
        raise RuntimeError(
            f"TShark failed with exit code {result.returncode}. "
            "Try an elevated PowerShell window and verify the interface."
        )
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError(f"TShark did not create a usable capture: {output}")


def normalize_pcap(pcap: Path, output_dir: Path, tshark: str | None) -> Path:
    if pcap.suffix.lower() == ".pcap":
        return pcap
    tshark_path = find_tshark(tshark)
    normalized = output_dir / f"{pcap.stem}-cicflowmeter.pcap"
    print(f"Converting {pcap.name} to classic PCAP format...")
    result = subprocess.run(
        [
            tshark_path,
            "-r",
            str(pcap),
            "-F",
            "pcap",
            "-w",
            str(normalized),
        ],
        check=False,
    )
    if result.returncode != 0 or not normalized.is_file():
        raise RuntimeError("TShark could not convert the capture to PCAP format.")
    return normalized


def ethernet_input(pcap: Path, output_dir: Path) -> Path:
    """Adapt loopback captures for CICFlowMeter's Ethernet packet reader."""
    with RawPcapReader(str(pcap)) as reader:
        if reader.linktype == 1:
            return pcap
        if reader.linktype not in (0, 108):
            raise ValueError(f"Unsupported capture link type {reader.linktype}")

        output = output_dir / pcap.with_suffix(".ethernet.pcap").name
        with RawPcapWriter(str(output), linktype=1, nano=reader.nano) as writer:
            writer.write_header(None)
            for packet, stamp in reader:
                family = packet[4] >> 4 if len(packet) > 4 else 0
                if family not in (4, 6):
                    continue
                ethertype = b"\x08\x00" if family == 4 else b"\x86\xdd"
                frame = bytes(12) + ethertype + packet[4:]
                writer.write_packet(
                    frame, sec=stamp.sec, usec=stamp.usec, wirelen=stamp.wirelen + 10
                )
    return output


def build_flowmeter(flowmeter_dir: Path) -> Path:
    target_dir = flowmeter_dir / "target"
    jars = sorted(target_dir.glob("CICFlowMeterV3-*.jar"))
    bundled_jar = next(
        (
            path
            for path in flowmeter_dir.glob("jnetpcap/win/*/jnetpcap.jar")
            if "1.4" in path.parent.name
        ),
        None,
    )
    if bundled_jar is None:
        raise FileNotFoundError(
            "Bundled Windows jNetPcap 1.4 JAR was not found."
        )
    import hashlib

    digest = hashlib.sha256()
    build_inputs = sorted(
        path for path in (flowmeter_dir / "src").rglob("*")
        if path.is_file()
    )
    build_inputs.extend([flowmeter_dir / "pom.xml", bundled_jar])

    for path in build_inputs:
        digest.update(
            path.relative_to(flowmeter_dir).as_posix().encode("utf-8")
        )
        digest.update(path.read_bytes())

    fingerprint = "1.4:" + digest.hexdigest()
    marker = target_dir / ".nids-jnetpcap-version"

    if jars and marker.is_file():
        if marker.read_text(encoding="utf-8").strip() == fingerprint:
            return jars[-1]
    mvn = shutil.which("mvn")
    if not mvn:
        raise FileNotFoundError(
            "CICFlowMeter is not built and Maven was not found. Install Maven "
            "or build the bundled project with Java 8 before running capture."
        )
    print("Building CICFlowMeter with Maven...")
    subprocess.run(
        [
            mvn,
            "install:install-file",
            f"-Dfile={bundled_jar}",
            "-DgroupId=org.jnetpcap",
            "-DartifactId=jnetpcap",
            "-Dversion=1.4.1",
            "-Dpackaging=jar",
        ],
        cwd=flowmeter_dir,
        check=True,
    )
    subprocess.run(
        [mvn, "-q", "-DskipTests", "clean", "package"],
        cwd=flowmeter_dir,
        check=True,
    )
    jars = sorted(target_dir.glob("CICFlowMeterV3-*.jar"))
    if not jars:
        raise RuntimeError("Maven completed but no CICFlowMeter executable JAR was produced.")
    marker.write_text(fingerprint, encoding="utf-8")
    return jars[-1]


def extract_flows(
    pcap: Path,
    output_dir: Path,
    flowmeter_dir: Path,
    tshark: str | None,
    heap: str,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    pcap = ethernet_input(normalize_pcap(pcap, output_dir, tshark), output_dir)
    jar = build_flowmeter(flowmeter_dir)
    native_candidates = sorted(flowmeter_dir.glob("jnetpcap/win/*"))
    native_dir = next(
        (path for path in native_candidates if "1.4" in path.name),
        native_candidates[-1] if native_candidates else None,
    )
    if native_dir is None or not (native_dir / "jnetpcap.dll").is_file():
        raise FileNotFoundError("Bundled Windows jNetPcap native library was not found.")
    print(f"Extracting flows from {pcap.name} with CICFlowMeter...")
    subprocess.run(
        [
            "java",
            f"-Xmx{heap}",
            f"-Djava.library.path={native_dir.resolve()}",
            "-cp",
            str(jar.resolve()),
            "cic.cs.unb.ca.ifm.Cmd",
            str(pcap.resolve()),
            str(output_dir.resolve()),
        ],
        cwd=flowmeter_dir,
        check=True,
    )
    flow_csv = output_dir / f"{pcap.name}_Flow.csv"
    if not flow_csv.is_file():
        raise RuntimeError(f"CICFlowMeter did not create the expected CSV: {flow_csv}")
    return flow_csv


def fetch_model_contract(api_url: str) -> dict:
    endpoint = api_url.rstrip("/").rsplit("/", 1)[0] + "/model"
    response = requests.get(endpoint, timeout=15)
    response.raise_for_status()
    contract = response.json()
    features = contract["features"]
    classes = contract["class_names"]
    for names, count in ((features, contract["feature_count"]),
                         (classes, contract["class_count"])):
        if (not isinstance(names, list) or not names
                or not all(isinstance(n, str) and n for n in names)
                or len(names) != count or len(set(names)) != count):
            raise RuntimeError("Invalid active model contract.")
    if "Normal" not in classes or contract["time_unit"] != "microseconds":
        raise RuntimeError("Unsupported model class or time-unit contract.")
    print(f"Active model: {contract['model_version']} | "
          f"{len(features)} features | {len(classes)} classes")
    return contract


def submit_prediction(session, api_url, payload):
    """Retry transient failures with the same flow identity."""
    for attempt in range(2):
        try:
            response = session.post(api_url, json=payload, timeout=(5, 30))
            if response.status_code not in (502, 503, 504) or attempt == 1:
                response.raise_for_status()
                return response
        except (requests.Timeout, requests.ConnectionError):
            if attempt == 1:
                raise
        time.sleep(0.5)


def send_predictions(flow_csv: Path, api_url: str, predictions=None) -> None:
    contract = fetch_model_contract(api_url)
    features = contract["features"]
    print(f"Sending extracted flows to {api_url}...")
    succeeded = 0
    failed = 0
    run_id = uuid4().hex
    journal = flow_csv.with_name(flow_csv.name + f".{run_id}.failed.jsonl")
    def failure(index, payload, exc):
        nonlocal failed
        failed += 1
        with journal.open("a", encoding="utf-8") as log:
            log.write(json.dumps(dict(row=index, payload=payload, error=str(exc), model_version=contract["model_version"])) + "\n")

    def flush(session, batch):
        nonlocal succeeded
        if not batch:
            return
        try:
            results = submit_prediction(session, api_url.rstrip("/") + "/batch", {"flows": [p for _, p in batch]}).json()
            if not isinstance(results, list) or len(results) != len(batch) or any(r.get("flow_id") != p["flow_id"] or r.get("predicted_class") not in contract["class_names"] for (_, p), r in zip(batch, results)):
                raise RuntimeError("Unexpected batch response")
        except (ValueError, RuntimeError, requests.RequestException) as exc:
            for index, payload in batch:
                failure(index, payload, exc)
            raise RuntimeError("Batch submission failed; original CSV retained") from exc
        for (_, payload), result in zip(batch, results):
            if predictions is not None:
                predictions.append({**{k: payload[k] for k in ("flow_id", "source_ip", "destination_ip", "source_port", "destination_port")}, "predicted_class": result["predicted_class"], "confidence": result["confidence"], "model_version": contract["model_version"]})
        succeeded += len(batch)
        print(f"[OK] Submitted {len(batch)} flows; total {succeeded}")
        batch.clear()

    with requests.Session() as session, flow_csv.open(newline="", encoding="utf-8-sig") as file:
        batch = []
        for index, row in enumerate(csv.DictReader(file), start=1):
            try:
                payload = dict(flow_id=f"capture-{run_id}-{index:04d}",
                    source_ip=row.get("src_ip") or row.get("Src IP"),
                    destination_ip=row.get("dst_ip") or row.get("Dst IP"),
                    source_port=_optional_int(row.get("src_port") or row.get("Src Port")),
                    destination_port=_optional_int(row.get("dst_port") or row.get("Dst Port")),
                    **adapt_flow(row, features, time_unit="microseconds"))
            except (ValueError, RuntimeError) as exc:
                failure(index, None, exc)
                continue
            batch.append((index, payload))
            if len(batch) >= 64:
                flush(session, batch)
        flush(session, batch)
    print(f"Completed: {succeeded} succeeded, {failed} failed.")
    if failed:
        raise RuntimeError(f"{failed} flow submissions failed; inspect the retained CSV.")


def _optional_int(value: str | None) -> int | None:
    return int(float(value)) if value not in (None, "") else None


def build_capture_filter(
    explicit_filter: str | None,
    client_ip: str | None,
    server_ip: str | None,
    server_port: int | None,
) -> str | None:
    if explicit_filter and any((client_ip, server_ip, server_port)):
        raise ValueError(
            "Use either --capture-filter or the client/server filter options, not both."
        )
    if explicit_filter:
        return explicit_filter
    if not any((client_ip, server_ip, server_port)):
        return None
    if not client_ip or not server_ip:
        raise ValueError(
            "--client-ip and --server-ip are both required when building a traffic filter."
        )
    expression = f"host {client_ip} and host {server_ip}"
    if server_port is not None:
        expression += f" and tcp port {server_port}"
    return expression


def process_capture(
    pcap: Path,
    output_dir: Path,
    flowmeter_dir: Path,
    tshark: str | None,
    heap: str,
    api_url: str,
    no_send: bool,
    predictions=None,
) -> None:
    flow_csv = extract_flows(pcap, output_dir, flowmeter_dir, tshark, heap)
    print(f"Flow CSV: {flow_csv}")
    if not no_send:
        send_predictions(flow_csv, api_url, predictions)



def publish_assessment(assessment, api_url, output_dir, no_send):
    from uuid import uuid5, NAMESPACE_URL
    alert = assessment['behavioral_evidence']
    identity = '|'.join(str(alert[k]) for k in ('session_id', 'source_ip', 'destination_ip', 'timestamp'))
    assessment['assessment_id'] = 'context-' + uuid5(NAMESPACE_URL, identity).hex
    with (output_dir / 'context_assessments.jsonl').open('a', encoding='utf-8') as log:
        log.write(json.dumps(assessment) + '\n')
    if not no_send:
        try:
            with requests.Session() as session:
                submit_prediction(session, api_url.rsplit('/', 1)[0] + '/context-assessments', assessment)
        except requests.RequestException as exc:
            print(f'[ERROR] Context submission failed; retained locally: {exc}')


def send_behavioral_alert(alert, api_url):
    from uuid import uuid5, NAMESPACE_URL

    endpoint = api_url.rstrip("/").rsplit("/", 1)[0]
    endpoint += "/behavioral-alerts"

    identity = (
        f"{alert['session_id']}|"
        f"{alert['source_ip']}|"
        f"{alert['destination_ip']}|"
        f"{alert['timestamp']}"
    )

    payload = {
        "alert_id": f"behavior-{uuid5(NAMESPACE_URL, identity).hex}",
        "alert_type": alert["type"],
        "source_ip": alert["source_ip"],
        "destination_ip": alert["destination_ip"],
        "distinct_ports": alert["distinct_ports"],
        "destination_ports": alert["destination_ports"],
        "window_seconds": alert["window_seconds"],
        "detection_method": "behavioral",
        "capture_file": alert["capture_file"],
        "session_id": alert["session_id"],
        "observed_at": datetime.fromtimestamp(
            alert["timestamp"], tz=timezone.utc
        ).isoformat()
    }

    response = requests.post(
        endpoint, json=payload, timeout=15
    )

    if response.status_code == 409:
        print("[INFO] Behavioral alert already stored")
        return

    response.raise_for_status()
    print("[OK] Behavioral alert stored in database")


def monitoring_worker(args, session_dir):
    scan_detector = PortScanDetector(window_seconds=30, min_ports=5)
    behavioral_log = session_dir / "behavioral_alerts.jsonl"
    stop_file = session_dir / "stop.request"
    processed, failed_batches, empty_batches = set(), set(), set()
    def record(pcap, status):
        with (session_dir / "batch_status.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps({"capture": pcap.name, "status": status}) + "\n")
    def process_ready():
        files = sorted(session_dir.glob("traffic_*.pcap"))

        # The newest file is still being written.
        ready = files[:-1]

        pending = [p for p in ready if p not in processed]

        if len(pending) > 3:
            print(f"[WARNING] Processing backlog: {len(pending)} batches")

        for pcap in pending:
            if stop_file.exists():
                break

            print(f"[BATCH] Processing {pcap.name}")

            # Classic PCAP header only: no captured packets.
            if pcap.stat().st_size <= 24:
                print("[INFO] Empty capture batch skipped.")
                empty_batches.add(pcap)
                processed.add(pcap)
                record(pcap, "empty")
                continue

            scan_alerts = []
            predictions = []
            try:
                scan_alerts = scan_detector.process_pcap(pcap)

                for alert in scan_alerts:
                    alert["capture_file"] = pcap.name
                    alert["session_id"] = session_dir.name

                    with behavioral_log.open(
                        "a", encoding="utf-8"
                    ) as log:
                        log.write(json.dumps(alert) + "\n")

                    if not args.no_send:
                        try:
                            send_behavioral_alert(
                                alert, args.api_url
                            )
                        except requests.RequestException as exc:
                            print(
                                f"[ERROR] Alert API failed: {exc}"
                            )
                            print(
                                "[INFO] Alert retained in local log"
                            )

                    print(
                        f"[BEHAVIORAL ALERT] {alert['type']} | "
                        f"{alert['source_ip']} -> "
                        f"{alert['destination_ip']} | "
                        f"Ports: {alert['destination_ports']} | "
                        f"Window: {alert['window_seconds']}s"
                    )

            except Exception as exc:
                print(f"[ERROR] Behavioral analysis failed: {exc}")

            try:
                process_capture(
                    pcap,
                    session_dir,
                    args.flowmeter_dir.resolve(),
                    args.tshark,
                    args.heap,
                    args.api_url,
                    args.no_send,
                    predictions,
                )
            except Exception as exc:
                failed_batches.add(pcap)
                print(f"[ERROR] Batch processing failed: {exc}")
                print(f"[INFO] Original capture retained: {pcap}")

            for alert in scan_alerts:
                assessment = assess_scan(alert, predictions)
                publish_assessment(assessment, args.api_url, session_dir, args.no_send)
                print(f"[ASSESSMENT] Suspected PortScan | AI candidates: {len(assessment['same_batch_ai_candidates'])} | AI type agreement: {assessment['ai_agrees_on_type']}")
            processed.add(pcap)
            record(pcap, "failed" if pcap in failed_batches else "processed")

    while not stop_file.exists():
        process_ready()
        time.sleep(0.2)


def stop_process_tree(process):
    if process.poll() is not None:
        return

    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                timeout=5,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"[WARNING] Process tree cleanup: {exc}")

    try:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=3)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"[WARNING] Process cleanup incomplete: {exc}")



def continuous_capture(args, tshark, output_dir, capture_filter):
    output_dir.mkdir(parents=True, exist_ok=True)
    build_flowmeter(args.flowmeter_dir.resolve())
    session_dir = output_dir / f"session-{uuid4().hex[:12]}"
    session_dir.mkdir()
    stop_file = session_dir / "stop.request"
    command = [tshark, "-i", args.interface, "-F", "pcap", "-b",
               f"duration:{args.duration}", "-w", str(session_dir / "traffic.pcap")]
    if capture_filter:
        command.extend(["-f", capture_filter])
    group = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
                 start_new_session=os.name != "nt")
    capture = worker = None
    print(f"Capture session: {session_dir}", flush=True)
    print("Continuous monitoring started. Press Ctrl+C to stop.", flush=True)
    try:
        capture = subprocess.Popen(command, **group)
        worker = subprocess.Popen([sys.executable, "-u", str(Path(__file__).resolve()),
                                   *sys.argv[1:], "--worker-session", str(session_dir)], **group)
        while not stop_file.exists():
            if capture.poll() is not None or worker.poll() is not None:
                raise RuntimeError("Capture or processing worker exited unexpectedly")
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("\n[STOP] Shutdown requested", flush=True)
    finally:
        stop_file.touch()
        if capture is not None and capture.poll() is None:
            try:
                capture.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
                capture.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                stop_process_tree(capture)
        if worker is not None and worker.poll() is None:
            try:
                worker.wait(timeout=2)
            except subprocess.TimeoutExpired:
                stop_process_tree(worker)
        print("--- MONITORING SUMMARY ---", flush=True)
        print(f"Capture files retained: {len(list(session_dir.glob('traffic_*.pcap')))}")
        print(f"Session: {session_dir}")
        print("Unfinished batches retained; no shutdown backlog drain.")
        print("Monitoring stopped.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="TShark/CICFlowMeter to NIDS API demonstration pipeline."
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--pcap", type=Path, help="Process an existing PCAP file.")
    source.add_argument("--interface", help="TShark interface number or name to capture.")
    parser.add_argument("--duration", type=int, default=30, help="Capture duration in seconds.")
    parser.add_argument("--tshark", help="Path to tshark.exe when it is not on PATH.")
    parser.add_argument(
        "--capture-filter",
        help="TShark BPF filter, for example: 'host 192.168.1.20 and host 192.168.1.30 and tcp port 8000'.",
    )
    parser.add_argument("--client-ip", help="Laptop K IP address for a host-to-host filter.")
    parser.add_argument("--server-ip", help="Laptop B IP address for a host-to-host filter.")
    parser.add_argument("--server-port", type=int, help="Website TCP port for a host-to-host filter.")
    parser.add_argument(
        "--continuous",
        action="store_true",
        help="Repeat fixed-duration captures until Ctrl+C.",
    )
    parser.add_argument("--flowmeter-dir", type=Path, default=FLOWMETER_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--api-url", default="http://127.0.0.1:8000/api/predict")
    parser.add_argument(
        "--heap",
        default="512m",
        help="Maximum Java heap for CICFlowMeter (default: 512m).",
    )
    parser.add_argument("--no-send", action="store_true", help="Only create the flow CSV.")
    parser.add_argument("--worker-session", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker_session:
        monitoring_worker(args, args.worker_session)
        return

    output_dir = args.output_dir.resolve()
    capture_filter = build_capture_filter(
        args.capture_filter,
        args.client_ip,
        args.server_ip,
        args.server_port,
    )
    if args.continuous and args.pcap:
        parser.error("--continuous requires --interface, not --pcap.")
    if args.pcap and capture_filter:
        parser.error("Capture filters require --interface; they do not apply to --pcap.")
    if args.pcap:
        pcap = args.pcap.resolve()
        if not pcap.is_file():
            raise FileNotFoundError(f"PCAP not found: {pcap}")
    else:
        if args.duration < 1:
            raise ValueError("--duration must be at least 1 second")
        tshark = find_tshark(args.tshark)
        if capture_filter:
            print(f"Using TShark capture filter: {capture_filter}")
        if args.continuous:
            continuous_capture(
                args, tshark, output_dir, capture_filter
            )
            return

        try:
            while True:
                pcap = output_dir / (
                    f"capture-{time.strftime('%Y%m%d-%H%M%S')}-"
                    f"{time.time_ns() % 1_000_000:06d}.pcapng"
                )
                capture_pcap(
                    tshark,
                    args.interface,
                    args.duration,
                    pcap,
                    capture_filter,
                )
                process_capture(
                    pcap,
                    output_dir,
                    args.flowmeter_dir.resolve(),
                    args.tshark,
                    args.heap,
                    args.api_url,
                    args.no_send,
                )
                if not args.continuous:
                    break
                print("Capture chunk complete; starting the next chunk. Press Ctrl+C to stop.")
                time.sleep(1)
        except KeyboardInterrupt:
            print("Continuous capture stopped.")
        return

    output_dir.mkdir(parents=True, exist_ok=True)
    alerts = PortScanDetector().process_pcap(pcap)
    predictions = []
    session_id = 'validation-replay-' + uuid4().hex[:12]
    for alert in alerts:
        alert.update(capture_file=pcap.name, session_id=session_id)
    try:
        process_capture(pcap, output_dir, args.flowmeter_dir.resolve(), args.tshark,
                        args.heap, args.api_url, args.no_send, predictions)
    finally:
        for alert in alerts:
            publish_assessment(assess_scan(alert, predictions), args.api_url, output_dir, args.no_send)


if __name__ == "__main__":
    main()
