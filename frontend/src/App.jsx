import React, { useCallback, useEffect, useRef, useState } from "react";
import { SAMPLES } from "./samples";
import DemoPanel from "./DemoPanel";
import LiveCapturePanel from "./LiveCapturePanel";

const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

/* ─── helpers ─────────────────────────────────────────────────────────────── */
function getGreeting() {
  const h = new Date().getHours();
  if (h < 12) return "Good Morning";
  if (h < 17) return "Good Afternoon";
  return "Good Evening";
}
function fmtTime(iso) {
  return new Date(/(?:Z|[+-]\d{2}:\d{2})$/.test(iso) ? iso : iso + "Z").toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
function fmtDate(iso) {
  return new Date(iso).toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" });
}

/* ─── icons (individual components, no shared path trick) ─────────────────── */
function HomeIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
      <polyline points="9 22 9 12 15 12 15 22" />
    </svg>
  );
}
function BrainIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="10" />
      <path d="M12 8v4l3 3" />
    </svg>
  );
}
function ClockIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="10" />
      <polyline points="12 6 12 12 16 14" />
    </svg>
  );
}
function GearIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </svg>
  );
}
function ShieldIcon({ size = 18, color = "currentColor" }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
    </svg>
  );
}
function ActivityIcon({ size = 18, color = "currentColor" }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
    </svg>
  );
}
function AlertIcon({ size = 18, color = "currentColor" }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
      <line x1="12" y1="9" x2="12" y2="13" />
      <line x1="12" y1="17" x2="12.01" y2="17" />
    </svg>
  );
}
function CheckIcon({ size = 18, color = "currentColor" }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="20 6 9 17 4 12" />
    </svg>
  );
}
function PlusIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
      <line x1="12" y1="5" x2="12" y2="19" />
      <line x1="5" y1="12" x2="19" y2="12" />
    </svg>
  );
}
function BarIcon({ size = 18, color = "currentColor" }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <line x1="18" y1="20" x2="18" y2="10" />
      <line x1="12" y1="20" x2="12" y2="4" />
      <line x1="6" y1="20" x2="6" y2="14" />
    </svg>
  );
}

/* ─── sidebar ─────────────────────────────────────────────────────────────── */
const NAV = [
  { id: "dashboard",   label: "Dashboard",   Ic: HomeIcon },
  { id: "predictions", label: "Predictions", Ic: BrainIcon },
  { id: "history",     label: "History",     Ic: ClockIcon },
];

function Sidebar({ active, onNav }) {
  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <div className="brand-icon"><ShieldIcon size={18} color="#fff" /></div>
        <span className="brand-name">NIDS</span>
      </div>
      <nav className="sidebar-nav">
        {NAV.map(({ id, label, Ic }) => (
          <button key={id} className={"nav-item" + (active === id ? " nav-active" : "")} aria-current={active === id ? "page" : undefined} onClick={() => onNav(id)}>
            <Ic /><span>{label}</span>
          </button>
        ))}
      </nav>
      <div className="sidebar-footer">
        <span className="live-dot" />
        <span>Dashboard</span>
      </div>
    </aside>
  );
}

/* ─── topbar ──────────────────────────────────────────────────────────────── */
function TopBar({ onNewPrediction }) {
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);
  const dateStr = now.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric", year: "numeric" });
  const timeStr = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  return (
    <header className="topbar">
      <div>
        <p className="greeting">{getGreeting()}, Admin 👋</p>
        <p className="topbar-date">{dateStr} · {timeStr}</p>
      </div>
      <button className="btn-primary" onClick={onNewPrediction}>
        <PlusIcon /> New Prediction
      </button>
    </header>
  );
}

/* ─── stat card ───────────────────────────────────────────────────────────── */
function StatCard({ label, value, Ic, iconBg, iconColor, valueColor }) {
  return (
    <div className="stat-card">
      <div className="stat-icon-wrap" style={{ background: iconBg }}>
        <Ic size={18} color={iconColor} />
      </div>
      <p className="stat-label">{label}</p>
      <p className="stat-value" style={{ color: valueColor }}>{value ?? "—"}</p>
    </div>
  );
}

