# NIDS

A flow-based network intrusion detection demonstration. The React dashboard calls a local FastAPI service. Live packet capture, recorded-flow prediction, saved-PCAP replay, and two-laptop lab traffic are separate input paths; see the documentation before interpreting a result.

## Start the app on Laptop A

Run these from the repository root in separate PowerShell windows. This assumes the Python environment and frontend packages are installed.

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

```powershell
npm.cmd --prefix frontend run dev -- --host 127.0.0.1
```

Open the URL Vite prints (usually <http://127.0.0.1:5173>; it may choose `5174` if `5173` is occupied). Live capture also needs Wireshark/TShark, Npcap, Java, and the `.venv-flow` capture environment. The Dashboard capture control starts and stops the worker.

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
