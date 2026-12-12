import { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { io } from "socket.io-client";
import {
  Bell,
  BellRing,
  Check,
  ChevronDown,
  Droplets,
  History,
  QrCode,
  Waves,
  WifiOff,
} from "lucide-react";
import "@fontsource-variable/manrope";
import "./user.css";

type Station = {
  ts: number;
  mode: string;
  simulation_active: boolean;
  sim_session_id: number | null;
  supply: boolean | null;
  valve: boolean | null;
  state: string;
  active: boolean;
  buckets_filled: number;
  total: number;
};
type Note = {
  id: number;
  title: string;
  message: string;
  created_at: number;
  status: string;
  mode: string;
  read_at: number | null;
};
type Phone = {
  name: string;
  binding: string;
  language: "en" | "ml";
  station: Station;
  enabled: boolean;
  vapid_key: string;
  notifications: Note[];
  unread: number;
};
type InstallEvent = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: string }>;
};
const scopeKey = (s: Station) =>
  [s.mode, s.simulation_active, s.sim_session_id].join("/");
const nowLang = () => (navigator.language.startsWith("ml") ? "ml" : "en");

async function api<T>(path: string, data?: unknown): Promise<T> {
  const res = await fetch("/api/user/" + path, {
    cache: "no-store",
    ...(data === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        }),
  });
  if (!res.ok) throw new Error(String(res.status));
  return res.json();
}

const canPush = () =>
  window.isSecureContext &&
  "serviceWorker" in navigator &&
  "PushManager" in window &&
  "Notification" in window;
async function syncPermission(key: string, requestPermission = false) {
  if (!canPush()) return api("push", { permission: "unsupported" });
  const permission = requestPermission
    ? await Notification.requestPermission()
    : Notification.permission;
  const registration = await navigator.serviceWorker.ready;
  let sub = await registration.pushManager.getSubscription();
  if (!sub && requestPermission && permission === "granted" && key) {
    const bytes = Uint8Array.from(
      atob(key.replace(/-/g, "+").replace(/_/g, "/")),
      (c) => c.charCodeAt(0),
    );
    sub = await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: bytes,
    });
  }
  await api("push", {
    permission,
    subscription: key && permission === "granted" ? sub?.toJSON() : undefined,
  });
  return !!sub;
}