/* ─── prediction panel ────────────────────────────────────────────────────── */
function PredictionPanel({ onResult }) {
  const [json, setJson] = useState("");
  const [status, setStatus] = useState("idle");
  const [errMsg, setErrMsg] = useState("");

  function loadSample(key) {
    const sample = { ...SAMPLES[key] };
    if (sample.flow_id) {
      sample.flow_id = `sample-${key}-${crypto.randomUUID()}`;
    }
    setJson(JSON.stringify(sample, null, 2));
    setStatus("idle");
    setErrMsg("");
  }

  async function handlePredict() {
    setStatus("loading");
    setErrMsg("");
    let parsed;
    try {
      parsed = JSON.parse(json);
    } catch {
      setStatus("error");
      setErrMsg("Invalid JSON — please check your input.");
      return;
    }
    try {
      const res = await fetch(`${API_BASE}/api/predict`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(parsed),
      });
      if (!res.ok) {
        const e = await res.json().catch(() => ({}));
        throw new Error(Array.isArray(e.detail) ? e.detail.map(item => item.msg).join("; ") : e.detail || `Server error ${res.status}`);
      }
      onResult(await res.json());
      setStatus("idle");
    } catch (e) {
      setStatus("error");
      setErrMsg(e.message || "Cannot reach the API. Is the backend running?");
    }
  }

  return (
    <div className="card">
      <div className="card-header">
        <ActivityIcon color="#3B82F6" />
        <h2 className="card-title">Run Prediction</h2>
      </div>
      <div className="sample-row">
        <span className="sample-label">Load captured sample:</span>
        <button className="btn-sample" onClick={() => loadSample("normal")}>✅ Normal Traffic</button>
        <button className="btn-sample btn-sample-red" onClick={() => loadSample("recon")}>Suspected Reconnaissance</button>

      </div>
      <textarea
        aria-label="Flow JSON"
        className="json-area"
        placeholder="Paste JSON flow features here, or load a sample above…"
        value={json}
        onChange={(e) => setJson(e.target.value)}
        spellCheck={false}
      />
      {status === "error" && (
        <div className="error-box">
          <AlertIcon size={15} color="#DC2626" />
          <span>{errMsg}</span>
        </div>
      )}
      <button className="btn-primary btn-full" onClick={handlePredict} disabled={status === "loading" || !json.trim()}>
        {status === "loading" ? <><span className="spinner" /> Analyzing…</> : <><ShieldIcon size={15} color="#fff" /> Predict</>}
      </button>
    </div>
  );
}

/* ─── result card ─────────────────────────────────────────────────────────── */
function ResultCard({ result }) {
  if (!result) {
    return (
      <div className="card placeholder-card">
        <ShieldIcon size={40} color="#D1D5DB" />
        <p className="placeholder-title">Awaiting prediction</p>
        <p className="placeholder-sub">Paste a flow JSON and click Predict.</p>
      </div>
    );
  }
  const isNonNormalPrediction = result.alert;
  return (
    <div className={"card result-card " + (isNonNormalPrediction ? "result-prediction" : "result-safe")}>
      <div className="card-header">
        <ShieldIcon size={18} color={isNonNormalPrediction ? "#2563EB" : "#22C55E"} />
        <h2 className="card-title">Prediction Result</h2>
      </div>
      {isNonNormalPrediction
        ? <div className="result-badge result-badge-prediction">AI prediction · non-Normal: <strong>{result.predicted_class}</strong></div>
        : <div className="result-badge result-badge-safe">✅ Predicted Normal Traffic</div>
      }
      <div className="result-meta">
        <div className="meta-row">
          <span className="meta-label">Model score (uncalibrated)</span>
          <span className="meta-mono">
            {Number.isFinite(result.confidence)
              ? (result.confidence * 100).toFixed(1) + "%"
              : "Unavailable"}
          </span>
        </div>
        <div className="meta-row"><span className="meta-label">Flow ID</span><span className="meta-mono">{result.flow_id}</span></div>
        <div className="meta-row"><span className="meta-label">Timestamp</span><span className="meta-mono">{new Date().toLocaleString()}</span></div>
        <div className="meta-row"><span className="meta-label">Model status</span><span className="meta-mono">{result.model_status}</span></div>
      </div>
    </div>
  );
}

