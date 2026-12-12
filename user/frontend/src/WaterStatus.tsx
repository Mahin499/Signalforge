import { useState } from "react";
import { Activity, Bell, ChartNoAxesCombined, CheckCheck, ChevronDown, Clock3, Droplet, Gauge, Radio, Ticket, Timer, Waves } from "lucide-react";
import { AreaChart, Area, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Session } from "./simulation";
import { duration, Metric, timeLabel } from "./ui";

function TapMonitor({ session, openQueue }: { session: Session | null; openQueue: () => void }) {
  const flowing = !!session?.flowing;
  return <section className="tap-hero" aria-labelledby="tap-status">
    <div className="hero-pattern" aria-hidden="true" />
    <div className="hero-contours" aria-hidden="true" />
    <div className="hero-copy">
      <div className="hero-kicker"><Radio size={16} /> Community tap</div>
      <h2 id="tap-status">{flowing ? "Water is flowing" : session ? "Water unavailable" : "Tap on standby"}</h2>
      <p>{flowing ? "Water is available at the tap. Book your collection turn below."
        : session ? "The supply is paused. Bookings reopen when water returns."
          : "Turn on simulation to monitor water flow and book your collection turn."}</p>
      <button className="hero-book" disabled={!flowing} onClick={openQueue}><Ticket size={17} />Book Water</button>
    </div>
    <div className="tap-stage" aria-hidden="true">
      <div className="orbit orbit-one" /><div className="orbit orbit-two" /><div className="orbit orbit-three" />
      <span className="sight sight-one">+</span><span className="sight sight-two">+</span>
      <div className="faucet"><img alt="" src="/community-tap.png" />{flowing && <div className="flow-stream" />}</div>
    </div>
    <span className={`hero-status ${session ? (flowing ? "available" : "unavailable") : ""}`}><i className="dot" />{session ? (flowing ? "Available" : "Unavailable") : "Idle"}</span>
  </section>;
}

function PressureHistory({ session }: { session: Session | null }) {
  const [windowSize, setWindowSize] = useState(60);
  const data = session?.readings.filter(r => r.at > session.now - windowSize * 1000) ?? [];
  return <section className="surface chart-panel">
    <div className="panel-heading">
      <div className="panel-title"><span className="heading-icon"><Activity size={20} /></span><h2>Water availability</h2></div>
      <label className="range-control"><select aria-label="Graph time range" value={windowSize} onChange={e => setWindowSize(Number(e.target.value))}>
        <option value={60}>Last minute</option><option value={300}>Last 5 minutes</option>
      </select><ChevronDown size={13} /></label>
    </div>
    <div className="graph-key"><i />Water pressure <span>(bar)</span></div>
    {session ? <div className="chart-canvas" aria-label="Live simulated water pressure graph">
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <AreaChart data={data} margin={{ top: 12, right: 9, bottom: 0, left: -31 }}>
          <defs><linearGradient id="pressure-fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#527bff" stopOpacity={0.26}/><stop offset="100%" stopColor="#527bff" stopOpacity={0.015}/></linearGradient></defs>
          <CartesianGrid vertical={false} stroke="#e4eaf2" strokeDasharray="4 5" />
          <XAxis dataKey="at" type="number" domain={[session.now - windowSize * 1000, session.now]} tickFormatter={v => timeLabel(v, true)} tick={{ fill: "#65758e", fontSize: 11 }} axisLine={false} tickLine={false} minTickGap={26} />
          <YAxis domain={[0,4]} ticks={[0,1,2,3,4]} tick={{ fill: "#65758e", fontSize: 11 }} axisLine={false} tickLine={false}/>
          <Tooltip labelFormatter={v => timeLabel(Number(v), true)} formatter={v => [Number(v).toFixed(2) + " bar", "Pressure"]} />
          <Area type="linear" dataKey="pressure" stroke="#4265ef" strokeWidth={2.5} fill="url(#pressure-fill)" dot={data.length === 1} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div> : <div className="graph-empty">
      <div className="grid-lines" aria-hidden="true"><i/><i/><i/><i/></div>
      <div className="empty-copy"><span className="empty-symbol chart-symbol"><ChartNoAxesCombined size={23} /></span>
        <strong>No readings yet</strong><p>Enable simulation to see the live graph.</p></div>
    </div>}
  </section>;
}

function Notifications({ session }: { session: Session | null }) {
  return <section className="surface notifications">
    <div className="panel-heading"><div className="panel-title"><span className="heading-icon"><Bell size={19} /></span><h2>Notifications</h2></div>
      <span className="count-badge">{session?.notices.length ?? 0}</span></div>
    {session ? <ol className="notice-list" aria-live="polite" aria-relevant="additions">
      {session.notices.map((n, i) => <li key={`${n.at}-${n.text}-${session.notices.length === 24 ? i : ""}`}>
        <span className={`notice-icon ${n.kind}`}>{n.kind === "arrival" ? <Droplet size={16}/> : n.kind === "pause" ? <Waves size={16}/> : <CheckCheck size={16}/>}</span>
        <div><div className="notice-meta"><strong>{n.kind === "arrival" ? "Water arrived" : n.kind === "pause" ? "Supply paused" : "Booking update"}</strong><time>{timeLabel(n.at)}</time></div><p>{n.text}</p></div>
      </li>)}</ol> : <div className="notice-empty empty-copy"><span className="empty-symbol"><Bell size={23}/></span>
        <strong>All quiet here</strong><p>Water alerts will appear here.</p></div>}
  </section>;
}

export function WaterStatus({session, openQueue}: {session: Session | null; openQueue: () => void}) {
  return <div className="view-layout">
    <TapMonitor session={session} openQueue={openQueue}/>
    <div className="stats-grid">
      <Metric icon={Gauge} tone="violet" label="Water pressure" value={session?.pressure.toFixed(2)} unit="bar" />
      <Metric icon={Clock3} tone="teal" label="Water arrival" value={session ? timeLabel(session.arrival) : undefined} unit={session ? undefined : "local time"} />
      <Metric icon={Timer} tone="amber" label="Availability duration" value={session ? duration(session.flowing ? Math.round((session.changesAt - session.arrival) / 1000) : 0) : undefined} unit={session ? undefined : "min"} />
    </div>
    <div className="detail-grid"><PressureHistory session={session}/><Notifications session={session}/></div>
  </div>;
}
