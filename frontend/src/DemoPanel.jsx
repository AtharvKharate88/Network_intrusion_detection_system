import React, { useCallback, useEffect, useState } from "react";

export default function DemoPanel({ api }) {
  const [addresses, setAddresses] = useState([]);
  const [address, setAddress] = useState("");
  const [port, setPort] = useState(8088);
  const [state, setState] = useState({});
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const call = useCallback(async (path, init) => {
    const response = await fetch(api + "/api/demo" + path, init);
    const data = await response.json();
    if (!response.ok) {
      const detail = data.detail;
      throw new Error(Array.isArray(detail) ? detail.map(item => `${item.loc?.slice(-1)[0] ?? "request"}: ${item.msg}`).join("; ") : detail || "Lab request failed");
    }
    return data;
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
      try { const data = await call(""); if (active) setState(data); }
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
  return <section className="live-overview">
    <h2>Laptop B test page</h2>
    <p>Start capture above on A’s network adapter. Open the pairing link on B to run live scenarios or separately labelled dataset tests.</p>
    {!state.url && <div className="lab-controls">
      <label>A’s LAN IPv4 address <select value={address} onChange={e => setAddress(e.target.value)}>
        <option value="">Choose A’s Wi-Fi / Ethernet address</option>
        {addresses.map(ip => <option key={ip}>{ip}</option>)}
      </select></label>
      <label>Page port <input type="number" min="1024" max="65535" value={port} onChange={e => setPort(e.target.value)} /></label>
      <p>Use the address on the same network as B. 127.0.0.1 is only for a same-laptop check; virtual adapters may not be reachable from B.</p>
    </div>}
    <button className="btn-primary" onClick={toggle} disabled={pending || (!state.url && !address)}>{pending ? "Working…" : state.url ? "Stop test page and runs" : "Start test page"}</button>
    {state.url && <div>
      <p><a href={state.url} target="_blank" rel="noreferrer">Open test page</a></p>
      <label>Copy this entire pairing link to B <input className="pairing-link" readOnly value={state.url} onFocus={e => e.target.select()} /></label>
      <p>HTTP tests run in B’s browser. For TCP/UDP tests, download and open the helper on B and paste this link. The page controls every test.</p>
    </div>}
    {error && <p role="alert">{error}</p>}
    {!!state.runs?.length && <div className="table-wrap"><table><thead><tr><th>Client</th><th>Live scenario</th><th>Service</th><th>Capture</th><th>Model label check · not validation</th></tr></thead><tbody>
      {state.runs.map(run => <tr key={run.id}><td>{run.client}</td><td>{run.scenario}</td><td>{run.state} · {run.requests} exchanges{run.errors.length ? ' · '+run.errors.join('; ') : ''}</td><td>{run.capture}</td><td>{run.detection}</td></tr>)}
    </tbody></table></div>}
    {!!state.results?.length && <details><summary>Recorded dataset / PCAP results</summary><table><thead><tr><th>Requested by</th><th>Recorded test</th><th>Result</th></tr></thead><tbody>{state.results.map((row,i)=><tr key={i}><td>{row.client}</td><td>{row.label??row.case}</td><td>{row.result}</td></tr>)}</tbody></table></details>}
  </section>;
}