function UserApp() {
  const [data, setData] = useState<Phone | null>(null);
  const [lang, setLang] = useState<"en" | "ml">(nowLang);
  const [paired, setPaired] = useState<boolean | null>(null);
  const [online, setOnline] = useState(false);
  const [error, setError] = useState("");
  const [archive, setArchive] = useState<Note[] | null>(null);
  const [cursors, setCursors] = useState<number[]>([]);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [subscribed, setSubscribed] = useState(false);
  const [install, setInstall] = useState<InstallEvent | null>(null);
  const [installed, setInstalled] = useState(
    matchMedia("(display-mode: standalone)").matches,
  );
  const [pairLink, setPairLink] = useState("");
  const [revision, setRevision] = useState(0);
  const activeScope = useRef("");
  const seq = useRef(0);
  const acknowledged = useRef(new Set<number>());
  const t = (en: string, ml: string) => (lang === "ml" ? ml : en);
  const reload = useCallback(async () => {
    const version = ++seq.current;
    const next = await api<Phone>("state");
    if (version !== seq.current) return;
    activeScope.current = scopeKey(next.station);
    setData((prev) => ({
      ...next,
      station:
        prev && prev.station.ts > next.station.ts ? prev.station : next.station,
    }));
    setRevision((v) => v + 1);
    return next;
  }, []);

  useEffect(() => {
    const socket = io("/user", { autoConnect: false });
    let live = true;
    function problem() {
      if (live) {
        setOnline(false);
        setError("connection");
      }
    }
    socket.on("connect", () => {
      setOnline(true);
      setError("");
      reload().catch(problem);
    });
    socket.on("disconnect", () => setOnline(false));
    socket.on("unpaired", () => {
      seq.current++;
      socket.disconnect();
      setData(null);
      setPaired(false);
    });
    socket.on("connect_error", problem);
    socket.on("inbox_changed", () => reload().catch(problem));
    socket.on("telemetry", (s: Station) => {
      if (scopeKey(s) !== activeScope.current) {
        activeScope.current = scopeKey(s);
        setData((d) => d && { ...d, notifications: [], unread: 0, station: s });
        reload().catch(problem);
      } else
        setData((d) => d && (d.station.ts > s.ts ? d : { ...d, station: s }));
    });
    async function start() {
      const token = new URLSearchParams(location.hash.slice(1)).get("pair");
      if (token) {
        try {
          await api("pair", { token });
        } catch {
          if (live) {
            setPaired(false);
            setError("pair");
          }
          return;
        }
        window.history.replaceState(null, "", location.pathname);
      }
      try {
        const result = await reload();
        if (!live || !result) return;
        setPaired(true);
        setLang(result.language);
        socket.connect();
        if (window.isSecureContext && "serviceWorker" in navigator) {
          await navigator.serviceWorker.register("/user/sw.js", {
            scope: "/user/",
          });
          const binding = await caches.open("av-phone-binding");
          await binding.put("/user/binding", new Response(result.binding));
        }
        const enabled = await syncPermission(result.vapid_key);
        if (live) setSubscribed(enabled === true);
      } catch (e) {
        if (live && e instanceof Error && e.message === "401") setPaired(false);
        else if (live) setError("connection");
      }
    }
    start();
    return () => {
      live = false;
      seq.current++;
      socket.disconnect();
    };
  }, [reload]);
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  useEffect(() => {
    if (!data) return;
    for (const note of data.notifications) {
      if (note.status !== "Queued" || acknowledged.current.has(note.id))
        continue;
      acknowledged.current.add(note.id);
      api("notifications/" + note.id + "/received", {}).catch(() =>
        acknowledged.current.delete(note.id),
      );
    }
  }, [data?.notifications]);
  useEffect(() => {
    if (!historyOpen || !paired) return;
    let live = true;
    const cursor = cursors.at(-1);
    api<Note[]>("history" + (cursor ? "?before=" + cursor : ""))
      .then((rows) => {
        if (live) setArchive(rows);
      })
      .catch(() => {
        if (live) setError("connection");
      });
    return () => {
      live = false;
    };
  }, [historyOpen, cursors, paired, revision]);
  useEffect(() => {
    function offer(e: Event) {
      e.preventDefault();
      setInstall(e as InstallEvent);
    }
    function done() {
      setInstall(null);
      setInstalled(true);
    }
    window.addEventListener("beforeinstallprompt", offer);
    window.addEventListener("appinstalled", done);
    return () => {
      window.removeEventListener("beforeinstallprompt", offer);
      window.removeEventListener("appinstalled", done);
    };
  }, []);

  const s = data?.station;
  const idle = s?.mode === "simulation" && !s.simulation_active;
  const simulated = s?.mode !== "hardware";
  const statusML: Record<string, string> = {
    "Received (Simulated)": "ലഭിച്ചു (സിമുലേഷൻ)",
    Queued: "കാത്തിരിക്കുന്നു",
    Received: "ലഭിച്ചു",
  };
  function notes(rows: Note[]) {
    return rows.map((n) => (
      <article key={n.id} className={"av-note " + (!n.read_at ? "unread" : "")}>
        <Bell size={18} />
        <div>
          <h3>{n.title}</h3>
          <p>{n.message}</p>
          <small>
            {new Date(n.created_at * 1000).toLocaleString(
              lang === "ml" ? "ml-IN" : "en-IN",
            )}{" "}
            · {lang === "ml" ? statusML[n.status] || n.status : n.status}
          </small>
          {!n.read_at && (
            <button
              onClick={async () => {
                try {
                  await api("notifications/" + n.id + "/read", {});
                  await reload();
                } catch {
                  setError("connection");
                }
              }}
            >
              <Check size={14} />
              {t("Mark as read", "വായിച്ചതായി അടയാളപ്പെടുത്തുക")}
            </button>
          )}
        </div>
      </article>
    ));
  }
  return (
    <div className="av-mobile">
      <header>
        <div>
          <Droplets size={25} />
          AquaVision
        </div>
        <button onClick={() => setLang(lang === "en" ? "ml" : "en")}>
          {t("മലയാളം", "English")}
        </button>
      </header>
      <main>
        {!paired || !data || !s ? (
          <section className="av-card av-pair">
            <QrCode size={36} />
            <h1>
              {paired === false
                ? t("Link your household", "നിങ്ങളുടെ ഉപകരണം ബന്ധിപ്പിക്കുക")
                : t("Connecting to station…", "സ്റ്റേഷനുമായി ബന്ധിപ്പിക്കുന്നു…")}
            </h1>
            <p>
              {error === "pair"
                ? t(
                    "This pairing link has expired or was used. Scan a fresh code from Device & SMS Management.",
                    "ഈ ലിങ്ക് അസാധുവാണ്. ഡാഷ്ബോർഡിലെ പുതിയ കോഡ് സ്കാൻ ചെയ്യുക.",
                  )
                : t(
                    "Scan the QR code for your registered phone in Device & SMS Management.",
                    "ഡാഷ്ബോർഡിൽ രജിസ്റ്റർ ചെയ്ത ഫോണിന്റെ QR കോഡ് സ്കാൻ ചെയ്യുക.",
                  )}
            </p>
            {paired === false && (
              <form
                className="av-pair-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  try {
                    const url = new URL(pairLink);
                    const token = new URLSearchParams(url.hash.slice(1)).get(
                      "pair",
                    );
                    if (url.origin !== location.origin || !token) throw Error();
                    location.replace(
                      "/user/#pair=" + encodeURIComponent(token),
                    );
                    location.reload();
                  } catch {
                    setError("pair");
                  }
                }}
              >
                <label>
                  {t(
                    "Or paste your pairing link",
                    "അല്ലെങ്കിൽ ജോടിയാക്കാനുള്ള ലിങ്ക് നൽകുക",
                  )}
                  <input
                    type="url"
                    required
                    value={pairLink}
                    onChange={(e) => setPairLink(e.target.value)}
                  />
                </label>
                <button>{t("Link phone", "ഫോൺ ബന്ധിപ്പിക്കുക")}</button>
              </form>
            )}
          </section>
        ) : (
          <>
            <div className="av-heading">
              <div>
                <small>{data.name}</small>
                <h1>{t("Water collection", "ജലശേഖരണം")}</h1>
              </div>
              <span>
                {online ? t("Connected", "ബന്ധിപ്പിച്ചു") : t("Offline", "ബന്ധമില്ല")}
              </span>
            </div>
            <section className="av-supply">
              <Waves size={27} />
              <small>
                {simulated
                  ? idle
                    ? t("Simulation off", "സിമുലേഷൻ ഓഫ്")
                    : s.mode === "webcam"
                      ? t(
                          "Webcam · simulated sensors",
                          "വെബ്ക്യാം · അനുകരണ സെൻസറുകൾ",
                        )
                      : t("Simulation on", "സിമുലേഷൻ ഓൺ")
                  : t("Hardware", "ഹാർഡ്‌വെയർ")}
              </small>
              <h2>
                {!online || s.supply === null
                  ? t("Supply unknown", "വിതരണം അജ്ഞാതം")
                  : idle
                    ? t("Supply inactive", "വിതരണം നിഷ്‌ക്രിയം")
                    : s.supply
                      ? t("Water available", "വെള്ളം ലഭ്യമാണ്")
                      : t("No water supply", "ജലവിതരണം ഇല്ല")}
              </h2>
              <p>
                {!online
                  ? t(
                      "Waiting for station updates",
                      "സ്റ്റേഷൻ വിവരങ്ങൾക്കായി കാത്തിരിക്കുന്നു",
                    )
                  : idle
                    ? t(
                        "Automatic filling is inactive",
                        "സ്വയമേവ നിറയ്ക്കൽ നിഷ്‌ക്രിയമാണ്",
                      )
                    : s.valve
                      ? t("Automatic filling in progress", "സ്വയമേവ നിറയ്ക്കുന്നു")
                      : s.state === "ALL_BUCKETS_FILLED"
                        ? t("Collection complete", "ശേഖരണം പൂർത്തിയായി")
                        : /ERROR|EMERGENCY/.test(s.state)
                          ? t(
                              "Filling stopped · station fault",
                              "തകരാർ മൂലം നിറയ്ക്കൽ നിർത്തി",
                            )
                          : t(
                              "Automatic filling on standby",
                              "സ്വയമേവ നിറയ്ക്കൽ കാത്തിരിപ്പിലാണ്",
                            )}
              </p>
            </section>
            <div className="av-metrics">
              <section className="av-card">
                <span>{t("Buckets filled", "നിറച്ച ബക്കറ്റുകൾ")}</span>
                <b>{online ? s.buckets_filled : "—"}</b>
              </section>
              <section className="av-card">
                <span>{t("Water collected", "ശേഖരിച്ച വെള്ളം")}</span>
                <b>
                  {online ? s.total.toFixed(2) : "—"}{" "}
                  <small>{t("L", "ലി")}</small>
                </b>
              </section>
            </div>
            <section className="av-card">
              <div className="av-title">
                <BellRing />
                <h2>{t("Notification centre", "അറിയിപ്പുകൾ")}</h2>
                <span>
                  {data.unread} {t("unread", "വായിക്കാത്തവ")}
                </span>
              </div>
              {!data.enabled && (
                <p>
                  {t(
                    "App notifications are disabled for this device.",
                    "ഈ ഉപകരണത്തിന്റെ അറിയിപ്പുകൾ ഓഫ് ആണ്.",
                  )}
                </p>
              )}
              {data.notifications.length ? (
                notes(data.notifications)
              ) : (
                <p>{t("No active notifications.", "നിലവിൽ അറിയിപ്പുകൾ ഇല്ല.")}</p>
              )}
            </section>
            <section className="av-card">
              <button
                className="av-history"
                aria-expanded={historyOpen}
                onClick={() => setHistoryOpen(!historyOpen)}
              >
                <History size={20} />
                {t("Notification history", "അറിയിപ്പ് ചരിത്രം")}
                <ChevronDown size={16} />
              </button>
              {historyOpen && (
                <>
                  {archive?.length ? (
                    notes(archive)
                  ) : (
                    <p>
                      {archive
                        ? t("No history yet.", "ചരിത്രം ലഭ്യമല്ല.")
                        : t("Loading…", "ലോഡ് ചെയ്യുന്നു…")}
                    </p>
                  )}
                  <div className="av-pages">
                    {!!cursors.length && (
                      <button onClick={() => setCursors((c) => c.slice(0, -1))}>
                        {t("Newer", "പുതിയവ")}
                      </button>
                    )}
                    {archive?.length === 50 && (
                      <button
                        onClick={() =>
                          setCursors((c) => [...c, archive.at(-1)!.id])
                        }
                      >
                        {t("Older", "പഴയവ")}
                      </button>
                    )}
                  </div>
                </>
              )}
            </section>
            <section className="av-card av-options">
              {!installed && (
                <>
                  {install ? (
                    <button
                      onClick={async () => {
                        await install.prompt();
                        await install.userChoice;
                        setInstall(null);
                      }}
                    >
                      {t("Install AquaVision", "AquaVision ഇൻസ്റ്റാൾ ചെയ്യുക")}
                    </button>
                  ) : (
                    <p>
                      {window.isSecureContext
                        ? t(
                            "To install, choose Add to Home Screen in your browser menu.",
                            "ഇൻസ്റ്റാൾ ചെയ്യാൻ ബ്രൗസർ മെനുവിൽ ഹോം സ്ക്രീനിലേക്ക് ചേർക്കുക തിരഞ്ഞെടുക്കുക.",
                          )
                        : t(
                            "Installation and background alerts require the station’s trusted HTTPS address.",
                            "ഇൻസ്റ്റാളിനും പശ്ചാത്തല അറിയിപ്പുകൾക്കും വിശ്വസനീയ HTTPS വിലാസം ആവശ്യമാണ്.",
                          )}
                    </p>
                  )}
                </>
              )}
              {canPush() && data.vapid_key && (
                <button
                  disabled={subscribed || !data.enabled}
                  onClick={async () => {
                    try {
                      const enabled = await syncPermission(
                        data.vapid_key,
                        true,
                      );
                      setSubscribed(enabled === true);
                      setError(enabled === true ? "" : "push");
                    } catch {
                      setError("push");
                    }
                  }}
                >
                  {subscribed
                    ? t("Background alerts enabled", "പശ്ചാത്തല അറിയിപ്പുകൾ ഓൺ")
                    : t(
                        "Enable background alerts",
                        "പശ്ചാത്തല അറിയിപ്പുകൾ ഓൺ ചെയ്യുക",
                      )}
                </button>
              )}
            </section>
          </>
        )}
        {error && error !== "pair" && (
          <p role="alert" className="av-error">
            <WifiOff size={16} />
            {error === "push"
              ? t(
                  "Background alerts unavailable. Check browser permission.",
                  "പശ്ചാത്തല അറിയിപ്പുകൾ ലഭ്യമല്ല. ബ്രൗസർ അനുമതി പരിശോധിക്കുക.",
                )
              : t(
                  "Connection unavailable. Reconnect to the station network.",
                  "ബന്ധമില്ല. സ്റ്റേഷൻ നെറ്റ്‌വർക്കിലേക്ക് വീണ്ടും ബന്ധിപ്പിക്കുക.",
                )}{" "}
            <button onClick={() => location.reload()}>
              {t("Retry", "വീണ്ടും ശ്രമിക്കുക")}
            </button>
          </p>
        )}
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<UserApp />);
