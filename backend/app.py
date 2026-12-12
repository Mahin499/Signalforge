import os
import time
from dataclasses import asdict
from urllib.parse import urlsplit

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, request, send_from_directory
from flask_socketio import SocketIO

from backend.control import State
from backend.runtime import Station
from backend.mobile import mobile_origin
from backend.mobile_routes import DIST, mount_mobile, phone_station, start_mobile_listener


def create_app(path=":memory:", auto=False, enable_worker=False):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024
    station = Station(path, auto=auto, enable_worker=enable_worker)
    try:
        phone_origins = [mobile_origin()]
    except OSError:
        phone_origins = []
    socket = SocketIO(
        app,
        async_mode="threading",
        cors_allowed_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:5050",
            "http://localhost:5050",
            "http://127.0.0.1:" + os.getenv("AQUAVISION_PORT", "5050"),
            *phone_origins,
        ],
    )
    app.extensions["station"] = station
    app.extensions["socket"] = socket
    mount_mobile(app, socket, station)

    @socket.on("connect")
    def operator_connect(auth=None):
        return not request.environ.get("aquavision.mobile_listener") and request.host.split(":")[0] in ("127.0.0.1", "localhost")

    def emit_station_events(snap):
        socket.emit("telemetry", phone_station(snap), namespace="/user")
        socket.emit("station", snap)
        socket.emit(
            "simulation_status",
            {
                "active": snap["simulation_active"],
                "running": snap["simulation_active"],
                "mode": snap["mode"],
                "session_id": snap["sim_session_id"],
                "state": snap["state"],
                "reading_status": snap["reading_status"],
                "sms_status": snap["sms_status"],
            },
        )
        socket.emit(
            "sensor_update",
            {
                "ts": snap["ts"],
                "reading_status": snap["reading_status"],
                "supply": snap["supply"],
                "metrics": snap["metrics"],
                "total": snap["total"],
            },
        )
        socket.emit(
            "bucket_update",
            {
                "slot": snap["slot"],
                "target": snap["target"],
                "flags": snap["flags"],
                "volumes": snap["volumes"],
                "levels": snap["levels"],
                "present": snap["present"],
                "buckets_detected": snap["buckets_detected"],
                "buckets_filled": snap["buckets_filled"],
            },
        )
        socket.emit(
            "system_status",
            {
                "mode": snap["mode"],
                "state": snap["state"],
                "valve": snap["valve"],
                "moving": snap["moving"],
                "controller": snap["controller"],
                "camera": snap["camera"],
                "active_alerts": snap["active_alerts"],
            },
        )

    def emit_sms_records(records):
        with station.lock:
            devices = station.sms.list_devices(
                station.sim_session_id, station.simulation_active
            )
        socket.emit("device_update", devices)
        for rec in records:
            socket.emit("notification_received", rec)
            socket.emit(
                "sms_status_update",
                {
                    "device_id": rec["device_id"],
                    "status": rec["status"],
                    "message": rec["message"],
                    "sent_at": rec["sent_at"],
                    "notification_mode": rec["notification_mode"],
                },
            )

    station._on_tick = emit_station_events
    station._on_sms = emit_sms_records

    @app.before_request
    def local_control():
        if request.path.startswith("/api/user/"):
            return
        if request.method in ("POST", "PUT", "DELETE"):
            origin = request.headers.get("Origin")
            if request.host.split(":")[0] not in ("127.0.0.1", "localhost") or (
                origin
                and urlsplit(origin).netloc != request.host
                and urlsplit(origin).netloc
                not in (
                    "localhost:5173",
                    "127.0.0.1:5173",
                    "localhost:5050",
                    "127.0.0.1:5050",
                )
            ):
                return jsonify(error="Local station controls only"), 403

    @app.errorhandler(ValueError)
    def invalid(exc):
        return jsonify(error=str(exc)), 400

    @app.errorhandler(LookupError)
    def not_found(exc):
        return jsonify(error=str(exc)), 404

    @app.get("/api/state")
    def state():
        with station.lock:
            return jsonify(station.snapshot())

    @app.get("/")
    def console():
        return send_from_directory(DIST, "index.html")

    @app.get("/aquavision.svg")
    def console_icon():
        return send_from_directory(DIST, "aquavision.svg")

    @app.get("/api/settings")
    def settings():
        return jsonify(asdict(station.config))

    @app.get("/api/simulation/status")
    def simulation_status():
        with station.lock:
            return jsonify(station.simulation_status())

    @app.post("/api/simulation/start")
    def simulation_start():
        with station.lock:
            status = station.start_simulation(prime=True)
            devices = station.sms.list_devices(
                station.sim_session_id, station.simulation_active
            )
        emit_station_events(status["snapshot"])
        socket.emit("device_update", devices)
        return jsonify(status)

    @app.post("/api/simulation/stop")
    def simulation_stop():
        status = station.stop_simulation()
        with station.lock:
            devices = station.sms.list_devices(
                station.sim_session_id, station.simulation_active
            )
        emit_station_events(status["snapshot"])
        socket.emit("device_update", devices)
        socket.emit(
            "sms_status_update",
            {"device_id": None, "status": "Not Sent", "message": "", "sent_at": None},
        )
        return jsonify(status)

    @app.get("/api/devices")
    def list_devices():
        with station.lock:
            return jsonify(
                station.sms.list_devices(
                    station.sim_session_id, station.simulation_active
                )
            )

    @app.post("/api/devices")
    def create_device():
        data = request.get_json()
        with station.lock:
            device = station.sms.create_device(
                data, station.sim_session_id, station.simulation_active
            )
            sent = None
            if (
                station.simulation_active
                and station.sim_session_id
                and station.ctrl.signals.supply
            ):
                sent = station.sms.notify_device_current_supply(
                    device["id"],
                    station.sim_session_id,
                    f"SUPPLY_ARRIVAL:{station.supply_seq}",
                )
                device = station.sms.get_device(
                    device["id"], station.sim_session_id, station.simulation_active
                )
            devices = station.sms.list_devices(
                station.sim_session_id, station.simulation_active
            )
        socket.emit("device_update", devices)
        if sent:
            emit_sms_records([sent])
        return jsonify(device), 201

    @app.put("/api/devices/<int:device_id>")
    def update_device(device_id):
        data = request.get_json()
        with station.lock:
            device = station.sms.update_device(
                device_id, data, station.sim_session_id, station.simulation_active
            )
            sent = None
            if (
                station.simulation_active
                and station.sim_session_id
                and station.ctrl.signals.supply
            ):
                sent = station.sms.notify_device_current_supply(
                    device["id"],
                    station.sim_session_id,
                    f"SUPPLY_ARRIVAL:{station.supply_seq}",
                )
                device = station.sms.get_device(
                    device["id"], station.sim_session_id, station.simulation_active
                )
            devices = station.sms.list_devices(
                station.sim_session_id, station.simulation_active
            )
        socket.emit("device_update", devices)
        if sent:
            emit_sms_records([sent])
        return jsonify(device)

    @app.delete("/api/devices/<int:device_id>")
    def delete_device(device_id):
        with station.lock:
            station.sms.delete_device(device_id)
            room = f"device:{device_id}"
            socket.emit("unpaired", namespace="/user", to=room)
            for sid, _ in list(socket.server.manager.get_participants("/user", room)):
                socket.server.disconnect(sid, namespace="/user")
            devices = station.sms.list_devices(
                station.sim_session_id, station.simulation_active
            )
        socket.emit("device_update", devices)
        return jsonify({"deleted": device_id})

    @app.get("/api/notifications")
    def notifications():
        return jsonify(station.sms.list_notifications(limit=200))

    @app.get("/api/devices/<int:device_id>/notifications")
    def device_notifications(device_id):
        return jsonify(station.sms.list_notifications(device_id=device_id, limit=200))

    @app.post("/api/control/<action>")
    def control(action):
        data = request.get_json()
        if not isinstance(data, dict):
            raise ValueError("JSON object required")
        station.command(action, data)
        with station.lock:
            snap = station.snapshot()
        emit_station_events(snap)
        return jsonify(snap)

    @app.get("/api/events")
    def events():
        return jsonify(station.store.recent(station.mode, 500))

    @app.get("/api/analytics")
    def analytics():
        return jsonify(station.store.analytics(station.mode, time.time()))

    @app.get("/api/export.csv")
    def export():
        return Response(
            station.store.export(station.mode),
            mimetype="text/csv",
            headers={
                "Content-Disposition": "attachment; filename=aquavision-"
                + station.mode
                + ".csv"
            },
        )

    @app.get("/api/camera/stream")
    def stream():
        camera = station.camera
        if camera is None:
            return jsonify(error="Select a camera mode"), 409
        return Response(
            camera.stream(),
            mimetype="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/camera/source")
    def camera_source():
        from vision.capture import upload_source

        with station.lock:
            if station.mode != "webcam" or station.ctrl.active:
                raise ValueError(
                    "Stop the run and select webcam mode before choosing a source"
                )
            uploaded = request.files.get("file")
            source = (
                upload_source(uploaded) if uploaded else station.config.webcam_index
            )
            station.camera.switch(source)
            station.note("USER", "Camera input changed")
        return state()

    return app, socket


