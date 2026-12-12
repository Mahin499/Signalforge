import math
from collections import deque
from dataclasses import dataclass
from enum import StrEnum, auto
from statistics import mean, median


class State(StrEnum):
    def _generate_next_value_(name, start, count, last_values):
        return name

    IDLE = auto()
    WAITING_FOR_SUPPLY = auto()
    SUPPLY_DETECTED = auto()
    SCANNING_FOR_BUCKET = auto()
    POSITIONING_BUCKET = auto()
    VERIFYING_ALIGNMENT = auto()
    CHECKING_WATER_LEVEL = auto()
    FILLING = auto()
    BUCKET_FULL = auto()
    MOVING_TO_NEXT_BUCKET = auto()
    ALL_BUCKETS_FILLED = auto()
    SUPPLY_INTERRUPTED = auto()
    SENSOR_ERROR = auto()
    CAMERA_ERROR = auto()
    MOTOR_ERROR = auto()
    COMMUNICATION_ERROR = auto()
    EMERGENCY_STOP = auto()


FAULTS = {
    State.SENSOR_ERROR,
    State.CAMERA_ERROR,
    State.MOTOR_ERROR,
    State.COMMUNICATION_ERROR,
    State.EMERGENCY_STOP,
}


@dataclass
class Sample:
    pressure: float | None = None
    distance: float | None = None
    pulses: int | None = None
    slot: int | None = None
    present: bool | None = None
    seen: bool | None = None
    error: float | None = None
    camera: bool = False
    connected: bool = False
    moving: bool | None = None
    valve: bool | None = None
    obstruction: bool = False
    estop: bool = False
    device_fault: str = ""


def valid(x, low, high):
    return type(x) in (int, float) and math.isfinite(x) and low <= x <= high


class Signals:
    def __init__(self):
        self.pressures, self.distances, self.flow_window = deque(), deque(), deque()
        self.supply = False
        self.candidate_since = None
        self.previous_pulses = None
        self.slot = None

    def update(self, s, c, t):
        raw = s.pressure
        pressure = (
            raw * c.pressure_gain + c.pressure_offset if valid(raw, 0, 1200) else None
        )
        if valid(pressure, 0, 1200):
            self.pressures.append(pressure)
            while len(self.pressures) > c.pressure_window:
                self.pressures.popleft()
            pressure = mean(self.pressures)
            candidate = pressure >= c.threshold_kpa - (
                c.hysteresis_kpa if self.supply else 0
            )
            if candidate == self.supply:
                self.candidate_since = None
            elif self.candidate_since is None:
                self.candidate_since = t
            elif t - self.candidate_since >= c.debounce_s:
                self.supply, self.candidate_since = candidate, None
        else:
            pressure, self.candidate_since = None, None
            self.pressures.clear()
        if s.slot != self.slot or s.moving or not s.present:
            self.distances.clear()
        self.slot = s.slot
        d = s.distance
        filtered = level = height = None
        if valid(d, c.minimum_cm, c.empty_cm + 5) and s.present and not s.moving:
            if not self.distances or abs(d - median(self.distances)) <= c.outlier_cm:
                self.distances.append(d)
                while len(self.distances) > c.median_window:
                    self.distances.popleft()
                filtered = median(self.distances)
                height = max(0, c.empty_cm - filtered)
                level = min(100, 100 * height / (c.empty_cm - c.full_cm))
            else:
                self.distances.clear()
        else:
            self.distances.clear()
        delta = rate = None
        if type(s.pulses) is int and s.pulses >= 0:
            if self.previous_pulses is None or s.pulses >= self.previous_pulses:
                delta = (
                    s.pulses
                    - (
                        self.previous_pulses
                        if self.previous_pulses is not None
                        else s.pulses
                    )
                ) / c.pulses_per_litre
                self.flow_window.append((t, s.pulses))
                while len(self.flow_window) > 1 and self.flow_window[1][0] <= t - 1:
                    self.flow_window.popleft()
                t0, p0 = self.flow_window[0]
                rate = (
                    60 * (s.pulses - p0) / c.pulses_per_litre / (t - t0)
                    if t > t0
                    else 0
                )
            else:
                self.flow_window.clear()
        else:
            self.flow_window.clear()
        self.previous_pulses = s.pulses
        return dict(
            pressure=pressure,
            raw_pressure=raw,
            distance=filtered,
            raw_distance=d,
            height=height,
            level=level,
            flow=rate,
            delta=delta,
            alignment=s.error,
            estimated_litres=height * c.litres_per_cm
            if height is not None and c.litres_per_cm
            else None,
        )


