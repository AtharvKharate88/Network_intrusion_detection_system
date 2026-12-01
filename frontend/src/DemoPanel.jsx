import React, { useCallback, useEffect, useState } from "react";
import { apiRequest } from "./api";

function ShieldIcon() {
  return <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /></svg>;
}

export default function DemoPanel({ api }) {
  const [addresses, setAddresses] = useState([]);
  const [address, setAddress] = useState("");
  const [port, setPort] = useState(8088);
  const [state, setState] = useState({});
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const call = useCallback(async (path, init) => {
    return apiRequest(api, "/api/demo" + path, init);
  }, [api]);
  useEffect(() => {
    let active = true, refreshing = false;
    call("/options").then(data => {
      if (!active) return;
      setAddresses(data.addresses);
      setAddress(current => current || data.addresses.find(ip => ip.startsWith("192.168.")) || data.addresses.find(ip => !ip.startsWith("127.")) || "");
    })
      .catch(e => { if (active) setError(e.message); });
    const refresh = async () => {
      if (refreshing) return;
      refreshing = true;
      try { const data = await call(""); if (active) { setState(data); setError(""); } }
      catch (e) { if (active) setError(e.message); }
      finally { refreshing = false; }
    };
    refresh(); const timer = setInterval(refresh, 3000);
    return () => { active = false; clearInterval(timer); };
  }, [call]);
  async function toggle() {
    setPending(true); setError("");
    try {
      setState(await call(state.url ? "/stop" : "/start", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ address, port: Number(port) })
      }));
    } catch (e) { setError(e.message); }
    finally { setPending(false); }
  }
  return <section className="live-overview control-card test-page-card">
    <div className="control-card-heading"><span className="control-icon lab-icon"><ShieldIcon /></span><div><p className="eyebrow">LAPTOP B · SAFE TEST TARGET</p><h2>Paired test page</h2></div></div>
    <p className="control-description">Start capture on A, then launch the temporary target and open its one-time link on B.</p>
    {!state.url && <div className="lab-controls">
      <label className="field-label">A’s LAN IPv4 address <select value={address} onChange={e => setAddress(e.target.value)}>
        <option value="">Choose A’s Wi-Fi / Ethernet address</option>
        {addresses.map(ip => <option key={ip}>{ip}</option>)}
      </select></label>
      <label className="field-label">Page port <input type="number" min="1024" max="65535" value={port} onChange={e => setPort(e.target.value)} /></label>
      <p className="panel-note">Use A’s address on the same private network as B. 127.0.0.1 only works for a same-laptop check.</p>
    </div>}
    <button className={`btn-primary ${state.url ? "btn-stop" : ""}`} onClick={toggle} disabled={pending || (!state.url && !address)}>{pending ? "Working…" : state.url ? "Stop test page" : "Start test page"}</button>
    {state.url && <div>
      <p className="pairing-open"><a href={state.url} target="_blank" rel="noreferrer">Open paired test page</a></p>
      <label className="field-label">Pairing link for B <input className="pairing-link" readOnly value={state.url} onFocus={e => e.target.select()} /></label>
      <p className="panel-note">Browser scenarios run on B. For TCP/UDP scenarios, open the helper on B and paste this link.</p>
    </div>}
    {error && <p role="alert">{error}</p>}
    {!!state.runs?.length && <div className="table-wrap"><table><thead><tr><th>Client</th><th>Live scenario</th><th>Service</th><th>Capture</th><th>Model label check · not validation</th></tr></thead><tbody>
      {state.runs.map(run => <tr key={run.id}><td>{run.client}</td><td>{run.scenario}</td><td>{run.state} · {run.requests} exchanges{run.errors.length ? ' · '+run.errors.join('; ') : ''}</td><td>{run.capture}</td><td>{run.detection}</td></tr>)}
    </tbody></table></div>}
    {!!state.results?.length && <details><summary>Recorded dataset / PCAP results</summary><table><thead><tr><th>Requested by</th><th>Recorded test</th><th>Result</th></tr></thead><tbody>{state.results.map((row,i)=><tr key={i}><td>{row.client}</td><td>{row.label??row.case}</td><td>{row.result}</td></tr>)}</tbody></table></details>}
  </section>;
}
