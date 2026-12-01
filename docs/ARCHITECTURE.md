# System and attack-data flow

## System at a glance

Laptop A runs the dashboard, FastAPI, the capture worker, the model, and the database. Laptop B is an optional LAN client that opens A's paired lab page and generates bounded test traffic. The dashboard itself and its control API stay local to A.

```mermaid
flowchart LR
  B["Laptop B: paired browser or helper"] -->|"real lab requests over LAN"| A["Laptop A: selected NIC"]
  A --> T["TShark: rotating 10-second PCAPs"]
  T --> C["CICFlowMeter: flow records"]
  C --> M["flow_adapter: active model feature contract"]
  M --> P["POST /api/predict/batch"]
  P --> X["XGBoost: class probabilities and argmax"]
  X --> D[("SQLAlchemy database")]
  D --> L["GET /api/events/live"]
  L --> UI["Dashboard: five-second refresh"]
  T --> R["PortScanDetector: separate TCP scan rule"]
  R --> D
```

## Live capture: packet to dashboard

1. On A's Dashboard, choose the TShark interface that carries the traffic and press **Start live capture**. The frontend calls `POST /api/capture/start` on A's local FastAPI service.
2. FastAPI starts `.venv-flow/Scripts/python.exe tools/live_monitor.py`. TShark captures on that interface and writes rotating PCAP files under `runtime/live/live-<session>/`. The capture interval is 10 seconds.
3. For each closed window, `tools/live_monitor.py` runs CICFlowMeter through `tools/capture_to_api.py`. CICFlowMeter turns packets into bidirectional flow rows; this is what the ML model classifies. The dashboard is not displaying every raw packet.
4. `tools/flow_adapter.py` maps CICFlowMeter headers and units into the ordered feature list returned by `GET /api/model`. The adapter rejects missing, nonnumeric, or non-finite values instead of silently filling features.
5. The worker sends feature batches to `POST /api/predict/batch`. `backend/app/services/predictor.py` computes class probabilities and selects the highest-probability class. `backend/app/api/predict.py` stores the result and flow endpoints in `network_events`.
6. `GET /api/events/live` returns recent events whose IDs start with `capture-live-`; it covers the last 60 seconds and at most the latest 20 rows. The dashboard refreshes every five seconds. A new prediction may appear after the capture window closes and flow extraction finishes.
7. **Stop live capture** asks TShark to stop and drains closed capture windows. Check the capture log if extraction, model submission, or cleanup fails. PCAP, extracted CSV and completion journals are retained after processing. Failed windows receive bounded retries and remain available for diagnosis.

The worker captures traffic visible on the chosen interface, including unrelated browsing and background connections. To verify a B-to-A lab run, look for B's IP, A's IP, and the lab service port in the captured flows. Seeing traffic from a remote port 443 to an ephemeral port is not by itself evidence of the lab attack.

## The two-laptop lab flow

1. The dashboard on A starts a separate LAN page at A's selected private IPv4 address and chosen page port. The current UI defaults to port `8088`; use another free port if needed.
2. A displays a temporary pairing URL. Its `#key=...` fragment is a bearer credential for the paired test page. Give the full link only to B and stop the page when finished.
3. B opens the paired page. HTTP/browser scenarios send bounded requests to run-owned temporary services on A. TCP/UDP scenarios require `tools/laptop_b_helper.py`, downloaded from the paired page or provided in this repository.
4. The lab records the requesting client's IP, run time, target port(s), exchange count, and helper report. The chosen scenario name is not passed into model inference.
5. A's lab controller correlates only live captured flow records that match the client IP, A's IP, a run-owned port, and the run time. A matching row means the actual capture worker produced a flow prediction for that run. A request received by A alone is not a successful NIDS detection.

Browser scenarios include Normal, BruteForce, WebAttack, DoS, Fuzzers, and Analysis. Helper scenarios include Reconnaissance, Backdoor, Exploits, Shellcode, Worms, and Generic. The helper traffic is bounded and inert: it does not execute commands, exploit services, propagate, or perform a real denial of service.

See [Attack classes and demonstration logic](ATTACK_SCENARIOS.md) for the per-scenario request sequences, model categories, and the separate port-scan rule.

## Reconnaissance rule and AI class are different signals

The separate `tools/scan_detector.py` rule examines captured TCP handshakes in a rolling 30-second window. It reports a **suspected port scan** when at least five distinct destination ports have a reset or payload-free closed connection; ports with observed payload do not count toward that threshold. It handles IPv4 and IPv6. This is behavioral evidence, not proof of an intrusion.

For live captures, `tools/live_monitor.py` runs this detector beside flow extraction and stores behavioral alerts separately. `/api/events/live` associates exact matching scan ports with flow rows as `Suspected PortScan (candidate)`; other flows in the same capture may be marked as occurring elsewhere in that window. The dashboard's attack card includes AI non-Normal predictions and exact scan candidates, and labels the evidence source.

## Other input paths (not live capture)

