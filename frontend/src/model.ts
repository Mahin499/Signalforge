export type Mode = "simulation" | "webcam" | "hardware";
export type Metric = Record<string, number | null>;
export type Log = {
  id: number;
  ts: number;
  kind: string;
  detail: string;
  mode: Mode;
  notification?: string;
};
export type DevicePreferences = {
  supply: boolean;
  filling: boolean;
  bucket_full: boolean;
  session_complete: boolean;
  faults: boolean;
};
export type SmsMessage = {
  id: number;
  device_id: number;
  device_name: string;
  phone_number: string;
  message: string;
  event_type: string;
  simulation_session_id: number;
  notification_mode: "simulated" | "real";
  status: string;
  created_at: number;
  sent_at: number | null;
  error_details: string;
};
export type RegisteredDevice = {
  app_enabled: boolean;
  app_registered: boolean;
  registration_count: number;
  app_status: string;
  push_permission: string;
  push_status: string;
  latest_app: { title: string; message: string; created_at: number } | null;
  id: number;
  device_name: string;
  owner_name: string;
  country_code: string;
  phone_number: string;
  notification_language: "en" | "ml";
  notifications_enabled: boolean;
  preferences: DevicePreferences;
  created_at: number;
  updated_at: number;
  total_simulated_sent: number;
  latest_sms_status: string;
  latest_sms_message: string;
  latest_sms_timestamp: number | null;
  last_historical_status: string;
  last_historical_message: string;
  last_historical_timestamp: number | null;
  session_messages: SmsMessage[];
  connection_state: string;
};
export type Arrival = {
  ts: number;
  ended: number | null;
  end_reason: string;
  litres: number;
};
export type Period = { period: string; litres: number };
export type Summary = {
  today: number;
  filled: number;
  litres?: number;
  average_flow?: number;
  waste?: number;
  interrupted?: number;
  daily?: Period[];
  weekly?: Period[];
  monthly?: Period[];
  arrivals?: Arrival[];
  prediction?: {
    enabled: boolean;
    samples: number;
    days?: [string, number][];
    window?: string[];
    mean_minutes?: number;
    interruptions_per_day?: number;
  };
};
export type Snapshot = {
  ts: number;
  mode: Mode;
  simulation_active: boolean;
  sim_session_id: number | null;
  reading_status: string;
  sms_status: string;
  sms_ts: number | null;
  active_alerts: string[];
  buckets_detected: number;
  buckets_filled: number;
  state: string;
  active: boolean;
  reason: string;
  supply: boolean | null;
  metrics: Metric;
  slot: number | null;
  target: number;
  flags: string[];
  volumes: number[];
  valve: boolean | null;
  moving: boolean | null;
  controller: boolean;
  camera: boolean;
  cam: {
    online?: boolean;
    source?: string;
    fps?: number;
    seen?: boolean;
    error?: number;
    tracks?: number[];
  };
  totals: Summary;
  tolerance: number;
  position: number | null;
  levels: (number | null)[];
  present: (boolean | null)[];
  faults: string[];
  inlet: boolean | null;
  history: Metric[];
  events: Log[];
  total: number;
};
export type Cmd = (
  action: string,
  data?: Record<string, unknown>,
) => Promise<boolean>;
export const title = (s: string) =>
  s
    .toLowerCase()
    .replaceAll("_", " ")
    .replace(/^./, (c) => c.toUpperCase());
export const number = (v: number | null | undefined, digits = 1) =>
  v == null || !Number.isFinite(v)
    ? "—"
    : v.toLocaleString("en-US", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      });
export const clock = (n: number) =>
  new Date(n * 1000).toLocaleTimeString("en-GB", { hour12: false });
export const pages = [
  "Overview",
  "Live camera",
  "Digital twin",
  "Signal laboratory",
  "Analytics",
  "Device & SMS Management",
  "Calibration",
  "Event log",
] as const;
export type Page = (typeof pages)[number];
export const route = (p: Page) =>
  p.toLowerCase().replaceAll("&", "").replaceAll(/\s+/g, "-");
export function pageFromHash(hash: string): Page {
  return pages.find((p) => route(p) === hash.replace("#", "")) ?? "Overview";
}
export async function api<T>(path: string, opts?: RequestInit): Promise<T> {
  const r = await fetch("/api/" + path, opts);
  const value = await r.json();
  if (!r.ok) throw Error(value.error ?? "Station request failed");
  return value;
}
