import json
import time
from collections import deque
from dataclasses import asdict, replace
from threading import Event, RLock, Thread

from backend.config import Config
from backend.control import FAULTS, Controller, Sample, State
from backend.sms import SMSService
from backend.storage import Store
from simulation.plant import Plant


class Station:
    def __init__(self, path, auto=False, enable_worker=False):
        self.lock = RLock()
        self.store = Store(path)
        self.config = Config().updated(self.store.config())
        self.mode = "simulation"
        self.plant = Plant()
        self.plant.supply = False
        self.ctrl = Controller()
        self.camera = self.hardware = self.notifier = None
        self.sms = SMSService(self.store)
        self.sample = Sample()
        self.run_id = self.supply_id = self.sim_session_id = None
        self.simulation_active = False
        self.supply_seq = 0
        self.history = deque(maxlen=300)
        self.last = time.monotonic()
        self.recorded = self.pruned = 0.0
        self.summary = self.store.analytics(self.mode, time.time())
        self.latest_events = self.store.recent(self.mode, 8)
        self.enable_worker = enable_worker
        self._sim_thread = None
        self._sim_stop = None
        self._on_tick = None
        self._on_sms = None
        self.restore_emergency()
        if auto and self.ctrl.state not in FAULTS:
            self.start_simulation(prime=False)

    def restore_emergency(self):
        rows = self.store.rows(
            "SELECT value FROM system_settings WHERE key=?", ("emergency_" + self.mode,)
        )
        if rows and rows[0]["value"] == "1":
            self.ctrl.fault(
                State.EMERGENCY_STOP,
                time.monotonic(),
                "Emergency stop requires acknowledgement",
            )

    def emergency_latch(self, engaged):
        self.store.write(
            "INSERT OR REPLACE INTO system_settings VALUES(?,?,?)",
            ("emergency_" + self.mode, str(int(engaged)), time.time()),
        )

    def _begin_sim_session(self):
        if self.sim_session_id is None:
            self.sim_session_id = self.store.write(
                "INSERT INTO simulation_sessions(start_ts,session_status,total_water_collected,buckets_filled) VALUES(?,?,?,?)",
                (time.time(), "running", 0.0, 0),
            )

    def _finish_sim_session(self, status):
        if self.sim_session_id is not None:
            filled = sum(1 for f in self.ctrl.flags if f == "full")
            self.store.write(
                "UPDATE simulation_sessions SET stop_ts=?,session_status=?,total_water_collected=?,buckets_filled=? WHERE id=? AND session_status='running'",
                (time.time(), status, round(self.ctrl.total, 4), filled, self.sim_session_id),
            )
            self.sim_session_id = None

    def _ensure_sim_worker(self):
        if not self.enable_worker:
            return
        if self._sim_thread is not None and self._sim_thread.is_alive():
            return
        stop_evt = Event()
        self._sim_stop = stop_evt

        def run():
            while not stop_evt.is_set():
                with self.lock:
                    if stop_evt.is_set() or not self.simulation_active or self.mode != "simulation":
                        break
                    snap = self.step()
                    cb = self._on_tick
                    if cb and not stop_evt.is_set():
                        cb(snap)
                stop_evt.wait(self.config.interval_ms / 1000)

        t = Thread(target=run, daemon=True, name="aquavision-sim-worker")
        self._sim_thread = t
        t.start()

    def _stop_sim_worker(self):
        with self.lock:
            stop_evt = self._sim_stop
            thread = self._sim_thread
            self._sim_stop = None
            self._sim_thread = None
            if stop_evt:
                stop_evt.set()
        if thread and thread.is_alive():
            import threading

            if thread is not threading.current_thread():
                thread.join(timeout=2)

    def active_worker_count(self):
        t = self._sim_thread
        return 1 if t is not None and t.is_alive() else 0

    def start(self):
        if self.mode == "simulation":
            self.simulation_active = True
            self.plant.supply = True
            self._begin_sim_session()
            self._ensure_sim_worker()
        self.ctrl.start(time.monotonic())
        if self.run_id is None:
            self.run_id = self.store.begin(self.mode, time.time(), self.ctrl)
        self.note("USER", "Operator started filling run")

    def start_simulation(self, prime=True):
        with self.lock:
            if self.mode == "hardware":
                raise ValueError(
                    "Hardware mode is active. Switch to simulation mode before starting simulation."
                )
            if self.mode != "simulation":
                raise ValueError("Switch to simulation mode before starting global simulation.")
            if self.simulation_active:
                self._ensure_sim_worker()
                return self.simulation_status()
            self.plant = Plant()
            self.plant.supply = True
            self.ctrl = Controller()
            self.sample = Sample()
            self.history.clear()
            self.recorded = 0.0
            self.run_id = None
            self.supply_id = None
            self.last = time.monotonic()
            self.emergency_latch(False)
            self.simulation_active = True
            self._begin_sim_session()
            self.ctrl.start(self.last)
            self.run_id = self.store.begin(self.mode, time.time(), self.ctrl)
            self.note("USER", "Global simulation started")
            if prime:
                t0 = self.last
                w0 = time.time()
                self.step(t0 + 0.2, w0)
                self.step(t0 + 0.2 + self.config.debounce_s + 0.05, w0 + 0.65)
            self._ensure_sim_worker()
            return self.simulation_status()

    def stop_simulation(self):
        self._stop_sim_worker()
        with self.lock:
            if self.mode == "hardware":
                raise ValueError("Hardware mode is active; simulation is not running.")
            self.ctrl.stop_outputs(time.monotonic())
            self.finish_supply("simulation stopped")
            if self.run_id is not None:
                self.store.write(
                    "UPDATE filling_sessions SET ended=?,status='interrupted' WHERE id=?",
                    (time.time(), self.run_id),
                )
                self.run_id = None
            self._finish_sim_session("stopped")
            self.simulation_active = False
            self.ctrl = Controller()
            self.plant = Plant()
            self.plant.supply = False
            self.sample = Sample()
            self.history.clear()
            self.recorded = 0.0
            self.emergency_latch(False)
            self.note("USER", "Global simulation stopped")
            return self.simulation_status()

    def _dispatch_sms(self, kind, detail):
        if self.mode == "simulation" and not self.simulation_active:
            return []
        if kind == "SUPPLY_ARRIVAL":
            dedup_key = f"SUPPLY_ARRIVAL:{self.supply_seq}"
        elif kind in ("SUPPLY_LOSS", "SUPPLY_INTERRUPTED"):
            dedup_key = f"{kind}:{self.supply_seq}"
        elif kind == "FILLING":
            dedup_key = f"FILLING:{self.ctrl.target}:{self.supply_seq}"
        elif kind == "BUCKET_FULL":
            dedup_key = f"BUCKET_FULL:{detail}"
        elif kind == "ALL_BUCKETS_FILLED":
            dedup_key = "ALL_BUCKETS_FILLED"
        else:
            dedup_key = f"{kind}:{detail}"
        if self.mode != "simulation" and self.latest_events:
            dedup_key = f"event:{self.latest_events[0]['id']}:{kind}"
        sent = self.sms.dispatch_event(
            self.mode,
            kind,
            detail,
            session_id=self.sim_session_id or 0,
            dedup_key=dedup_key,
        )
        if sent and self._on_sms:
            self._on_sms(sent)
        return sent

    def note(self, kind, detail):
        ts = time.time()
        eid = self.store.event(self.mode, ts, kind, detail)
        self.latest_events = self.store.recent(self.mode, 8)
        if self.notifier:
            self.notifier.enqueue(eid, kind, detail, self.mode)

    def finish_supply(self, reason):
        if self.supply_id:
            self.store.write(
                "UPDATE supply_events SET ended=?, end_reason=? WHERE id=?",
                (time.time(), reason, self.supply_id),
            )
            self.supply_id = None

    def set_mode(self, mode, confirmed=False):
        if mode not in ("simulation", "webcam", "hardware"):
            raise ValueError("Unknown operating mode")
        if mode == "hardware" and confirmed is not True:
            raise ValueError("Explicit hardware activation required")
        if mode == self.mode:
            return
        if self.ctrl.active or self.ctrl.valve or self.ctrl.move is not None or self.simulation_active:
            raise ValueError("Stop the run before changing modes")
        if self.hardware:
            self.hardware.close()
        if self.camera:
            self.camera.close()
        self.finish_supply("mode change")
        if self.run_id:
            self.store.write(
                "UPDATE filling_sessions SET ended=?,status='interrupted' WHERE id=?",
                (time.time(), self.run_id),
            )
        self._finish_sim_session("stopped")
        self.hardware = self.camera = None
        self.mode = mode
        self.sms.mode = mode
        self.simulation_active = False
        self.ctrl = Controller()
        self.plant = Plant() if mode != "hardware" else None
        if self.plant and mode == "simulation":
            self.plant.supply = False
        self.history.clear()
        self.summary = self.store.analytics(mode, time.time())
        self.run_id = self.supply_id = None
        self.sample = Sample()
        self.recorded = 0
        if mode != "simulation":
            from vision.capture import Camera

            self.camera = Camera(
                self.config.camera_url
                if mode == "hardware"
                else self.config.webcam_index,
                self.config,
            )
        if mode == "hardware":
            from backend.mqtt_adapter import Hardware

            self.hardware = Hardware(self.config)
        self.restore_emergency()
        self.note("USER", f"{mode.capitalize()} mode selected")

    def command(self, action, data):
        with self.lock:
            t = time.monotonic()
            if action == "start":
                self.start()
            elif action == "stop":
                if self.mode == "simulation" and self.simulation_active:
                    self.stop_simulation()
                    return
                self.ctrl.stop(t)
                if self.hardware:
                    self.hardware.apply(self.ctrl, t)
            elif action == "emergency":
                self.ctrl.fault(State.EMERGENCY_STOP, t, "Emergency stop engaged")
                if self.hardware:
                    self.hardware.emergency()
                self.emergency_latch(True)
                if self.mode == "simulation":
                    self._dispatch_sms("EMERGENCY_STOP", "Emergency stop engaged")
            elif action == "acknowledge":
                if self.hardware:
                    if self.sample.estop or not self.sample.connected:
                        raise ValueError(
                            "Release the physical stop and restore telemetry first"
                        )
                    if self.sample.device_fault:
                        self.hardware.acknowledge()
                        self.note(
                            "USER", "Requested local controller fault acknowledgement"
                        )
                        return
                self.ctrl.acknowledge(t)
                self.emergency_latch(False)
            elif action == "mode":
                self.set_mode(data.get("mode"), data.get("confirm"))
            elif action == "simulation":
                self.simulate(data)
            elif action == "calibrate":
                if self.ctrl.active or self.simulation_active:
                    raise ValueError("Stop the run before applying calibration")
                new = self.config.updated(data)
                if self.hardware and any(
                    getattr(new, key) != getattr(self.config, key)
                    for key in ("mqtt_host", "mqtt_port", "camera_url")
                ):
                    raise ValueError(
                        "Select simulation mode to reconfigure the hardware connection"
                    )
                self.config = new
                self.ctrl.signals = type(self.ctrl.signals)()
                if self.camera:
                    self.camera.configure(new)
                self.store.write(
                    "INSERT INTO calibration_settings(ts,settings) VALUES(?,?)",
                    (time.time(), json.dumps(asdict(new))),
                )
            else:
                raise ValueError("Unknown command")
            self.note("USER", f"Operator action · {action}")

    def simulate(self, data):
        if self.plant is None:
            raise ValueError("Simulation controls unavailable in hardware mode")
        key = data.get("key")
        value = data.get("value")
        if type(value) is not bool:
            raise ValueError("Boolean switch required")
        if key == "supply":
            self.plant.supply = value
        elif (
            key == "present" and type(data.get("slot")) is int and 0 <= data["slot"] < 3
        ):
            self.plant.present[data["slot"]] = value
        elif (
            key == "replace"
            and self.ctrl.state in (State.IDLE, State.ALL_BUCKETS_FILLED)
            and not self.ctrl.active
        ):
            if self.run_id is not None:
                self.store.write(
                    "UPDATE filling_sessions SET ended=?,status='interrupted' WHERE id=?",
                    (time.time(), self.run_id),
                )
                self.run_id = None
            self.plant.levels = [0.0] * 3
            self.plant.present = [True] * 3
            self.ctrl.flags = ["pending"] * 3
            self.ctrl.volumes = [0.0] * 3
        elif key in {
            "camera",
            "pressure",
            "ultrasonic",
            "obstruction",
            "connection",
            "no_flow",
            "leak",
            "alignment",
        }:
            if value:
                self.plant.faults.add(key)
            else:
                self.plant.faults.discard(key)
        else:
            raise ValueError("Unknown or unavailable simulation control")

    def step(self, now=None, wall=None):
        with self.lock:
            t = time.monotonic() if now is None else now
            ts = time.time() if wall is None else wall
            if self.mode == "simulation" and not self.simulation_active:
                self.last = t
                return self.snapshot()
            dt = max(0.0, t - self.last)
            if self.plant:
                dt = min(dt, 0.75)
            self.last = t
            s = (
                self.plant.read(dt, self.ctrl, self.config)
                if self.plant
                else self.hardware.read(t)
            )
            if self.camera:
                cam = self.camera.observation()
                s = replace(
                    s, seen=cam["seen"], camera=cam["online"], error=cam["error"]
                )
            self.sample = s
            prior_state = self.ctrl.state
            self.ctrl.tick(s, self.config, t)
            if s.estop and prior_state != State.EMERGENCY_STOP:
                self.emergency_latch(True)
            if self.hardware:
                self.hardware.apply(self.ctrl, t)
            for kind, detail in self.ctrl.events:
                self.note(kind, detail)
                if kind == "SUPPLY_ARRIVAL":
                    if self.supply_id is None:
                        self.supply_id = self.store.write(
                            "INSERT INTO supply_events(mode,ts) VALUES(?,?)",
                            (self.mode, ts),
                        )
                    self.supply_seq += 1
                if kind == "SUPPLY_LOSS":
                    self.finish_supply("loss")
                self._dispatch_sms(kind, detail)
            self.ctrl.events.clear()
            m = self.ctrl.metrics
            if not s.connected or m["pressure"] is None:
                self.finish_supply("offline")
                self.ctrl.signals.supply = False
                self.ctrl.signals.candidate_since = None
                self.ctrl.was_supply = False
            delivery_seconds = (
                dt if m["delta"] is not None and (s.valve or m["delta"] > 0) else 0
            )
            self.store.checkpoint(
                self.mode,
                ts,
                self.ctrl,
                self.run_id,
                self.supply_id,
                m["delta"] or 0,
                delivery_seconds,
                self.sample.slot
                if self.sample.present
                and (
                    self.ctrl.valve
                    or (
                        self.ctrl.previous_flowing_slot == self.sample.slot
                        and t - self.ctrl.closed_at < 1.5
                    )
                )
                else None,
            )
            if self.ctrl.state == State.ALL_BUCKETS_FILLED and self.run_id:
                self.store.write(
                    "UPDATE filling_sessions SET ended=?,status='complete' WHERE id=?",
                    (ts, self.run_id),
                )
                self.run_id = None
                # Keep the active session's messages visible until simulation is switched off.
                if self.sim_session_id:
                    self.store.write("""UPDATE simulation_sessions SET session_status='completed',
                        stop_ts=?, total_water_collected=?, buckets_filled=? WHERE id=?""",
                        (ts, self.ctrl.total, sum(f == "full" for f in self.ctrl.flags), self.sim_session_id))
            if t - self.recorded >= 1:
                self.history.append(dict(ts=ts, **m, total=self.ctrl.total))
                self.store.telemetry(self.mode, ts, m, s)
                self.recorded = t
                self.summary = self.store.analytics(self.mode, ts)
            if t - self.pruned >= 3600:
                self.store.write(
                    "DELETE FROM sensor_readings WHERE ts<?", (ts - 7 * 86400,)
                )
                self.pruned = t
            return self.snapshot()

    def _current_sms_summary(self):
        if self.mode == "simulation" and not self.simulation_active:
            return "Not Sent", None
        if self.sim_session_id:
            rows = self.store.rows(
                "SELECT status, sent_at, created_at FROM sms_notifications WHERE simulation_session_id=? ORDER BY id DESC LIMIT 1",
                (self.sim_session_id,),
            )
            if rows:
                return rows[0]["status"], rows[0]["sent_at"] or rows[0]["created_at"]
        return "Not Sent", None

    def simulation_status(self):
        snap = self.snapshot()
        return dict(
            active=snap["simulation_active"],
            running=snap["simulation_active"],
            mode=snap["mode"],
            session_id=snap["sim_session_id"],
            state=snap["state"],
            supply=snap["supply"],
            valve=snap["valve"],
            moving=snap["moving"],
            camera=snap["camera"],
            buckets_detected=snap["buckets_detected"],
            buckets_filled=snap["buckets_filled"],
            water_collected=snap["total"],
            metrics=snap["metrics"],
            reading_status=snap["reading_status"],
            sms_status=snap["sms_status"],
            active_alerts=snap["active_alerts"],
            worker_count=self.active_worker_count(),
            snapshot=snap,
        )

    def snapshot(self):
        c = self.ctrl
        cam = self.camera.observation() if self.camera else {}
        sms_status, sms_ts = self._current_sms_summary()

        if self.mode == "simulation" and not self.simulation_active:
            zero_metrics = dict(
                pressure=0.0,
                raw_pressure=0.0,
                pressure_bar=0.0,
                distance=0.0,
                raw_distance=0.0,
                height=0.0,
                level=0.0,
                flow=0.0,
                delta=0.0,
                alignment=None,
                estimated_litres=0.0,
            )
            return dict(
                ts=time.time(),
                mode=self.mode,
                simulation_active=False,
                sim_session_id=None,
                reading_status="inactive_simulation",
                sms_status="Not Sent",
                sms_ts=None,
                active_alerts=[],
                buckets_detected=0,
                buckets_filled=0,
                state=State.IDLE.value,
                active=False,
                reason="",
                supply=False,
                metrics=zero_metrics,
                slot=None,
                target=0,
                flags=["pending", "pending", "pending"],
                volumes=[0.0, 0.0, 0.0],
                valve=False,
                moving=False,
                controller=True,
                camera=False,
                cam={},
                totals=self.summary,
                tolerance=self.config.tolerance,
                position=0.0,
                levels=[0.0, 0.0, 0.0],
                present=[False, False, False],
                faults=[],
                inlet=False,
                history=[],
                events=self.latest_events,
                total=0.0,
            )

        metrics = dict(c.metrics)
        if metrics.get("pressure") is not None:
            metrics["pressure_bar"] = round(metrics["pressure"] / 100.0, 3)
        else:
            metrics["pressure_bar"] = None
        buckets_filled = sum(1 for f in c.flags if f == "full")
        if self.mode == "hardware":
            buckets_detected = 1 if self.sample.seen else 0
            reading_status = "hardware"
        elif self.mode == "webcam":
            buckets_detected = len(cam.get("tracks", [])) if cam.get("online") else 0
            reading_status = "webcam_plus_simulated"
        else:
            buckets_detected = 1 if self.sample.seen else 0
            reading_status = "simulated"

        return dict(
            ts=time.time(),
            mode=self.mode,
            simulation_active=self.simulation_active,
            sim_session_id=self.sim_session_id,
            reading_status=reading_status,
            sms_status=sms_status,
            sms_ts=sms_ts,
            active_alerts=[c.reason] if c.reason else [],
            buckets_detected=buckets_detected,
            buckets_filled=buckets_filled,
            state=c.state.value,
            active=c.active,
            reason=c.reason,
            supply=c.signals.supply if c.metrics.get("pressure") is not None else None,
            metrics=metrics,
            slot=self.sample.slot,
            target=c.target,
            flags=c.flags.copy(),
            volumes=c.volumes.copy(),
            valve=self.sample.valve,
            moving=self.sample.moving,
            controller=self.sample.connected,
            camera=self.sample.camera,
            cam=cam,
            totals=self.summary,
            tolerance=self.config.tolerance,
            position=self.plant.position if self.plant else self.sample.slot,
            levels=self.plant.levels.copy()
            if self.plant
            else [
                c.metrics.get("level") if i == self.sample.slot else None
                for i in range(3)
            ],
            present=self.plant.present.copy()
            if self.plant
            else [
                self.sample.present if i == self.sample.slot else None for i in range(3)
            ],
            faults=sorted(self.plant.faults) if self.plant else [],
            inlet=self.plant.supply if self.plant else None,
            history=list(self.history),
            events=self.latest_events,
            total=c.total,
        )
