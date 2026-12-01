import React, { useEffect, useState } from "react";
import { apiRequest } from "./api";

function ActivityIcon() {
  return <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12" /></svg>;
}

export default function LiveCapturePanel({ api }) {
  const [interfaces, setInterfaces] = useState([]);
  const [adapter, setAdapter] = useState("");
  const [state, setState] = useState({});
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  async function call(path, init) {
    return apiRequest(api, path, init);
  }
  useEffect(() => {
    let active = true, refreshing = false;
    call("/api/demo/options").then(data => {
      if (!active) return;
      setInterfaces(data.interfaces);
      setAdapter(current => current || data.interfaces.find(line => /Wi-Fi|Wireless/i.test(line))?.split(".")[0] || data.interfaces.find(line => /Ethernet/i.test(line) && !/virtual|vEthernet/i.test(line))?.split(".")[0] || "");
    })
      .catch(e => { if (active) setError(e.message); });
    const refresh = async () => {if(refreshing)return;refreshing=true;
      try{const data=await call("/api/capture");if(active){setState(data);setError("")}}
      catch(e){if(active)setError(e.message)}finally{refreshing=false}};
    refresh();
    const timer = setInterval(refresh, 3000);
    return () => { active = false; clearInterval(timer); };
  }, [api]);
  async function toggle() {
    setPending(true); setError("");
    try {
      setState(await call(`/api/capture/${state.running ? "stop" : "start"}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ interface: Number(adapter) })
      }));
    } catch (e) { setError(e.message); }
    finally { setPending(false); }
  }
  return <section className="live-overview control-card capture-card">
    <div className="control-card-heading"><span className="control-icon capture-icon"><ActivityIcon /></span><div><p className="eyebrow">LAPTOP A · SENSOR</p><h2>Live packet capture</h2></div></div>
    <p className="control-description">NIC → TShark → 10-second PCAP windows → CICFlowMeter → prediction API → SQLite → live feed.</p>
    <label className="field-label">Network adapter <select value={adapter} disabled={state.running} onChange={e => setAdapter(e.target.value)}>
      <option value="">Choose Wi-Fi, Ethernet, or loopback</option>
      {interfaces.map(line => <option key={line} value={line.split(".")[0]}>{line}</option>)}
    </select></label>{" "}
    <button className={`btn-primary ${state.running ? "btn-stop" : ""}`} onClick={toggle} disabled={pending || state.stopping || (!state.running && !adapter)}>
      {state.stopping ? "Stopping and finishing queued flows…" : state.running ? "Stop live capture" : "Start live capture"}
    </button>
    <div className="capture-metrics"><span>State <strong>{state.state || "unknown"}</strong></span><span>Saved <strong>{state.persisted_predictions ?? 0}</strong></span><span>Pending <strong>{state.pending_windows ?? 0}</strong></span></div>
    <p className="panel-note" role="status">{state.running ? `Capturing on adapter ${state.interface}. New flows appear after extraction and prediction.` : "Capture is stopped."}</p>
    {state.exit_code != null && state.exit_code !== 0 && <p role="alert">Capture failed. See the capture log below.</p>}
    {error && <p role="alert">{error}</p>}
    <details className="log-details"><summary>Capture log</summary><pre>{state.log || "No capture started yet."}</pre></details>
  </section>;
}