def main():
    load_dotenv()
    app, socket = create_app(
        os.getenv("AQUAVISION_DB", "data/aquavision.sqlite3"),
        auto=False,
        enable_worker=True,
    )
    station = app.extensions["station"]
    from backend.notify import Notifier

    station.notifier = Notifier.from_env(station.store)

    def loop():
        last_view = None
        while True:
            try:
                if station.mode != "simulation":
                    snap = station.step()
                    view = (
                        station.recorded,
                        snap["mode"],
                        snap["state"],
                        snap["valve"],
                        snap["moving"],
                    )
                    if view != last_view:
                        if station._on_tick:
                            station._on_tick(snap)
                        else:
                            socket.emit("station", snap)
                        last_view = view
            except Exception:
                app.logger.exception("Acquisition loop failed")
                with station.lock:
                    station.ctrl.fault(
                        State.COMMUNICATION_ERROR,
                        time.monotonic(),
                        "Acquisition loop failed",
                    )
                    if station.hardware:
                        station.hardware.emergency()
            socket.sleep(station.config.interval_ms / 1000)

    socket.start_background_task(loop)
    def push_loop():
        while True:
            try:
                changed = station.sms.mobile.send_pending(lambda: station.mode == "hardware" and not station.simulation_active)
                if changed:
                    with station.lock:
                        socket.emit("device_update", station.sms.list_devices(station.sim_session_id, station.simulation_active))
            except Exception:
                app.logger.exception("Web Push processing failed")
            socket.sleep(2)

    socket.start_background_task(push_loop)
    try:
        start_mobile_listener(app)
    except (OSError, ValueError, SystemExit) as exc:
        app.logger.warning("Phone listener unavailable: %s", exc)
    socket.run(
        app, host="127.0.0.1", port=int(os.getenv("AQUAVISION_PORT","5050")),
        allow_unsafe_werkzeug=True, use_reloader=False
    )


if __name__ == "__main__":
    main()
