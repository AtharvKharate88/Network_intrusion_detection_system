# Demonstration problems and troubleshooting

This page records the issues seen while bringing up the Laptop A/B demo and what each message means. Start with the observed status instead of rerunning dataset samples as if they were live traffic.

## `POST /api/demo/start` returns 422

The dashboard sends A's LAN `address` and page `port`. A 422 that says `interface` is missing means the backend process is serving an older API schema than the current workspace. Stop the stale Uvicorn process, start FastAPI from this repository's `backend` code, and hard-refresh the frontend. Check `http://127.0.0.1:8000/openapi.json` or `/docs` to confirm `/api/demo/start` accepts `address` and `port`. Make sure only one backend owns port `8000`.

## `/api/predict/batch` returns 500 while `/api/health` says healthy

The earlier health endpoint only reported that FastAPI was running; it did not check the database. The current endpoint also runs a SQLite `SELECT 1` and reports the SQLite file path. If the error mentions Neon/PostgreSQL quota, a stale backend process is still serving requests. Stop capture, stop all old Uvicorn terminals, then launch one backend from the current repository code. Check `http://127.0.0.1:8000/api/health` and `/api/events/stats` before starting capture again. Failed windows are retained as `.failed`; they are not automatically retried, so start a new capture/test after the backend is healthy.

## The test page cannot bind its port

`Could not bind the test page (PermissionError)` usually means the selected address/port is unavailable or permission is denied. The previous `8080` choice was occupied on this machine; the current UI defaults to `8088`. Keep the A LAN address, choose another unused port, and retry. Do not kill an unknown process just to reclaim a port.

## Capture says zero packets or only shows unrelated flows

The capture control listens on the selected TShark adapter on A. Earlier, a virtual `Local Area Connection*` adapter was selected and showed zero packets. Choose A's physical Wi-Fi/Ethernet adapter used by B instead. The auto-selection prefers Wi-Fi, but verify the selected interface yourself.

The capture is not filtered to the lab service. It can include ordinary browsing and background traffic. Rows with a remote source port `443` and a high-numbered destination port are consistent with HTTPS response flows; they do not prove the lab attack was captured. A paired test should show B's client IP, A's IP, and the run-owned service port. If the pair page shows A as the client, open the pairing link on B and start a new run.

## A run stays `awaiting_capture` / `not yet verified`

The service recorded exchanges, but the lab did not find a matching live-flow prediction. The correlation requires the correct client IP, A IP, destination port from the run, and compatible capture time. Do this in order:

1. Start capture on A's physical NIC before starting the scenario.
2. Open the paired link on B and confirm the run's client address is B.
3. Run a fresh scenario from the paired page. TCP/UDP scenarios also need the helper open on B.
4. Wait for a 10-second PCAP to close and for CICFlowMeter/model processing to finish. Then inspect the capture log on A.
5. Confirm the resulting flow has the client/server addresses and run-owned port. If not, the packet path/adapter is wrong or the extractor did not produce that flow.

An old run may remain unverified; rerun after correcting capture rather than treating its traffic receipt as detection success.

## Many rows say `Reconnaissance` or another class is missed

The model classifies every flow independently using aggregate features. The class shown is the highest-probability class (`argmax`); the current API flags all non-`Normal` winners and applies no confidence threshold. Repeated rows can be separate flows, while a wrong repeated label can reflect model confusion or traffic unlike its training set.

The screenshot during this work showed IPv6 connections from remote source port `443` to high-numbered peer ports, not the expected B-to-A lab ports. That is likely unrelated HTTPS traffic. A `Reconnaissance` AI label alone is not proof of a scan. For a live port-scan demonstration, use the paired Reconnaissance scenario and look for the separate behavioral `Suspected PortScan` signal on at least five qualifying TCP ports within 30 seconds.

The bundled v2 model metadata reports `0.5519` test balanced accuracy and `0.7220` attack-type accuracy, with `independent_capture_test: false`. Dataset validation does not establish accuracy on the user's NIC traffic. Do not change labels manually to make the scenario name and prediction match.

## A dataset sample predicts the “wrong” class

The paired page sends the saved numeric row directly into the active model. The sample label comes from a different dataset; it is not inserted as the model's answer. For example, the observed XSS sample predicted Reconnaissance at 39.6% confidence. That is a low-confidence model classification of one stored row, not a live XSS attempt or evidence that reconnaissance packets were sent.

Check the active model version in the dashboard/API and compare the fixture's label with the actual result. Current model class and training-data limitations are documented in [Architecture](ARCHITECTURE.md#model-and-database-contract).

## B cannot open the pairing URL

- Use A's private IPv4 address on the same Wi-Fi/LAN as B; never use `127.0.0.1` from B.
- Confirm both devices are on the same non-isolated network and A uses the correct LAN adapter/address.
- Allow the chosen page TCP port and lab TCP/UDP port range `20000–20447` on A's private network profile.
- If the backend returns `403`, use the full current pairing URL including its `#key=...` fragment. Restarting the test page creates a new key.
- Do not expose backend port `8000` to B. The paired page provides only the limited lab access.

## Helper reports “pairing required” or keeps retrying

Use the complete current pairing link and paste it into the helper on B. The helper must remain open while a TCP/UDP scenario runs. If A stops/restarts the page, stop the old helper and restart it with the new pairing link. Browser scenarios do not need the helper.

## Predictions/history disagree across restarts

The API is SQLite-only. It uses `backend/nids.db` by default and ignores non-SQLite `DATABASE_URL` values, so a Neon quota limit no longer blocks startup. Restart the backend after updating the code. Existing cloud records remain in Neon and are not imported into the local SQLite file.

## What is not yet verified

The repository's lab page explicitly says no scenario has passed repeated two-laptop detection validation. Loopback tests can prove service code works on one host, but they do not prove Laptop B can reach A through Wi-Fi, that A's selected NIC captures those packets, or that the model assigns the expected class. Record the B run, A capture log, matching flow IDs, model version, and behavioral result before calling a scenario verified.
