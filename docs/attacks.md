# How the NIDS attack demos work

Laptop B triggers a test from its browser. Each button submits a fixed case ID by HTTP POST to the test page hosted on laptop A. A looks up that ID, runs the selected test, and returns the result to B. A's dashboard shows the same result in **Two-laptop test page** after its next refresh, normally within two seconds.

## Run a demo

1. On A, select its LAN address and capture adapter in the dashboard, then click **Start test page**.
2. On B, open the URL shown on A. Click **Test live HTTP** to check connectivity and capture.
3. Click **Replay Port scan capture v2** for a behavioral alert, or choose a **Recorded flows** button to see a model prediction. The result appears above the buttons on B.

See the [two-laptop setup guide](A_B_NIDS_DEMO.md) for starting the backend and frontend.

## What A processes

| Button | Input on A | How A produces the result |
|---|---|---|
| **Test live HTTP** | B's actual HTTP request | A confirms receipt. TShark independently counts captured packets on A's selected adapter that match the test page address and TCP port. Page loads and button submissions also contribute to this count. |
| **Replay** a packet capture | A bundled `.pcapng` file | A reads the saved packets locally and applies the behavioral port-scan rule. |
| **Recorded flows** | One row of numeric CIC-IDS2017 flow features | A gives the flow features to its XGBoost model and displays the input's dataset label, the model's highest-scoring class, and that class's confidence score. |

The attack cases use saved inputs on A. The traffic that B sends when you click an attack button is the HTTP request that selects the recording.

### Behavioral port-scan detection

The detector reads TCP connections from the capture and groups attempts by source and destination IP. In a rolling 30-second window, it looks for at least five distinct destination ports with connections that were reset or closed without payload. A port with observed payload is excluded from that suspicious-port count. When the rule matches, the demo displays **Suspected Port Scan** and the number of qualifying ports. The rule uses the IPs and timestamps in the capture.

| Capture button | Result with the bundled capture |
|---|---|
| **Replay Normal traffic** | No behavioral alert |
| **Replay Port scan trial** | No behavioral alert |
| **Replay Port scan capture** | Suspected port scan across five ports |
| **Replay Port scan capture v2** | Suspected port scan across five ports |

### Recorded-flow classification

The recording's dataset label identifies the sample shown in the interface. The model receives only numeric features such as flow duration, packet counts, packet lengths, and timings. For v2, the sample provides all 36 required features. The confidence displayed is the model's score for its chosen class.

| Recording | v2 prediction in the verification run |
|---|---|
| DDoS | Normal |
| Bot | Normal |
| Infiltration | Normal |
| Web attack, brute force | Normal |
| Web attack, XSS | Reconnaissance |
| Web attack, SQL injection | Normal |
| FTP brute force | Reconnaissance |
| SSH brute force | Normal |
| DoS Slowloris | Normal |
| DoS SlowHTTPTest | Normal |
| DoS Hulk | Normal |
| DoS GoldenEye | WebAttack |
| Heartbleed | Reconnaissance |

The v2 model can output `Normal`, `Analysis`, `Backdoor`, `BruteForce`, `DoS`, `Exploits`, `Fuzzers`, `Generic`, `Reconnaissance`, `Shellcode`, `WebAttack`, and `Worms`. Its class names come from its training datasets. The demo recordings come from CIC-IDS2017, which uses different labels. The table describes one flow per button and shows how those individual flows scored.

## Source files

- [Test page and case dispatch](../backend/app/api/demo.py)
- [Behavioral port-scan rule](../tools/scan_detector.py) and [packet captures](../tests/fixtures/captures)
- [Model inference](../backend/app/services/predictor.py) and [recorded flow samples](../tests/fixtures/flows/demo-attack-flows.csv)
