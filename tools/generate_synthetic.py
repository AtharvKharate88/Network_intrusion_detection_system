"""Generate synthetic model inputs from the deployed model's training split."""

import argparse
import csv
import json
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
METADATA = ROOT / "backend/artifacts/nids_metadata_v2.json"
DEFAULT_TRAINING_DIR = Path(
    r"D:\ASHISH\MINI Poject\Datasets\processed\training\robust_training"
)


def training_statistics(directory, metadata):
    features = metadata["features"]
    classes = metadata["class_names"]
    training_metadata = json.loads(
        (directory / "training_metadata.json").read_text(encoding="utf-8")
    )
    if training_metadata["features"] != features:
        raise ValueError("Training feature order differs from the deployed model.")

    source_features = []
    source_labels = []
    # The multiclass training script concatenates UNSW before IoT.
    for source in ("unsw", "iot"):
        matrix = np.load(directory / f"{source}_X.npy")
        with (directory / f"{source}_provenance.csv").open(
            encoding="utf-8-sig", newline=""
        ) as stream:
            labels = np.array([row["Label"] for row in csv.DictReader(stream)])
        if matrix.shape != (len(labels), len(features)):
            raise ValueError(f"{source} feature array and labels are misaligned.")
        source_features.append(matrix)
        source_labels.append(labels)

    matrix = np.concatenate(source_features)
    labels = np.concatenate(source_labels)
    with np.load(directory / "optimized_model/split_indices.npz") as splits:
        train = splits["train"]
        partition = np.concatenate([train, splits["validation"], splits["test"]])
    if (
        partition.ndim != 1
        or not np.issubdtype(partition.dtype, np.integer)
        or not np.array_equal(np.sort(partition), np.arange(len(labels)))
        or len(train) != metadata["training_rows"]
    ):
        raise ValueError("The saved split does not match the deployed training data.")

    matrix = matrix.astype(np.float32, copy=False)[train]
    labels = labels[train]
    if set(labels) != set(classes) or not np.isfinite(matrix).all():
        raise ValueError("Training labels or feature values are invalid.")

    statistics = {}
    for label in classes:
        rows = matrix[labels == label]
        statistics[label] = (
            rows.mean(axis=0, dtype=np.float64),
            rows.std(axis=0, dtype=np.float64),
            rows.min(axis=0),
            rows.max(axis=0),
        )
    return statistics


def generate_flow(features, stats, label, rng):
    mean, std, minimum, maximum = stats
    values = np.clip(rng.normal(mean, std), minimum, maximum)
    flow = {"flow_id": f"synthetic-{label}-{time.time_ns()}-{uuid4().hex}"}
    flow.update(zip(features, values.tolist()))
    return flow


def send_flow(url, flow):
    request = Request(
        url,
        data=json.dumps(flow, allow_nan=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        result = json.load(response)
    if result.get("flow_id") != flow["flow_id"]:
        raise ValueError("API response flow ID does not match the submitted flow.")
    return result


def main():
    metadata = json.loads(METADATA.read_text(encoding="utf-8"))
    classes = metadata["class_names"]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attack-type", choices=[*classes, "PortScan"], required=True)
    parser.add_argument("--training-dir", type=Path, default=DEFAULT_TRAINING_DIR)
    parser.add_argument("--send", action="store_true")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000/api/predict")
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--seed", type=int, help="Reproduce the sampled feature values.")
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be at least 1")
    if args.seed is not None and args.seed < 0:
        parser.error("--seed must be nonnegative")

    label = "Reconnaissance" if args.attack_type == "PortScan" else args.attack_type
    rng = np.random.default_rng(args.seed)
    try:
        stats = training_statistics(args.training_dir, metadata)
        for index in range(args.count):
            if index:
                time.sleep(0.25)
            flow = generate_flow(metadata["features"], stats[label], label, rng)
            output = send_flow(args.api_url, flow) if args.send else flow
            print(json.dumps(output, allow_nan=False), flush=True)
    except HTTPError as exc:
        parser.exit(1, f"Prediction API returned HTTP {exc.code}: {exc.read().decode(errors='replace')}\n")
    except (OSError, URLError, ValueError, KeyError) as exc:
        parser.exit(1, f"Generation failed: {exc}\n")


if __name__ == "__main__":
    main()