class Controller:
    def __init__(self):
        self.state = State.IDLE
        self.active = self.valve = False
        self.move = None
        self.since = self.closed_at = self.last_flow = 0
        self.flags = ["pending"] * 3
        self.target = 0
        self.reason = ""
        self.events = []
        self.signals = Signals()
        self.total = 0.0
        self.volumes = [0.0] * 3
        self.metrics = {}
        self.was_supply = False
        self.previous_flowing_slot = None
        self.verified_since = None
        self.presence_condition = None

    def transition(self, state, t, detail=""):
        if self.state != state:
            self.state, self.since = state, t
            self.verified_since = self.presence_condition = None
            self.events.append(
                (state.value, detail or state.value.replace("_", " ").capitalize())
            )

    def stop_outputs(self, t):
        if self.valve:
            self.closed_at = t
        self.valve, self.move = False, None

    def fault(self, state, t, reason):
        self.stop_outputs(t)
        if self.state not in FAULTS or state == State.EMERGENCY_STOP:
            self.reason = reason
            self.transition(state, t, reason)
        self.active = False

    def start(self, t):
        if self.state in FAULTS or self.active:
            raise ValueError("Acknowledge the fault or stop the current run first")
        if self.state == State.ALL_BUCKETS_FILLED:
            self.flags, self.volumes, self.target = ["pending"] * 3, [0.0] * 3, 0
        self.active = True
        self.transition(State.WAITING_FOR_SUPPLY, t)

    def stop(self, t):
        self.stop_outputs(t)
        self.active = False
        if self.state not in FAULTS:
            self.transition(State.IDLE, t)

    def acknowledge(self, t):
        if self.state not in FAULTS:
            raise ValueError("There is no latched fault")
        self.reason = ""
        self.transition(State.IDLE, t)

    def tick(self, s, c, t):
        m = self.metrics = self.signals.update(s, c, t)
        elapsed = t - self.since
        delta = m["delta"] or 0
        self.total += delta
        if self.valve:
            self.previous_flowing_slot = self.target
        if (
            self.valve or t - self.closed_at < 1.5
        ) and self.previous_flowing_slot is not None:
            self.volumes[self.previous_flowing_slot] += delta
        if self.signals.supply != self.was_supply:
            self.was_supply = self.signals.supply
            self.events.append(
                (
                    "SUPPLY_ARRIVAL" if self.was_supply else "SUPPLY_LOSS",
                    "Water supply arrived"
                    if self.was_supply
                    else "Water supply interrupted",
                )
            )
        if s.estop:
            return self.fault(State.EMERGENCY_STOP, t, "Emergency stop engaged")
        if not s.connected:
            return self.fault(
                State.COMMUNICATION_ERROR, t, "Controller telemetry unavailable"
            )
        if s.obstruction:
            return self.fault(State.MOTOR_ERROR, t, "Conveyor obstructed")
        if s.device_fault:
            return self.fault(State.SENSOR_ERROR, t, s.device_fault)
        if not s.camera:
            return self.fault(State.CAMERA_ERROR, t, "Camera frames unavailable")
        if m["pressure"] is None or m["delta"] is None:
            return self.fault(State.SENSOR_ERROR, t, "Invalid pressure or flow counter")
        if not self.valve and t - self.closed_at > 1.5 and (delta > 0 or s.valve):
            return self.fault(
                State.SENSOR_ERROR, t, "Unexpected flow or valve feedback"
            )
        if self.state in FAULTS or not self.active:
            return
        if not self.signals.supply:
            self.stop_outputs(t)
            if self.state != State.WAITING_FOR_SUPPLY:
                self.transition(State.SUPPLY_INTERRUPTED, t)
            return
        if self.state in (State.WAITING_FOR_SUPPLY, State.SUPPLY_INTERRUPTED):
            self.transition(State.SUPPLY_DETECTED, t)
        elif self.state == State.SUPPLY_DETECTED:
            self.transition(State.SCANNING_FOR_BUCKET, t)
        elif self.state in (State.SCANNING_FOR_BUCKET, State.MOVING_TO_NEXT_BUCKET):
            if s.valve or m["flow"] or t - self.closed_at < 1.2:
                return
            if "pending" not in self.flags:
                self.active = False
                self.transition(
                    State.ALL_BUCKETS_FILLED, t, "All available buckets processed"
                )
            else:
                self.target = self.flags.index("pending")
                self.transition(State.POSITIONING_BUCKET, t)
        elif self.state == State.POSITIONING_BUCKET:
            if elapsed > c.motor_timeout_s:
                return self.fault(State.MOTOR_ERROR, t, "Position limit timeout")
            if s.valve or m["flow"]:
                return self.fault(
                    State.MOTOR_ERROR, t, "Flow interlock inhibited movement"
                )
            self.move = None if s.slot == self.target else self.target
            if self.move is None and s.moving is False:
                self.transition(State.VERIFYING_ALIGNMENT, t)
        elif self.state == State.VERIFYING_ALIGNMENT:
            condition = (
                "missing"
                if s.present is False and not s.seen
                else "aligned"
                if self.aligned(s, c)
                else "uncertain"
            )
            if condition != self.presence_condition:
                self.verified_since, self.presence_condition = t, condition
            stable = t - self.verified_since >= 0.6
            if s.present is False and not s.seen:
                if stable:
                    self.flags[self.target] = "missing"
                    self.transition(
                        State.MOVING_TO_NEXT_BUCKET, t, "Empty position skipped"
                    )
            elif condition == "aligned" and stable:
                self.transition(State.CHECKING_WATER_LEVEL, t)
            elif elapsed >= 3:
                self.fault(
                    State.CAMERA_ERROR,
                    t,
                    "Presence or tap alignment could not be verified",
                )
        elif self.state in (State.CHECKING_WATER_LEVEL, State.FILLING):
            if not s.present:
                return self.fault(State.SENSOR_ERROR, t, "Bucket removed unexpectedly")
            if not self.aligned(s, c):
                return self.fault(State.CAMERA_ERROR, t, "Bucket alignment lost")
            if m["level"] is None:
                return self.fault(
                    State.SENSOR_ERROR, t, "Invalid ultrasonic echo or distance outlier"
                )
            cutoff = c.empty_cm - (c.empty_cm - c.full_cm) * c.maximum_level / 100
            if m["level"] >= c.maximum_level or s.distance <= cutoff:
                self.stop_outputs(t)
                self.flags[self.target] = "full"
                self.transition(
                    State.BUCKET_FULL, t, f"Bucket {self.target + 1:02} reached target"
                )
            elif self.state == State.CHECKING_WATER_LEVEL:
                self.valve, self.last_flow = True, t
                self.transition(
                    State.FILLING, t, f"Filling bucket {self.target + 1:02}"
                )
            elif elapsed > c.max_fill_s:
                self.fault(State.SENSOR_ERROR, t, "Maximum filling duration exceeded")
            elif delta:
                self.last_flow = t
            elif t - self.last_flow > 2:
                self.fault(State.SENSOR_ERROR, t, "No flow with valve open")
        elif (
            self.state == State.BUCKET_FULL
            and not s.valve
            and not m["flow"]
            and t - self.closed_at >= 1.2
        ):
            self.transition(State.MOVING_TO_NEXT_BUCKET, t)

    def aligned(self, s, c):
        return (
            s.present is True
            and s.seen is True
            and valid(s.error, 0, c.tolerance)
            and s.slot == self.target
            and s.moving is False
        )
