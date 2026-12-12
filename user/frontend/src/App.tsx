import { useRef, useState, type KeyboardEvent } from "react";
import { CalendarDays, Droplets, FlaskConical, ListOrdered, Radio, Waves } from "lucide-react";
import { BookingQueue } from "./BookingQueue";
import { WaterStatus } from "./WaterStatus";
import { myBooking, turnMessage, useSimulation } from "./simulation";

const tabs = ["Water Status", "Booking Queue"] as const;
type Tab = typeof tabs[number];

function Brand() {
  return <div className="brand" aria-label="AquaQueue">
    <span className="brand-mark" aria-hidden="true">
      <svg viewBox="0 0 32 32" fill="none">
        <path d="M16 3C13 8.2 6.5 14.5 6.5 20a9.5 9.5 0 0 0 19 0C25.5 14.5 19 8.2 16 3Z" fill="white"/>
        <path d="M8 20.1c3.3-3.1 6.5.5 9.7.6 2.3.1 4.3-1.2 6.5-2.5" stroke="#3863ef" strokeWidth="2.6" strokeLinecap="round"/>
      </svg>
    </span>
    <span>Aqua<span className="brand-blue">Queue</span></span>
  </div>;
}

export default function App() {
  const { session, toggle, act } = useSimulation();
  const [tab, setTab] = useState<Tab>("Water Status");
  const tabButtons = useRef<(HTMLButtonElement | null)[]>([]);
  const water = tab === "Water Status";
  const mine = session && myBooking(session);
  const turn = mine?.status === "Checking in" && session?.flowing;
  const date = new Date(session?.now ?? Date.now());
  function changeTab(next: Tab, focus = false) {
    setTab(next);
    if (focus) tabButtons.current[tabs.indexOf(next)]?.focus();
  }
  function navigate(event: KeyboardEvent<HTMLButtonElement>) {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const next = event.key === "Home" ? tabs[0] : event.key === "End" ? tabs[1] : tabs[water ? 1 : 0];
    changeTab(next, true);
  }
  return <div className="app-shell">
    <header className="topbar">
      <div className="shell-width header-inner">
        <Brand />
        <nav aria-label="Main navigation">
          <div className="tabs" role="tablist" aria-label="AquaQueue views">
            {tabs.map((name, i) => {
              const Icon = i === 0 ? Waves : ListOrdered;
              return <button key={name} id={`tab-${i}`} role="tab" aria-selected={tab === name}
                aria-controls={`panel-${i}`} tabIndex={tab === name ? 0 : -1}
                ref={node => { tabButtons.current[i] = node; }}
                className={`nav-tab ${tab === name ? "selected" : ""}`}
                onKeyDown={navigate} onClick={() => changeTab(name)}>
                <Icon size={17} />{name}
              </button>;
            })}
          </div>
        </nav>
        <button role="switch" aria-label="Simulation" aria-checked={!!session} onClick={toggle} className="simulation-switch">
          <FlaskConical size={16} className="simulation-icon" />
          <span>Simulation</span><span className={`toggle-track ${session ? "on" : ""}`} aria-hidden="true"><i /></span>
          <span className={`toggle-word ${session ? "on" : ""}`}>{session ? "ON" : "OFF"}</span>
        </button>
      </div>
    </header>
    <main className="shell-width main-area" id={water ? "panel-0" : "panel-1"} role="tabpanel" aria-labelledby={water ? "tab-0" : "tab-1"}>
      <div className="page-intro">
        <div><h1>{tab}</h1><p>{water ? "Monitor water availability at your community tap." : "Book a collection turn and follow the live queue."}</p></div>
        <span className="date-label"><CalendarDays size={15} />{date.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" })}</span>
      </div>
      <div aria-live="polite" aria-atomic="true">
        {turn && <div className="turn-alert"><Radio size={19} /><strong>{turnMessage}</strong>
          {water && <button onClick={() => changeTab("Booking Queue", true)}>View pass</button>}</div>}
      </div>
      {water ? <WaterStatus session={session} openQueue={() => changeTab("Booking Queue", true)} />
        : <BookingQueue session={session} act={act} />}
    </main>
    <footer className="shell-width footer"><span><Droplets size={14} /> AquaQueue</span><span><i className={`dot ${session ? "green" : ""}`} />Simulation {session ? "running" : "off"}</span></footer>
  </div>;
}
