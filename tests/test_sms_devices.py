import pytest

from backend.app import create_app
from backend.sms import RealSMSProvider, SMSService
from backend.storage import Store


def test_simulation_off_by_default_and_resets_on_stop(tmp_path):
    db = tmp_path / "station.sqlite3"
    app, _ = create_app(db, auto=False, enable_worker=True)
    client = app.test_client()
    station = app.extensions["station"]

    try:
        # 1. Simulation is OFF by default and all readings are zero / inactive.
        st = client.get("/api/simulation/status").json
        assert st["active"] is False
        assert st["running"] is False
        assert st["mode"] == "simulation"
        assert st["reading_status"] == "inactive_simulation"
        assert st["sms_status"] == "Not Sent"
        assert st["supply"] is False
        assert st["valve"] is False
        assert st["moving"] is False
        assert st["camera"] is False
        assert st["buckets_detected"] == 0
        assert st["buckets_filled"] == 0
        assert st["water_collected"] == 0.0
        assert st["active_alerts"] == []
        assert st["metrics"]["pressure"] == 0.0
        assert st["metrics"]["pressure_bar"] == 0.0
        assert st["metrics"]["flow"] == 0.0
        assert st["metrics"]["distance"] == 0.0
        assert st["metrics"]["level"] == 0.0

        # 2. Register an enabled phone and a disabled phone.
        r1 = client.post(
            "/api/devices",
            json={
                "device_name": "Kitchen Phone",
                "owner_name": "Ananya",
                "country_code": "+91",
                "mobile_number": "9876543210",
                "notification_language": "en",
                "notifications_enabled": True,
            },
        )
        assert r1.status_code == 201
        d1 = r1.json

        r2 = client.post(
            "/api/devices",
            json={
                "device_name": "Backup Phone",
                "owner_name": "Rahul",
                "country_code": "+91",
                "mobile_number": "9123456789",
                "notification_language": "ml",
                "notifications_enabled": False,
            },
        )
        assert r2.status_code == 201
        d2 = r2.json

        # 3. Switching ON generates dynamic readings and simulated SMS for enabled devices only.
        on = client.post("/api/simulation/start", json={})
        assert on.status_code == 200
        on_data = on.json
        assert on_data["active"] is True
        assert on_data["supply"] is True
        assert on_data["reading_status"] == "simulated"
        assert on_data["metrics"]["pressure"] > 0
        assert on_data["metrics"]["pressure_bar"] > 0
        assert on_data["metrics"]["distance"] > 0
        assert on_data["buckets_detected"] == 1
        assert on_data["sms_status"] == "Sent (Simulated)"
        assert station.active_worker_count() == 1

        # Step simulation through filling so bucket 1 fills and more SMS events fire.
        for _ in range(180):
            station.step(station.last + 0.2)
            if station.ctrl.flags[0] == "full":
                break
        assert station.ctrl.flags[0] == "full"

        devs = client.get("/api/devices").json
        by_id = {d["id"]: d for d in devs}
        assert by_id[d1["id"]]["latest_sms_status"] == "Sent (Simulated)"
        assert by_id[d1["id"]]["total_simulated_sent"] >= 2
        assert by_id[d2["id"]]["latest_sms_status"] == "Not Sent"
        assert by_id[d2["id"]]["total_simulated_sent"] == 0

        # 4. Newly registered enabled device receives current supply notification once.
        r3 = client.post(
            "/api/devices",
            json={
                "device_name": "Hall Tablet",
                "owner_name": "Meera",
                "country_code": "+91",
                "mobile_number": "9988776655",
                "notification_language": "ml",
                "notifications_enabled": True,
            },
        )
        assert r3.status_code == 201
        d3 = r3.json
        assert d3["latest_sms_status"] == "Sent (Simulated)"
        assert d3["total_simulated_sent"] == 1
        # Updating the same device again must not duplicate the current supply notification.
        u3 = client.put(
            f"/api/devices/{d3['id']}",
            json={"device_name": "Hall Phone"},
        )
        assert u3.status_code == 200
        assert u3.json["total_simulated_sent"] == 1

        # 5. Switching OFF stops worker, resets readings and SMS status, preserves devices & history.
        history_before = client.get("/api/notifications").json
        assert len(history_before) >= 3

        off = client.post("/api/simulation/stop", json={})
        assert off.status_code == 200
        off_data = off.json
        assert off_data["active"] is False
        assert off_data["worker_count"] == 0
        assert off_data["sms_status"] == "Not Sent"
        assert off_data["metrics"]["pressure"] == 0.0
        assert off_data["metrics"]["pressure_bar"] == 0.0
        assert off_data["metrics"]["flow"] == 0.0
        assert off_data["metrics"]["distance"] == 0.0
        assert off_data["metrics"]["level"] == 0.0
        assert off_data["water_collected"] == 0.0
        assert off_data["buckets_detected"] == 0
        assert off_data["buckets_filled"] == 0
        assert off_data["supply"] is False
        assert off_data["valve"] is False
        assert off_data["moving"] is False
        assert off_data["camera"] is False
        assert off_data["active_alerts"] == []
        assert off_data["mode"] == "simulation"
        assert station.hardware is None

        # Registered devices and historical notifications remain preserved.
        assert len(client.get("/api/devices").json) == 3
        assert len(client.get("/api/notifications").json) == len(history_before)
        d1_hist = client.get(f"/api/devices/{d1['id']}/notifications").json
        assert len(d1_hist) == by_id[d1["id"]]["total_simulated_sent"]
    finally:
        station.stop_simulation()
        station.store.db.close()

    # 6. Devices and history survive database reopen (application restart).
    app2, _ = create_app(db, auto=False, enable_worker=False)
    client2 = app2.test_client()
    try:
        assert len(client2.get("/api/devices").json) == 3
        assert len(client2.get("/api/notifications").json) == len(history_before)
        assert client2.get("/api/simulation/status").json["active"] is False
    finally:
        app2.extensions["station"].store.db.close()


