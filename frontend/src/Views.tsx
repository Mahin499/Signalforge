import { useEffect, useState, type FormEvent, type MouseEvent } from "react";
import {
  Activity,
  AlertTriangle,
  CalendarDays,
  Camera,
  Download,
  Layers3,
  Radio,
  Save,
  Settings2,
  SlidersHorizontal,
  Upload,
  Waves,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Panel, Pill, Queue, Schematic, Trend, EventList } from "./components";
import {
  api,
  clock,
  number,
  title,
  type Cmd,
  type Log,
  type Snapshot,
} from "./model";

function Switch({
  label,
  checked,
  act,
}: {
  label: string;
  checked: boolean;
  act: () => void;
}) {
  return (
    <button
      role="switch"
      aria-checked={checked}
      onClick={act}
      className="switch-line"
    >
      <span>{label}</span>
      <i className={"switch " + (checked ? "on" : "")} />
    </button>
  );
}
export function Twin({ s, cmd }: { s: Snapshot; cmd: Cmd }) {
  const sim = (key: string, value: boolean, slot?: number) =>
    cmd("simulation", { key, value, slot });
  const simOff = s.mode === "simulation" && !s.simulation_active;
  return (
    <>
      {simOff && (
        <div role="status" className="alert info-alert">
          Simulation is OFF. Toggle Simulation ON in the header to run the
          digital twin and generate live telemetry.
        </div>
      )}
      <div className="overview-grid">
        <Schematic s={s} />
        <Queue s={s} />
      </div>
      {s.mode !== "hardware" && (
        <div className="two-col">
          <Panel title="Plant controls" icon={SlidersHorizontal}>
            <div className="form-body">
              <Switch
                label="Water supply available"
                checked={!!s.inlet}
                act={() => sim("supply", !s.inlet)}
              />
              {s.present.map((p, i) => (
                <Switch
                  key={i}
                  label={"Bucket 0" + (i + 1) + " present"}
                  checked={!!p}
                  act={() => sim("present", !p, i)}
                />
              ))}
              <button
                className="btn"
                disabled={
                  s.active || !["IDLE", "ALL_BUCKETS_FILLED"].includes(s.state)
                }
                onClick={() => sim("replace", true)}
              >
                Load three empty buckets
              </button>
            </div>
          </Panel>
          <Panel title="Fault injection" icon={AlertTriangle}>
            <div className="form-body">
              {Object.entries({
                ultrasonic: "Invalid ultrasonic echo",
                camera: "Camera disconnected",
                pressure: "Pressure sensor failure",
                obstruction: "Conveyor obstruction",
                no_flow: "No delivery flow",
                leak: "Unexpected flow",
                alignment: "Bucket misaligned",
                connection: "Controller offline",
              })
                .filter(
                  ([key]) =>
                    s.mode !== "webcam" ||
                    !["alignment", "camera"].includes(key),
                )
                .map(([k, v]) => (
                  <Switch
                    key={k}
                    label={v}
                    checked={s.faults.includes(k)}
                    act={() => sim(k, !s.faults.includes(k))}
                  />
                ))}
            </div>
          </Panel>
        </div>
      )}
    </>
  );
}
export function Live({
  s,
  cmd,
  selectMode,
  feedback,
}: {
  s: Snapshot;
  cmd: Cmd;
  selectMode: () => void;
  feedback: (msg: string) => void;
}) {
  const [key, setKey] = useState(0);
  const [tool, setTool] = useState<"tap" | "roi" | null>(null);
  const [corner, setCorner] = useState<number[] | null>(null);
  async function pickPoint(e: MouseEvent<HTMLImageElement>) {
    if (!tool || s.active) return;
    const img = e.currentTarget,
      r = img.getBoundingClientRect();
    const scale = Math.min(
      r.width / img.naturalWidth,
      r.height / img.naturalHeight,
    );
    if (!Number.isFinite(scale) || !scale) return;
    const w = img.naturalWidth * scale,
      h = img.naturalHeight * scale;
    const x = (e.clientX - r.left - (r.width - w) / 2) / w;
    const y = (e.clientY - r.top - (r.height - h) / 2) / h;
    if (x < 0 || x > 1 || y < 0 || y > 1) return;
    if (tool === "roi" && !corner) {
      setCorner([x, y]);
      return;
    }
    const changes =
      tool === "tap"
        ? { tap_x: x, tap_y: y }
        : {
            roi_x: Math.min(x, corner![0]),
            roi_y: Math.min(y, corner![1]),
            roi_w: Math.abs(x - corner![0]),
            roi_h: Math.abs(y - corner![1]),
          };
    if (await cmd("calibrate", changes)) feedback("Camera calibration saved");
    setTool(null);
    setCorner(null);
  }
  async function change(file?: File) {
    try {
      const body = new FormData();
      if (file) body.append("file", file);
      await api("camera/source", { method: "POST", body });
      setKey((x) => x + 1);
      feedback("Camera input changed");
    } catch (e) {
      feedback(String(e));
    }
  }
  return (
    <div className="overview-grid">
      <Panel
        title="Camera feed"
        icon={Camera}
        extra={
          <Pill tone={s.cam.online ? "green" : "neutral"}>
            {s.cam.source ?? "Simulation"}
          </Pill>
        }
      >
        <div className="camera-view">
          {s.mode !== "simulation" && s.cam.online ? (
            <img
              key={key}
              src={"/api/camera/stream?source=" + key}
              alt="Annotated bucket camera feed"
              onClick={pickPoint}
              style={{ cursor: tool ? "crosshair" : "default" }}
            />
          ) : (
            <div>
              <Camera size={38} />
              <h3>
                {s.mode === "simulation"
                  ? "No camera in simulation"
                  : "Waiting for camera frames"}
              </h3>
              <p>
                {s.mode === "simulation"
                  ? "Choose webcam mode to inspect a live feed or a test file."
                  : "Check the selected source and camera connection."}
              </p>
              {s.mode === "simulation" && (
                <button className="btn" onClick={selectMode}>
                  Select camera mode
                </button>
              )}
            </div>
          )}
        </div>
        {s.cam.online && !s.active && (
          <div className="form-body">
            <div className="controls">
              <button
                className="btn"
                onClick={() => {
                  setTool("tap");
                  setCorner(null);
                }}
              >
                Set tap centre
              </button>
              <button
                className="btn"
                onClick={() => {
                  setTool("roi");
                  setCorner(null);
                }}
              >
                Select ROI
              </button>
              {tool && (
                <button className="btn" onClick={() => setTool(null)}>
                  Cancel
                </button>
              )}
            </div>
            {tool && (
              <p role="status">
                {tool === "tap"
                  ? "Select the tap centre in the frame."
                  : corner
                    ? "Select the opposite corner. The ROI must contain the tap."
                    : "Select the first corner of the region of interest."}
              </p>
            )}
          </div>
        )}
      </Panel>
      <Panel title="Detection status" icon={Radio}>
        <div className="form-body">
          {[
            ["Frame rate", number(s.cam.fps, 1) + " FPS"],
            [
              "Bucket detected",
              s.cam.seen == null ? "—" : s.cam.seen ? "Yes" : "No",
            ],
            ["Tracking IDs", s.cam.tracks?.join(", ") || "—"],
            [
              "Alignment error",
              number(s.cam.error == null ? null : s.cam.error * 100, 1) + "%",
            ],
            ["Sensor source", s.mode === "hardware" ? "ESP32" : "Simulated"],
          ].map(([k, v]) => (
            <div className="kv" key={k}>
              <span>{k}</span>
              <b>{v}</b>
            </div>
          ))}
          {s.mode === "webcam" && (
            <>
              <button
                className="btn"
                disabled={s.active}
                onClick={() => change()}
              >
                <Camera size={15} /> Use configured webcam
              </button>
              <label className={"btn upload " + (s.active ? "disabled" : "")}>
                <Upload size={15} /> Upload image or video
                <input
                  disabled={s.active}
                  type="file"
                  accept=".jpg,.jpeg,.png,.mp4,.avi,.mov"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) change(f);
                    e.target.value = "";
                  }}
                />
              </label>
              <p className="hint">
                Stop the run to change input. Configure the camera index on
                Calibration.
              </p>
            </>
          )}
        </div>
      </Panel>
    </div>
  );
}

