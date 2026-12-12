import type { LucideIcon } from "lucide-react";

export function Metric({ icon: Icon, tone, label, value, unit }: {
  icon: LucideIcon; tone: string; label: string; value?: string | number; unit?: string;
}) {
  return <article className="surface metric">
    <div className="metric-heading"><span className={`icon-tile ${tone}`}><Icon size={19} /></span><h3>{label}</h3></div>
    <p className="metric-value">{value ?? "—"}{unit && <small>{unit}</small>}</p>
  </article>;
}

export const timeLabel = (at: number, seconds = false) => new Date(at).toLocaleTimeString("en-GB", {
  hour: "2-digit", minute: "2-digit", ...(seconds ? { second: "2-digit" } : {}),
});

export function duration(seconds: number) {
  if (seconds < 60) return seconds + "s";
  return Math.floor(seconds / 60) + "m " + String(seconds % 60).padStart(2, "0") + "s";
}