| Input path | What enters inference or detection | Stored ID / result | Appears in live feed? |
| --- | --- | --- | --- |
| Live NIC capture | Real packets → CICFlowMeter flow features → model | `capture-live-...` prediction rows | Yes, during the last 60 seconds |
| Paired browser/helper test | B sends real, bounded traffic to A; the live capture worker must independently see and classify its flows | Run status correlated with matching `capture-live-...` rows | Only if capture produces those predictions |
| Recorded dataset flow | One saved numeric feature row from `tests/fixtures/flows/demo-attack-flows.csv` goes directly to the model | `dataset-...` | No; shown as a recorded result and stored in history |
| Saved PCAP replay | A saved `.pcapng` file goes to the behavioral scan detector | Replay result | No; it is not new network traffic or a live model prediction |
| Predictions form | Sample vector from `frontend/src/samples.js` or user-supplied feature JSON goes to `/api/predict` | `sample-...` or supplied ID | No |
| CLI CSV sender | Saved CSV rows are adapted and posted to the prediction API | CLI flow IDs | No, unless a caller incorrectly uses a live ID prefix |

Dataset labels describe their source rows; the active model independently predicts a class. A disagreement is a model/data result, not proof that the named attack ran on the network.

## Model and database contract

- `GET /api/model` is the runtime source of truth for model version, feature order, classes, and evaluation metadata.
- `backend/app/services/predictor.py` chooses v3.3 only when both v3.3 model and metadata artifacts are present; otherwise it uses bundled v2 unless `NIDS_MODEL_VERSION` selects another installed version. The current checkout has the bundled v2 artifacts and no `runtime/v3_3_validation` artifact directory.
- The bundled v2 model has 36 features and 12 classes including `Normal`. It uses `multi:softprob`; `confidence` is the winning class probability, not a calibrated probability of an attack. The API's legacy `alert=true` field means only that the winning class is non-`Normal`; it does not mean an attack was confirmed. No confidence threshold is applied because independent capture validation is not available to justify one.
- Bundled v2 metadata reports test balanced accuracy `0.5519`, attack-type accuracy `0.7220`, and `independent_capture_test: false`. Treat class labels as experimental, especially on traffic unlike the training data.
- SQLite is the only application database. The default file is `backend/nids.db`; non-SQLite `DATABASE_URL` values are ignored. FastAPI applies additive, versioned migrations before accepting requests. See DATABASE.md. Legacy rows are preserved with unknown provenance.
- The dashboard presents non-`Normal` model outputs as AI predictions and scan-rule matches separately as suspected behavioral scan evidence. Neither is presented as a confirmed incident; flow classification and the behavioral scan detector remain separate signals.
- The live API status describes whether an AI or scan signal was observed, whether flows arrived without either signal, or whether it is waiting for live flows. A window without alerts is not described as a normal or clean network.

## Main implementation files

| Responsibility | Code |
| --- | --- |
| API assembly and shutdown | `backend/app/main.py` |
| Capture control API | `backend/app/api/capture.py` |
| Paired page setup and recorded samples | `backend/app/api/demo.py` |
| Paired scenario services and run correlation | `backend/app/api/lab.py`, `backend/app/api/lab.html` |
| Live feed and event storage | `backend/app/api/events.py`, `backend/app/api/predict.py` |
| Model loading and inference | `backend/app/services/predictor.py` |
| Capture, extraction, and feature adapter | `tools/live_monitor.py`, `tools/capture_to_api.py`, `tools/flow_adapter.py` |
| Behavioral scan rule | `tools/scan_detector.py` |
| Dashboard | `frontend/src/App.jsx`, `frontend/src/LiveCapturePanel.jsx`, `frontend/src/DemoPanel.jsx` |


## Repair additions

Closed PCAP windows retain original packet evidence and generated CSVs. Completion markers prevent reprocessing, failed windows have at most three attempts with backoff, and a configurable session disk budget stops capture rather than deleting evidence. Extraction runs in staging to avoid append-on-retry duplication. Long-lived flows can still be split across windows; validated reassembly remains outstanding.

Events persist the independent model result, model version, feature-contract hash, feature vector, input provenance, protocol/packet metadata where supplied, capture IDs and analyst review separately. Capture-window reports and verification summaries have dedicated tables. Local journals preserve evidence if SQLite is unavailable; they are not claims of successful database persistence.

The target's disposable SQLite users remain separate from the NIDS database. Pairing expires after 30 minutes; disconnect revokes the client's current session access. Browser requests originate on the page's device. Helpers remain bounded to the paired address and target port range. Labels never enter inference or matching criteria.


The frontend uses relative `/api/*` requests through Vite's proxy to FastAPI at `127.0.0.1:8000` by default. An explicit `VITE_API_URL` can point the frontend to another API address. The sidebar keeps Overview, Predictions, and History; capture and paired lab controls live together in Overview. Capture and lab panels mount once, avoiding duplicated polling and conflicting controls. On startup FastAPI applies additive SQLite schema changes and `/api/health` reports the SQLite file path. See DATABASE.md.
