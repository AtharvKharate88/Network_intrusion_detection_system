import React, { useCallback, useEffect, useRef, useState } from "react";
import { SAMPLES } from "./samples";
import { apiRequest, normalizeApiBase } from "./api";
import DemoPanel from "./DemoPanel";
import LiveCapturePanel from "./LiveCapturePanel";

const API_BASE = normalizeApiBase(import.meta.env.VITE_API_URL);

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
  { id: "dashboard",   label: "Overview",   Ic: HomeIcon },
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
        <span className="sidebar-footer-mark" />
        <span>Network defense console</span>
      </div>
    </aside>
  );
}

function MobileNav({ active, onNav }) {
  return <nav className="mobile-nav" aria-label="Main navigation">
    {NAV.map(({ id, label, Ic }) => <button key={id} className={`mobile-nav-item${active === id ? " nav-active" : ""}`} aria-current={active === id ? "page" : undefined} onClick={() => onNav(id)}>
      <Ic /><span>{label}</span>
    </button>)}
  </nav>;
}

/* ─── topbar ──────────────────────────────────────────────────────────────── */
function TopBar({ apiLoading, apiError }) {
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 60000);
    return () => clearInterval(t);
  }, []);
  const dateStr = now.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric", year: "numeric" });
  const timeStr = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return (
    <header className="topbar">
      <div>
        <p className="greeting">{getGreeting()}, Admin 👋</p>
        <p className="topbar-date">{dateStr} · {timeStr}</p>
      </div>
      <div className={`connection-pill ${apiError ? "connection-error" : apiLoading ? "connection-loading" : "connection-ready"}`} role="status">
        <span className="connection-dot" />
        {apiError ? "API unavailable" : apiLoading ? "Connecting" : "API connected"}
      </div>
    </header>
  );
}

