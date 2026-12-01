# NIDS

A flow-based network intrusion detection demonstration. The React dashboard calls a local FastAPI service. Live packet capture, recorded-flow prediction, saved-PCAP replay, and two-laptop lab traffic are separate input paths; see the documentation before interpreting a result.

## Start the app on Laptop A

The backend stores events locally in `backend/nids.db` using SQLite. No database URL or `.env` file is required; non-SQLite `DATABASE_URL` values are ignored. FastAPI applies the additive SQLite schema migration during startup. See [database notes](docs/DATABASE.md).

Run these from the repository root in separate PowerShell windows. This assumes the Python environment and frontend packages are installed.

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

```powershell
npm.cmd --prefix frontend run dev -- --host 127.0.0.1
```

Open the URL Vite prints (usually <http://127.0.0.1:5173>; it may choose `5174` if `5173` is occupied). The frontend sends `/api` requests through Vite's proxy to FastAPI on port `8000`; set `VITE_API_URL` only when the API runs at a different address. Live capture also needs Wireshark/TShark, Npcap, Java, and the `.venv-flow` capture environment. The Overview page has one capture controller and one paired test-page controller.

## Documentation

- [Documentation index](docs/README.md)
- [System and attack-data flow](docs/ARCHITECTURE.md)
- [Attack classes and demonstration logic](docs/ATTACK_SCENARIOS.md)
- [Laptop A/B demonstration runbook](docs/TWO_LAPTOP_DEMO.md)
- [Observed problems and troubleshooting](docs/TROUBLESHOOTING.md)

## Important limits

- The classifier predicts from flow statistics; it does not inspect encrypted application payloads or prove an intrusion.
- `alert` is currently true whenever the highest-scoring class is not `Normal`; there is no confidence threshold.
- Dataset rows and saved PCAP replays are not live attacks. Only `capture-live-` flow IDs appear in the live feed.
- No repeated independent two-laptop detection validation is recorded yet. Treat demo results as experimental.
- The app does not block traffic or perform mitigation.


## Repair verification

Run frontend checks with `npm.cmd --prefix frontend test` and `npm.cmd --prefix frontend run build`. Run backend checks with `.\backend\.venv\Scripts\python.exe -m unittest discover -s tests -v`. See [implementation status](docs/IMPLEMENTATION_REPORT.md), [root causes](docs/ROOT_CAUSE_ANALYSIS.md), [test results](docs/VERIFICATION_RESULTS.md), and [false-positive analysis](docs/RECONNAISSANCE_FALSE_POSITIVE_ANALYSIS.md). Physical Wi-Fi capture and the same-machine packet-to-prediction path were exercised; a distinct Laptop B still needs a fresh physical acceptance run. The model is unchanged and its measured false positives are not hidden.
