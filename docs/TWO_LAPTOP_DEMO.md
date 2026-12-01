# Laptop A/B demonstration runbook

## Roles

- **Laptop A** hosts the NIDS API and dashboard, selects the NIC to capture, runs the model/database, and serves the paired lab page.
- **Laptop B** opens A's one-time pairing link and sends bounded demo traffic. B does not run the model or need access to A's dashboard/API.

Use a trusted private LAN with no client isolation. Do not expose the backend port `8000` to B or the public internet. The paired URL is a temporary bearer credential; stop the page after use.

## Prepare Laptop A

Prerequisites: Windows, Python environment at `backend\.venv`, Node/npm dependencies in `frontend`, and (for live capture) Wireshark/TShark with Npcap, Java, and `.venv-flow` with the Python capture dependencies. The flow extractor can build its bundled CICFlowMeter Java project when required; Java and Maven must be available for that build.

From the repository root, start the backend in one PowerShell window:

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Start the frontend in a second window:

```powershell
npm.cmd --prefix frontend run dev -- --host 127.0.0.1
```

Open the URL Vite prints on A (usually <http://127.0.0.1:5173>; it may choose `5174` when `5173` is occupied). The **Overview** page contains both **Live packet capture** and **Paired test page** controls; there is no Settings tab.

## Start capture before the test

1. In **Live network capture**, select A's physical Wi-Fi or Ethernet adapter connected to B. Avoid loopback, VPN, and virtual adapters for a separate-laptop run.
2. Press **Start live capture** and confirm the status says the worker is running on that adapter. The capture log should report TShark starting. Keep capture running through the scenario and allow time for the final 10-second window, flow extraction, and prediction upload.
3. Check the local dashboard/API on A if the frontend cannot connect. Do not use A's LAN address for the React dashboard; the dashboard control endpoints are intentionally local-only.

## Start the paired test page

1. In **Laptop B test page**, select A's private IPv4 address on the same LAN as B. Do not use `127.0.0.1` or a virtual adapter address.
2. Keep the default page port `8088` if it is free. If binding fails, choose another unused port; do not terminate an unrelated process that owns the port.
3. Press **Start test page**, copy the entire pairing link including `#key=...`, and open it on B. The paired page is served directly by A's lab service.
4. On B, confirm the page reports a client IP belonging to B. If it shows A's IP, the link was opened/tested from A rather than B.

Allow inbound connections on A's Windows Firewall for the private/trusted profile: the chosen page TCP port and the bounded lab service range TCP/UDP `20000–20447`. Keep the FastAPI port `8000` bound to localhost. Router/client isolation or a public network profile can prevent B from reaching A even when the page opens locally.

## Run scenarios on B

**Browser scenarios** run from buttons on the paired page: Normal, BruteForce, WebAttack, DoS, Fuzzers, and Analysis. They make bounded requests to A's temporary test service.

**Helper scenarios** require the helper on B. Download `laptop_b_helper.py` from the paired page (or copy `tools/laptop_b_helper.py` from the repository), then run it from PowerShell:

```powershell
py .\laptop_b_helper.py
```

Paste the complete pairing link when prompted and keep the helper open. Start Reconnaissance, Backdoor, Exploits, Shellcode, Worms, or Generic from the paired page; do not start these by running arbitrary commands in the helper window. The Reconnaissance demo connects to six temporary run-owned ports. It does not scan arbitrary hosts or services.

## Read the results correctly

- **Requests/exchanges** means A's demo service received bounded application/socket interactions.
- **Capture: not yet verified** means no matching live-flow prediction has been associated with the run yet. It is not a pass. Check the adapter, capture log, client IP, destination IP, and run-owned port. Start a fresh run after fixing capture.
- **Flows observed** means matching flow predictions were found. The predicted class is still a model result, not a guarantee that the requested scenario was correctly classified.
- Expected live test rows have B's client address, A's selected address, and one of the run's temporary ports. Unrelated HTTPS background traffic (often remote port `443` and an ephemeral peer port) is not the B test.
- The live dashboard covers the most recent 60 seconds and at most 20 flows. The run page separately matches predictions to its own client, ports, and time range.

Dataset and saved-PCAP buttons are explicitly separate controls. A recorded dataset result feeds a feature row directly to the model; a saved PCAP replay feeds packets to the behavioral detector. Neither creates a new B-to-A live attack.

## Stop and clean up

1. Stop the active scenario from B if it is still running.
2. Stop the paired test page on A. This ends the pairing session and closes its temporary services.
3. Stop live capture on A and wait for the worker to finish draining queued windows.
4. Close the frontend and backend terminals when done. Keep failed PCAP windows/logs if diagnosing a capture failure; do not share the pairing URL publicly.


## Current acceptance procedure (2026-12-01)

1. On A, install the backend and frontend dependencies, Wireshark/TShark with Npcap, Java/Maven, and the existing `.venv-flow` dependencies. The application persists predictions in `backend/nids.db` (SQLite); no cloud database configuration is needed.
2. Stop any old FastAPI processes listening on port `8000` and start one backend from the repository root:

   ```powershell
   .\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
   ```

3. In another terminal, start the frontend with `npm.cmd --prefix frontend run dev`. Open the URL Vite prints. The frontend uses Vite's `/api` proxy to the local backend.
4. Verify `http://127.0.0.1:8000/api/health` reports `healthy`, `backend: sqlite`, and a database path. Check `/api/model` for the expected model contract.
5. In Overview, select A's physical Wi-Fi/Ethernet adapter connected to B, then start capture. Avoid loopback, VPN, and virtual adapters for a separate-laptop run. Confirm the worker is running.
6. In the paired test-page card, select A's private IPv4 address and start the page. Allow only the page port and bounded run-service range TCP/UDP `20000–20447` on A's private firewall profile. Keep the NIDS API bound to localhost.
7. B opens the full pairing link. Confirm that the client address shown on the paired page belongs to B and differs from A. Pairing expires after 30 minutes.
8. Run one bounded scenario from B. Check its observed client, target, port and time against the live feed on A. The run is capture-verified only after a matching persisted flow prediction appears. The model label remains an experimental output, not ground truth.
9. Stop the scenario, stop the paired page, then stop capture and allow final-window drain. Review the capture log and `capture_windows` / `verification_runs` data if a flow is missing.
10. Repeat for desired scenarios. Dataset and saved-PCAP results remain separate from a new B-to-A live run. Record class mismatches; do not treat a request count as proof of packet capture or detection.

Same-machine tests and previously recorded physical Wi-Fi capture do not replace a fresh two-device acceptance run. Physical Laptop B verification remains pending until the steps above are performed with distinct devices.