/* ─── stat card ───────────────────────────────────────────────────────────── */
function StatCard({ label, value, Ic, tone = "blue" }) {
  return (
    <div className={`stat-card tone-${tone}`}>
      <div className="stat-icon-wrap">
        <Ic size={18} />
      </div>
      <p className="stat-label">{label}</p>
      <p className="stat-value">{value ?? "—"}</p>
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
      const data = await apiRequest(API_BASE, "/api/predict", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(parsed),
      });
      onResult(data);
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
        const data = await apiRequest(API_BASE, "/api/behavioral-alerts?limit=50", { signal: controller.signal });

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
  const [historyQuery, setHistoryQuery] = useState("");

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" });
    if (activeNav === "predictions") panelRef.current?.querySelector("textarea")?.focus({ preventScroll: true });
  }, [activeNav]);

  const fetchInFlight = useRef(false);
  const fetchData = useCallback(async () => {
    if(fetchInFlight.current)return;
    fetchInFlight.current=true;
    try {
      const [evData, stData, activeModel, liveData] = await Promise.all([
        apiRequest(API_BASE, "/api/events?limit=100"),
        apiRequest(API_BASE, "/api/events/stats"),
        apiRequest(API_BASE, "/api/model"),
        apiRequest(API_BASE, "/api/events/live"),
      ]);
      setLive(liveData);
      setEvents(evData);
      setStats(stData);
      setModelInfo(activeModel);
      setEvError("");
    } catch (e) {
      setEvError(e.message || "Cannot reach the API.");
    } finally {
      fetchInFlight.current=false;
      setEvLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
    const t = setInterval(fetchData, 5000);
    return () => clearInterval(t);
  }, [fetchData]);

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
        <TopBar apiLoading={evLoading} apiError={evError} />
        <MobileNav active={activeNav} onNav={setActiveNav} />
        <div className="page-content">
          <h1 className="page-title">{NAV.find(item => item.id === activeNav).label}</h1>
          {activeNav === "dashboard" && <>
            <section className="overview-hero">
              <div>
                <p className="eyebrow">NETWORK DETECTION · LIVE</p>
                <h2>{liveStatus}</h2>
                <p>Packet capture, flow extraction, model predictions, and event storage in one view.</p>
              </div>
              <div className="hero-model">
                <span>ACTIVE MODEL</span>
                <strong>{modelInfo?.model_version || "Loading"}</strong>
                <small>{modelInfo ? `${modelInfo.feature_count} features · ${modelInfo.class_count} classes` : "Connecting to model service"}</small>
              </div>
            </section>

            <div className="stats-grid">
              <StatCard label="Live flows · 60 sec" value={live?.total} Ic={ActivityIcon} tone="blue" />
              <StatCard label="AI non-Normal · 60 sec" value={live?.flagged} Ic={AlertIcon} tone="teal" />
              <StatCard label="Latest live signal" value={live?.latest || "None"} Ic={ShieldIcon} tone="navy" />
              <StatCard label="Stored predictions" value={stats?.total_events} Ic={BarIcon} tone="blue" />
            </div>

            <div className="control-grid">
              <LiveCapturePanel api={API_BASE} />
              <DemoPanel api={API_BASE} />
            </div>

            <section className="live-overview feed-panel" aria-label="Live network monitor">
              <div className="section-heading">
                <div><p className="eyebrow">LAST 60 SECONDS</p><h2>Live flow feed</h2></div>
                <span className={`status-chip ${evError ? "status-error" : "status-live"}`}><span className="connection-dot" />{evError ? "Connection issue" : "Auto refresh · 5 sec"}</span>
              </div>
              <p className="panel-note">These rows are captured flow predictions. Model labels are investigation signals, not confirmed attacks.</p>
              <div className="table-wrap"><table><thead><tr><th>Time</th><th>Connection</th><th>AI prediction · score</th></tr></thead>
              <tbody>{liveEvents.map(event => <tr key={event.id} className={event.predicted_class !== "Normal" ? "live-alert" : ""}>
                <td>{fmtTime(event.created_at)}</td><td>{event.source_ip}:{event.source_port} → {event.destination_ip}:{event.destination_port}</td>
                <td><span className={`badge ${event.predicted_class === "Normal" ? "badge-normal" : "badge-attack"}`}>{event.predicted_class}</span> · {(100 * event.confidence).toFixed(1)}%</td>
              </tr>)}{liveEvents.length === 0 && <tr><td colSpan="3" className="td-empty">{evError ? "Cannot refresh live predictions. Check the backend status." : "No live predictions received yet. Start capture on the adapter carrying your traffic."}</td></tr>}</tbody></table></div>
              <p className="feed-updated">Last live report: {live?.last_report_at ? new Date(live.last_report_at).toLocaleString() : "No reports received"}</p>
            </section>

            <div className="two-col signal-grid">
              <section className="live-overview signal-panel" aria-label="AI attack predictions">
                <div className="section-heading"><div><p className="eyebrow">MODEL SIGNALS</p><h2>AI flagged flows</h2></div><span className="count-pill">{aiPredictions.length}</span></div>
                <p className="panel-note">Only non-Normal AI classifications appear here. Scores are uncalibrated.</p>
                <div className="table-wrap"><table><thead><tr><th>Time</th><th>Connection</th><th>Prediction</th></tr></thead><tbody>
                  {aiPredictions.map(event => <tr key={event.id}><td>{fmtTime(event.created_at)}</td><td>{event.source_ip}:{event.source_port} → {event.destination_ip}:{event.destination_port}</td><td><span className="badge badge-attack">{event.predicted_class}</span> · {(100 * event.confidence).toFixed(1)}%</td></tr>)}
                  {aiPredictions.length === 0 && <tr><td colSpan="3" className="td-empty">No non-Normal model signals in this window.</td></tr>}
                </tbody></table></div>
              </section>
              <section className="live-overview signal-panel" aria-label="Behavioral port scan evidence">
                <div className="section-heading"><div><p className="eyebrow">TRAFFIC BEHAVIOR</p><h2>Scan candidates</h2></div><span className="count-pill count-teal">{scanCandidates.length}</span></div>
                <p className="panel-note">Exact matches to the local port-scan rule. A candidate needs analyst review.</p>
                <div className="table-wrap"><table><thead><tr><th>Time</th><th>Connection</th><th>Evidence</th></tr></thead><tbody>
                  {scanCandidates.map(event => <tr key={event.id}><td>{fmtTime(event.created_at)}</td><td>{event.source_ip}:{event.source_port} → {event.destination_ip}:{event.destination_port}</td><td>{event.behavior}</td></tr>)}
                  {scanCandidates.length === 0 && <tr><td colSpan="3" className="td-empty">No exact flow matches to a scan candidate.</td></tr>}
                </tbody></table></div>
              </section>
            </div>

            <details className="model-details"><summary>Connection and model details</summary>
              <p>{evError ? `API error: ${evError}` : evLoading ? "Connecting to backend…" : `Backend connected · refreshes every 5 seconds · ${API_BASE || "same-origin API proxy"}`}</p>
              <p>{modelInfo?.model_type || "Model loading"} · {modelInfo?.model_version || "—"} · {modelInfo?.feature_count ?? "—"} features · {modelInfo?.class_count ?? "—"} classes</p>
              <p>{modelInfo?.class_names?.join(" · ")}</p>
              <p>Predictions are experimental model outputs. They are not confirmed attacks.</p>
            </details>
          </>}

          {activeNav === "history" && <>
            <div className="stats-grid">
              <StatCard label="Stored predictions" value={stats?.total_events} Ic={ActivityIcon} tone="blue" />
              <StatCard label="AI non-Normal" value={stats?.attack_events ?? stats?.total_alerts} Ic={AlertIcon} tone="teal" />
              <StatCard label="Normal traffic" value={stats?.normal_events} Ic={CheckIcon} tone="navy" />
              <StatCard label="Non-Normal share" value={nonNormalPredictionRate} Ic={BarIcon} tone="blue" />
            </div>
            <div className="card distribution-card">
              <div className="card-heading"><div><p className="eyebrow">ALL STORED EVENTS</p><h2 className="card-title">Prediction distribution</h2></div></div>
              <div className="distribution-list">{Object.entries(stats?.attack_distribution ?? {}).sort((a, b) => b[1] - a[1]).map(([category, count]) => (
                <div className="distribution-row" key={category}><div><span>{category}</span><strong>{count}</strong></div><div className="distribution-track"><span className={category === "Normal" ? "distribution-normal" : "distribution-attack"} style={{ width: `${stats?.total_events ? count / stats.total_events * 100 : 0}%` }} /></div></div>
              ))}{!Object.keys(stats?.attack_distribution ?? {}).length && <p className="empty-note">No stored predictions yet.</p>}</div>
            </div>
            <label className="history-search">Search recent predictions
              <input type="search" value={historyQuery} onChange={event => setHistoryQuery(event.target.value)} placeholder="Flow ID, class, or IP address" />
            </label>
            <RecentTable events={events.filter(event => [event.flow_id, event.predicted_class, event.source_ip, event.destination_ip].some(value => String(value ?? "").toLowerCase().includes(historyQuery.toLowerCase())))} loading={evLoading} error={evError} />
            <BehavioralAlerts />
          </>}

          {activeNav === "predictions" && <>
            <p className="view-description">Send a feature row to the active model. Each successful result is saved in History with its source marked as a manual prediction.</p>
            <div className="two-col prediction-layout" ref={panelRef}>
              <PredictionPanel onResult={handleResult} />
              <ResultCard result={result} />
            </div>
          </>}
        </div>
      </div>
    </div>
  );
}
