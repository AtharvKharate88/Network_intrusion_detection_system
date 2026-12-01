# Testing and acceptance

Run from repository root:

```powershell
.\backend\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv-flow\Scripts\python.exe tools/test_ipv6_detection.py
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test
.\backend\.venv\Scripts\python.exe tools/diagnostics/verify_loopback.py
```

Baseline: 12 tests passed with host socket access. Sandboxed baseline failed with WinError 10013; those failures were not hidden or removed. The capture environment contains Scapy; backend environment does not, so IPv6 packet tests use .venv-flow.

Expanded suite tests migration preservation/repeatability, feature/model metadata persistence, idempotent retry, conflicting batch rollback, finite-value rejection, time units, duplicate headers, API pagination/search/detail/review, class mapping and replay/live separation. Existing tests cover pairing, target HTTP, all helper services, cancellation, client ownership, bidirectional run correlation exclusion and timeouts.

The loopback diagnostic creates a new runtime/repair-loopback-* directory and explicit SQLite database. It uses a stable NPF loopback device and only five benign local requests. It is not a two-laptop test. Requires TShark/Npcap and native extractor permissions.

Remote database migration/reconnect is out of scope; the backend uses SQLite only. V3 reference test tools/test_batch_prediction.py cannot run: runtime/v3_3_validation/v3_3_reference_predictions.json is absent. Full independent detection validation across all twelve classes remains outstanding.

See VERIFICATION_RESULTS.md for measured outcomes. Capture files are private local runtime artifacts, excluded from Git.

Earlier expanded suite: **22 tests passed**; context test: **1 passed**; IPv4/IPv6/VLAN behavioral test: **1 passed**. For the current frontend/backend repair, `npm.cmd --prefix frontend test` exercises API URL normalization, successful responses and validation errors. `.\backend\.venv\Scripts\python.exe tools/diagnostics/verify_frontend_proxy.py` starts an isolated SQLite API and Vite server on temporary loopback ports, then checks the proxied health, model, live-feed endpoints, and served dashboard. Current repair test counts are recorded in `IMPLEMENTATION_REPORT.md`. A Starlette/httpx deprecation warning may appear; it does not fail tests.
