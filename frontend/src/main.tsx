import { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { io } from "socket.io-client";
import {
  Activity,
  AudioWaveform,
  Box,
  Camera,
  ChartNoAxesCombined,
  Check,
  ChevronDown,
  ChevronRight,
  CircleAlert,
  CircleStop,
  Cpu,
  Droplet,
  FileClock,
  FlaskConical,
  LayoutDashboard,
  Menu,
  Moon,
  Play,
  Radio,
  Settings2,
  ShieldAlert,
  Smartphone,
  Square,
  Sun,
  Wifi,
  X,
} from "lucide-react";
import "@fontsource-variable/manrope";
import "@fontsource/ibm-plex-mono/latin-400.css";
import {
  api,
  clock,
  pageFromHash,
  pages,
  route,
  title,
  type Cmd,
  type Mode,
  type Page,
  type RegisteredDevice,
  type SmsMessage,
  type Snapshot,
} from "./model";
import { Overview, Pill } from "./components";
import { Analytics, Calibration, Lab, Live, Logs, Twin } from "./Views";
import { DeviceSmsManagement } from "./DeviceSms";
import "./style.css";

const navIcons = [
  LayoutDashboard,
  Camera,
  Box,
  AudioWaveform,
  ChartNoAxesCombined,
  Smartphone,
  Settings2,
  FileClock,
];
const descriptions: Record<Page, string> = {
  Overview: "Live status of your automated water collection station.",
  "Live camera": "Inspect bucket openings, tracking IDs and tap alignment.",
  "Digital twin":
    "Operate the three-position conveyor and exercise station faults.",
  "Signal laboratory":
    "Inspect incoming measurements and tune the signal filters.",
  Analytics: "Review metered water collection and supply history.",
  "Device & SMS Management":
    "Register household mobile phones, preview simulated SMS alerts and inspect notification history.",
  Calibration:
    "Configure measurement limits, alignment and device connections.",
  "Event log": "Review station transitions, operator actions and fault events.",
};
const pageTitles: Record<Page, string> = {
  Overview: "Station overview",
  "Live camera": "Live camera",
  "Digital twin": "Digital twin",
  "Signal laboratory": "Signal laboratory",
  Analytics: "Collection analytics",
  "Device & SMS Management": "Device & SMS management",
  Calibration: "Calibration & settings",
  "Event log": "Notifications & logs",
};
function App() {
  const [s, set] = useState<Snapshot | null>(null),
    [devices, setDevices] = useState<RegisteredDevice[]>([]),
    [smsHistory, setSmsHistory] = useState<SmsMessage[]>([]),
    [connected, online] = useState(false),
    [page, pageSet] = useState<Page>(pageFromHash(location.hash)),
    [dark, theme] = useState(localStorage.getItem("av-theme") === "dark"),
    [menu, openMenu] = useState(false),
    [modeDialog, modal] = useState(false),
    [selected, select] = useState<Mode>("simulation"),
    [msg, notify] = useState(""),
    [busy, setBusy] = useState(false);

  const deviceRevision = useRef(0);
  const refreshDevices = useCallback(async () => {
    const revision = ++deviceRevision.current;
    try {
      const [devs, notes] = await Promise.all([
        api<RegisteredDevice[]>("devices"),
        api<SmsMessage[]>("notifications"),
      ]);
      if (revision === deviceRevision.current) {
        setDevices(devs);
        setSmsHistory(notes);
      }
    } catch {
      // Initial fetch error handled by connection state.
    }
  }, []);

  useEffect(() => {
    const socket = io({ transports: ["websocket", "polling"] });
    let live = true;
    const receive = (v: Snapshot) => {
      if (live) {
        set(v);
        online(true);
      }
    };
    function reconnect() {
      api<Snapshot>("state").then(v => {
        if (live) { set(prev => prev && prev.ts > v.ts ? prev : v); online(true); }
      }).catch(() => online(false));
      refreshDevices();
    }
    reconnect();
    socket.on("connect", reconnect);
    socket.on("station", receive);
    socket.on(
      "simulation_status",
      (payload: {
        active: boolean;
        session_id: number | null;
        state: string;
        reading_status: string;
        sms_status: string;
      }) => {
        if (!live) return;
        set((prev) =>
          prev
            ? {
                ...prev,
                simulation_active: payload.active,
                sim_session_id: payload.session_id,
                state: payload.state,
                reading_status: payload.reading_status,
                sms_status: payload.sms_status,
              }
            : prev,
        );
      },
    );
    socket.on("device_update", (devs: RegisteredDevice[]) => {
      if (live) { deviceRevision.current++; setDevices(devs); }
    });
    socket.on("notification_received", (rec: SmsMessage) => {
      if (!live) return;
      setSmsHistory((prev) =>
        prev.some((x) => x.id === rec.id) ? prev : [rec, ...prev],
      );
      refreshDevices();
    });
    socket.on("sms_status_update", () => {
      if (live) refreshDevices();
    });
    socket.on("disconnect", () => online(false));
    socket.on("connect_error", () => online(false));
    const hash = () => {
      pageSet(pageFromHash(location.hash));
      openMenu(false);
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", hash);
    return () => {
      live = false;
      socket.disconnect();
      window.removeEventListener("hashchange", hash);
    };
  }, [refreshDevices]);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("av-theme", dark ? "dark" : "light");
  }, [dark]);
  useEffect(() => {
    if (!msg) return;
    const t = setTimeout(() => notify(""), 7000);
    return () => clearTimeout(t);
  }, [msg]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        modal(false);
        openMenu(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const go = (p: Page) => {
    location.hash = route(p);
    openMenu(false);
  };
  const cmd: Cmd = async (action, data = {}) => {
    setBusy(true);
    try {
      const v = await api<Snapshot>("control/" + action, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
      set(v);
      return true;
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e));
      return false;
    } finally {
      setBusy(false);
    }
  };
  const toggleSimulation = async () => {
    if (!s || s.mode === "hardware") return;
    setBusy(true);
    try {
      const endpoint = s.simulation_active
        ? "simulation/stop"
        : "simulation/start";
      const res = await api<{ snapshot: Snapshot }>(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      set(res.snapshot);
      await refreshDevices();
      notify(
        res.snapshot.simulation_active
          ? "Simulation ON — water supply session started"
          : "Simulation OFF — all current readings reset to zero",
      );
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  const completedDemo =
    s?.mode === "simulation" && s.state === "ALL_BUCKETS_FILLED";
  const toggleRun = async () => {
    if (s?.mode === "simulation") {
      if (completedDemo) {
        await cmd("simulation", { key: "replace", value: true });
        await toggleSimulation();
        return;
      }
      await toggleSimulation();
      return;
    }
    await cmd(s?.active ? "stop" : "start");
  };
  const pick = () => {
    select(s?.mode ?? "simulation");
    modal(true);
  };
  const render = () => {
    if (!s)
      return (
        <section className="panel empty">
          <Radio /> Waiting for the local backend on port 5050.
        </section>
      );
    switch (page) {
      case "Overview":
        return <Overview s={s} go={go} />;
      case "Digital twin":
        return <Twin s={s} cmd={cmd} />;
      case "Live camera":
        return <Live s={s} cmd={cmd} selectMode={pick} feedback={notify} />;
      case "Signal laboratory":
        return <Lab s={s} cmd={cmd} />;
      case "Analytics":
        return <Analytics s={s} />;
      case "Device & SMS Management":
        return (
          <DeviceSmsManagement
            s={s}
            devices={devices}
            notifications={smsHistory}
            refreshDevices={refreshDevices}
            feedback={notify}
          />
        );
      case "Calibration":
        return <Calibration s={s} cmd={cmd} />;
      case "Event log":
        return <Logs s={s} />;
    }
  };
  const simOn = s?.mode === "simulation" && s.simulation_active;
  return (
    <div className="app">
      {menu && (
        <button
          className="scrim"
          aria-label="Close menu"
          onClick={() => openMenu(false)}
        />
      )}
      <aside className={menu ? "open" : ""}>
        <div className="brand">
          <div className="brand-mark">
            <Droplet size={27} strokeWidth={2.2} />
            <i />
          </div>
          <div>
            <strong>
              Aqua<span>Vision</span>
            </strong>
            <small>STATION CONSOLE</small>
          </div>
        </div>
        <div className="workspace">
          <div className="station-icon">
            <Cpu size={19} />
          </div>
          <div>
            <b>Station 01</b>
            <small>Collection station</small>
          </div>
          <span
            className={
              "status-dot " + (s?.controller && connected ? "good" : "")
            }
          />
        </div>
        <nav>
          {pages.map((p, i) => {
            const Icon = navIcons[i];
            return (
              <div key={p}>
                {(i === 0 || i === 5) && (
                  <div className="nav-label">
                    {i === 0 ? "WORKSPACE" : "MANAGEMENT"}
                  </div>
                )}
                <a
                  href={"#" + route(p)}
                  aria-current={page === p ? "page" : undefined}
                  className={page === p ? "active" : ""}
                >
                  <Icon size={18} />
                  {p}
                  {page === p && <i />}
                </a>
              </div>
            );
          })}
        </nav>
        <div className="side-bottom">
          <div className="side-status">
            <Radio size={15} />
            <span>{connected ? "Console connected" : "Console offline"}</span>
            <i className={"status-dot " + (connected ? "good" : "")} />
          </div>
          <div className="signature">
            <span className="forge-mark">SF</span>
            <div>
              <b>SignalForge</b>
              <small>IoT & Image Processing</small>
            </div>
          </div>
        </div>
      </aside>
      <main>
        <header>
          <div className="crumb">
            <button
              className="hamburger square-btn"
              aria-label="Open navigation"
              onClick={() => openMenu(true)}
            >
              <Menu size={18} />
            </button>
            <LayoutDashboard size={15} />
            <span>Workspace</span>
            <ChevronRight size={13} />
            <b>{page}</b>
          </div>
          <div className="head-actions">
            <time className="mono">{s ? clock(s.ts) : "—"}</time>
            <button
              type="button"
              role="switch"
              aria-checked={!!simOn}
              aria-label="Global simulation toggle"
              disabled={busy || !connected || s?.mode !== "simulation"}
              className={"sim-toggle " + (simOn ? "on" : "")}
              onClick={toggleSimulation}
              title={
                s?.mode === "hardware"
                  ? "Hardware mode active — switch to Simulation mode first"
                  : simOn
                    ? "Turn simulation OFF and reset readings"
                    : "Turn simulation ON"
              }
            >
              <span>Simulation {simOn ? "ON" : "OFF"}</span>
              <i className={"switch " + (simOn ? "on" : "")} />
            </button>
            {s && s.mode !== "hardware" && (
              <Pill tone={simOn ? "green" : "neutral"}>SIMULATION MODE</Pill>
            )}
            <button className="mode-button" onClick={pick}>
              <FlaskConical size={14} />
              {title(s?.mode ?? "simulation")} mode
              <ChevronDown size={13} />
            </button>
            <button
              className="square-btn"
              aria-label="Toggle color theme"
              onClick={() => theme(!dark)}
            >
              {dark ? <Sun size={16} /> : <Moon size={16} />}
            </button>
          </div>
        </header>
        <div className="content">
          <div className="page-kicker">
            <span /> STATION CONTROL
          </div>
          <div className="heading">
            <div>
              <h1>{pageTitles[page]}</h1>
              <p>{descriptions[page]}</p>
            </div>
            <div className="controls">
              {s?.reason ? (
                <button
                  disabled={busy || !connected}
                  className="btn"
                  onClick={() => cmd("acknowledge")}
                >
                  <ShieldAlert size={15} />
                  Acknowledge
                </button>
              ) : (
                <button
                  disabled={busy || !connected}
                  className="btn"
                  onClick={toggleRun}
                >
                  {s?.active || simOn ? (
                    <Square size={12} />
                  ) : (
                    <Play size={14} />
                  )}{" "}
                  {s?.mode === "simulation"
                    ? simOn
                      ? "Stop simulation"
                      : completedDemo
                        ? "New demo run"
                        : "Start simulation"
                    : s?.active
                      ? "Stop run"
                      : "Start run"}
                </button>
              )}
              <button
                className="btn danger"
                disabled={!connected}
                onClick={() => cmd("emergency")}
              >
                <CircleStop size={16} />
                Emergency stop
              </button>
            </div>
          </div>
          {!connected && s && (
            <div role="alert" className="alert">
              <CircleAlert size={16} />
              Connection lost. Showing last received readings.
            </div>
          )}
          {s?.reason && (
            <div role="alert" className="alert">
              <ShieldAlert size={16} />
              {s.reason}
            </div>
          )}
          {page === "Overview" && (
            <div className="section-label">
              <div>
                <span className="live-dot" />
                Station telemetry
              </div>
              <span className="tiny-code">
                {s?.mode === "hardware"
                  ? "ESP32 TELEMETRY"
                  : simOn
                    ? "SIMULATION MODE · ACTIVE"
                    : "SIMULATION MODE · INACTIVE (0 VALUES)"}
              </span>
            </div>
          )}
          {render()}
          <footer>
            <span>
              <Wifi size={13} />
              {s?.controller ? "Controller online" : "Controller offline"}
              <i /> <Camera size={13} />
              {s?.mode === "simulation"
                ? simOn
                  ? "Camera simulation active"
                  : "Camera simulation: Inactive"
                : s?.camera
                  ? "Camera online"
                  : "Camera offline"}
            </span>
            <span className="mono">AQUAVISION / AV–01</span>
          </footer>
        </div>
      </main>
      {modeDialog && (
        <div className="overlay" onClick={() => modal(false)}>
          <div
            className="dialog"
            role="dialog"
            aria-modal="true"
            aria-label="Select operating mode"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="panel-head">
              <h2>Operating mode</h2>
              <button
                className="square-btn"
                aria-label="Close"
                onClick={() => modal(false)}
              >
                <X size={17} />
              </button>
            </div>
            <div className="form-body">
              {(["simulation", "webcam", "hardware"] as Mode[]).map((m, i) => (
                <button
                  autoFocus={i === 0}
                  key={m}
                  className={"mode-choice " + (m === selected ? "chosen" : "")}
                  onClick={() => select(m)}
                >
                  <span>
                    <b>{title(m)}</b>
                    <small>
                      {
                        [
                          "Virtual sensors, camera and actuators",
                          "Live video with simulated sensors and actuators",
                          "ESP32 telemetry, real actuators and MJPEG camera",
                        ][i]
                      }
                    </small>
                  </span>
                  {selected === m && <Check size={17} />}
                </button>
              ))}
              {(s?.active || simOn) && selected !== s?.mode && (
                <p className="hint">
                  Stop the current run before changing modes.
                </p>
              )}
              <button
                className="btn primary"
                disabled={
                  busy ||
                  !connected ||
                  ((s?.active || simOn) && selected !== s?.mode)
                }
                onClick={async () => {
                  if (
                    await cmd("mode", {
                      mode: selected,
                      confirm: selected === "hardware",
                    })
                  )
                    modal(false);
                }}
              >
                {selected === "hardware"
                  ? "Activate physical hardware"
                  : "Apply mode"}
              </button>
            </div>
          </div>
        </div>
      )}
      {msg && (
        <div role="status" className="toast">
          <Activity size={15} />
          {msg}
          <button onClick={() => notify("")} aria-label="Dismiss message">
            <X size={14} />
          </button>
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
