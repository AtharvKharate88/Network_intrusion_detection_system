# Implementation status — 2026-12-01

This is the current implementation record. A file named `implementation.md` was not present in the repository. The requested repair focused on the current backend/frontend connection, simplifying the dashboard, and making the UI clearer. It does not claim independent detection validation or physical two-laptop acceptance.

## Dashboard and API connection

- The sidebar now has three destinations: **Overview**, **Predictions**, and **History**. Capture and the paired test page are together on Overview; settings, diagnostics, analytics, and duplicate event tabs were removed from navigation.
- The contextual incident-assessment endpoint and capture-worker correlation path were removed. The separate suspected-port-scan detector and its behavioral alert feed remain available.
- Capture and test-page controls render only once. The older hidden page sections kept their React components mounted, which created duplicate polling and multiple controls for the same backend worker.
- Frontend API calls share `frontend/src/api.js`. They preserve useful FastAPI validation messages and use a 15-second request timeout.
- With no `VITE_API_URL`, the browser sends same-origin `/api/*` requests and Vite proxies them to `http://127.0.0.1:8000`. Set `VITE_API_URL` only when FastAPI is at another address. The Laptop B pairing target is still served by A's lab service, not by the dashboard API.
- The top bar reports backend connection state. The mobile layout has a compact three-item navigation bar.
- The dashboard palette uses navy, blue, and teal with neutral surfaces; cards, capture controls, feed tables, and the prediction/history screens share the same spacing and color system.

## Backend persistence

- Prediction persistence is SQLite-only. The default file is `backend/nids.db`; no `.env` or database account is required. Non-SQLite `DATABASE_URL` values are ignored.
- The batch prediction endpoint uses SQLite's conflict-safe insert and retains the idempotent flow-ID retry check.
- FastAPI runs additive SQLite migrations before serving requests. `/api/health` checks the schema and returns `backend: sqlite`, connection state, and the selected file path.
- Old remote database processes must be stopped and the backend restarted from this checkout before relying on these changes.

## Data path

```mermaid
flowchart LR
  UI[React dashboard] -->|same-origin /api via Vite proxy| API[FastAPI on Laptop A]
  B[Laptop B paired page/helper] -->|bounded LAN test traffic| NIC[Selected NIC on A]
  NIC --> TS[TShark PCAP windows]
  TS --> FLOW[CICFlowMeter + feature adapter]
  FLOW --> PRED[POST /api/predict/batch]
  UI -->|manual flow JSON| SINGLE[POST /api/predict]
  SINGLE --> MODEL[Active model]
  PRED --> MODEL
  MODEL --> DB[(SQLite: backend/nids.db)]
  DB --> FEED[GET /api/events/live and History]
  FEED --> UI
```

Manual prediction JSON is one labeled input mode and does not prove a packet was captured. A live B-to-A flow follows the NIC → TShark → CICFlowMeter → batch prediction path. Dataset/PCAP replay stays marked as replay and does not appear as newly captured traffic.

## Verification

The current change was checked with:

- Backend suite: **24 tests passed**, covering batch persistence, migrations, lab safety/correlation, API behavior, capture shutdown, and SQLite-only configuration.
- Frontend API tests: **3 passed**; production build succeeded.
- Frontend proxy smoke: **passed** against an isolated in-memory SQLite FastAPI process. Through Vite it verified `/api/health`, the 36-feature/12-class model contract, `/api/events/live`, and the served dashboard page.
- Python syntax compilation and `git diff --check`: passed.

See [testing](TESTING.md) and [recorded verification](VERIFICATION_RESULTS.md) for earlier capture measurements and their limits. A frontend build and unit tests cannot confirm that a stale Uvicorn process has been restarted or that B's packets traverse A's selected physical adapter.

## Still requires physical verification

1. Stop old FastAPI processes on A and start one backend from this checkout. Confirm `/api/health` reports the SQLite path.
2. Start Vite and confirm the top bar says **API connected**.
3. Start capture on A's physical Wi-Fi/Ethernet adapter. Start the paired test page and open its link from a distinct Laptop B.
4. Run a bounded browser scenario from B. Check B's source IP, A's target IP, run port, capture result, and persisted prediction. A matching run flow proves capture and persistence for that run; the predicted attack class remains an uncalibrated model output.

No new physical B-to-A run was performed during this UI/backend repair. The active model and its weights were not changed. See [architecture](ARCHITECTURE.md), [two-laptop runbook](TWO_LAPTOP_DEMO.md), and [database](DATABASE.md).
