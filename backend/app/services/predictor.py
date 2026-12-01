
import os
import json
from typing import Any
from pathlib import Path

import numpy as np
import xgboost as xgb


# ============================================================
# MODEL CONFIGURATION
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[2]
ARTIFACT_DIR = BACKEND_DIR / "artifacts"

model_artifacts = {
    "v2": (
        ARTIFACT_DIR / "nids_multiclass_v2.json",
        ARTIFACT_DIR / "nids_metadata_v2.json",
    ),
}
for version in ("v3.1", "v3.3"):
    version_tag = version.replace(".", "_")
    validation_dir = BACKEND_DIR.parent / "runtime" / f"{version_tag}_validation"
    model_artifacts[version] = (
        validation_dir / f"nids_multiclass_{version_tag}.ubj",
        validation_dir / f"nids_metadata_{version_tag}.json",
    )

from app.config import settings
MODEL_VERSION = settings.model_version

if MODEL_VERSION not in model_artifacts:
    raise RuntimeError(
        f"Unsupported NIDS model version: {MODEL_VERSION}"
    )

MODEL_PATH, METADATA_PATH = model_artifacts[MODEL_VERSION]


# ============================================================
# ARTIFACT VALIDATION
# ============================================================

for path in (MODEL_PATH, METADATA_PATH):
    if not path.is_file():
        raise RuntimeError(
            f"Missing model artifact for {MODEL_VERSION}: {path}. "
            "Install the required artifacts or set NIDS_MODEL_VERSION=v2 to use the bundled model."
        )

with METADATA_PATH.open("r", encoding="utf-8") as file:
    metadata = json.load(file)

FEATURES = metadata["features"]
CLASS_NAMES = metadata["class_names"]
REMOVED_FEATURES = metadata.get("removed_features", [])


# ============================================================
# LOAD MODEL ONCE
# ============================================================

ARTIFACT_SHA256 = __import__("hashlib").sha256(MODEL_PATH.read_bytes()).hexdigest()
model = xgb.Booster()
model.load_model(str(MODEL_PATH))

# CPU inference optimized for local laptop deployment.
model.set_param({
    "device": "cpu",
    "nthread": 2,
})


# ============================================================
# MODEL CONTRACT VALIDATION
# ============================================================

if model.num_features() != len(FEATURES):
    raise RuntimeError(
        "Model feature count does not match metadata."
    )

if len(FEATURES) != metadata["feature_count"]:
    raise RuntimeError(
        "Invalid metadata feature count."
    )

config = json.loads(model.save_config())

model_class_count = int(
    config["learner"]["learner_model_param"]["num_class"]
)

if model_class_count != len(CLASS_NAMES):
    raise RuntimeError(
        "Model class count does not match metadata."
    )

if metadata.get("class_count", len(CLASS_NAMES)) != len(CLASS_NAMES):
    raise RuntimeError(
        "Invalid metadata class count."
    )

if len(set(FEATURES)) != len(FEATURES):
    raise RuntimeError("Duplicate model features.")

if len(set(CLASS_NAMES)) != len(CLASS_NAMES):
    raise RuntimeError("Duplicate class names.")

if "Normal" not in CLASS_NAMES:
    raise RuntimeError("Normal class is missing.")

if MODEL_VERSION in ("v3.1", "v3.3") and "PortScan" not in CLASS_NAMES:
    raise RuntimeError(
        "PortScan class is missing from the selected V3 model."
    )

if model.feature_names is not None:
    if model.feature_names != FEATURES:
        raise RuntimeError(
            "Model feature ordering mismatch."
        )

objective = config["learner"]["objective"]["name"]

if objective != "multi:softprob":
    raise RuntimeError(
        f"Unexpected model objective: {objective}"
    )


# ============================================================
# MULTICLASS PREDICTION
# ============================================================

def _feature_vector(features):
    """Predict an attack category from named flow features."""

    missing = [
        name for name in FEATURES
        if name not in features
    ]

    if missing:
        raise ValueError(
            f"Missing {len(missing)} model features. "
            f"First missing features: {missing[:5]}"
        )

    if any(
        isinstance(features[name], (bool, np.bool_))
        for name in FEATURES
    ):
        raise ValueError(
            "Boolean values are not valid model features."
        )

    try:
        values = np.asarray(
            [features[name] for name in FEATURES],
            dtype=np.float32,
        )

    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(
            "All model features must be numeric."
        ) from exc

    if values.shape != (len(FEATURES),):
        raise ValueError(
            "Each model feature must be a scalar numeric value."
        )

    if not np.isfinite(values).all():
        raise ValueError(
            "Features must contain only finite numeric values."
        )

    return values


def predict_flows(rows):
    if not 1 <= len(rows) <= 128:
        raise ValueError("Expected 1 to 128 flows.")
    values = np.stack([_feature_vector(row) for row in rows])
    output = model.predict(xgb.DMatrix(values, feature_names=FEATURES))
    if (output.shape != (len(rows), len(CLASS_NAMES))
            or not np.isfinite(output).all()
            or np.any(output < 0) or np.any(output > 1)
            or not np.allclose(output.sum(axis=1), 1, rtol=1e-5, atol=1e-6)):
        raise RuntimeError("Invalid model output.")
    results = []
    for probabilities in output:
        index = int(np.argmax(probabilities))
        label = CLASS_NAMES[index]
        results.append(dict(predicted_class=label, confidence=float(probabilities[index]),
                            alert=label != "Normal", model_status="loaded",
                            probabilities=dict(zip(CLASS_NAMES, map(float, probabilities)))))
    return results


def predict_flow(features):
    return predict_flows([features])[0]


# ============================================================
# MODEL INFORMATION
# ============================================================

def model_info() -> dict[str, Any]:
    """Return the immutable model contract used by the API and dashboard."""

    return {
        "artifact_sha256": ARTIFACT_SHA256,
        "recorded_evaluation": metadata.get("evaluation", []),
        "model_type": metadata["model_type"],
        "model_version": metadata["model_version"],
        "architecture": metadata["architecture"],
        "class_count": len(CLASS_NAMES),
        "time_unit": metadata["time_unit"],
        "feature_count": len(FEATURES),
        "features": FEATURES,
        "class_names": CLASS_NAMES,
        "removed_features": REMOVED_FEATURES,
        "dataset": metadata.get(
            "dataset", metadata.get("datasets")
        ),
        "training_rows": metadata.get("training_rows"),
        "testing_rows": metadata.get("testing_rows"),
        "status": metadata.get("status", "unspecified"),
        "independent_capture_test": metadata.get(
            "independent_capture_test", False
        ),
        "evaluation_strategy": metadata.get(
            "evaluation_strategy"
        ),
    }
