# Model evaluation

Default: bundled multiclass-v2, XGBoost, 36 features, 12 classes, microseconds. Explicit NIDS_MODEL_VERSION selects alternatives only when their artifacts exist. GET /api/model exposes class order, feature order, artifact SHA-256 and recorded evaluation. Model output validates shape, finiteness, range and probability sum; expected scenario names are never features.

Recorded V2 test metadata (not rerun): accuracy 83.3841%, balanced accuracy 55.1935%, macro F1 54.9657%, weighted F1 83.0259%, attack recall 84.5441%, Normal FPR 6.52%. Strategy: stratified row holdout; independent_capture_test=false.

Current measured benign evaluation and limitations are in RECONNAISSANCE_FALSE_POSITIVE_ANALYSIS.md. No new model, calibration or threshold has been promoted. The model binary is unchanged. No impact on attack recall can be claimed.

Reproduce the benchmark check from repository root:

```powershell
.\backend\.venv\Scripts\python.exe tools/diagnostics/evaluate_model.py --csv dataset/CIC-IDS2017/MachineLearningCVE/Monday-WorkingHours.pcap_ISCX.csv --limit 2000 --provenance 'CIC-IDS2017 benchmark; overlap unverified' --output runtime/repair-baseline.json
```

The evaluator reads labels only for comparison, never as model inputs. Provide independently labeled evidence for other classes. Generic and Analysis retain dataset class names; this repair does not invent semantics equating them with random bytes or ordinary HTTP methods. Precise benchmark taxonomy needs the corresponding dataset documentation.