/* ─── recent table ────────────────────────────────────────────────────────── */
function RecentTable({ events, loading, error }) {
  return (
    <div className="card">
      <div className="card-header">
        <BarIcon color="#3B82F6" />
        <h2 className="card-title">Recent Predictions</h2>
        <span className="refresh-badge"><span className="live-dot" />Auto-refresh 5s</span>
      </div>
      {error && <div className="error-box" style={{ marginBottom: 12 }}><AlertIcon size={15} color="#DC2626" /><span>{error}</span></div>}
      <div className="table-wrap">
        <table>
          <thead>
            <tr><th>Time</th><th>Flow ID</th><th>Source</th><th>Destination</th><th>Predicted Class</th><th>Model Score</th><th>Origin</th><th>Status</th></tr>
          </thead>
          <tbody>
            {events.map((ev) => (
              <tr key={ev.id}>
                <td><span className="mono">{fmtTime(ev.created_at)}</span><br /><span className="sub-text">{fmtDate(ev.created_at)}</span></td>
                <td className="mono truncate">{ev.flow_id}</td>
                <td>{ev.source_ip ?? "-"}:{ev.source_port ?? "-"}</td>
                <td>{ev.destination_ip ?? "-"}:{ev.destination_port ?? "-"}</td>
                <td>{ev.predicted_class}</td>
                <td>{Number.isFinite(ev.confidence)
                  ? (ev.confidence * 100).toFixed(1) + "%"
                  : "-"}</td>
                <td>{ev.flow_id.startsWith("capture-live-")
                  ? "Live capture"
                  : ev.flow_id.startsWith("dataset-")
                    ? "Recorded dataset"
                  : ev.flow_id.startsWith("sample-")
                    ? "Manual sample"
                  : ev.flow_id.startsWith("capture-")
                    ? "Capture / replay"
                  : ev.flow_id.startsWith("csv-flow-")
                    ? "CSV replay"
                    : "Manual / other"}</td>
                <td><span className={"badge " + (ev.alert ? "badge-prediction" : "badge-normal")}>{ev.alert ? "AI prediction" : "Predicted normal"}</span></td>
              </tr>
            ))}
            {!loading && events.length === 0 && <tr><td colSpan="8" className="td-empty">No predictions yet — run your first one above.</td></tr>}
            {loading && events.length === 0 && <tr><td colSpan="8" className="td-empty">Loading…</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/* ─── root ────────────────────────────────────────────────────────────────── */
function BehavioralAlerts() {
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [lastUpdated, setLastUpdated] = useState(null);
  const [session, setSession] = useState("all");

  useEffect(() => {
    let active = true;
    let busy = false;
    const controller = new AbortController();

    async function refresh() {
      if (busy) return;
      busy = true;

      try {
        const res = await fetch(
          `${API_BASE}/api/behavioral-alerts?limit=50`,
          { signal: controller.signal }
        );

        if (!res.ok) {
          throw new Error(`Behavioral API error: ${res.status}`);
        }

        const data = await res.json();

        if (active) {
          setAlerts(data);
          setLastUpdated(new Date());
          setError("");
        }
      } catch (e) {
        if (active) setError(e.message);
      } finally {
        busy = false;
        if (active) setLoading(false);
      }
    }

    refresh();
    const timer = setInterval(refresh, 5000);

    return () => {
      active = false;
      controller.abort();
      clearInterval(timer);
    };
  }, []);

  const sessions = [...new Set(alerts.map(a => a.session_id))];

  const visible = session === "all"
    ? alerts
    : alerts.filter(a => a.session_id === session);

  function getOrigin(id) {
    if (id.startsWith("validation-replay-")) return "Validation replay";
    if (id.startsWith("session-")) return "Capture session";
    return "Other session";
  }

  return (
    <div className="card" style={{ marginTop: 16 }}>
      <div className="card-header">
        <AlertIcon color="#D97706" />
        <h2 className="card-title">Behavioral Security Alerts</h2>
        <span className="refresh-badge">Auto-refresh 5s</span>
      </div>

      <p style={{ fontSize: 13, marginBottom: 12 }}>
        Packet-level detection of suspicious connection patterns.
        These alerts are separate from AI flow classifications.
        Suspected scans are not confirmed intrusions.
      </p>

      <div style={{
        display: "flex",
        gap: 12,
        alignItems: "center",
        flexWrap: "wrap",
        marginBottom: 16
      }}>
        <span className="badge badge-attack">
          {visible.length} displayed alerts
        </span>

        <label>
          Session:{" "}
          <select
            value={session}
            onChange={e => setSession(e.target.value)}
            style={{ padding: 6, maxWidth: 260 }}
          >
            <option value="all">All recent sessions</option>
            {sessions.map(id => (
              <option key={id} value={id}>{id}</option>
            ))}
          </select>
        </label>

        <span className="sub-text">
          {lastUpdated
            ? `Last refreshed: ${lastUpdated.toLocaleTimeString()}`
            : "Waiting for API"}
        </span>
      </div>

      {error && (
        <div className="error-box" style={{ marginBottom: 12 }}>
          <AlertIcon size={15} color="#DC2626" />
          <span>{error}. Displayed records may be outdated.</span>
        </div>
      )}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Observed At</th>
              <th>Alert Type</th>
              <th>Source IP</th>
              <th>Destination IP</th>
              <th>Destination Ports</th>
              <th>Window</th>
              <th>Origin / Session</th>
              <th>Detection Method</th>
            </tr>
          </thead>
          <tbody>
            {visible.map(alert => (
              <tr key={alert.alert_id}>
                <td>
                  <span className="mono">
                    {fmtTime(alert.observed_at)}
                  </span>
                  <br />
                  <span className="sub-text">
                    {fmtDate(alert.observed_at)}
                  </span>
                </td>
                <td>
                  <span className="badge badge-attack">
                    {alert.alert_type}
                  </span>
                </td>
                <td className="mono">{alert.source_ip}</td>
                <td className="mono">{alert.destination_ip}</td>
                <td style={{ minWidth: 140, whiteSpace: "normal" }}>
                  <strong>{alert.distinct_ports} distinct ports</strong>
                  <br />
                  {alert.destination_ports.join(", ")}
                </td>
                <td>{alert.window_seconds}s</td>
                <td>
                  {getOrigin(alert.session_id)}
                  <br />
                  <span className="sub-text">{alert.session_id}</span>
                  <br />
                  <span className="sub-text">{alert.capture_file}</span>
                </td>
                <td>Behavioral rule</td>
              </tr>
            ))}

            {visible.length === 0 && (
              <tr>
                <td colSpan="8" className="td-empty">
                  {loading
                    ? "Loading behavioral alerts..."
                    : error
                      ? "Behavioral alerts unavailable."
                      : "No behavioral alerts in this selection."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <p className="sub-text" style={{ marginTop: 12 }}>
        Showing up to 50 recent stored alerts.
        Capture sessions do not necessarily indicate active monitoring.
      </p>
    </div>
  );
}


export default function App() {
  const [activeNav, setActiveNav] = useState("dashboard");
  const [events, setEvents]       = useState([]);
  const [live, setLive] = useState(null);
  const [modelInfo, setModelInfo] = useState(null);
  const [stats, setStats]         = useState(null);
  const [evError, setEvError]     = useState("");
  const [evLoading, setEvLoading] = useState(true);
  const [result, setResult]       = useState(null);
  const panelRef = useRef(null);
  const [predictionFocus, setPredictionFocus] = useState(0);
  const [historyQuery, setHistoryQuery] = useState("");

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" });
    if (activeNav === "predictions") panelRef.current?.querySelector("textarea")?.focus({ preventScroll: true });
  }, [activeNav, predictionFocus]);

  const fetchData = useCallback(async () => {
    try {
      const [evRes, stRes, modelRes, liveRes] = await Promise.all([
        fetch(`${API_BASE}/api/events?limit=100`),
        fetch(`${API_BASE}/api/events/stats`),
        fetch(`${API_BASE}/api/model`),
        fetch(`${API_BASE}/api/events/live`),
      ]);
      if (!evRes.ok || !stRes.ok || !modelRes.ok || !liveRes.ok) throw new Error("API error");
      const [evData, stData] = await Promise.all([evRes.json(), stRes.json()]);
      setLive(await liveRes.json());
      setEvents(evData);
      setStats(stData);
      setModelInfo(await modelRes.json());
      setEvError("");
    } catch (e) {
      setEvError(e.message || "Cannot reach the API.");
    } finally {
      setEvLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
    const t = setInterval(fetchData, 5000);
    return () => clearInterval(t);
  }, [fetchData]);

  function handleNewPrediction() {
    setActiveNav("predictions");
    setPredictionFocus(value => value + 1);
  }

  function handleResult(data) {
    setResult(data);
    fetchData();
  }

  const nonNormalPredictionRate = stats && stats.total_events > 0
    ? ((stats.total_alerts / stats.total_events) * 100).toFixed(1) + "%"
    : "—";
  const liveEvents = evError ? [] : live?.events ?? [];
  const aiPredictions = liveEvents.filter(event => event.predicted_class !== "Normal");
  const scanCandidates = liveEvents.filter(event =>
    event.behavior === "Suspected PortScan (candidate)"
  );
  const liveStatus = evError
    ? "Live status unavailable"
    : !live
      ? "Connecting to monitor"
      : live.latest
        ? `Recent signal: ${live.latest}`
        : live.total > 0
          ? "No non-Normal AI predictions or scan alerts in the last 60 seconds"
          : "Waiting for live traffic";

  return (
    <div className="app-shell">
      <Sidebar active={activeNav} onNav={setActiveNav} />
      <div className="main-area">
        <TopBar onNewPrediction={handleNewPrediction} />
        <div className="page-content">
          <h1 className="page-title">{NAV.find(item => item.id === activeNav).label}</h1>
          <section hidden={activeNav !== "dashboard"} aria-label="Dashboard view">
          <LiveCapturePanel api={API_BASE} />
          <DemoPanel api={API_BASE} />
          <section className="live-overview" aria-label="Live network monitor">
            <h2 className={evError || !live ? "idle" : live.latest ? "warning" : "idle"} role="status">
              {liveStatus}
            </h2>
            <small>These are recent flow predictions and behavioral signals, not confirmed attacks. Rows and counts cover the last 60 seconds; stored samples are excluded.</small>
            <div className="live-counts">
              <span>Live flows (60s) <strong>{live?.total ?? "—"}</strong></span>
              <span>Non-Normal AI predictions (60s) <strong>{live?.flagged ?? "—"}</strong></span>
              <span>Latest signal <strong>{live?.latest ?? "None"}</strong></span>
            </div>
            <p>Last received: {live?.last_report_at ? new Date(live.last_report_at).toLocaleString() : "None"}</p>
            <h3>Live feed · newest first</h3>
            <div className="table-wrap"><table><thead><tr><th>Time</th><th>Connection</th><th>AI prediction · uncalibrated score</th></tr></thead>
            <tbody>{(evError ? [] : live?.events ?? []).map(e => <tr key={e.id} className={e.behavior === "Suspected PortScan (candidate)" ? "live-alert" : ""}>
              <td>{fmtTime(e.created_at)}</td><td>{e.source_ip}:{e.source_port} → {e.destination_ip}:{e.destination_port}</td>
              <td>{e.predicted_class} · {(100 * e.confidence).toFixed(1)}%</td>
            </tr>)}{(!live?.events.length || evError) && <tr><td colSpan="3">{evError ? "Cannot refresh live predictions. Check the API connection." : "No live predictions received in the last 60 seconds. Start capture on the adapter carrying your traffic."}</td></tr>}</tbody></table></div>
          </section>
          <section className="live-overview" aria-label="AI predictions for review">
            <h2>AI predictions · review signals</h2>
            <small>{aiPredictions.length} non-Normal model predictions in the last 60 seconds. These are model classifications, not confirmed attacks.</small>
            <div className="table-wrap"><table><thead><tr><th>Time</th><th>Connection</th><th>Model prediction</th><th>Evidence type</th></tr></thead>
            <tbody>{aiPredictions.map(event => <tr key={event.id}>
              <td>{fmtTime(event.created_at)}</td>
              <td>{event.source_ip}:{event.source_port} → {event.destination_ip}:{event.destination_port}</td>
              <td>{event.predicted_class} · {(100 * event.confidence).toFixed(1)}%</td>
              <td>AI classification only</td>
            </tr>)}{aiPredictions.length === 0 && <tr><td colSpan="4">No non-Normal AI predictions in the last 60 seconds.</td></tr>}</tbody></table></div>
          </section>
          <section className="live-overview" aria-label="Behavioral port scan evidence">
            <h2>Behavioral scan candidates</h2>
            <small>{scanCandidates.length} exact flow matches to the port-scan rule in the last 60 seconds. A suspected scan is evidence for investigation, not confirmation of malicious intent.</small>
            <div className="table-wrap"><table><thead><tr><th>Time</th><th>Connection</th><th>AI prediction</th><th>Behavioral evidence</th></tr></thead>
            <tbody>{scanCandidates.map(event => <tr key={event.id} className="live-alert">
              <td>{fmtTime(event.created_at)}</td>
              <td>{event.source_ip}:{event.source_port} → {event.destination_ip}:{event.destination_port}</td>
              <td>{event.predicted_class} · {(100 * event.confidence).toFixed(1)}%</td>
              <td>{event.behavior}</td>
            </tr>)}{scanCandidates.length === 0 && <tr><td colSpan="4">No exact flow matches to a behavioral scan candidate in the last 60 seconds.</td></tr>}</tbody></table></div>
          </section>
          <details><summary>API connection and active model</summary>
          <div className="card" style={{ marginBottom: 16 }}>
            <h2 className="card-title">API connection</h2>
            <p>{API_BASE}</p>
            <p role="status">{evError ? `Connection error: ${evError}` : evLoading ? "Connecting…" : "Connected · dashboard refreshes every 5 seconds"}</p>
            <button className="btn-sample" onClick={fetchData}>Check connection</button>
          </div>
          <div className="card" style={{ marginBottom: 16 }}>
            <h2 className="card-title">Active Detection Model</h2>
            <p>{modelInfo?.model_type ?? "Loading model..."}</p>
            <p>{modelInfo?.model_version} | {modelInfo?.feature_count} features
              | {modelInfo?.class_count} categories</p>
            <p style={{ fontSize: 12, marginTop: 8 }}>
              {modelInfo?.class_names?.join(" | ")}
            </p>
            <p style={{ fontSize: 12, marginTop: 8 }}>
              Experimental model. Predictions are not confirmed attacks.
              Dashboard statistics include historical and replayed events.
            </p>
          </div>
          </details>
          </section>
          <section hidden={activeNav !== "history"} aria-label="History view">
          <div className="stats-grid">
            <StatCard label="All Stored Predictions" value={stats?.total_events}  Ic={ActivityIcon} iconBg="#EFF6FF" iconColor="#3B82F6" valueColor="#1D4ED8" />
            <StatCard label="Non-Normal AI Predictions"  value={stats?.total_alerts}  Ic={AlertIcon}    iconBg="#FEF2F2" iconColor="#EF4444" valueColor="#B91C1C" />
            <StatCard label="Normal Traffic"    value={stats?.normal_events} Ic={CheckIcon}    iconBg="#F0FDF4" iconColor="#22C55E" valueColor="#15803D" />
            <StatCard label="Non-Normal Prediction Rate" value={nonNormalPredictionRate}            Ic={BarIcon}      iconBg="#F5F3FF" iconColor="#8B5CF6" valueColor="#6D28D9" />
          </div>
          <div className="card" style={{ marginBottom: 16 }}>
            <h2 className="card-title">Historical Classification Distribution</h2>
            {Object.entries(stats?.attack_distribution ?? {})
              .sort((a, b) => b[1] - a[1])
              .map(([category, count]) => (
                <div key={category} style={{ marginTop: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <span>{category}</span>
                    <strong>{count}</strong>
                  </div>
                  <div style={{ background: "#E5E7EB", height: 7, borderRadius: 4 }}>
                    <div style={{
                      width: `${stats.total_events
                        ? count / stats.total_events * 100 : 0}%`,
                      background: category === "Normal" ? "#22C55E" : "#EF4444",
                      height: 7,
                      borderRadius: 4
                    }} />
                  </div>
                </div>
              ))}
          </div>
          <label className="history-search">Search latest 100 predictions
            <input type="search" value={historyQuery} onChange={e => setHistoryQuery(e.target.value)} placeholder="Flow ID, class, or IP address" />
          </label>
          <RecentTable events={events.filter(event => [event.flow_id, event.predicted_class, event.source_ip, event.destination_ip].some(value => String(value ?? "").toLowerCase().includes(historyQuery.toLowerCase())))} loading={evLoading} error={evError} />
          <BehavioralAlerts />
          </section>
          <section hidden={activeNav !== "predictions"} aria-label="Predictions view">
          <p className="view-description">Submit a saved sample or your own flow features to the active model. Results are saved in History.</p>
          <div className="two-col" ref={panelRef}>
            <PredictionPanel onResult={handleResult} />
            <ResultCard result={result} />
          </div>
          </section>
        </div>
      </div>
    </div>
  );
}
