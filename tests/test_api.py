from backend.app import create_app


def test_api_and_retention():
    app, _ = create_app()
    client = app.test_client()
    station = app.extensions["station"]
    assert client.get("/api/state").json["mode"] == "simulation"
    assert client.post("/api/control/start", json={}).status_code == 200
    for i in range(50):
        station.step(station.last + 0.2)
    assert client.get("/api/analytics").json["today"] > 0
    assert client.get("/api/export.csv").data.startswith(b"ts,mode")
    assert (
        client.post("/api/control/mode", json={"mode": "hardware"}).status_code == 400
    )
    assert (
        client.post("/api/control/calibrate", json={"minimum_cm": 80}).status_code
        == 400
    )
    client.post("/api/control/stop", json={})
    assert (
        client.post("/api/control/calibrate", json={"median_window": 5}).status_code
        == 200
    )
    assert (
        client.post("/api/control/calibrate", json={"minimum_cm": 80}).status_code
        == 400
    )
    assert (
        client.post("/api/control/mode", json={"mode": "hardware"}).status_code == 400
    )
    assert (
        client.post(
            "/api/control/start", json={}, headers={"Origin": "https://example.org"}
        ).status_code
        == 403
    )
    assert client.get("/api/events").json


def test_power_recovery(tmp_path):
    from backend.control import Controller
    from backend.storage import Store

    f = tmp_path / "station.db"
    store = Store(f)
    c = Controller()
    run = store.begin("hardware", 10, c)
    c.flags[0] = "full"
    store.checkpoint("hardware", 11, c, run, None, 2, 1, 0)
    store.db.close()
    app, _ = create_app(f)
    station = app.extensions["station"]
    assert station.mode == "simulation" and not station.ctrl.valve
    fresh = Controller()
    assert station.store.begin("hardware", 15, fresh) == run
    assert fresh.flags == ["full", "pending", "pending"] and not fresh.active
