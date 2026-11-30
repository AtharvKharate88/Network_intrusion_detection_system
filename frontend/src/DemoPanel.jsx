import React, { useCallback, useEffect, useState } from "react";

export default function DemoPanel({ api }) {
  const [options, setOptions] = useState({ addresses: [], interfaces: [] });
  const [address, setAddress] = useState("");
  const [adapter, setAdapter] = useState("");
  const [state, setState] = useState({});
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const call = useCallback(async (path, init) => {
    const response = await fetch(api + "/api/demo" + path, init);
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Demo API unavailable");
    return data;
  }, [api]);

  useEffect(() => {
    let active = true;
    const report = e => { if (active) setError(e.message); };
    call("/options").then(data => {
      if (!active) return;
      setOptions(data);
      setAddress(data.addresses.find(ip => ip !== "127.0.0.1") || "127.0.0.1");
    }).catch(report);
    const refresh = () => call("").then(data => { if (active) setState(data); }).catch(report);
    refresh();
    const timer = setInterval(refresh, 2000);
    return () => { active = false; clearInterval(timer); };
  }, [call]);

  async function toggle() {
    setPending(true);
    setError("");
    try {
      setState(await call(state.url ? "/stop" : "/start", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ address, interface: Number(adapter) })
      }));
    } catch (e) { setError(e.message); }
    finally { setPending(false); }
  }

  return <section className="live-overview">
    <h2>Two-laptop test page</h2>
    <p>Live HTTP counts actual packets to the test page. Recorded attack buttons use saved dataset rows; their AI results appear in historical predictions, never in the live feed. Start Live network capture above to classify actual adapter traffic.</p>
    {state.url ? <p>Open on laptop B · <a href={state.url}>{state.url}</a></p> : <>
      <label>A’s LAN address <select value={address} onChange={e => setAddress(e.target.value)}>
        {options.addresses.map(ip => <option key={ip}>{ip}</option>)}
      </select></label>{" "}
      <label>Capture adapter <select value={adapter} onChange={e => setAdapter(e.target.value)}>
        <option value="">Choose A’s Wi-Fi or Ethernet adapter</option>
        {options.interfaces.map(line => <option key={line} value={line.split(".")[0]}>{line}</option>)}
      </select></label>{" "}
    </>}
    <button onClick={toggle} disabled={pending || (!state.url && (!address || !adapter))}>
      {state.url ? "Stop test page" : "Start test page"}
    </button>
    {error && <p role="alert">{error}</p>}
    {state.url && <p role="status">{state.capturing ? "Capturing" : "Capture stopped. Check Npcap and the selected adapter."} · {state.packets} live packets</p>}
    {state.results?.length > 0 && <table><thead><tr><th>Requested by</th><th>Test</th><th>Result</th></tr></thead>
      <tbody>{state.results.map((row, i) => <tr key={i}><td>{row.client}</td>
        <td>{row.case === "http" ? "Live HTTP" : "Recorded · " + (row.label ?? row.case)}</td><td>{row.result}</td></tr>)}</tbody></table>}
  </section>;
}
