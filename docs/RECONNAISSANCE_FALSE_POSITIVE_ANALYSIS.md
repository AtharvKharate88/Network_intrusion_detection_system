# Reconnaissance false-positive analysis

## Measured results

V2 artifact and raw predictions were not changed. Evaluate the first 2,000 rows of the local CIC-IDS2017 Monday benchmark: 10 invalid/nonfinite rows rejected, 1,990 accepted with BENIGN labels normalized to Normal. Duplicate Fwd Header Length columns were verified equal before accepting rows.

| Prediction | Count |
|---|---:|
| Normal | 1560 |
| Reconnaissance | 325 |
| DoS | 57 |
| WebAttack | 25 |
| Fuzzers | 12 |
| BruteForce | 6 |
| Shellcode | 3 |
| Exploits | 2 |

Normal-to-Reconnaissance rate: **16.3317%**. Any-attack false-positive rate: **21.6080%**. Overall winning scores range 0.3072–0.99972; scores are not calibrated intrusion probabilities. This is a limited benchmark prefix, not a representative live baseline or an independent capture-separated test. Training overlap is not fully verified.

Before/after on this same artifact: unchanged (16.3317% Reconnaissance FPR, 21.6080% any-attack FPR). There is no validated model-quality improvement or measured attack-recall improvement. Pipeline repairs improve evidence and reliability, not classifier accuracy.

Five controlled benign HTTP requests captured on loopback yielded seven flows, all Normal (0/7 Reconnaissance). This very small different sample must not be presented as a reduction from the benchmark rate. A separate five-second Wi-Fi capture yielded 136 rows: 124 Normal and 12 Reconnaissance. Its background traffic has unknown ground truth, so its false-positive rate is undefined.

## Feature evidence

Eight benchmark false-positive examples and actual XGBoost per-class contributions are retained locally in runtime/repair-attributions.json. For the first example, leading absolute Reconnaissance-logit contributions include Flow IAT Mean (-0.9855), Flow IAT Min (+0.6557), Fwd Packets/s (+0.2183), Bwd Packets/s (+0.2044), and Max Packet Length (-0.2004). Contributions describe model arithmetic, not malicious intent. Features and probabilities remain unmodified.

V2 uses 36 features and microseconds. Java extraction sends microseconds directly; the seconds adapter conversion is separately tested. Nonfinite values and duplicate live CSV headers are rejected. The benchmark Fwd Header Length duplicate requires equality, not silently taking the last value.

## Interpretation and limits

The model itself reproduces false positives without behavioral scan evidence, frontend mapping or database history. Domain mismatch and short/incomplete flow statistics remain plausible contributors. Current rotating files are extracted independently; validated cross-window flow reassembly is still outstanding. Available artifacts do not establish a safe replacement model or independently calibrated thresholds. V3.1/V3.3 comparison CSVs report better row-holdout metrics but do not justify automatic deployment, and those runtime model binaries are absent here.

Normal/Reconnaissance precision, attack recall impact and a complete twelve-class confusion matrix require an independently labeled evaluation set. Do not infer them from this Normal-only slice. Analyst feedback is retained separately and never automatically becomes training ground truth.

Use tools/diagnostics/compare_live_training_features.py with explicit compatible input CSVs and units for descriptive feature min/max, mean, median, standard deviation, percentiles, missing/zero rates and out-of-reference rates. Actual original training matrices are unavailable in this checkout; no training-distribution comparison is claimed.
