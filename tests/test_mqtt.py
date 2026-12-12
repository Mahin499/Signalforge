import json
import time
from types import SimpleNamespace

from backend.config import Config
from backend.control import Controller
from backend.mqtt_adapter import ROOT, Hardware
from backend.runtime import Station


class FakeClient:
    def __init__(self):
        self.sent = []

    def __getattr__(self, name):
        return lambda *args, **kwargs: None

    def publish(self, topic, payload, **kwargs):
        self.sent.append((topic, json.loads(payload), kwargs))
        return SimpleNamespace(rc=0)


def hardware():
    client = FakeClient()
    h = Hardware(Config(), client)
    h.connected = True
    return h, client


def seed(h, t):
    items = {
        "status": dict(online=True, estop=False, valve=False, fault=""),
        "pressure": dict(value=180),
        "distance": dict(value=61),
        "flow": dict(pulses=5),
        "motor": dict(slot=0, moving=False, obstruction=False),
        "bucket_presence": dict(present=True),
    }
    for k, v in items.items():
        h.ingest(
            ROOT + "telemetry/" + k,
            json.dumps(dict(boot="board", ts_ms=1000, **v)),
            False,
            t,
        )


def test_freshness_and_invalid_data():
    h, _ = hardware()
    assert h.read(10).distance is None
    seed(h, 10)
    assert h.read(10).connected and h.read(10).distance == 61
    assert not h.read(12).connected and h.read(12).pressure is None
    h.ingest(ROOT + "telemetry/flow", b'{"pulses":"bad"}', False, 11)
    assert not h.read(11).connected


def test_no_retained_or_replayed_readings():
    h, _ = hardware()
    seed(h, 10)
    pkt = json.dumps(dict(boot="board", ts_ms=1100, value=8))
    h.ingest(ROOT + "telemetry/distance", pkt, True, 10)
    assert h.read(10).distance == 61
    h.ingest(ROOT + "telemetry/distance", pkt, False, 10)
    h.ingest(ROOT + "telemetry/distance", pkt.replace("1100", "1050"), False, 10)
    assert h.read(10).distance == 8
    h.ingest(ROOT + "telemetry/status", '{"online":false}', True, 10)
    assert not h.read(10).connected


def test_command_ack_and_timeout():
    h, client = hardware()
    t = time.monotonic()
    seed(h, t)
    h.apply(Controller(), t)
    _, cmd, opts = client.sent[-1]
    assert opts == dict(qos=0, retain=False) and not cmd["open"]
    assert "timeout" in h.read(t + 1.3).device_fault
    h.ingest(
        ROOT + "system/ack",
        json.dumps(dict(boot="board", session=h.session, seq=cmd["seq"], ok=True)),
        False,
        t,
    )
    assert not h.pending


def test_mode_isolation(monkeypatch):
    from unittest.mock import Mock

    import backend.mqtt_adapter
    import vision.capture

    h, client = hardware()
    cam = Mock()
    cam.observation.return_value = dict(online=False, seen=None, error=None)
    monkeypatch.setattr(vision.capture, "Camera", lambda *args: cam)
    monkeypatch.setattr(backend.mqtt_adapter, "Hardware", lambda c: h)
    st = Station(":memory:", False)
    assert st.hardware is None
    st.command("mode", dict(mode="hardware", confirm=True))
    st.step()
    assert st.plant is None and st.snapshot()["metrics"]["pressure"] is None
    assert st.snapshot()["state"] == "COMMUNICATION_ERROR"
    import pytest

    with pytest.raises(ValueError):
        st.command("simulation", dict(key="supply", value=True))


def test_fault_rejection_reboot_and_disconnect():
    h, client = hardware()
    t = time.monotonic()
    seed(h, t)

    c = Controller()
    c.move = 2
    h.apply(c, t)
    topic, cmd, opts = client.sent[-1]
    assert topic == ROOT + "command/conveyor"
    assert cmd["target"] == 2 and not cmd["open"]
    assert opts == dict(qos=0, retain=False)

    h.ingest(
        ROOT + "system/ack",
        json.dumps(dict(boot="board", session=h.session, seq=cmd["seq"], ok=False)),
        False,
        t,
    )
    assert "rejected" in h.read(t).device_fault

    h.ingest(
        ROOT + "system/fault",
        json.dumps(dict(boot="board", reason="Local ultrasonic failure")),
        False,
        t,
    )
    assert h.read(t).device_fault == "Local ultrasonic failure"

    h.emergency()
    topic, emg, opts = client.sent[-1]
    assert topic == ROOT + "command/emergency_stop"
    assert emg["engaged"] is True and opts == dict(qos=0, retain=False)

    h.acknowledge()
    topic, ack_cmd, opts = client.sent[-1]
    assert topic == ROOT + "command/emergency_stop"
    assert ack_cmd["engaged"] is False and opts == dict(qos=0, retain=False)

    # New boot clears stale channel cache until all telemetry channels republish.
    h.ingest(
        ROOT + "telemetry/status",
        json.dumps(dict(boot="board2", ts_ms=10, online=True, estop=False, valve=False, fault="")),
        False,
        t + 0.1,
    )
    assert not h.read(t + 0.1).connected and h.read(t + 0.1).pressure is None

    h.on_disconnect(client, None, None, None, None)
    assert not h.connected and not h.cache
