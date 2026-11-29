import sys
import json
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.services.predictor import predict_flow, predict_flows, FEATURES, CLASS_NAMES
p = Path("runtime/v3_3_validation/v3_3_reference_predictions.json")
data = json.loads(p.read_text())
rows = [dict(zip(FEATURES, row)) if not isinstance(row, dict) else row for row in data["inputs"]]
results = []
for start in range(0, len(rows), 64):
    results.extend(predict_flows(rows[start:start+64]))
for row, result in zip(rows, results):
    single = predict_flow(row)
    assert single["predicted_class"] == result["predicted_class"]
    assert np.allclose(list(single["probabilities"].values()), list(result["probabilities"].values()), atol=1e-6)
assert np.allclose([[r["probabilities"][c] for c in CLASS_NAMES] for r in results], data["expected_probabilities"], atol=1e-6)
print(f"PASS: {len(rows)} batch predictions match single inference and reference scores")
