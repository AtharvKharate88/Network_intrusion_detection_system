"""Continuously classify closed TShark capture windows. Ctrl+C stops and drains."""
import argparse
import csv
import logging
import json
from flow_adapter import flow_rows
import signal
import subprocess
import time
from pathlib import Path
from uuid import uuid4

import requests

from capture_to_api import (PortScanDetector, send_behavioral_alert, FLOWMETER_DIR, ROOT, adapt_flow, build_flowmeter,
                            ethernet_input, extract_flows, fetch_model_contract, find_tshark,
                            submit_prediction, _optional_int, stop_process_tree)

log = logging.getLogger("live_monitor")


def deliver(session, url, rows):
    """Amortize database writes and isolate rows rejected by validation."""
    try:
        response = submit_prediction(session, url.rstrip("/") + "/batch", {"flows": rows})
        results = response.json()
        if [r["flow_id"] for r in results] != [r["flow_id"] for r in rows]:
            raise ValueError("Unexpected batch acknowledgement")
        return results
    except requests.HTTPError as exc:
        if exc.response.status_code not in (409, 422):
            detail = (exc.response.text or "").strip().replace("\n", " ")[:500]
            raise RuntimeError(
                f"Prediction API batch returned HTTP {exc.response.status_code}: {detail}"
            ) from exc
    results = []
    for row in rows:
        try:
            result = submit_prediction(session, url, row).json()
            results.append(result)
        except requests.RequestException as exc:
            log.error("%s: %s", row["flow_id"], exc)
    return results

def process_flows(path, args, session):
    start = time.monotonic()
    if path.stat().st_size < 24:
        raise ValueError("Truncated PCAP header; evidence retained")
    if path.stat().st_size == 24:
        path.with_suffix(".done.json").write_text(json.dumps({"state": "empty", "packet_count": 0}))
        return
    source = ethernet_input(path, path.parent)
    flows = extract_flows(source, path.parent, FLOWMETER_DIR, args.tshark, "512m")
    features = fetch_model_contract(args.api_url)["features"]
    sent = failed = flagged = 0
    pending = []
    def flush():
        nonlocal sent, failed, flagged
        results = deliver(session, args.api_url, pending)
        count = len(results)
        sent += count
        flagged += sum(bool(r["alert"]) for r in results)
        failed += len(pending) - count
        pending.clear()
    with flows.open(newline="", encoding="utf-8-sig") as stream:
        for number, row in enumerate(flow_rows(stream), 1):
            try:
                payload = adapt_flow(row, features, time_unit="microseconds")
                payload.update(flow_id=f"capture-{path.parent.name}-{path.stem}-{number}",
                               source_ip=row.get("Src IP"), destination_ip=row.get("Dst IP"),
                               source_port=_optional_int(row.get("Src Port")),
                               destination_port=_optional_int(row.get("Dst Port")),
                               provenance="live", capture_session_id=path.parent.name,
                               capture_window_id=path.stem,
                               protocol=_optional_int(row.get("Protocol")),
                               packet_count=int(payload.get("Total Fwd Packets", 0)+payload.get("Total Backward Packets", 0)))
            except (ValueError, KeyError, TypeError) as exc:
                failed += 1
                log.error("%s row %d: %s", flows, number, exc)
                continue
            pending.append(payload)
            if len(pending) == 64:
                flush()
    if pending:
        flush()
    log.info("%s extracted=%d sent=%d flagged=%d failed=%d elapsed=%.2fs",
             path.name, sent + failed, sent, flagged, failed, time.monotonic() - start)
    from scapy.utils import RawPcapReader
    with RawPcapReader(str(path)) as reader:
        packet_count = sum(1 for _ in reader)
    report = {"packet_count": packet_count, "state": "completed" if not failed else "degraded", "capture_file": path.name,
              "extracted_flows": sent + failed, "persisted_predictions": sent,
              "failed_predictions": failed, "elapsed_seconds": time.monotonic()-start,
              "bytes_captured": path.stat().st_size}
    if not failed:
        endpoint = args.api_url.rsplit('/predict', 1)[0] + '/capture/windows'
        submit_prediction(session, endpoint, {"window_id": path.parent.name+'-'+path.stem, "data": report})
        path.with_suffix(".done.json").write_text(json.dumps(report))
    if failed:
        raise RuntimeError("Some flows failed; PCAP and CSV retained for explicit retry")


