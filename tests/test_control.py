import pytest

from backend.config import Config
from backend.control import Controller, State
from simulation.plant import Plant


class Rig:
    def __init__(self):
        self.c = Config()
        self.p = Plant()
        self.machine = Controller()
        self.t = 10.0
        self.machine.start(self.t)

    def run(self, seconds):
        for _ in range(round(seconds / 0.2)):
            self.t += 0.2
            s = self.p.read(0.2, self.machine, self.c)
            self.machine.tick(s, self.c, self.t)
            assert not (self.machine.valve and self.machine.move is not None)
        return self.machine.state

    def until(self, state, limit=150):
        for _ in range(limit * 5):
            if self.run(0.2) == state:
                return
        pytest.fail(f"Expected {state}, got {self.machine.state}")


def test_sequential_and_no_recirculation():
    r = Rig()
    r.until(State.ALL_BUCKETS_FILLED)
    assert r.machine.flags == ["full"] * 3
    assert r.machine.total == pytest.approx(9, abs=0.10)
    assert r.run(10) == State.ALL_BUCKETS_FILLED


def test_no_supply():
    r = Rig()
    r.p.supply = False
    assert r.run(10) == State.WAITING_FOR_SUPPLY
    assert r.machine.total == 0


def test_missing_full_partial():
    r = Rig()
    r.p.present[0] = False
    r.p.levels[1:] = [100, 50]
    r.until(State.ALL_BUCKETS_FILLED)
    assert r.machine.flags == ["missing", "full", "full"]
    assert r.machine.total == pytest.approx(1.5, abs=0.05)


@pytest.mark.parametrize(
    "fault,state",
    [
        ("alignment", State.CAMERA_ERROR),
        ("camera", State.CAMERA_ERROR),
        ("pressure", State.SENSOR_ERROR),
        ("ultrasonic", State.SENSOR_ERROR),
        ("no_flow", State.SENSOR_ERROR),
        ("connection", State.COMMUNICATION_ERROR),
        ("obstruction", State.MOTOR_ERROR),
    ],
)
def test_faults_latch(fault, state):
    r = Rig()
    r.until(State.FILLING)
    r.p.faults.add(fault)
    assert r.run(4) == state
    r.p.faults.clear()
    assert r.run(5) == state
    assert not r.machine.valve
    r.machine.acknowledge(r.t)
    assert r.run(2) == State.IDLE


def test_interruption_and_removal():
    r = Rig()
    r.until(State.FILLING)
    r.run(4)
    r.p.supply = False
    r.until(State.SUPPLY_INTERRUPTED)
    assert not r.machine.valve
    r.p.supply = True
    r.until(State.FILLING)
    r.p.present[0] = False
    assert r.run(0.2) == State.SENSOR_ERROR
    assert "removed" in r.machine.reason


def test_emergency():
    r = Rig()
    r.until(State.FILLING)
    r.machine.fault(State.EMERGENCY_STOP, r.t, "Emergency stop engaged")
    assert r.run(5) == State.EMERGENCY_STOP
    with pytest.raises(ValueError):
        r.machine.start(r.t)


def test_unexpected_flow():
    r = Rig()
    r.p.supply = False
    r.p.faults.add("leak")
    assert r.run(2) == State.SENSOR_ERROR
