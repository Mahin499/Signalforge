import base64
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

from backend.app import create_app
from backend.sms import RealSMSProvider


@pytest.fixture
def station_app(tmp_path, monkeypatch):
    monkeypatch.setenv("AQUAVISION_MOBILE_ORIGIN", "http://192.0.2.10:5051")
    monkeypatch.delenv("AQUAVISION_VAPID_PUBLIC_KEY", raising=False)
    app, socket = create_app(tmp_path / "phones.sqlite3")
    station = app.extensions["station"]
    station.sms.real_provider = RealSMSProvider()
    yield app, socket, station
    station.stop_simulation()
    station.store.db.close()


def register(admin, number, language="en"):
    return admin.post(
        "/api/devices",
        json={
            "device_name": "Kitchen",
            "owner_name": "Household",
            "mobile_number": number,
            "notification_language": language,
        },
    ).json["id"]


def pair(admin, phone, device):
    url = admin.post(f"/api/devices/{device}/invite").json["url"]
    assert urlsplit(url).hostname == "192.0.2.10"
    token = urlsplit(url).fragment.removeprefix("pair=")
    assert phone.post("/api/user/pair", json={"token": token}).status_code == 200
    assert phone.post("/api/user/pair", json={"token": token}).status_code == 400


def test_two_households_receive_only_their_own_inbox_and_preserve_history(station_app):
    app, socket, station = station_app
    admin, a, b = (app.test_client() for _ in range(3))
    one, two = register(admin, "9876500001"), register(admin, "9876500002", "ml")
    assert a.get("/api/user/state").status_code == 401
    assert not socket.test_client(app, namespace="/user").is_connected("/user")
    pair(admin, a, one)
    pair(admin, b, two)
    mobile = socket.test_client(app, namespace="/user", flask_test_client=a)
    console = socket.test_client(app)
    assert a.get("/api/user/state").json["unread"] == 0
    admin.post("/api/simulation/start")
    dev = admin.get("/api/devices").json[0]
    assert dev["app_registered"] and dev["latest_sms_status"] == "Sent (Simulated)"
    assert dev["app_status"] == "Received (Simulated)"
    mobile_events = mobile.get_received("/user")
    assert "device_update" not in {e["name"] for e in mobile_events}
    summary = [e["args"][0] for e in mobile_events if e["name"] == "telemetry"][-1]
    dashboard = [
        e["args"][0] for e in console.get_received() if e["name"] == "station"
    ][-1]
    assert (
        summary["sim_session_id"] == dashboard["sim_session_id"] and summary["supply"]
    )
    assert any(e["name"] == "inbox_changed" for e in mobile_events)
    first = a.get("/api/user/state").json
    note = next(
        n for n in first["notifications"] if n["title"] == "Water Supply Detected"
    )
    other = b.get("/api/user/state").json
    assert any(n["title"] == "ജലവിതരണം ആരംഭിച്ചു" for n in other["notifications"])
    assert b.post(f"/api/user/notifications/{note['id']}/read").status_code == 404
    for _ in range(2):
        assert a.post(f"/api/user/notifications/{note['id']}/read").status_code == 200
    assert a.get("/api/user/state").json["unread"] == first["unread"] - 1
    assert b.get("/api/user/state").json["unread"] == other["unread"]
    pre = a.get("/api/user/history").json
    admin.post("/api/simulation/stop")
    final = a.get("/api/user/state").json
    assert final["notifications"] == [] and final["unread"] == 0
    assert final["station"]["total"] == final["station"]["buckets_filled"] == 0
    assert a.get("/api/user/history").json == pre
    assert admin.get("/api/devices").json[0]["app_status"] == "Not Sent"
    assert [e for e in mobile.get_received("/user") if e["name"] == "telemetry"][-1][
        "args"
    ][0]["simulation_active"] is False
    assert not station.store.rows("SELECT * FROM app_push")
    mobile.disconnect(namespace="/user")
    console.disconnect()


def test_independent_channels_and_all_events(station_app):
    app, _, station = station_app
    admin, phone = app.test_client(), app.test_client()
    device = register(admin, "9876500003")
    pair(admin, phone, device)
    admin.put(f"/api/devices/{device}", json={"notifications_enabled": False})
    admin.post("/api/simulation/start")
    for key, detail in [
        ("FILLING", "Bucket 1"),
        ("BUCKET_FULL", "Bucket 1"),
        ("ALL_BUCKETS_FILLED", ""),
        ("SUPPLY_INTERRUPTED", ""),
        ("SENSOR_ERROR", "sensor failed"),
    ]:
        station._dispatch_sms(key, detail)
    rows = phone.get("/api/user/state").json["notifications"]
    assert {
        "Water Supply Detected",
        "Automatic Filling Started",
        "Bucket Filled",
        "All Buckets Filled",
        "Water Supply Interrupted",
        "System Fault",
    } <= {r["title"] for r in rows}
    assert admin.get("/api/notifications").json == []
    admin.put(f"/api/devices/{device}/app-settings", json={"enabled": False})
    admin.put(f"/api/devices/{device}", json={"notifications_enabled": True})
    station._dispatch_sms("MOTOR_ERROR", "motor error")
    assert phone.get("/api/user/state").json["notifications"] == rows
    assert admin.get("/api/notifications").json[0]["event_type"] == "MOTOR_ERROR"
    admin.delete(f"/api/devices/{device}")
    assert phone.get("/api/user/state").status_code == 401


def test_push_status_requires_real_ack_and_simulation_never_queues_push(
    station_app, monkeypatch
):
    app, _, station = station_app
    for key in ("PRIVATE_KEY", "PUBLIC_KEY", "SUBJECT"):
        monkeypatch.setenv("AQUAVISION_VAPID_" + key, "fixture")
    admin, phone = app.test_client(), app.test_client()
    device = register(admin, "9876500004")
    pair(admin, phone, device)
    sub = {
        "endpoint": "https://fcm.googleapis.com/fcm/send/fixture",
        "keys": {
            k: base64.urlsafe_b64encode(bytes(n)).decode()
            for k, n in (("p256dh", 65), ("auth", 16))
        },
    }
    assert (
        phone.post(
            "/api/user/push", json={"permission": "granted", "subscription": sub}
        ).status_code
        == 200
    )
    service = station.sms
    service.dispatch_event("simulation", "SUPPLY_ARRIVAL", "", 1, "start")
    assert not station.store.rows("SELECT * FROM app_push")
    service.dispatch_event("hardware", "SUPPLY_ARRIVAL", "", 0, "real-a")
    push = station.store.rows("SELECT * FROM app_push")[0]
    nid = push["notification_id"]
    assert push["status"] == "Queued"
    calls = []

    def transport(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status_code=201)

    service.mobile.send_pending(lambda: False, transport)
    assert not calls
    service.mobile.send_pending(lambda: True, transport)
    assert len(calls) == 1
    assert station.store.rows("SELECT status FROM app_push")[0]["status"] == "Sent"
    assert phone.get("/api/user/history").json[0]["status"] == "Queued"
    assert phone.post(f"/api/user/notifications/{nid}/push-received").status_code == 200
    assert station.store.rows("SELECT status FROM app_push")[0]["status"] == "Received"
    assert phone.get("/api/user/history").json[0]["status"] == "Received"
    service.dispatch_event("hardware", "SENSOR_ERROR", "", 0, "real-b")
    service.mobile.send_pending(
        lambda: True, lambda **kwargs: SimpleNamespace(status_code=503)
    )
    assert (
        station.store.rows("SELECT status FROM app_push ORDER BY notification_id DESC")[
            0
        ]["status"]
        == "Failed"
    )
