import { useMemo, useState, type FormEvent } from "react";
import {
  Bell,
  BellOff,
  CheckCircle2,
  Edit3,
  MessageSquare,
  Plus,
  Smartphone,
  Trash2,
  X,
} from "lucide-react";
import { Panel, Pill } from "./components";
import { PhoneLink } from "./PhoneLink";
import {
  api,
  clock,
  type DevicePreferences,
  type RegisteredDevice,
  type SmsMessage,
  type Snapshot,
} from "./model";

const defaultPrefs: DevicePreferences = {
  supply: true,
  filling: true,
  bucket_full: true,
  session_complete: true,
  faults: true,
};

const prefLabels: [keyof DevicePreferences, string][] = [
  ["supply", "Water supply arrival & interruption"],
  ["filling", "Automatic filling started"],
  ["bucket_full", "Bucket filled"],
  ["session_complete", "All buckets completed"],
  ["faults", "Unexpected removal, sensor fault & emergency stop"],
];

function smsTone(status: string): "green" | "red" | "neutral" {
  const low = status.toLowerCase();
  if (low.includes("sent") && !low.includes("not")) return "green";
  if (low.includes("delivered")) return "green";
  if (low.includes("fail")) return "red";
  return "neutral";
}

function validatePhoneClient(countryCode: string, mobile: string): string {
  const cc = countryCode.trim();
  if (!/^\+[1-9]\d{0,3}$/.test(cc)) {
    return "Country code must start with + followed by 1 to 4 digits (e.g. +91).";
  }
  const digits = mobile.replace(/[\s\-()]+/g, "");
  if (!/^\d{7,14}$/.test(digits)) {
    return "Enter a valid mobile number (7 to 14 digits).";
  }
  if (cc === "+91" && digits.length !== 10) {
    return "Indian (+91) mobile numbers must be 10 digits.";
  }
  return "";
}