def process(path, args, session, detector):
    try:
        alerts = detector.process_pcap(path)
    except Exception:
        log.exception("Behavioral analysis unavailable for %s", path.name)
        alerts = []
    try:
        process_flows(path, args, session)
    finally:
        for alert in alerts:
            alert.update(session_id=path.parent.name, capture_file=path.name)
            try:
                send_behavioral_alert(alert, args.api_url)
            except requests.RequestException:
                log.exception("Behavioral alert API failed; evidence retained in the local journal")
            log.info("Behavioral: suspected PortScan | %s | %d distinct ports",
                     path.name, alert["distinct_ports"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interface", required=True)
    parser.add_argument("--api-url", default="http://127.0.0.1:8000/api/predict")
    parser.add_argument("--tshark")
    parser.add_argument("--interval", type=int, default=10)
    parser.add_argument("--max-disk-mb", type=int, default=1024, help="Stop capture at this session evidence budget; never silently delete evidence")
    parser.add_argument("--run-seconds", type=int, help="Optional timed shutdown for verification")
    parser.add_argument("--stop-file", type=Path, help="Stop and drain when this file exists")
    args = parser.parse_args()
    if args.interval < 1 or (args.run_seconds is not None and args.run_seconds < 1):
        parser.error("Durations must be positive")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    exe = find_tshark(args.tshark)
    build_flowmeter(FLOWMETER_DIR)
    fetch_model_contract(args.api_url)
    detector = PortScanDetector()
    folder = ROOT / "runtime" / "live" / ("live-" + uuid4().hex[:12])
    folder.mkdir(parents=True)
    command = [exe, "-i", args.interface, "-F", "pcap", "-b", f"duration:{args.interval}",
               "-w", str(folder / "traffic.pcap")]
    group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    capture = subprocess.Popen(command, creationflags=group, start_new_session=not group)
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    deadline = time.monotonic() + args.run_seconds if args.run_seconds else float("inf")
    log.info("Capturing on %s in %s", args.interface, folder)
    with requests.Session() as session:
        def drain(closed):
            files = sorted(folder.glob("traffic_*.pcap"), key=lambda p: (p.stem.rsplit("_", 1)[-1], p.name))
            files = [p for p in files if len(p.suffixes) == 1]
            ready = []
            for path in (files if closed else files[:-1]):
                if path.with_suffix(".done.json").exists():
                    continue
                marker = path.with_suffix(".error.json")
                prior = json.loads(marker.read_text()) if marker.exists() else {}
                if prior.get("attempts", 0) >= 3 or time.time() < prior.get("retry_after", 0):
                    continue
                ready.append(path)
            if len(ready) > 2:
                log.warning("Backlog: %d closed capture windows", len(ready))
            for path in ready:
                try:
                    process(path, args, session, detector)

                except Exception:
                    log.exception("Window failed, retaining %s", path)
                    marker = path.with_suffix(".error.json")
                    prior = json.loads(marker.read_text()) if marker.exists() else {}
                    attempts = prior.get("attempts", 0) + 1
                    marker.write_text(json.dumps({"state": "failed" if attempts >= 3 else "retry_pending",
                        "attempts": attempts, "retry_after": time.time() + 5 * 2**attempts,
                        "message": "Inspect worker log; evidence retained; retry uses identical flow IDs"}))
        try:
            while not stopping and time.monotonic() < deadline and not (args.stop_file and args.stop_file.exists()):
                if capture.poll() is not None:
                    raise RuntimeError(f"TShark exited with {capture.returncode}")
                if sum(p.stat().st_size for p in folder.rglob('*') if p.is_file()) >= args.max_disk_mb * 1024**2:
                    raise RuntimeError("Session evidence disk budget reached; stopped without deleting evidence")
                drain(False)
                time.sleep(0.25)
        finally:
            if capture.poll() is None:
                try:
                    capture.send_signal(signal.CTRL_BREAK_EVENT if group else signal.SIGINT)
                    capture.wait(timeout=5)
                except (OSError, subprocess.TimeoutExpired):
                    stop_process_tree(capture)
            drain(True)


if __name__ == "__main__":
    main()


