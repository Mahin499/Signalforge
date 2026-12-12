import os
import time
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

from flask import abort, g, jsonify, redirect, request, send_from_directory
from flask_socketio import join_room
from werkzeug.serving import make_server

from backend.mobile import digest, lan_ip, public_key, validate_subscription

DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
COOKIE = "av_phone"


def phone_station(snap):
    keys = (
        "ts",
        "mode",
        "simulation_active",
        "sim_session_id",
        "reading_status",
        "supply",
        "state",
        "valve",
        "active",
        "buckets_filled",
        "total",
    )
    return {key: snap[key] for key in keys}


def mount_mobile(app, socket, station):
    service = station.sms.mobile
    store = station.store

    def refresh(device_id):
        socket.emit("inbox_changed", namespace="/user", to=f"device:{device_id}")
        socket.emit(
            "device_update",
            station.sms.list_devices(station.sim_session_id, station.simulation_active),
        )

    station.sms.on_app = refresh

    @app.before_request
    def phone_auth():
        if not request.path.startswith("/api/user/"):
            return
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).netloc != request.host:
            abort(403)
        if request.path != "/api/user/pair":
            g.phone = service.client(request.cookies.get(COOKIE))
            if not g.phone:
                return jsonify(error="Scan the pairing QR for your device."), 401

    @app.after_request
    def phone_cache(response):
        if request.path.startswith(("/api/user/", "/user/", "/api/devices/")):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @socket.on("connect", namespace="/user")
    def phone_connect(auth=None):
        with station.lock:
            client = service.client(request.cookies.get(COOKIE))
            if not client:
                return False
            join_room(f"device:{client['device_id']}")
            socket.emit(
                "telemetry",
                phone_station(station.snapshot()),
                namespace="/user",
                to=request.sid,
            )

    @app.get("/user")
    def phone_redirect():
        return redirect("/user/")

    @app.get("/user/")
    def phone_home():
        return send_from_directory(DIST / "user", "index.html")

    @app.get("/user/<path:name>")
    def phone_asset(name):
        return send_from_directory(DIST / "user", name)

    @app.get("/assets/<path:name>")
    def assets(name):
        return send_from_directory(DIST / "assets", name)

    @app.post("/api/devices/<int:device_id>/invite")
    def invite(device_id):
        station.sms.get_device(device_id)
        return jsonify(service.invite(device_id))

    @app.post("/api/user/pair")
    def pair():
        token = request.get_json().get("token")
        if not isinstance(token, str) or len(token) > 100:
            abort(400)
        with station.lock:
            credential, device = service.pair(token)
            old = request.cookies.get(COOKIE)
            if old:
                store.write("DELETE FROM app_clients WHERE token=?", (digest(old),))
            refresh(device)
        result = jsonify(paired=True)
        result.set_cookie(
            COOKIE,
            credential,
            max_age=365 * 86400,
            httponly=True,
            secure=request.is_secure,
            samesite="Strict",
            path="/",
        )
        return result

    @app.put("/api/devices/<int:device_id>/app-settings")
    def app_settings(device_id):
        enabled = request.get_json().get("enabled")
        if type(enabled) is not bool:
            raise ValueError("Expected an enabled flag")
        with station.lock:
            station.sms.get_device(device_id)
            store.write(
                "INSERT OR REPLACE INTO app_settings(device_id,enabled) VALUES(?,?)",
                (device_id, enabled),
            )
            if not enabled:
                store.write(
                    """UPDATE app_push SET status='Cancelled' WHERE status='Queued'
                    AND notification_id IN (SELECT id FROM app_notifications WHERE device_id=?)""",
                    (device_id,),
                )
            elif station.simulation_active and station.ctrl.signals.supply:
                station.sms.notify_device_current_supply(
                    device_id,
                    station.sim_session_id,
                    f"SUPPLY_ARRIVAL:{station.supply_seq}",
                )
            refresh(device_id)
        return jsonify(enabled=enabled)

    @app.get("/api/user/state")
    def phone_state():
        with station.lock:
            device = station.sms.get_device(
                g.phone["device_id"], station.sim_session_id, station.simulation_active
            )
            session = station.sim_session_id if station.mode == "simulation" else 0
            return jsonify(
                station=phone_station(station.snapshot()),
                name=device["device_name"],
                language=device["notification_language"],
                enabled=device["app_enabled"],
                binding=digest(g.phone["token"]),
                vapid_key=public_key(),
                **service.inbox(device["id"], station.mode, session),
            )

    @app.get("/api/user/history")
    def phone_history():
        before = request.args.get("before", default=2**63 - 1, type=int)
        return jsonify(
            service.history(g.phone["device_id"], min(max(0, before), 2**63 - 1))
        )

    @app.post("/api/user/notifications/<int:nid>/<action>")
    def phone_ack(nid, action):
        device = g.phone["device_id"]
        if action not in ("read", "received", "push-received"):
            abort(404)
        with station.lock, store.lock, store.db as db:
            if not db.execute(
                "SELECT 1 FROM app_notifications WHERE id=? AND device_id=?",
                (nid, device),
            ).fetchone():
                abort(404)
            if action == "read":
                db.execute(
                    "UPDATE app_notifications SET read_at=coalesce(read_at,?) WHERE id=?",
                    (time.time(), nid),
                )
            if action in ("received", "read", "push-received"):
                db.execute(
                    "UPDATE app_notifications SET status='Received' WHERE id=? AND mode='hardware' AND status='Queued'",
                    (nid,),
                )
            if action == "push-received":
                confirmed = db.execute(
                    """UPDATE app_push SET status='Received' WHERE notification_id=? AND client=?
                    AND status IN ('Queued','Sent','Received')""",
                    (nid, g.phone["token"]),
                )
                if not confirmed.rowcount:
                    abort(404)
        refresh(device)
        return jsonify(ok=True)

    @app.post("/api/user/push")
    def push_setup():
        data = request.get_json()
        permission = data.get("permission")
        if permission not in ("default", "unsupported", "granted", "denied"):
            raise ValueError("Invalid push permission")
        sub = data.get("subscription")
        if sub is not None and (permission != "granted" or not public_key()):
            raise ValueError("Push is unavailable")
        subscription = validate_subscription(sub) if sub is not None else None
        store.write(
            "UPDATE app_clients SET permission=?,subscription=? WHERE token=?",
            (permission, subscription, g.phone["token"]),
        )
        refresh(g.phone["device_id"])
        return jsonify(ok=True)


def start_mobile_listener(app):
    """Serve the phone app from the same station without exposing operator endpoints."""

    def mobile_only(environ, start_response):
        path = environ.get("PATH_INFO", "")
        if path != "/user" and not path.startswith(
            ("/user/", "/api/user/", "/assets/", "/socket.io/")
        ):
            start_response("403 Forbidden", [("Content-Type", "text/plain")])
            return [b"Phone application only"]
        environ["aquavision.mobile_listener"] = True
        return app(environ, start_response)

    cert, key = os.getenv("AQUAVISION_MOBILE_CERT"), os.getenv("AQUAVISION_MOBILE_KEY")
    if bool(cert) != bool(key):
        raise ValueError("Set both mobile TLS certificate and key")
    server = make_server(
        lan_ip(),
        int(os.getenv("AQUAVISION_MOBILE_PORT", "5051")),
        mobile_only,
        threaded=True,
        ssl_context=(cert, key) if cert else None,
    )
    Thread(target=server.serve_forever, daemon=True, name="aquavision-mobile").start()
    return server
