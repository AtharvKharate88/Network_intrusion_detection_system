"""Continuously classify closed TShark capture windows. Ctrl+C stops and drains."""
import argparse
import csv
import logging
import signal
import subprocess
import time
from pathlib import Path
from uuid import uuid4

import requests

from capture_to_api import (PortScanDetector, assess_scan, publish_assessment, send_behavioral_alert, FLOWMETER_DIR, ROOT, adapt_flow, build_flowmeter,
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

def process_flows(path, args, session, predictions):
    start = time.monotonic()
    if path.stat().st_size <= 24:
        path.unlink()
        return
    source = ethernet_input(path, path.parent)
    flows = extract_flows(source, path.parent, FLOWMETER_DIR, args.tshark, "512m")
    features = fetch_model_contract(args.api_url)["features"]
    sent = failed = flagged = 0
    pending = []
    def flush():
        nonlocal sent, failed, flagged
        results = deliver(session, args.api_url, pending)
        payloads = {row["flow_id"]: row for row in pending}
        for result in results:
            row = payloads[result["flow_id"]]
            predictions.append({**result, **{key: row[key] for key in ("source_ip", "destination_ip", "destination_port")}})
        count = len(results)
        sent += count
        flagged += sum(bool(r["alert"]) for r in results)
        failed += len(pending) - count
        pending.clear()
    with flows.open(newline="", encoding="utf-8-sig") as stream:
        for number, row in enumerate(csv.DictReader(stream), 1):
            try:
                payload = adapt_flow(row, features, time_unit="microseconds")
                payload.update(flow_id=f"capture-{path.parent.name}-{path.stem}-{number}",
                               source_ip=row.get("Src IP"), destination_ip=row.get("Dst IP"),
                               source_port=_optional_int(row.get("Src Port")),
                               destination_port=_optional_int(row.get("Dst Port")))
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
    if not failed:
        for item in {flows, path, source}:
            item.unlink()


def process(path, args, session, detector):
    try:
        alerts = detector.process_pcap(path)
    except Exception:
        log.exception("Behavioral analysis unavailable for %s", path.name)
        alerts = []
    predictions = []
    try:
        process_flows(path, args, session, predictions)
    finally:
        for alert in alerts:
            alert.update(session_id=path.parent.name, capture_file=path.name)
            assessment = assess_scan(alert, predictions)
            publish_assessment(assessment, args.api_url, path.parent, False)
            try:
                send_behavioral_alert(alert, args.api_url)
            except requests.RequestException:
                log.exception("Alert API failed; evidence retained in context journal")
            log.info("Behavioral: suspected PortScan | %s | %d ports | %d same-window AI candidates",
                     path.name, alert["distinct_ports"], len(assessment["same_batch_ai_candidates"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interface", required=True)
    parser.add_argument("--api-url", default="http://127.0.0.1:8000/api/predict")
    parser.add_argument("--tshark")
    parser.add_argument("--interval", type=int, default=10)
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
            ready = files if closed else files[:-1]
            if len(ready) > 2:
                log.warning("Backlog: %d closed capture windows", len(ready))
            for path in ready:
                try:
                    process(path, args, session, detector)
                    if path.exists():
                        path.rename(path.with_suffix(".failed"))
                except Exception:
                    log.exception("Window failed, retaining %s", path)
                    path.rename(path.with_suffix(".failed"))
        try:
            while not stopping and time.monotonic() < deadline and not (args.stop_file and args.stop_file.exists()):
                if capture.poll() is not None:
                    raise RuntimeError(f"TShark exited with {capture.returncode}")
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


