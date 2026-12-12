import type { ReactNode } from "react";
import {
  Activity,
  ArrowDownToLine,
  ArrowUpRight,
  Check,
  ChevronRight,
  CircleDot,
  Clock3,
  Droplet,
  Layers3,
  Radio,
  ScanLine,
  Waves,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import Diagram from "./Diagram";
import {
  clock,
  number,
  title,
  type Metric,
  type Snapshot,
  type Page,
  type Log,
} from "./model";

export function Pill({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: string;
}) {
  return (
    <span className={"pill " + tone}>
      <i />
      {children}
    </span>
  );
}
export function Panel({
  title: heading,
  icon: Icon = Activity,
  extra,
  children,
}: {
  title: string;
  icon?: typeof Activity;
  extra?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>
          <Icon size={17} />
          {heading}
        </h2>
        {extra}
      </div>
      {children}
    </section>
  );
}
export function Spark({
  values,
  color,
}: {
  values: (number | null)[];
  color: string;
}) {
  const v = values.filter((x): x is number => x != null).slice(-32);
  if (v.length < 2) return <span />;
  const lo = Math.min(...v),
    hi = Math.max(...v),
    d = v
      .map(
        (n, i) =>
          (i ? "L" : "M") +
          ((i * 69) / (v.length - 1)).toFixed(1) +
          " " +
          (21 - ((n - lo) / (hi - lo || 1)) * 17).toFixed(1),
      )
      .join(" ");
  return (
    <svg className="spark" viewBox="0 0 70 25" aria-hidden="true">
      <path d={d + " L69 25 L0 25 Z"} fill={color} opacity=".09" />
      <path d={d} fill="none" stroke={color} strokeWidth="1.6" />
    </svg>
  );
}
export function Stats({ s }: { s: Snapshot }) {
  const simOff = s.mode === "simulation" && !s.simulation_active;
  const pressureBar =
    s.metrics.pressure_bar ??
    (s.metrics.pressure != null ? s.metrics.pressure / 100 : null);
  const cards = [
    {
      label: "Water supply",
      val: simOff
        ? "Inactive"
        : s.supply == null
          ? "Unknown"
          : s.supply
            ? "Available"
            : "Unavailable",
      unit: "",
      icon: Radio,
      color: "mint",
      foot: simOff ? "Inactive simulation" : "Upstream detection",
      key: "pressure",
    },
    {
      label: "Inlet pressure",
      val: simOff ? "0.00" : number(pressureBar, 2),
      unit: "bar",
      icon: Activity,
      color: "blue",
      foot: simOff
        ? "0.0 kPa · Inactive simulation"
        : `${number(s.metrics.pressure)} kPa · ${s.mode === "hardware" ? "Physical" : "Simulated"}`,
      key: "pressure",
    },
    {
      label: "Flow rate",
      val: simOff ? "0.00" : number(s.metrics.flow, 2),
      unit: "L/min",
      icon: Waves,
      color: "violet",
      foot: simOff ? "Inactive simulation" : "Pulse measurement",
      key: "flow",
    },
    {
      label: "Water collected",
      val: simOff
        ? "0.00"
        : number(s.mode === "simulation" ? s.total : s.totals.today, 2),
      unit: "L",
      icon: Droplet,
      color: "amber",
      foot: simOff
        ? "Inactive simulation"
        : s.mode === "simulation"
          ? `Session · Today ${number(s.totals.today, 2)} L`
          : "Metered volume",
      key: "total",
    },
  ];
  return (
    <div className="stats">
      {cards.map((k) => (
        <div className={"stat " + k.color} key={k.label}>
          <div className="stat-label">
            <span className="icon-tile">
              <k.icon size={17} />
            </span>
            {k.label}
          </div>
          <strong>
            {k.val} <small>{k.unit}</small>
          </strong>
          <div className="stat-foot">
            {k.foot}
            {k.label === "Water supply" ? (
              <i className={"status-dot " + (s.supply ? "good" : "")} />
            ) : (
              <Spark
                values={s.history.map((p) => p[k.key])}
                color={
                  { blue: "#4284dc", violet: "#8f73cc", amber: "#dc9841" }[
                    k.color
                  ] ?? "#31918d"
                }
              />
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
export function Schematic({ s, open }: { s: Snapshot; open?: () => void }) {
  return (
    <Panel
      title="Station schematic"
      icon={Layers3}
      extra={
        open ? (
          <button className="text-btn" onClick={open}>
            Open twin <ArrowUpRight size={14} />
          </button>
        ) : (
          <Pill tone="blue">{title(s.mode)}</Pill>
        )
      }
    >
      <div className="blueprint">
        <div className="plate-meta">
          <span>
            <i /> STATION 01
          </span>
          <span>FRONT ELEVATION</span>
        </div>
        <Diagram s={s} />
        <div className="plate-key">
          <span>
            <i className="aqua" />
            Filling head
          </span>
          <span>
            <i />
            Conveyor assembly
          </span>
          <span className="plate-id">AV–01 / FIG. 01</span>
        </div>
      </div>
      <div className="actuators">
        <span>
          <CircleDot />
          Valve{" "}
          <b>{s.valve == null ? "Unknown" : s.valve ? "Open" : "Closed"}</b>
        </span>
        <span>
          <Layers3 />
          Conveyor{" "}
          <b>
            {s.moving == null ? "Unknown" : s.moving ? "Moving" : "Stationary"}
          </b>
        </span>
      </div>
    </Panel>
  );
}
export function Queue({ s }: { s: Snapshot }) {
  const simOff = s.mode === "simulation" && !s.simulation_active;
  const n = simOff ? 0 : s.buckets_filled;
  const smsTone =
    s.sms_status.toLowerCase().includes("sent") &&
    !s.sms_status.toLowerCase().includes("not")
      ? "green"
      : s.sms_status.toLowerCase().includes("fail")
        ? "red"
        : "neutral";
  return (
    <Panel
      title="Bucket queue"
      icon={Layers3}
      extra={<span className="tiny-code">03 SLOTS</span>}
    >
      <div className="queue-body">
        <div className="queue-state">
          <span className="eyebrow">CONTROL STATE</span>
          <div>
            <i
              className={
                "status-dot " +
                (s.reason ? "bad" : simOff ? "" : "good")
              }
            />
            {simOff ? "Simulation OFF (Idle)" : title(s.state)}
          </div>
        </div>
        {s.flags.map((flag, i) => {
          const active =
              !simOff && s.active && s.target === i && flag === "pending",
            full = !simOff && flag === "full",
            level = simOff ? 0 : s.levels[i];
          return (
            <div className={"queue-item " + (active ? "selected" : "")} key={i}>
              <span className="bucket-icon">
                {full ? <Check size={17} /> : <BucketIcon />}
              </span>
              <div className="queue-info">
                <div>
                  <b>Bucket 0{i + 1}</b>
                  <small>
                    {simOff ? "0.00" : number(s.volumes[i], 2)} L ·{" "}
                    {simOff
                      ? "Inactive"
                      : full
                        ? "Full"
                        : s.present[i] === null
                          ? "Unobserved"
                          : s.present[i] === false
                            ? "Missing"
                            : active
                              ? "At station"
                              : "Queued"}
                  </small>
                </div>
                <div className="progress">
                  <i style={{ width: (level ?? 0) + "%" }} />
                </div>
              </div>
              <span className="percent">{number(level, 0)}%</span>
            </div>
          );
        })}
        <div className="queue-summary">
          <span>Buckets detected · Filled</span>
          <b>
            {s.buckets_detected} · {n} <em>/ 3</em>
          </b>
        </div>
        <div className="queue-summary">
          <span>SMS status</span>
          <Pill tone={smsTone}>{s.sms_status}</Pill>
        </div>
      </div>
    </Panel>
  );
}
function BucketIcon() {
  return (
    <svg
      width="19"
      height="20"
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.4"
      aria-hidden="true"
    >
      <path d="M3 7h14l-2 10H5L3 7zM5 7a5 5 0 0 1 10 0M7 10l.6 4" />
    </svg>
  );
}
export function Trend({
  data,
  field,
  color = "#168fbc",
  unit = "",
  height = 160,
}: {
  data: Metric[];
  field: string;
  color?: string;
  unit?: string;
  height?: number;
}) {
  return (
    <div className="trend" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart
          data={data}
          margin={{ top: 10, right: 12, bottom: 0, left: -21 }}
        >
          <defs>
            <linearGradient id={"fill-" + field} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={color} stopOpacity={0.23} />
              <stop offset="100%" stopColor={color} stopOpacity={0.015} />
            </linearGradient>
          </defs>
          <CartesianGrid
            vertical={false}
            stroke="var(--line)"
            strokeDasharray="3 4"
          />
          <XAxis
            dataKey="ts"
            minTickGap={35}
            tickFormatter={clock}
            axisLine={false}
            tickLine={false}
            tick={{ fill: "var(--muted)", fontSize: 9 }}
          />
          <YAxis
            width={60}
            domain={["auto", "auto"]}
            axisLine={false}
            tickLine={false}
            tick={{ fill: "var(--muted)", fontSize: 10 }}
            tickFormatter={(v) => number(v, 1)}
          />
          <Tooltip
            labelFormatter={(v) => clock(Number(v))}
            formatter={(v) => [number(Number(v), 2) + " " + unit, title(field)]}
            contentStyle={{
              background: "var(--card)",
              border: "1px solid var(--line)",
              borderRadius: 6,
              fontSize: 12,
            }}
          />
          <Area
            type="linear"
            dataKey={field}
            stroke={color}
            strokeWidth={2}
            fill={"url(#fill-" + field + ")"}
            isAnimationActive={false}
            connectNulls={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
export function EventList({
  events,
  compact = false,
}: {
  events: Log[];
  compact?: boolean;
}) {
  return (
    <div className={"events " + (compact ? "compact" : "")}>
      {events.length === 0 ? (
        <p className="empty">No events recorded in this mode.</p>
      ) : (
        events.map((e) => (
          <div key={e.id} className="event">
            <span
              className={
                "event-icon " +
                (e.kind.includes("ERROR") || e.kind === "EMERGENCY_STOP"
                  ? "red"
                  : e.kind.includes("SUPPLY")
                    ? "green"
                    : "")
              }
            >
              <Clock3 size={14} />
            </span>
            <div>
              <b>{e.detail}</b>
              {!compact && (
                <small>
                  {title(e.kind)} · {title(e.mode)} ·{" "}
                  {new Date(e.ts * 1000).toLocaleDateString()}
                  {e.notification ? " · Telegram " + e.notification : ""}
                </small>
              )}
            </div>
            <time>{clock(e.ts)}</time>
          </div>
        ))
      )}
    </div>
  );
}
export function Overview({ s, go }: { s: Snapshot; go: (p: Page) => void }) {
  return (
    <>
      <Stats s={s} />
      <div className="overview-grid">
        <Schematic s={s} open={() => go("Digital twin")} />
        <Queue s={s} />
        <Panel
          title="Pressure signal"
          icon={Activity}
          extra={
            <button
              className="text-btn"
              onClick={() => go("Signal laboratory")}
            >
              Signal lab <ArrowUpRight size={14} />
            </button>
          }
        >
          <div className="chart-caption">
            <i />
            Filtered inlet pressure <b>kPa</b>
          </div>
          <Trend data={s.history} field="pressure" unit="kPa" />
        </Panel>
        <Panel
          title="Recent activity"
          icon={Clock3}
          extra={
            <button
              className="text-btn"
              aria-label="View all events"
              onClick={() => go("Event log")}
            >
              <ChevronRight size={17} />
            </button>
          }
        >
          <EventList events={s.events.slice(0, 4)} compact />
        </Panel>
      </div>
    </>
  );
}
export const icons = { Activity, ArrowDownToLine, ScanLine };