export function DeviceSmsManagement({
  s,
  devices,
  notifications,
  refreshDevices,
  feedback,
}: {
  s: Snapshot;
  devices: RegisteredDevice[];
  notifications: SmsMessage[];
  refreshDevices: () => Promise<void>;
  feedback: (msg: string) => void;
}) {
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<RegisteredDevice | null>(null);
  const [deviceName, setDeviceName] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [countryCode, setCountryCode] = useState("+91");
  const [mobileNumber, setMobileNumber] = useState("");
  const [language, setLanguage] = useState<"en" | "ml">("en");
  const [enabled, setEnabled] = useState(true);
  const [prefs, setPrefs] = useState<DevicePreferences>(defaultPrefs);
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);

  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [historyFilterId, setHistoryFilterId] = useState<number | "all">("all");

  const simActive = s.mode === "simulation" && s.simulation_active;

  const activeDevice = useMemo(() => {
    if (!devices.length) return null;
    return devices.find((d) => d.id === selectedId) ?? devices[0];
  }, [devices, selectedId]);

  const filteredHistory = useMemo(() => {
    if (historyFilterId === "all") return notifications;
    return notifications.filter((n) => n.device_id === historyFilterId);
  }, [notifications, historyFilterId]);

  function openAdd() {
    setEditing(null);
    setDeviceName("");
    setOwnerName("");
    setCountryCode("+91");
    setMobileNumber("");
    setLanguage("en");
    setEnabled(true);
    setPrefs({ ...defaultPrefs });
    setFormError("");
    setFormOpen(true);
  }

  function openEdit(d: RegisteredDevice) {
    setEditing(d);
    setDeviceName(d.device_name);
    setOwnerName(d.owner_name);
    setCountryCode(d.country_code);
    setMobileNumber(
      d.phone_number.startsWith(d.country_code)
        ? d.phone_number.slice(d.country_code.length)
        : d.phone_number,
    );
    setLanguage(d.notification_language);
    setEnabled(d.notifications_enabled);
    setPrefs({ ...defaultPrefs, ...d.preferences });
    setFormError("");
    setFormOpen(true);
  }

  async function submitDevice(e: FormEvent) {
    e.preventDefault();
    const err = validatePhoneClient(countryCode, mobileNumber);
    if (err) {
      setFormError(err);
      return;
    }
    setSaving(true);
    setFormError("");
    try {
      const payload = {
        device_name: deviceName.trim(),
        owner_name: ownerName.trim(),
        country_code: countryCode.trim(),
        mobile_number: mobileNumber.replace(/[\s\-()]+/g, ""),
        notification_language: language,
        notifications_enabled: enabled,
        preferences: prefs,
      };
      if (editing) {
        await api<RegisteredDevice>(`devices/${editing.id}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        feedback("Device updated");
      } else {
        const created = await api<RegisteredDevice>("devices", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        setSelectedId(created.id);
        feedback("Device registered");
      }
      await refreshDevices();
      setFormOpen(false);
    } catch (ex) {
      setFormError(ex instanceof Error ? ex.message : String(ex));
    } finally {
      setSaving(false);
    }
  }

  async function toggleEnabled(d: RegisteredDevice) {
    try {
      await api<RegisteredDevice>(`devices/${d.id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          notifications_enabled: !d.notifications_enabled,
        }),
      });
      await refreshDevices();
      feedback(
        !d.notifications_enabled
          ? `Notifications enabled for ${d.device_name}`
          : `Notifications disabled for ${d.device_name}`,
      );
    } catch (ex) {
      feedback(ex instanceof Error ? ex.message : String(ex));
    }
  }

  async function removeDevice(d: RegisteredDevice) {
    try {
      await api(`devices/${d.id}`, { method: "DELETE" });
      if (selectedId === d.id) setSelectedId(null);
      if (historyFilterId === d.id) setHistoryFilterId("all");
      await refreshDevices();
      feedback(`Removed ${d.device_name}`);
    } catch (ex) {
      feedback(ex instanceof Error ? ex.message : String(ex));
    }
  }

  const previewMessages =
    activeDevice?.session_messages ?? [];
  const previewStatus =
    activeDevice?.latest_sms_status ?? "Not Sent";

  return (
    <>
      <div className="section-tools">
        <div className="sms-badges">
          <Pill tone={s.mode === "hardware" ? "neutral" : "blue"}>
            {s.mode === "hardware"
              ? "HARDWARE MODE"
              : simActive
                ? "SIMULATION MODE · ACTIVE"
                : "SIMULATION MODE · INACTIVE"}
          </Pill>
          <Pill tone={smsTone(s.sms_status)}>
            Current session SMS: {s.sms_status}
          </Pill>
        </div>
        <button className="btn primary" onClick={openAdd}>
          <Plus size={15} />
          Add Device
        </button>
      </div>

      <div className="overview-grid">
        <Panel
          title="Registered mobile devices"
          icon={Smartphone}
          extra={
            <span className="tiny-code">
              {devices.length} {devices.length === 1 ? "DEVICE" : "DEVICES"}
            </span>
          }
        >
          {devices.length === 0 ? (
            <div className="empty">
              No mobile phones registered yet. Click Add Device to register a
              household phone for simulated or optional gateway SMS alerts.
            </div>
          ) : (
            <div className="device-cards">
              {devices.map((d) => {
                const statusText = d.latest_sms_status;
                const tone = smsTone(statusText);
                const selected = activeDevice?.id === d.id;
                return (
                  <article
                    key={d.id}
                    className={"device-card " + (selected ? "selected" : "")}
                  >
                    <div className="device-card-head">
                      <div className="device-avatar">
                        <Smartphone size={20} />
                      </div>
                      <div className="device-meta">
                        <b>{d.device_name}</b>
                        <small>
                          {d.owner_name} · {d.phone_number}
                        </small>
                      </div>
                      <Pill tone={d.notifications_enabled ? "green" : "neutral"}>
                        {d.notifications_enabled ? "Enabled" : "Disabled"}
                      </Pill>
                    </div>

                    <div className="device-stats">
                      <div className="kv">
                        <span>SMS status</span>
                        <Pill tone={tone}>{statusText}</Pill>
                      </div>
                      <div className="kv">
                        <span>Latest SMS time</span>
                        <b>
                          {d.latest_sms_timestamp
                            ? clock(d.latest_sms_timestamp)
                            : "—"}
                        </b>
                      </div>
                      <div className="kv"><span>User app</span><b>{d.app_registered ? "Registered" : "Awaiting pairing"}</b></div>
                      <div className="kv"><span>App notifications</span><Pill tone={d.app_status?.startsWith("Received") ? "green" : "neutral"}>{d.app_status ?? "Not Sent"}</Pill></div>
                      <div className="kv"><span>Push permission</span><b>{d.push_permission ?? "Not requested"}</b></div>
                      <div className="kv"><span>Latest push</span><b>{d.push_status ?? "Not Sent"}</b></div>
                      <div className="kv">
                        <span>Language · Mode</span>
                        <b>
                          {d.notification_language === "ml"
                            ? "Malayalam"
                            : "English"}{" "}
                          · {d.connection_state}
                        </b>
                      </div>
                      <div className="kv">
                        <span>Total simulated sent</span>
                        <b>{d.total_simulated_sent}</b>
                      </div>
                    </div>

                    <div className="device-preview-line">
                      <span>Latest message:</span>
                      <p>
                        {d.latest_sms_message
                          ? d.latest_sms_message
                          : "No current SMS."}
                      </p>
                    </div>

                    <div className="device-actions">
                      <button
                        className="btn"
                        onClick={() => setSelectedId(d.id)}
                      >
                        <MessageSquare size={14} />
                        Preview
                      </button>
                      <button
                        className="btn"
                        onClick={() => toggleEnabled(d)}
                      >
                        {d.notifications_enabled ? (
                          <>
                            <BellOff size={14} /> Disable SMS
                          </>
                        ) : (
                          <>
                            <Bell size={14} /> Enable SMS
                          </>
                        )}
                      </button>
                      <button className="btn" onClick={async () => {
                        try {
                          await api(`devices/${d.id}/app-settings`, {method:"PUT", headers:{"Content-Type":"application/json"},body:JSON.stringify({enabled:!d.app_enabled})});
                          await refreshDevices();
                        } catch (e) { feedback(e instanceof Error ? e.message : String(e)); }
                      }}><Smartphone size={14}/>{d.app_enabled ? "Disable app" : "Enable app"}</button>
                      <button className="btn" onClick={() => openEdit(d)}>
                        <Edit3 size={14} />
                        Edit
                      </button>
                      <button
                        className="btn danger"
                        onClick={() => removeDevice(d)}
                      >
                        <Trash2 size={14} />
                        Delete
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </Panel>

        <Panel
          title="Phone SMS preview"
          icon={MessageSquare}
          extra={
            devices.length > 0 ? (
              <select
                aria-label="Select device for SMS preview"
                value={activeDevice?.id ?? ""}
                onChange={(e) => setSelectedId(Number(e.target.value))}
              >
                {devices.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.device_name} ({d.phone_number})
                  </option>
                ))}
              </select>
            ) : (
              <Pill tone="neutral">No device</Pill>
            )
          }
        >
          <div className="phone-preview-wrap">
            <div className="phone-bezel">
              <div className="phone-notch" />
              <div className="phone-top-bar">
                <span className="mono">
                  {activeDevice ? activeDevice.phone_number : "No target"}
                </span>
                <Pill tone={smsTone(previewStatus)}>{previewStatus}</Pill>
              </div>
              <div className="phone-contact">
                <div className="contact-badge">AV</div>
                <div>
                  <b>AquaVision</b>
                  <small>
                    {s.mode === "hardware" ? "Hardware SMS" : simActive
                      ? "Simulated SMS session"
                      : "Simulation OFF · Not Sent"}
                  </small>
                </div>
              </div>
              <div className="phone-thread">
                <div className="device-preview-line"><span>In-app · {activeDevice?.app_status ?? "Not Sent"}</span>
                  {activeDevice?.latest_app && <><b>{activeDevice.latest_app.title}</b><p>{activeDevice.latest_app.message}</p><small>{clock(activeDevice.latest_app.created_at)}</small></>}
                </div>
                {!activeDevice ? (
                  <div className="phone-empty">
                    Register a device to preview AquaVision SMS alerts.
                  </div>
                ) : !simActive && s.mode !== "hardware" ? (
                  <div className="phone-empty">
                    <Pill tone="neutral">Not Sent</Pill>
                    <p>
                      Simulation is currently OFF. Turn Simulation ON in the
                      header to generate live simulated SMS notifications.
                    </p>
                  </div>
                ) : !activeDevice.notifications_enabled ? (
                  <div className="phone-empty">
                    <Pill tone="neutral">Notifications disabled</Pill>
                    <p>
                      Enable notifications on {activeDevice.device_name} to
                      receive simulated SMS alerts.
                    </p>
                  </div>
                ) : previewMessages.length === 0 ? (
                  <div className="phone-empty">
                    <Pill tone="neutral">Waiting for event</Pill>
                    <p>
                      Waiting for water supply or bucket events.
                    </p>
                  </div>
                ) : (
                  previewMessages.map((m) => (
                    <div className="sms-bubble" key={m.id}>
                      <p>{m.message}</p>
                      <div className="sms-bubble-meta">
                        <time>{clock(m.sent_at ?? m.created_at)}</time>
                        <span className="sms-sent-tag">
                          <CheckCircle2 size={12} /> {m.status}
                        </span>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
          {activeDevice && <PhoneLink key={`${activeDevice.id}-${activeDevice.registration_count}`} deviceId={activeDevice.id} name={activeDevice.device_name}/>}
        </Panel>
      </div>

      <Panel
        title="SMS notification history"
        icon={Bell}
        extra={
          <select
            aria-label="Filter SMS history by device"
            value={historyFilterId}
            onChange={(e) =>
              setHistoryFilterId(
                e.target.value === "all" ? "all" : Number(e.target.value),
              )
            }
          >
            <option value="all">All devices</option>
            {devices.map((d) => (
              <option key={d.id} value={d.id}>
                {d.device_name} ({d.phone_number})
              </option>
            ))}
          </select>
        }
      >
        {filteredHistory.length === 0 ? (
          <p className="empty">
            No SMS notifications recorded yet. History is preserved even when
            simulation is turned OFF.
          </p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Device</th>
                  <th>Event</th>
                  <th>Mode</th>
                  <th>Status</th>
                  <th>Message</th>
                </tr>
              </thead>
              <tbody>
                {filteredHistory.map((n) => (
                  <tr key={n.id}>
                    <td className="mono">{clock(n.sent_at ?? n.created_at)}</td>
                    <td>
                      <b>{n.device_name}</b>
                      <div className="tiny-sub">{n.phone_number}</div>
                    </td>
                    <td>{n.event_type}</td>
                    <td>{n.notification_mode}</td>
                    <td>
                      <Pill tone={smsTone(n.status)}>{n.status}</Pill>
                    </td>
                    <td>{n.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {formOpen && (
        <div className="overlay" onClick={() => setFormOpen(false)}>
          <div
            className="dialog device-dialog"
            role="dialog"
            aria-modal="true"
            aria-label={editing ? "Edit device" : "Add device"}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="panel-head">
              <h2>{editing ? "Edit device" : "Add mobile device"}</h2>
              <button
                className="square-btn"
                aria-label="Close"
                onClick={() => setFormOpen(false)}
              >
                <X size={17} />
              </button>
            </div>
            <form className="form-body" onSubmit={submitDevice}>
              <div className="fields device-fields">
                <label>
                  Device name
                  <input
                    required
                    value={deviceName}
                    placeholder="e.g. Kitchen Phone"
                    onChange={(e) => setDeviceName(e.target.value)}
                  />
                </label>
                <label>
                  Owner name
                  <input
                    required
                    value={ownerName}
                    placeholder="e.g. Ananya"
                    onChange={(e) => setOwnerName(e.target.value)}
                  />
                </label>
                <label>
                  Country code
                  <input
                    required
                    value={countryCode}
                    placeholder="+91"
                    onChange={(e) => setCountryCode(e.target.value)}
                  />
                </label>
                <label>
                  Mobile number
                  <input
                    required
                    value={mobileNumber}
                    placeholder="9876543210"
                    onChange={(e) => setMobileNumber(e.target.value)}
                  />
                </label>
                <label>
                  Notification language
                  <select
                    value={language}
                    onChange={(e) =>
                      setLanguage(e.target.value as "en" | "ml")
                    }
                  >
                    <option value="en">English</option>
                    <option value="ml">Malayalam</option>
                  </select>
                </label>
                <label>
                  Notifications status
                  <button
                    type="button"
                    role="switch"
                    aria-checked={enabled}
                    className="switch-line inline-switch"
                    onClick={() => setEnabled(!enabled)}
                  >
                    <span>{enabled ? "Enabled" : "Disabled"}</span>
                    <i className={"switch " + (enabled ? "on" : "")} />
                  </button>
                </label>
              </div>
              <div className="pref-group">
                <span className="eyebrow">NOTIFICATION PREFERENCES</span>
                {prefLabels.map(([k, label]) => (
                  <label className="pref-check" key={k}>
                    <input
                      type="checkbox"
                      checked={prefs[k]}
                      onChange={(e) =>
                        setPrefs({ ...prefs, [k]: e.target.checked })
                      }
                    />
                    <span>{label}</span>
                  </label>
                ))}
              </div>
              {formError && (
                <div role="alert" className="alert">
                  {formError}
                </div>
              )}
              <div className="controls">
                <button
                  type="button"
                  className="btn"
                  onClick={() => setFormOpen(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn primary"
                  disabled={saving}
                >
                  {editing ? "Save changes" : "Register device"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