const fields: Record<string, string> = {
  empty_cm: "Empty distance (cm)",
  full_cm: "Target distance (cm)",
  minimum_cm: "Minimum range (cm)",
  maximum_level: "Cutoff level (%)",
  litres_per_cm: "Container geometry (L/cm, 0 disables)",
  median_window: "Median samples (odd)",
  outlier_cm: "Outlier limit (cm)",
  interval_ms: "Sample interval (ms)",
  threshold_kpa: "Supply threshold (kPa)",
  hysteresis_kpa: "Pressure hysteresis (kPa)",
  pressure_window: "Pressure average samples",
  debounce_s: "Supply debounce (s)",
  pressure_gain: "Pressure gain",
  pressure_offset: "Pressure offset (kPa)",
  pulses_per_litre: "Flow pulses per litre",
  max_fill_s: "Maximum filling time (s)",
  motor_timeout_s: "Conveyor timeout (s)",
  tap_x: "Tap centre X (0–1)",
  tap_y: "Tap centre Y (0–1)",
  tolerance: "Alignment tolerance (frame width)",
  roi_x: "ROI left",
  roi_y: "ROI top",
  roi_w: "ROI width",
  roi_h: "ROI height",
  webcam_index: "USB camera index",
  mqtt_host: "MQTT host",
  mqtt_port: "MQTT port",
  camera_url: "ESP32-CAM stream URL",
};
const groups: Record<string, string[]> = {
  "Water level": [
    "empty_cm",
    "full_cm",
    "minimum_cm",
    "maximum_level",
    "litres_per_cm",
    "median_window",
    "outlier_cm",
    "interval_ms",
  ],
  "Pressure & flow": [
    "threshold_kpa",
    "hysteresis_kpa",
    "pressure_window",
    "debounce_s",
    "pressure_gain",
    "pressure_offset",
    "pulses_per_litre",
  ],
  "Filling limits": ["max_fill_s", "motor_timeout_s"],
  "Camera alignment": [
    "tap_x",
    "tap_y",
    "tolerance",
    "roi_x",
    "roi_y",
    "roi_w",
    "roi_h",
  ],
  "Device connections": [
    "webcam_index",
    "mqtt_host",
    "mqtt_port",
    "camera_url",
  ],
};
export function Calibration({
  s,
  cmd,
  lab = false,
}: {
  s: Snapshot;
  cmd: Cmd;
  lab?: boolean;
}) {
  const [values, set] = useState<Record<string, string | number>>({}),
    [error, err] = useState(""),
    [saved, setSaved] = useState(false);
  useEffect(() => {
    api<Record<string, string | number>>("settings")
      .then(set)
      .catch((e) => err(e.message));
  }, []);
  async function save(e: FormEvent) {
    e.preventDefault();
    const ok = await cmd("calibrate", values);
    setSaved(ok);
  }
  return (
    <form onSubmit={save}>
      <div className="setting-grid">
        {Object.entries(groups)
          .filter(
            ([g]) => !lab || ["Water level", "Pressure & flow"].includes(g),
          )
          .map(([g, keys]) => (
            <Panel key={g} title={g} icon={Settings2}>
              <div className="fields">
                {keys.map((k) => (
                  <label key={k}>
                    {fields[k]}
                    <input
                      required
                      value={values[k] ?? ""}
                      type={
                        ["mqtt_host", "camera_url"].includes(k)
                          ? "text"
                          : "number"
                      }
                      step="any"
                      onChange={(e) => {
                        setSaved(false);
                        set({
                          ...values,
                          [k]: ["mqtt_host", "camera_url"].includes(k)
                            ? e.target.value
                            : e.target.value === ""
                              ? ""
                              : Number(e.target.value),
                        });
                      }}
                    />
                  </label>
                ))}
              </div>
            </Panel>
          ))}
      </div>
      <div className="save-bar">
        <p>
          {error ||
            (s.active
              ? "Stop the run to apply calibration."
              : s.mode === "hardware"
                ? "Connection addresses can be changed in simulation mode."
                : saved
                  ? "Calibration saved."
                  : "Settings apply to the next run.")}
        </p>
        <button
          className="btn primary"
          disabled={s.active || !Object.keys(values).length}
        >
          <Save size={16} />
          Save calibration
        </button>
      </div>
    </form>
  );
}
export function Lab({ s, cmd }: { s: Snapshot; cmd: Cmd }) {
  const [tune, setTune] = useState(false);
  const simOff = s.mode === "simulation" && !s.simulation_active;
  return (
    <>
      <div className="section-tools">
        <div className="sms-badges">
          <Pill tone="blue">{s.history.length} samples</Pill>
          {s.mode !== "hardware" && (
            <Pill tone={simOff ? "neutral" : "green"}>
              {simOff ? "Inactive simulation" : "SIMULATION MODE"}
            </Pill>
          )}
        </div>
        <button className="btn" onClick={() => setTune(!tune)}>
          <SlidersHorizontal size={15} />
          {tune ? "Show signals" : "Adjust parameters"}
        </button>
      </div>
      {tune ? (
        <Calibration s={s} cmd={cmd} lab />
      ) : (
        <div className="two-col">
          {[
            ["raw_distance", "Raw ultrasonic distance", "cm"],
            ["distance", "Filtered ultrasonic distance", "cm"],
            ["height", "Water height", "cm"],
            ["raw_pressure", "Raw inlet pressure", "kPa"],
            ["pressure", "Filtered inlet pressure", "kPa"],
            ["flow", "Flow rate", "L/min"],
            ["total", "Cumulative water", "L"],
            ["alignment", "Alignment error", "frame width"],
          ].map(([k, v, u]) => (
            <Panel
              key={k}
              title={v}
              icon={Activity}
              extra={
                <b className="metric-readout">
                  {number(s.history.at(-1)?.[k], 2)} {u}
                </b>
              }
            >
              <Trend data={s.history} field={k} unit={u} />
            </Panel>
          ))}
        </div>
      )}
    </>
  );
}
export function Analytics({ s }: { s: Snapshot }) {
  const a = s.totals,
    [period, setPeriod] = useState<"daily" | "weekly" | "monthly">("daily");
  const data = [...(a[period] ?? [])].reverse();
  return (
    <>
      <div className="section-tools">
        <Pill tone="blue">{title(s.mode)} history</Pill>
        <a className="btn" href="/api/export.csv" download>
          <Download size={15} />
          Export CSV
        </a>
      </div>
      <div className="stats summary-stats">
        {[
          ["Total collected", number(a.litres, 2) + " L"],
          ["Average delivery", number(a.average_flow, 2) + " L/min"],
          ["Completed buckets", number(a.filled, 0)],
          ["Interrupted runs", number(a.interrupted, 0)],
        ].map(([k, v]) => (
          <div className="stat" key={k}>
            <span>{k}</span>
            <strong>{v}</strong>
          </div>
        ))}
      </div>
      <div className="two-col">
        <Panel
          title="Water collection"
          icon={Waves}
          extra={
            <select
              aria-label="Collection period"
              value={period}
              onChange={(e) => setPeriod(e.target.value as typeof period)}
            >
              {["daily", "weekly", "monthly"].map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          }
        >
          {data.length ? (
            <ResponsiveContainer height={220} width="100%">
              <BarChart
                data={data}
                margin={{ top: 25, right: 28, left: -15, bottom: 5 }}
              >
                <CartesianGrid vertical={false} stroke="var(--line)" />
                <XAxis dataKey="period" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} />
                <Tooltip />
                <Bar
                  dataKey="litres"
                  fill="#2c9ab8"
                  radius={[4, 4, 0, 0]}
                  maxBarSize={68}
                />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <p className="empty">
              Collection history begins with the first measured flow.
            </p>
          )}
        </Panel>
        <Panel title="Supply prediction" icon={CalendarDays}>
          <div className="form-body">
            <Pill tone="blue">
              {a.prediction?.samples ?? 0} observed intervals
            </Pill>
            {a.prediction?.enabled ? (
              <>
                <h3>{a.prediction.window?.join(" – ")}</h3>
                <p>
                  Historical 10th–90th percentile arrival window in local time.
                  Common days include{" "}
                  {a.prediction.days?.map((d) => d[0]).join(", ")}.
                </p>
                <p>
                  Average duration {number(a.prediction.mean_minutes)} min ·{" "}
                  {number(a.prediction.interruptions_per_day, 2)}{" "}
                  interruptions/day.
                </p>
              </>
            ) : (
              <p>
                Prediction opens after seven complete supply intervals across at
                least three days.
              </p>
            )}
            <div className="kv">
              <span>Unexpected flow events</span>
              <b>{a.waste ?? 0}</b>
            </div>
          </div>
        </Panel>
      </div>
      <Panel title="Supply intervals" icon={Radio}>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Water arrival</th>
                <th>Duration</th>
                <th>Collected</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {a.arrivals?.map((x) => (
                <tr key={x.ts}>
                  <td>{new Date(x.ts * 1000).toLocaleString()}</td>
                  <td>{number(((x.ended ?? s.ts) - x.ts) / 60)} min</td>
                  <td>{number(x.litres, 2)} L</td>
                  <td>{x.end_reason ?? "Active"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </>
  );
}
export function Logs({ s }: { s: Snapshot }) {
  const [events, set] = useState<Log[]>([]),
    [filter, change] = useState(""),
    [error, err] = useState("");
  const last = s.events[0]?.id;
  useEffect(() => {
    let live = true;
    api<Log[]>("events")
      .then((v) => {
        if (live) set(v);
      })
      .catch((e) => err(e.message));
    return () => {
      live = false;
    };
  }, [last, s.mode]);
  return (
    <Panel
      title="Station events"
      icon={Layers3}
      extra={
        <input
          className="filter"
          placeholder="Filter events…"
          aria-label="Filter events"
          value={filter}
          onChange={(e) => change(e.target.value)}
        />
      }
    >
      {error && <p>{error}</p>}
      <EventList
        events={events.filter((e) =>
          (e.kind + " " + e.detail + " " + clock(e.ts))
            .toLowerCase()
            .includes(filter.toLowerCase()),
        )}
      />
    </Panel>
  );
}
