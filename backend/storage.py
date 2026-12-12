import csv
import io
import json
import sqlite3
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean
from threading import RLock

from backend.control import FAULTS

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices(mode TEXT, name TEXT, online INTEGER, ts REAL, PRIMARY KEY(mode,name));
CREATE TABLE IF NOT EXISTS sensor_readings(id INTEGER PRIMARY KEY, mode TEXT, ts REAL, metrics TEXT);
CREATE INDEX IF NOT EXISTS reading_time ON sensor_readings(mode,ts);
CREATE TABLE IF NOT EXISTS buckets(run_id INTEGER, slot INTEGER, status TEXT, litres REAL, ts REAL, PRIMARY KEY(run_id,slot));
CREATE TABLE IF NOT EXISTS filling_sessions(id INTEGER PRIMARY KEY, mode TEXT, ts REAL, ended REAL, status TEXT);
CREATE TABLE IF NOT EXISTS supply_events(id INTEGER PRIMARY KEY, mode TEXT, ts REAL, ended REAL, end_reason TEXT);
CREATE TABLE IF NOT EXISTS water_consumption_records(id INTEGER PRIMARY KEY, mode TEXT, ts REAL, run_id INTEGER, supply_id INTEGER, slot INTEGER, litres REAL, seconds REAL);
CREATE INDEX IF NOT EXISTS water_time ON water_consumption_records(mode,ts);
CREATE TABLE IF NOT EXISTS calibration_settings(id INTEGER PRIMARY KEY, ts REAL, settings TEXT);
CREATE TABLE IF NOT EXISTS fault_events(id INTEGER PRIMARY KEY, event_id INTEGER UNIQUE, mode TEXT, ts REAL, detail TEXT);
CREATE TABLE IF NOT EXISTS notifications(event_id INTEGER PRIMARY KEY, ts REAL, status TEXT);
CREATE TABLE IF NOT EXISTS system_settings(key TEXT PRIMARY KEY, value TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, mode TEXT, ts REAL, kind TEXT, detail TEXT);
CREATE INDEX IF NOT EXISTS event_time ON events(mode,ts);
CREATE INDEX IF NOT EXISTS supply_time ON supply_events(mode,ts);
CREATE TABLE IF NOT EXISTS app_settings(device_id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS app_invites(token TEXT PRIMARY KEY, device_id INTEGER NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS app_clients(
    token TEXT PRIMARY KEY, device_id INTEGER NOT NULL, registered REAL NOT NULL,
    permission TEXT NOT NULL DEFAULT 'default', subscription TEXT
);
CREATE INDEX IF NOT EXISTS app_clients_device ON app_clients(device_id);
CREATE TABLE IF NOT EXISTS app_notifications(
    id INTEGER PRIMARY KEY, device_id INTEGER NOT NULL, event_type TEXT NOT NULL,
    mode TEXT NOT NULL, session_id INTEGER NOT NULL, event_key TEXT NOT NULL,
    title TEXT NOT NULL, message TEXT NOT NULL, created_at REAL NOT NULL,
    status TEXT NOT NULL, read_at REAL,
    UNIQUE(device_id,mode,session_id,event_key)
);
CREATE INDEX IF NOT EXISTS app_inbox ON app_notifications(device_id,id DESC);
CREATE TABLE IF NOT EXISTS app_push(
    notification_id INTEGER NOT NULL, client TEXT NOT NULL, status TEXT NOT NULL,
    PRIMARY KEY(notification_id,client)
);
CREATE TABLE IF NOT EXISTS registered_devices(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_name TEXT NOT NULL,
    owner_name TEXT NOT NULL,
    country_code TEXT NOT NULL DEFAULT '+91',
    phone_number TEXT NOT NULL UNIQUE,
    notification_language TEXT NOT NULL DEFAULT 'en',
    notifications_enabled INTEGER NOT NULL DEFAULT 1,
    preferences TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sms_notifications(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id INTEGER NOT NULL,
    device_name TEXT NOT NULL DEFAULT '',
    phone_number TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL,
    event_type TEXT NOT NULL,
    dedup_key TEXT NOT NULL DEFAULT '',
    simulation_session_id INTEGER NOT NULL DEFAULT 0,
    notification_mode TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at REAL NOT NULL,
    sent_at REAL,
    error_details TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS sms_dedup ON sms_notifications(device_id, simulation_session_id, dedup_key);
CREATE INDEX IF NOT EXISTS sms_device_time ON sms_notifications(device_id, created_at DESC);
CREATE TABLE IF NOT EXISTS simulation_sessions(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    start_ts REAL NOT NULL,
    stop_ts REAL,
    session_status TEXT NOT NULL,
    total_water_collected REAL NOT NULL DEFAULT 0.0,
    buckets_filled INTEGER NOT NULL DEFAULT 0
);
"""


class Store:
    def __init__(self, path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = RLock()
        self.db.executescript(SCHEMA)
        with self.db:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute(
                "UPDATE filling_sessions SET status='interrupted',ended=? WHERE status='running'",
                (time.time(),),
            )
            self.db.execute(
                "UPDATE supply_events SET ended=COALESCE((SELECT MAX(ts) FROM sensor_readings WHERE mode=supply_events.mode),ts),end_reason='offline' WHERE ended IS NULL"
            )
            self.db.execute(
                "UPDATE simulation_sessions SET session_status='stopped',stop_ts=? WHERE session_status='running'",
                (time.time(),),
            )

    def rows(self, sql, args=()):
        with self.lock:
            return [dict(row) for row in self.db.execute(sql, args)]

    def write(self, sql, args=()):
        with self.lock, self.db:
            return self.db.execute(sql, args).lastrowid

    def config(self):
        rows = self.rows(
            "SELECT settings FROM calibration_settings ORDER BY id DESC LIMIT 1"
        )
        return json.loads(rows[0]["settings"]) if rows else {}

    def begin(self, mode, ts, ctrl):
        old = (
            self.rows(
                "SELECT id FROM filling_sessions WHERE mode=? AND status='interrupted' ORDER BY id DESC LIMIT 1",
                (mode,),
            )
            if mode == "hardware"
            else []
        )
        if old:
            run = old[0]["id"]
            for row in self.rows("SELECT * FROM buckets WHERE run_id=?", (run,)):
                ctrl.flags[row["slot"]] = row["status"]
                ctrl.volumes[row["slot"]] = row["litres"]
            self.write(
                "UPDATE filling_sessions SET status='running',ended=NULL WHERE id=?",
                (run,),
            )
            return run
        return self.write(
            "INSERT INTO filling_sessions(mode,ts,status) VALUES(?,?,'running')",
            (mode, ts),
        )

    def event(self, mode, ts, kind, detail):
        eid = self.write(
            "INSERT INTO events(mode,ts,kind,detail) VALUES(?,?,?,?)",
            (mode, ts, kind, detail),
        )
        if kind in FAULTS:
            self.write(
                "INSERT INTO fault_events(event_id,mode,ts,detail) VALUES(?,?,?,?)",
                (eid, mode, ts, detail),
            )
        return eid

    def checkpoint(self, mode, ts, ctrl, run, supply, litres, seconds, slot):
        with self.lock, self.db:
            if litres or seconds:
                # A minute/slot accumulator bounds historical growth during long runs.
                last = self.db.execute(
                    "SELECT id,ts,run_id,supply_id,slot FROM water_consumption_records WHERE mode=? ORDER BY id DESC LIMIT 1",
                    (mode,),
                ).fetchone()
                if (
                    last
                    and int(last["ts"] // 60) == int(ts // 60)
                    and (last["run_id"], last["supply_id"], last["slot"])
                    == (run, supply, slot)
                ):
                    self.db.execute(
                        "UPDATE water_consumption_records SET litres=litres+?,seconds=seconds+? WHERE id=?",
                        (litres, seconds, last["id"]),
                    )
                else:
                    self.db.execute(
                        "INSERT INTO water_consumption_records(mode,ts,run_id,supply_id,slot,litres,seconds) VALUES(?,?,?,?,?,?,?)",
                        (mode, ts, run, supply, slot, litres, seconds),
                    )
            if run:
                self.db.executemany(
                    "INSERT INTO buckets VALUES(?,?,?,?,?) ON CONFLICT(run_id,slot) DO UPDATE SET status=excluded.status,litres=excluded.litres,ts=excluded.ts WHERE status!=excluded.status OR litres!=excluded.litres",
                    [
                        (run, i, status, ctrl.volumes[i], ts)
                        for i, status in enumerate(ctrl.flags)
                    ],
                )

    def telemetry(self, mode, ts, metrics, sample):
        with self.lock, self.db:
            self.db.execute(
                "INSERT INTO sensor_readings(mode,ts,metrics) VALUES(?,?,?)",
                (mode, ts, json.dumps(metrics)),
            )
            self.db.executemany(
                "INSERT OR REPLACE INTO devices VALUES(?,?,?,?)",
                [
                    (mode, "controller", sample.connected, ts),
                    (mode, "camera", sample.camera, ts),
                ],
            )

    def recent(self, mode, limit=100):
        return self.rows(
            "SELECT e.*,n.status AS notification FROM events e LEFT JOIN notifications n ON n.event_id=e.id WHERE e.mode=? ORDER BY e.id DESC LIMIT ?",
            (mode, limit),
        )

    def analytics(self, mode, ts):
        volumes = {}
        for label, fmt in [
            ("daily", "%Y-%m-%d"),
            ("weekly", "%Y-W%W"),
            ("monthly", "%Y-%m"),
        ]:
            volumes[label] = self.rows(
                """SELECT strftime(?,ts,'unixepoch','localtime') period,
                round(sum(litres),3) litres FROM water_consumption_records WHERE mode=? AND slot IS NOT NULL
                GROUP BY period ORDER BY period DESC LIMIT 31""",
                (fmt, mode),
            )
        arrivals = self.rows(
            "SELECT s.*, COALESCE((SELECT SUM(litres) FROM water_consumption_records w WHERE w.supply_id=s.id AND w.slot IS NOT NULL),0) litres FROM supply_events s WHERE mode=? ORDER BY ts DESC LIMIT 100",
            (mode,),
        )
        totals = self.rows(
            """SELECT COALESCE(SUM(litres),0) litres, COALESCE(60*SUM(litres)/NULLIF(SUM(seconds),0),0) average_flow
                 FROM water_consumption_records WHERE mode=? AND slot IS NOT NULL""",
            (mode,),
        )[0]
        counts = self.rows(
            """SELECT count(*) filled FROM buckets b JOIN filling_sessions f ON b.run_id=f.id
                  WHERE f.mode=? AND b.status='full' AND b.litres>0""",
            (mode,),
        )[0]
        waste = self.rows(
            "SELECT count(*) n FROM fault_events WHERE mode=? AND detail LIKE 'Unexpected flow%' ",
            (mode,),
        )[0]["n"]
        interrupted = self.rows(
            "SELECT COUNT(DISTINCT f.id) n FROM filling_sessions f WHERE mode=? AND (status='interrupted' OR EXISTS (SELECT 1 FROM events e WHERE e.mode=f.mode AND e.kind='SUPPLY_INTERRUPTED' AND e.ts BETWEEN f.ts AND COALESCE(f.ended,?)))",
            (mode, ts),
        )[0]["n"]
        today = datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
        return dict(
            **volumes,
            **totals,
            **counts,
            waste=waste,
            interrupted=interrupted,
            today=next(
                (v["litres"] for v in volumes["daily"] if v["period"] == today), 0
            ),
            arrivals=arrivals,
            prediction=prediction(arrivals),
        )

    def export(self, mode):
        rows = self.rows(
            "SELECT ts,mode,run_id,supply_id,slot,litres,seconds FROM water_consumption_records WHERE mode=? ORDER BY ts",
            (mode,),
        )
        out = io.StringIO()
        writer = csv.DictWriter(
            out,
            fieldnames=[
                "ts",
                "mode",
                "run_id",
                "supply_id",
                "slot",
                "litres",
                "seconds",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
        return out.getvalue()


def prediction(arrivals):
    finished = [
        s for s in arrivals if s["ended"] is not None and s["end_reason"] == "loss"
    ]
    starts = [datetime.fromtimestamp(s["ts"]) for s in finished]
    result = {"samples": len(starts), "enabled": False}
    if len(starts) < 7 or len({s.date() for s in starts}) < 3:
        return result
    minutes = sorted(s.hour * 60 + s.minute for s in starts)
    # Unwrap around the largest gap so midnight arrivals share a window.
    gaps = [(minutes[(i + 1) % len(minutes)] - m) % 1440 for i, m in enumerate(minutes)]
    pivot = (gaps.index(max(gaps)) + 1) % len(minutes)
    unwrapped = minutes[pivot:] + [m + 1440 for m in minutes[:pivot]]

    def hhmm(m):
        return f"{(m % 1440) // 60:02d}:{m % 60:02d}"

    return dict(
        enabled=True,
        samples=len(starts),
        days=Counter(s.strftime("%A") for s in starts).most_common(3),
        window=[hhmm(unwrapped[int((len(starts) - 1) * q)]) for q in (0.1, 0.9)],
        mean_minutes=mean(s["ended"] - s["ts"] for s in finished) / 60,
        interruptions_per_day=len(starts)
        / max(1, (max(starts).date() - min(starts).date()).days + 1),
    )
