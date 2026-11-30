"""Replay labeled feature CSVs or the paired UNSW provenance and NumPy export."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from uuid import uuid4

import numpy as np
import requests

from flow_adapter import FEATURE_MAP, HEADER_ALIASES, adapt_flow


def paired_matrix(path, label):
    features = json.loads(path.with_name("training_metadata.json").read_text())["features"]
    matrix = np.load(path.with_name("unsw_X.npy"), mmap_mode="r")
    binary = np.load(path.with_name("unsw_y.npy"), mmap_mode="r")
    if matrix.shape != (len(binary), len(features)):
        raise ValueError("Inconsistent feature matrix dimensions")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        pairs = zip(csv.DictReader(stream), binary, strict=True)
        if any((row[label].strip() != "Normal") != value for row, value in pairs):
            raise ValueError("Provenance and binary labels disagree")
    return features, matrix


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--api-url", default="http://127.0.0.1:8000/api/predict")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--label-filter")
    parser.add_argument("--time-unit", choices=("seconds", "microseconds"), default="microseconds")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 0:
        parser.error("--limit must be nonnegative")
    skipped = sent = failed = 0
    predictions = Counter()
    confidence = []
    run = uuid4().hex
    with args.csv.open(encoding="utf-8-sig", newline="") as stream, requests.Session() as session:
        response = session.get(args.api_url.rsplit("/", 1)[0] + "/model", timeout=15)
        response.raise_for_status()
        contract = response.json()
        features = contract["features"]
        if not features or len(features) != contract["feature_count"] or contract["time_unit"] != "microseconds":
            raise ValueError("Unsupported model contract")
        reader = csv.DictReader(stream)
        reader.fieldnames = [key.strip() for key in reader.fieldnames or []]
        columns = reader.fieldnames
        label = next((key for key in columns if key.lower() in ("label", "target")), None)
        if label is None:
            parser.error("Expected Label or Target column")
        matrix = None
        if args.csv.name.lower() == "unsw_provenance.csv":
            columns, matrix = paired_matrix(args.csv, label)
        missing = [f for f in features if not any(key in columns for key in
                   (f, FEATURE_MAP.get(f), *HEADER_ALIASES.get(f, ())))]
        if missing:
            parser.error(f"Missing feature columns: {missing}")
        for index, row in enumerate(reader):
            if sent == args.limit:
                break
            truth = (row[label] or "").strip()
            if args.label_filter and truth.casefold() != args.label_filter.casefold():
                continue
            try:
                values = row if matrix is None else dict(zip(columns, matrix[index]))
                payload = adapt_flow(values, features, time_unit=args.time_unit)
                if not truth or not all(np.isfinite(list(payload.values()))):
                    raise ValueError("Empty label or nonfinite measurement")
                for field, names in {
                    "source_ip": ("src_ip", "Src IP"), "destination_ip": ("dst_ip", "Dst IP"),
                    "source_port": ("src_port", "Src Port", "Source Port"),
                    "destination_port": ("dst_port", "Dst Port", "Destination Port"),
                }.items():
                    value = next((row[n] for n in names if row.get(n)), None)
                    if value:
                        payload[field] = int(value) if field.endswith("port") else value
            except (TypeError, ValueError):
                skipped += 1
                continue
            payload["flow_id"] = f"csv-{run}-{index}"
            sent += 1
            response = session.post(args.api_url, json=payload, timeout=30)
            if response.status_code == 422:
                print(index, response.text)
                failed += 1
                continue
            response.raise_for_status()
            result = response.json()
            prediction, score = result["predicted_class"], result["confidence"]
            predictions[(truth, prediction)] += 1
            confidence.append(score)
            print(payload["flow_id"], truth, prediction, score)
    print(f"Sent={sent} skipped={skipped} rejected={failed} counts={dict(predictions)}")
    if confidence:
        print(f"Confidence range={min(confidence)}..{max(confidence)}")
    return int(bool(failed))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, requests.RequestException) as exc:
        raise SystemExit(str(exc))
