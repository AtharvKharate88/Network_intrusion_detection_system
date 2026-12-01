# Root cause analysis — 2026-12-01

## Confirmed

- The current request asked to keep persistence in SQLite. The prior working tree still accepted PostgreSQL URLs and included a PostgreSQL-specific prediction insert, conflicting with that instruction. Configuration now always resolves to SQLite and batch prediction uses SQLite's conflict-safe insert.
- `main.py` created tables on import and health described SQLite only. Schema changes now run through an explicit versioned additive migration; health checks mapped tables/columns and sanitizes errors.
- The migration initially only ran through `python -m app.init_db`; FastAPI startup omitted it. Existing local SQLite schemas therefore rejected the new batch INSERT fields with an HTTP 500. Startup now runs additive reconciliation before serving.
- Old Neon-related database settings are ignored; this application no longer connects to that external database. The SQLite database path is returned by `/api/health`.
- Local V3.3 artifacts could silently override V2. Default is explicitly V2; other versions require NIDS_MODEL_VERSION. Model checksum, contract and recorded evaluation are exposed.
- Completed live windows deleted PCAP and CSV evidence. Evidence is now retained with completion/failure journals, bounded retries and a session disk budget.
- Extraction retries could append to an existing CICFlowMeter CSV. Extraction now uses a fresh staging directory and atomically replaces the completed generated CSV.
- Adapter numbers differ by execution context. Sandboxed TShark listed loopback as 1; host TShark listed Wi-Fi as 5 and loopback as 9. Two numeric-interface attempts captured zero packets. Stable NPF device selection captured 59 loopback packets and 952 physical Wi-Fi packets.
- Runs stayed `awaiting_capture` even after matching predictions arrived. Runs now become completed on a matching persisted result and time out after five minutes without one.
- Run lookup errors exposed only the exception class and never cleared after recovery. Sanitized actionable messages now clear on successful lookup.
- Browser checks named BruteForce generated repeated invalid passwords; Fuzzers sent random bytes. Replaced by fixed invalid/valid credential controls and deterministic JSON parser controls. These do not establish attack ground truth.
- History was limited to 100 fetched rows. New event views use server pagination, search and provenance filtering; aggregates use SQL counts rather than materializing all records.
- V2 itself predicts Reconnaissance on labeled benign benchmark flows: 325/1,990 valid Normal rows (16.33%). This reproduces false positives independently of dashboard mapping, scan rules or database history.

## Not established

The user’s HTTP 500 was consistent with the old SQLite schema missing the new inserted columns; the reported client traceback omitted the backend exception, so the original backend exception cannot be confirmed. Historical records lack model/feature provenance; no retroactive metadata was invented. No evidence establishes that every historical Reconnaissance prediction was false. Physical background traffic is unlabelled.

Training/live domain shift is plausible: V2 metadata identifies CIC-UNSW-NB15-2024 + CIC-IoT-DIAD-2024, a stratified row holdout and no independent capture test. Ten-second independent extraction windows can split long-lived connections compared with the Java flow timeout (120 seconds). No unvalidated aggregation or threshold change was applied.

The referenced alternative target_app.py and live_scenarios_b.py were not attached as separate source files. Existing lab.py, helper and UI were audited instead; no claim of auditing absent source.