def test_repeated_toggles_never_duplicate_workers():
    app, _ = create_app(":memory:", auto=False, enable_worker=True)
    client = app.test_client()
    station = app.extensions["station"]
    try:
        for _ in range(5):
            assert client.post("/api/simulation/start", json={}).status_code == 200
            assert station.active_worker_count() == 1
        for _ in range(3):
            assert client.post("/api/simulation/stop", json={}).status_code == 200
            assert station.active_worker_count() == 0
        # Repeated ON/OFF toggling leaves at most 1 worker when ON and 0 when OFF.
        for _ in range(4):
            client.post("/api/simulation/start", json={})
            assert station.active_worker_count() == 1
            client.post("/api/simulation/stop", json={})
            assert station.active_worker_count() == 0
    finally:
        station.stop_simulation()
        station.store.db.close()


def test_device_validation_crud_and_duplicate_prevention():
    app, _ = create_app(":memory:", auto=False, enable_worker=False)
    client = app.test_client()
    try:
        assert (
            client.post(
                "/api/devices",
                json={
                    "device_name": "Bad Phone",
                    "owner_name": "User",
                    "country_code": "+91",
                    "mobile_number": "12345",
                },
            ).status_code
            == 400
        )
        ok = client.post(
            "/api/devices",
            json={
                "device_name": "Primary",
                "owner_name": "Asha",
                "country_code": "+91",
                "mobile_number": "98765 43210",
                "notification_language": "en",
            },
        )
        assert ok.status_code == 201
        assert ok.json["phone_number"] == "+919876543210"

        dup = client.post(
            "/api/devices",
            json={
                "device_name": "Duplicate",
                "owner_name": "Asha",
                "country_code": "+91",
                "mobile_number": "9876543210",
            },
        )
        assert dup.status_code == 400
        assert "already registered" in dup.json["error"].lower()

        del_res = client.delete(f"/api/devices/{ok.json['id']}")
        assert del_res.status_code == 200
        assert client.get(f"/api/devices/{ok.json['id']}/notifications").status_code == 404
    finally:
        app.extensions["station"].store.db.close()


def test_simulation_never_calls_real_sms_and_real_provider_statuses():
    real_calls = []

    def spy_transport(phone, msg):
        real_calls.append((phone, msg))
        return "delivered"

    store = Store(":memory:")
    real = RealSMSProvider(enabled=True, gateway_url="https://sms.invalid/send", transport=spy_transport)
    service = SMSService(store, real_provider=real)
    dev = service.create_device(
        {
            "device_name": "Phone",
            "owner_name": "Test",
            "country_code": "+91",
            "mobile_number": "9876543210",
            "notification_language": "en",
            "notifications_enabled": True,
        }
    )

    sim_sent = service.dispatch_event("simulation", "SUPPLY_ARRIVAL", "", session_id=1, dedup_key="S1")
    assert len(sim_sent) == 1
    assert sim_sent[0]["status"] == "Sent (Simulated)"
    assert real_calls == []

    # Real provider works only in hardware mode when explicitly enabled and tracks statuses.
    hw_sent = service.dispatch_event("hardware", "SUPPLY_ARRIVAL", "", session_id=0, dedup_key="HW1")
    assert len(hw_sent) == 1
    assert hw_sent[0]["status"] == "delivered"
    assert len(real_calls) == 1

    # Disabled or failing real provider reports failed instead of falsely reporting sent.
    disabled_real = RealSMSProvider(enabled=False)
    rec = disabled_real.send(store, dev, "test", "EMERGENCY_STOP", 0, "HW_FAIL")
    assert rec["status"] == "failed"

    def bad_transport(phone, msg):
        raise RuntimeError("gateway offline")

    err_real = RealSMSProvider(enabled=True, gateway_url="https://sms.invalid", transport=bad_transport)
    rec2 = err_real.send(store, dev, "test", "EMERGENCY_STOP", 0, "HW_ERR")
    assert rec2["status"] == "failed" and "gateway offline" in rec2["error_details"]
    store.db.close()


def test_hardware_mode_rejects_simulation_start_and_stop(monkeypatch):
    from unittest.mock import Mock

    import backend.mqtt_adapter
    import vision.capture

    cam = Mock()
    cam.observation.return_value = dict(online=False, seen=None, error=None)
    hw = Mock()
    hw.read.return_value = pytest.importorskip("backend.control").Sample()
    monkeypatch.setattr(vision.capture, "Camera", lambda *args: cam)
    monkeypatch.setattr(backend.mqtt_adapter, "Hardware", lambda c: hw)

    app, _ = create_app(":memory:", auto=False, enable_worker=False)
    client = app.test_client()
    try:
        assert (
            client.post(
                "/api/control/mode", json={"mode": "hardware", "confirm": True}
            ).status_code
            == 200
        )
        assert client.post("/api/simulation/start", json={}).status_code == 400
        assert client.post("/api/simulation/stop", json={}).status_code == 400
    finally:
        app.extensions["station"].store.db.close()
