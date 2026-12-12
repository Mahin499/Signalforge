from dataclasses import replace

from backend.config import Config
from backend.control import Sample, Signals, State
from backend.runtime import Station
from backend.storage import prediction
from tests.test_control import Rig


def test_max_duration_and_position_timeout():
    r = Rig()
    r.c = Config(max_fill_s=3)
    r.until(State.SENSOR_ERROR)
    assert "Maximum filling" in r.machine.reason
    r = Rig()
    r.p.present[0] = False
    r.until(State.POSITIONING_BUCKET)
    r.until(State.MOVING_TO_NEXT_BUCKET)
    r.until(State.POSITIONING_BUCKET)
    for _ in range(60):
        r.t += 0.2
        s = r.p.read(0, r.machine, r.c)
        r.machine.tick(s, r.c, r.t)
    assert r.machine.state == State.MOTOR_ERROR and r.machine.move is None


def test_invalid_echo_and_outlier_never_means_empty():
    c = Config()
    f = Signals()
    s = Sample(pressure=170, distance=46, present=True, slot=0, pulses=0, moving=False)
    assert f.update(s, c, 20)["level"] == 50
    for d in [62, None, -2, 16, float("nan")]:
        assert f.update(replace(s, distance=d), c, 21)["level"] is None
    assert f.update(replace(s, distance=28), c, 22)["level"] == 100


def test_pressure_hysteresis_requires_stability():
    c = Config(pressure_window=1, debounce_s=0.5)
    f = Signals()
    s = Sample(pressure=60, pulses=0)
    for t in (1, 1.2, 1.4):
        f.update(s, c, t)
        assert not f.supply
    f.update(s, c, 1.6)
    assert f.supply
    for t in (2, 3):
        f.update(replace(s, pressure=40), c, t)
        assert f.supply
    for t in (4, 4.6):
        f.update(replace(s, pressure=30), c, t)
    assert not f.supply


def test_emergency_survives_host_restart(tmp_path):
    path = tmp_path / "station.db"
    s = Station(path, True)
    s.command("emergency", {})
    s.store.db.close()
    s = Station(path, True)
    assert s.ctrl.state == State.EMERGENCY_STOP and not s.ctrl.active
    s.command("acknowledge", {})
    s.step()
    assert s.ctrl.state == State.IDLE and not s.ctrl.valve


def test_supply_prediction_gate_and_uncertainty():
    assert prediction([]) == dict(samples=0, enabled=False)
    arrivals = [
        dict(ts=i * 86400 + 3600, ended=i * 86400 + 4500, end_reason="loss")
        for i in range(7)
    ]
    p = prediction(arrivals)
    assert p["enabled"] and p["samples"] == 7 and p["mean_minutes"] == 15
    assert p["window"][0] == p["window"][1]
    assert not prediction(
        [dict(ts=i, ended=i + 1, end_reason="loss") for i in range(10)]
    )["enabled"]


def test_actual_flow_stops_before_move():
    r = Rig()
    r.p.levels[0] = 99
    r.until(State.BUCKET_FULL)
    r.p.faults.add("leak")
    r.until(State.SENSOR_ERROR)
    assert r.machine.move is None


def test_no_bucket_anywhere():
    r = Rig()
    r.p.present = [False, False, False]
    r.until(State.ALL_BUCKETS_FILLED)
    assert r.machine.total == 0 and r.machine.flags == ["missing"] * 3


def test_calibration_persists_and_history_is_bounded(tmp_path):
    path = tmp_path / "station.db"
    s = Station(path, False)
    s.command("calibrate", {"median_window": 5, "outlier_cm": 8.5})
    s.start_simulation(prime=False)
    for i in range(320):
        s.step(now=s.last + 1.0, wall=1000.0 + i)
    assert len(s.history) == 300
    s.stop_simulation()
    assert len(s.history) == 0
    s.store.db.close()

    reloaded = Station(path, False)
    try:
        assert reloaded.config.median_window == 5
        assert reloaded.config.outlier_cm == 8.5
    finally:
        reloaded.store.db.close()


def test_webcam_mode_combines_live_camera_with_simulated_sensors(tmp_path, monkeypatch):
    import io

    import cv2

    from backend.app import create_app
    from tests.test_vision import opening

    img = tmp_path / "bucket.png"
    cv2.imwrite(str(img), opening())
    monkeypatch.chdir(tmp_path)

    app, _ = create_app()
    client = app.test_client()
    station = app.extensions["station"]
    try:
        assert (
            client.post("/api/control/mode", json={"mode": "webcam"}).status_code == 200
        )
        res = client.post(
            "/api/camera/source",
            data={"file": (io.BytesIO(img.read_bytes()), "bucket.png")},
            content_type="multipart/form-data",
        )
        assert res.status_code == 200
        for _ in range(50):
            if station.camera.observation()["online"]:
                break
            import time

            time.sleep(0.04)
        snap = station.step(station.last + 0.2)
        assert snap["mode"] == "webcam"
        assert snap["camera"] is True
        assert snap["cam"]["seen"] is True
        assert snap["inlet"] is True
        assert snap["metrics"]["pressure"] is not None
    finally:
        if station.camera:
            station.camera.close()
        station.store.db.close()
