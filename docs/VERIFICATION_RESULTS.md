# Verification results — 2026-12-01

## Pipeline evidence

- Controlled same-machine test: five successful benign HTTP requests, 59 captured packets, seven extracted CSV flows, 36 validated features per flow, seven predictions, seven persisted isolated-SQLite events, seven exact run matches, state completed. All seven predicted Normal. A repeated batch did not duplicate records. Evidence: runtime/repair-loopback-173063c8.
- Capture startup trials selecting interface number 1 captured zero packets; these trials FAILED. Stable loopback identifier passed. Their empty captures were retained.
- Physical Wi-Fi: 952 captured packets in five seconds; extractor accepted 922 packets and discarded 30; CSV contains 136 flows (Java's final log says 137, an apparent reporting count difference). 124 predictions Normal, 12 Reconnaissance. Background ground truth unknown; no false-positive claim.
- Existing recorded fixture: 100 packets; 94 valid, six discarded; Java reported 22 flows. No claim of attack ground truth based on filename.
- Browser: seven replay-tagged predictions reached Network Events; feature detail and pause controls worked against an isolated SQLite backend. They were not displayed as new live traffic.
- Remote database: not used. The current application is SQLite-only; no remote persistence or migration is claimed.
- Physical Laptop B: NOT RUN; no second device was controlled.

## Twelve-class catalog

All classes are checked against the loaded model contract. Safe checks never establish the named attack. N/A means no independently labeled class capture was available, not a pass.

| Class | Functional safe mode | Independent attack evaluation |
|---|---|---|
| Normal | Browser browsing, successful login, profile and logout | Seven controlled loopback flows Normal; benchmark results reported separately |
| Reconnaissance | Helper reachability of run-owned services | N/A; scan fixtures lack independently verified class ground truth |
| DoS | Five sequential non-disruptive HTTP requests | N/A; available demonstration rows are not independent validation |
| BruteForce | One fixed rejected login and one accepted login | N/A; no credential guessing |
| Fuzzers | Valid/invalid JSON schema/parser checks | N/A; no random bytes treated as attack proof |
| Exploits | Bounded inert TCP frames | N/A; no exploitation |
| WebAttack | Parameterized search with inert probes | N/A; rejection/handling is not exploitation |
| Generic | Paired bounded UDP exchange | N/A; no cryptographic attack claim |
| Analysis | HTTP method/response checks | N/A; ordinary HTTP is not attack ground truth |
| Backdoor | Inert TCP acknowledgement exchange | N/A; no command execution |
| Worms | Run-owned service reachability | N/A; no propagation |
| Shellcode | Inert transport bytes | N/A; no executable payload |

Helper service behavior, authorization, cancellation and source restrictions pass integration tests. Per-class captured packet counts, recall, precision, false negatives and confidence distributions for missing labeled attack captures remain NOT MEASURED. Expected-label matches do not establish ground truth. Recorded PCAP and dataset modes remain separate from safe live controls.

## Performance

Measured loopback extraction: 6.8498 seconds including extractor subprocess. Inference + two SQLite batch submissions (including duplicate retry): 0.1075 seconds. Benchmark 1,990-row inference measured 0.506 seconds on the first pass and 2.308 seconds on a loaded rerun; these are observed runs, not stable throughput benchmarks. CPU/memory profiles, dashboard delivery latency and Laptop B latency remain NOT MEASURED.


## Rotating physical capture acceptance

An eight-second physical Wi-Fi worker run (runtime/live/live-35959d100093) captured 210 packets in two windows. The first window extracted and persisted 20 predictions; final-window drain persisted 17 more. Both windows reported zero failed predictions. Per-window processing took 1.91 and 1.93 seconds. 37 live-tagged records were sent to an isolated SQLite backend. Ground truth of background traffic remains unknown.
