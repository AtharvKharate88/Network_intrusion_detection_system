# Run the two-laptop demo from the dashboard

On laptop A, use two PowerShell windows in the repository root. The backend automatically uses the bundled v2 model when the v3.3 model or metadata is missing. Set `NIDS_MODEL_VERSION` to select a specific model. The API needs its backend environment, the dashboard needs its installed npm dependencies, and packet capture needs Wireshark with TShark and Npcap. The recorded tests use Scapy from the existing .venv-flow environment when available, otherwise from the backend environment.

**Window 1 — backend**

```powershell
$env:DATABASE_URL = 'sqlite:///./ab-demo.db'
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

**Window 2 — frontend**

```powershell
npm.cmd --prefix frontend run dev -- --host 127.0.0.1 --strictPort
```

1. On A, open http://127.0.0.1:5173/ and find **Two-laptop test page**. Select A's LAN IPv4 address and the Wi-Fi or Ethernet capture adapter for that address. Choose **Start test page**.
2. On B, open the displayed HTTP address. Both laptops need LAN connectivity and A must accept connections from B on the displayed TCP port. The loopback address 127.0.0.1 is for a single-machine check.
3. On B, press **Test live HTTP**. A shows B's address, the request result and the live packet count. The count includes page loads and test submissions on the selected interface.
4. Press **Replay Port scan capture v2** to run A's behavioral detector against the bundled capture. It produces one suspected scan across five ports. **Replay Normal traffic** produces zero behavioral alerts. Results appear on B and in A's dashboard.
5. Use the **Recorded flows** buttons to send the name of a saved CIC-IDS2017 flow to A for model inference. B and A display the recording's label, the model's actual predicted class, and its confidence. Each button uses one recorded flow. These fixtures use the bundled v2 feature columns.
6. On A, choose **Stop test page** to stop serving and capturing. Results from the most recent session stay visible until the next start or backend restart.

| Recorded demo | Buttons on B |
|---|---|
| Scan detection | Port scan captures and ordinary packet control |
| Denial of service | DDoS, Slowloris, SlowHTTPTest, Hulk, GoldenEye |
| Brute force | FTP, SSH, web login |
| Web attacks | XSS and SQL injection |
| Other recordings | Heartbleed, Bot, and Infiltration |

The bundled v2 model has 11 attack labels: `Analysis`, `Backdoor`, `BruteForce`, `DoS`, `Exploits`, `Fuzzers`, `Generic`, `Reconnaissance`, `Shellcode`, `WebAttack`, and `Worms`. It also has a `Normal` class. The test page lists the active model's classes. Fixture labels come from a separate dataset and can differ from the model's prediction.

The packet count on A measures live HTTP traffic. The recorded tests process their saved inputs locally on A. The dashboard lists the address of the browser that requested each test.
