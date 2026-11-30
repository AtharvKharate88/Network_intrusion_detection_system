# Laptop A/B live verification lab

## Start A

Start FastAPI with your normal backend terminal command, then Vite with your normal frontend command. On A’s Dashboard:

1. Choose A’s active Wi-Fi/Ethernet address and adapter; avoid VPN/virtual adapters unless B routes through them.
2. Press **Start live capture**.
3. Start the **Laptop B test page** using port 8080 or another free port. The UI shows A’s full pairing link.
4. Copy the entire link to B. Run the downloaded `laptop_b_helper.py` on B for TCP/UDP scenarios. Paste the link when its small launcher asks. Keep the helper open; all scenario choices remain browser buttons.

On B, open the paired link and run a live scenario. Stop it from B or use the Stop button. Stop capture and the test page from A’s Dashboard. Do not expose the unpaired backend API to the LAN; only the selected test page and its bounded run ports need LAN access.

The test page pairing token is a temporary bearer credential. Share the displayed URL only with the intended test laptop and stop the page when finished. The page uses HTTP on the LAN; use it only on a trusted isolated lab network.

## Page controls and verification meaning

- **Normal**: ordinary page/search requests and one successful synthetic test login.
- **BruteForce**: twenty failed synthetic test logins.
- **WebAttack**: inert search strings; SQL is parameterized and scripts are never executed.
- **DoS**: up to forty sequential/concurrent bounded HTTP requests; this is a local load pattern, not a denial-of-service claim.
- **Fuzzers**: six bounded binary upload sizes.
- **Analysis**: HEAD/OPTIONS and search requests.
- **Reconnaissance**: B connects to six temporary, run-owned TCP ports.
- **Backdoor**: one temporary mock TCP service returns a banner and acknowledgements; no command is executed.
- **Exploits / Shellcode**: inert bytes sent to the mock TCP service; no exploit or executable shellcode is run.
- **Worms**: bounded repeated connections only to that run’s six mock ports; nothing propagates.
- **Generic**: bounded UDP request/ack exchanges to that run’s mock UDP port.

The run result separates HTTP/socket exchanges, matching capture predictions, and prediction labels. It does not claim a scenario is detected merely because traffic was sent. The model name is never inserted into its feature vector. Predictions are matched by the B address, A address, run-owned port, and capture run time. The model’s supported labels are shown on B. A scenario whose requested name is not a model label is reported as unsupported/mismatched.

Dataset buttons remain explicitly labelled **Recorded dataset** and are kept separate from live verification until repeated live tests and normal controls pass. They do not generate network traffic.

## Current implementation results

- HTTP target functions, test login, parameterized search, bounded upload, cancellation, unique run ports, pairing access checks, and all six B helper traffic patterns passed isolated integration tests on A’s loopback.
- The regular live capture worker extracted and stored flows during the test. A three-request loopback normal run reached the service, but no extracted prediction contained the run-owned target port. Exact live run correlation therefore **failed** in the local test and needs further debugging before detection can be called verified.
- The A-to-B LAN path, B firewall behavior, and page opening on a separate laptop have not been verified from this machine. The helper is included for B; install Python 3 on B if it does not already have it.
- The runtime has an existing SQLite timestamp issue for behavioral-alert responses; the API now normalizes SQLite’s naive stored timestamps to UTC before returning them.

## Test commands

```powershell
.\backend\.venv\Scripts\python.exe tests/test_lab.py
.\backend\.venv\Scripts\python.exe tests/test_live_feed.py
npm.cmd --prefix frontend run build
```
