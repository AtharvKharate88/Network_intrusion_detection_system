# Verification catalog — current interpretation

The authoritative current modes and measured limits are in [VERIFICATION_RESULTS.md](VERIFICATION_RESULTS.md). All twelve cards run benign application/security-control or inert transport checks; none is a confirmed live attack. BruteForce performs one fixed rejected and one accepted disposable-account login. Fuzzers tests deterministic valid/invalid JSON. DoS makes five sequential requests. Helper connectivity and byte transfer do not establish reconnaissance, backdoors, worms, exploits, Generic attacks or executable shellcode. Independently labeled captures are required for class validation. Expected labels never enter inference.

The following older descriptions are historical context and must not override these evidence requirements.

# Attack classes and demonstration logic

This guide explains what each class means in the model and what the current Laptop B demonstration actually sends. A class name is a label, not a command to launch a real attack. The live lab sends bounded, inert traffic only to temporary services owned by Laptop A. It does not exploit public targets, execute code, propagate, or perform an unbounded denial of service.

## How a live scenario becomes a prediction

1. Start live packet capture on A and open the full pairing link on B.
2. Choose a live scenario on B. The paired page asks A to create one run-specific service and sends the scenario name to the lab controller. The helper is required for TCP/UDP scenarios.
3. B sends the fixed test pattern described below to A's run-owned address and port(s). The lab records the real client IP, ports, bytes, and exchanges.
4. Independently, TShark on A captures packets on the selected NIC. CICFlowMeter converts captured packets into flow statistics; the model receives the numeric features, not the scenario name.
5. The lab compares captured predictions against the run's client IP, A's IP, temporary port(s), and time. If nothing matches, the run stays unverified even when A's test service received requests.

The label/pattern list is in `backend/app/api/lab.py`; browser request sequences are in `backend/app/api/lab.html`; TCP/UDP sequences are in `tools/laptop_b_helper.py`. Model inference is in `backend/app/services/predictor.py`.

## Live demonstration scenarios

| Scenario / model label | Where it runs | What B sends | What A's test service does | What this does not prove |
| --- | --- | --- | --- | --- |
| **Normal** | B browser | Three small GET requests (`/`, search, `/`) and one successful synthetic login | Reads a safe search value and checks a temporary in-memory test account | It is a normal-traffic control, not a security finding |
| **Analysis** | B browser | Four rounds of `HEAD`, `OPTIONS`, and a small search request | Returns ordinary method/route responses | It does not inspect or fingerprint an arbitrary service |
| **Backdoor** | B helper | Six copies of the fixed text `LAB STATUS (NOT A COMMAND)` over one TCP connection | Sends a lab banner and ACKs; executes no command | It is not a real backdoor or remote shell |
| **BruteForce** | B browser | Twenty login attempts with distinct invalid test passwords, paced with a short delay | Checks only the temporary lab account and returns rejection | It does not test a real account or password database |
| **DoS** | B browser | Ten batches of four concurrent GETs (40 total), with a pause between batches | Returns a small local response; the test is bounded | It is not an availability attack or a capacity benchmark |
| **Exploits** | B helper | Six copies of an inert length-test frame of about 2 KB over TCP | Reads bytes and replies with ACK | No vulnerability is exercised and no exploit code runs |
| **Fuzzers** | B browser | Six random binary uploads sized 128, 519, 1,024, 2,048, 3,500, and 8,192 bytes | Confirms the received byte count; body limit is 256 KiB | It does not discover parser bugs or fuzz an installed service |
| **Generic** | B helper | Twelve fixed 136-byte UDP blocks, each requiring a matching lab ACK | Echoes a fixed acknowledgement | It is not encryption, malware, or an arbitrary UDP flood |
| **Reconnaissance** | B helper | One payload-free TCP connection to each of six temporary A ports | Closes each run-owned connection without sending a banner/payload | It scans only its six lab ports, not A's other services or the LAN |
| **Shellcode** | B helper | Six copies of a fixed inert byte string containing NUL/control bytes | Receives bytes and sends ACK; never executes them | It is not executable shellcode or code injection |
| **WebAttack** | B browser | Four URL-encoded search queries: SQL-like text, script-like text, a traversal-like path, and a normal query | Treats each as a search string; SQL uses a parameterized query and no script is executed | It does not exploit a real website or confirm XSS/SQL injection |
| **Worms** | B helper | Two connection attempts to each of six temporary A ports (12 total), with no payload | Closes each connection | It does not copy itself or contact another host |

