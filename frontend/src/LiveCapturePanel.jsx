import React, { useEffect, useState } from "react";

export default function LiveCapturePanel({ api }) {
  const [interfaces, setInterfaces] = useState([]);
  const [adapter, setAdapter] = useState("");
  const [state, setState] = useState({});
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  async function call(path, init) {
    const res = await fetch(api + path, init);
    const data = await res.json();
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Capture API unavailable");
    return data;
  }
  useEffect(() => {
    let active = true;
    call("/api/demo/options").then(data => {
      if (!active) return;
      setInterfaces(data.interfaces);
      setAdapter(current => current || data.interfaces.find(line => /Wi-Fi|Wireless/i.test(line))?.split(".")[0] || data.interfaces.find(line => /Ethernet/i.test(line) && !/virtual|vEthernet/i.test(line))?.split(".")[0] || "");
    })
      .catch(e => { if (active) setError(e.message); });
    const refresh = () => call("/api/capture").then(data => { if (active) setState(data); })
      .catch(e => { if (active) setError(e.message); });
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
  return <section className="live-overview">
    <h2>Live network capture</h2>
    <p>Selected adapter → TShark → 10-second capture windows → CICFlowMeter → AI prediction API → database → live feed.</p>
    <label>Network adapter <select value={adapter} disabled={state.running} onChange={e => setAdapter(e.target.value)}>
      <option value="">Choose Wi-Fi, Ethernet, or loopback</option>
      {interfaces.map(line => <option key={line} value={line.split(".")[0]}>{line}</option>)}
    </select></label>{" "}
    <button onClick={toggle} disabled={pending || state.stopping || (!state.running && !adapter)}>
      {state.stopping ? "Stopping and finishing queued flows…" : state.running ? "Stop live capture" : "Start live capture"}
    </button>
    <p role="status">{state.running ? `Capture worker running on adapter ${state.interface}. Allow time for extraction and prediction.` : "Capture worker stopped."}</p>
    {state.exit_code != null && state.exit_code !== 0 && <p role="alert">Capture failed. See the capture log below.</p>}
    {error && <p role="alert">{error}</p>}
    <details><summary>Capture log</summary><pre style={{ whiteSpace: "pre-wrap", maxHeight: 240, overflow: "auto" }}>{state.log || "No capture started yet."}</pre></details>
  </section>;
}
