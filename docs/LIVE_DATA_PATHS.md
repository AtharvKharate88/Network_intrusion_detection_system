# Live traffic and recorded attack inputs

The dashboard has two separate input paths. Dataset buttons do not generate attacks on the network.

## Live capture

1. Open Settings and select your Wi-Fi or Ethernet adapter in **Live network capture**. Choose loopback only for traffic between programs on this laptop.
2. **Start live capture** calls `POST /api/capture/start` in `backend/app/api/capture.py`.
3. That starts `.venv-flow/Scripts/python.exe tools/live_monitor.py`. TShark listens on the selected interface and closes a PCAP window every 10 seconds under `runtime/live/live-<session>/`.
4. `tools/capture_to_api.py` runs the bundled Java CICFlowMeter to extract flows. `tools/flow_adapter.py` maps the extracted columns to the active model's feature contract from `GET /api/model`.
5. The worker sends batches to `POST /api/predict/batch`. `backend/app/services/predictor.py` runs the selected XGBoost model; `backend/app/api/predict.py` saves the predictions in `network_events`.
6. The dashboard polls `GET /api/events/live` every five seconds. Rows, counts, and the AI alert are limited to predictions received in the last 60 seconds with a `capture-live-` flow ID. Most recent rows appear first. Capture, extraction, and database writes add latency beyond the 10-second window.
7. **Stop live capture** asks the worker to stop TShark and finish queued windows. The capture log shows failures and successful submissions. Successfully processed temporary captures are removed; failed windows are retained.

The API loads `backend/.env`. It uses its configured database, or `backend/nids.db` (SQLite) when configuration is absent or the remote connection fails. Historical totals therefore reflect the database currently connected. These are prediction receipt timestamps, not original packet timestamps.

The two-laptop test page also runs a separate TShark observer, filtered to its HTTP port. Its packet counter is actual traffic, but that counter alone does not run AI classification. Start the live capture worker on the same network adapter to classify that traffic.

## Manual dataset and replay inputs

- The two-laptop page's **Recorded flows** buttons select rows from `tests/fixtures/flows/demo-attack-flows.csv`. `backend/app/api/demo.py` reads this CSV and passes numeric features through the same prediction and storage function, using `dataset-...` IDs. Results appear in historical predictions and the demo result table, not the live feed. The dataset label and model prediction may differ. A sample with missing active-model features is reported as incompatible instead of inventing features.
- **Replay** buttons analyze saved PCAPNG files from `tests/fixtures/captures/` with `tools/scan_detector.py`. These are behavioral scan tests, not newly captured traffic or model predictions.
- **New Prediction** opens the JSON form in `frontend/src/App.jsx`. Its sample buttons load saved vectors from `frontend/src/samples.js`; Predict posts them to `/api/predict` with `sample-...` IDs. A pasted JSON flow follows the same endpoint.
- `tools/csv_to_api.py` and `tools/send_flows_to_api.py` are command-line CSV input paths. The training datasets under `dataset/` are not continuously fed into live capture.

Contextual incident assessments have been removed from the dashboard. Existing stored assessment data and compatibility endpoints remain available to existing command-line tools.

## Start the application

From the repository root, in two terminals:

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
npm.cmd --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open http://127.0.0.1:5173 and select the live adapter in Settings. Wireshark/TShark, Npcap, the flow environment, and the bundled Java extractor are required. The dashboard capture controls are local-only and manage the worker they start; independently started CLI workers are not controlled by those buttons.

Verification commands:

```powershell
.\backend\.venv\Scripts\python.exe tests/test_live_feed.py
npm.cmd --prefix frontend run build
```

## Dashboard navigation

Dashboard shows the live feed and two-laptop test page. Predictions (also opened by New Prediction) contains the JSON form and latest result. History shows aggregates, the latest 100 predictions with a search box, and behavioral alerts. Settings contains capture controls, API connection status, and the active model contract. Switching views preserves an unfinished prediction.