The target permits at most 256 service observations for one run. The helper validates the paired target, scenario name, and bounded port list, and enforces a short time limit. Scenario services are run-owned and closed when the test finishes.

## Model classes versus live test names

The bundled v2 model returns these twelve labels:

| Model output | Interpretation in this project |
| --- | --- |
| `Normal` | Model's benign class |
| `Analysis` | Analysis/probing category; the live case is limited HTTP method/response inspection |
| `Backdoor` | Backdoor-labelled model category; live case is inert status text to a mock service |
| `BruteForce` | Credential-guessing category; live case is twenty rejected synthetic logins |
| `DoS` | Denial-of-service-labelled category; live case is a small bounded HTTP request pattern |
| `Exploits` | Exploit-labelled category; live case is inert oversized text to a mock service |
| `Fuzzers` | Fuzzing-labelled category; live case checks six bounded random upload sizes |
| `Generic` | Generic attack category; live case is fixed UDP blocks with acknowledgements |
| `Reconnaissance` | Reconnaissance-labelled category; live case connects to six temporary ports |
| `Shellcode` | Shellcode-labelled category; live case transfers inert bytes without execution |
| `WebAttack` | Web-attack-labelled category; live case sends inert search probes |
| `Worms` | Worm-labelled category; live case repeats connections only to its temporary ports |

These are **model categories**, not deterministic detectors. For each input flow, the current classifier returns the class with the highest probability. The `confidence` number is that winning probability; the current implementation has no confidence threshold and marks every non-`Normal` winning class as an AI alert. So a low-confidence or incorrect label can still appear as an alert, and one scenario's name is never forced into the prediction.

The bundled v2 model has a 36-feature input contract. Its metadata reports test balanced accuracy `0.5519`, attack-type accuracy `0.7220`, and no independent live-capture evaluation. Read the result as experimental evidence, not confirmation that an attack was detected.

## Separate Reconnaissance behavior rule

The AI's `Reconnaissance` class is different from the packet-level `PortScanDetector` rule:

- It looks at captured TCP connection attempts grouped by source and destination IP in a rolling 30-second window.
- It requires at least five distinct destination ports with a reset or a closed connection that carried no payload. Ports with observed payload are excluded from the qualifying count.
- It emits a **Suspected Port Scan** behavioral alert. Matching flow rows can be marked as `Suspected PortScan (candidate)` in the dashboard.
- It can identify scan-like connection behavior even when the multiclass model predicts another class. It does not claim intent or prove compromise.

The bundled **Recorded PCAP replay** buttons run saved captures through this behavioral rule locally. They do not produce new Laptop B packets and do not run those PCAP flows through the live model. The test page currently states that repeated independent two-laptop validation has not yet been achieved.

## Recorded demonstrations are different

| UI action | Actual input | Result |
| --- | --- | --- |
| **Recorded dataset test** | One saved feature row in `tests/fixtures/flows/demo-attack-flows.csv` | Direct model prediction. Its dataset label is shown alongside the model result; no packet is sent. |
| **Recorded PCAP replay** | One saved `.pcapng` in `tests/fixtures/captures/` | Local behavioral scan-rule result; no live capture or model classification. |
| **Predictions tab** | A selected UI sample or pasted numeric flow JSON | Direct API/model prediction saved to history; no packet capture. |
| **Live scenario on B** | Actual bounded packets sent from B to A | Only an A NIC capture followed by flow extraction and a matching prediction counts as live model evidence. |

For the exact startup, adapter selection, pairing steps, and result meanings, see [the Laptop A/B runbook](TWO_LAPTOP_DEMO.md). For observed setup failures, see [troubleshooting](TROUBLESHOOTING.md).
