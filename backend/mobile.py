"""Per-device phone registrations, inboxes and optional Web Push."""

import base64
import hashlib
import json
import os
import secrets
import socket
import time
from urllib.parse import urlsplit

from backend.sms import EVENT_PREFERENCE_MAP, format_sms


TITLES = {
    "supply": ("Water Supply Detected", "ജലവിതരണം ആരംഭിച്ചു"),
    "interrupted": ("Water Supply Interrupted", "ജലവിതരണം തടസ്സപ്പെട്ടു"),
    "filling": ("Automatic Filling Started", "ബക്കറ്റ് നിറയ്ക്കൽ ആരംഭിച്ചു"),
    "bucket_full": ("Bucket Filled", "ബക്കറ്റ് നിറഞ്ഞു"),
    "session_complete": ("All Buckets Filled", "എല്ലാ ബക്കറ്റുകളും നിറഞ്ഞു"),
    "faults": ("System Fault", "സിസ്റ്റം തകരാർ"),
}


def lan_ip():
    # Route selection only. UDP connect does not transmit a packet.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(("192.0.2.1", 9))
        return sock.getsockname()[0]


def mobile_origin():
    configured = os.getenv("AQUAVISION_MOBILE_ORIGIN")
    if configured:
        return configured.rstrip("/")
    protocol = "https" if os.getenv("AQUAVISION_MOBILE_CERT") else "http"
    return f"{protocol}://{lan_ip()}:{int(os.getenv('AQUAVISION_MOBILE_PORT', '5051'))}"


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def public_key():
    if os.getenv("AQUAVISION_VAPID_PRIVATE_KEY") and os.getenv(
        "AQUAVISION_VAPID_SUBJECT"
    ):
        return os.getenv("AQUAVISION_VAPID_PUBLIC_KEY", "")
    return ""


def validate_subscription(sub):
    if not isinstance(sub, dict):
        raise ValueError("Invalid push subscription")
    url = urlsplit(str(sub.get("endpoint", "")))
    host = url.hostname or ""
    providers = ("push.apple.com", "push.services.mozilla.com", "notify.windows.com")
    if (
        url.scheme != "https"
        or url.port not in (443, None)
        or url.username
        or url.password
        or not (
            host == "fcm.googleapis.com"
            or any(host == p or host.endswith("." + p) for p in providers)
        )
    ):
        raise ValueError("Unsupported push service")
    keys = sub.get("keys")
    if not isinstance(keys, dict):
        raise ValueError("Invalid subscription keys")
    for name, length in (("p256dh", 65), ("auth", 16)):
        key = keys.get(name)
        if (
            not isinstance(key, str)
            or len(key) > 120
            or len(base64.b64decode(key + "==", altchars=b"-_")) != length
        ):
            raise ValueError("Invalid subscription key")
    return json.dumps(
        {"endpoint": url.geturl(), "keys": {k: keys[k] for k in ("auth", "p256dh")}}
    )


class MobileService:
    def __init__(self, store):
        self.store = store

    def invite(self, device_id):
        token = secrets.token_urlsafe(32)
        now = time.time()
        self.store.write("DELETE FROM app_invites WHERE expires<=?", (now,))
        self.store.write(
            "INSERT INTO app_invites VALUES(?,?,?)",
            (digest(token), device_id, now + 600),
        )
        return {"url": mobile_origin() + "/user/#pair=" + token, "expires": now + 600}

    def pair(self, token):
        with self.store.lock, self.store.db as db:
            row = db.execute(
                """SELECT device_id FROM app_invites JOIN registered_devices
                ON id=device_id WHERE token=? AND expires>?""",
                (digest(token), time.time()),
            ).fetchone()
            if not row:
                raise ValueError("Pairing link expired or already used")
            db.execute("DELETE FROM app_invites WHERE token=?", (digest(token),))
            credential = secrets.token_urlsafe(36)
            db.execute(
                "INSERT INTO app_clients(token,device_id,registered) VALUES(?,?,?)",
                (digest(credential), row["device_id"], time.time()),
            )
            return credential, row["device_id"]

    def client(self, token):
        rows = self.store.rows(
            """SELECT c.* FROM app_clients c JOIN registered_devices d
            ON d.id=c.device_id WHERE c.token=?""",
            (digest(token or ""),),
        )
        return rows[0] if rows else None

    def preview(self, device_id, mode, session_id):
        clients = self.store.rows(
            "SELECT permission FROM app_clients WHERE device_id=? ORDER BY registered DESC",
            (device_id,),
        )
        settings = self.store.rows(
            "SELECT enabled FROM app_settings WHERE device_id=?", (device_id,)
        )
        latest = (
            self.store.rows(
                """SELECT * FROM app_notifications WHERE device_id=? AND mode=?
            AND session_id=? ORDER BY id DESC LIMIT 1""",
                (device_id, mode, session_id),
            )
            if session_id is not None
            else []
        )
        push = (
            self.store.rows(
                "SELECT DISTINCT status FROM app_push WHERE notification_id=?",
                (latest[0]["id"],),
            )
            if latest
            else []
        )
        return dict(
            registration_count=len(clients),
            push_status=", ".join(r["status"] for r in push) or "Not Sent",
            app_enabled=bool(settings[0]["enabled"]) if settings else True,
            app_registered=bool(clients),
            push_permission=", ".join(dict.fromkeys(c["permission"] for c in clients))
            or "Not requested",
            app_status=latest[0]["status"] if latest else "Not Sent",
            latest_app=latest[0] if latest else None,
        )

    def record(self, device, mode, session_id, event, detail, key):
        event, message = format_sms(event, device["notification_language"], detail)
        pref = EVENT_PREFERENCE_MAP.get(event)
        if (
            not pref
            or not device["preferences"].get(pref, True)
            or not device["app_enabled"]
        ):
            return None
        ml = device["notification_language"] == "ml"
        title = TITLES[
            "interrupted" if event in ("SUPPLY_LOSS", "SUPPLY_INTERRUPTED") else pref
        ][ml]
        if event == "SUPPLY_ARRIVAL":
            message = (
                "ജല അതോറിറ്റി വിതരണം ലഭ്യമാണ്. AquaVision സ്വയമേവ ജലശേഖരണം ആരംഭിച്ചു."
                if ml
                else "Water Authority supply is now available. AquaVision has started automatic water collection."
            )
        with self.store.lock, self.store.db as db:
            cur = db.execute(
                """INSERT OR IGNORE INTO app_notifications(
                device_id,event_type,mode,session_id,event_key,title,message,created_at,status)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    device["id"],
                    event,
                    mode,
                    session_id,
                    key,
                    title,
                    message.removeprefix("AquaVision: "),
                    time.time(),
                    "Queued" if mode == "hardware" else "Received (Simulated)",
                ),
            )
            if not cur.rowcount:
                return None
            nid = cur.lastrowid
            if mode == "hardware" and public_key():
                db.execute(
                    """INSERT INTO app_push SELECT ?,token,'Queued' FROM app_clients
                    WHERE device_id=? AND permission='granted' AND subscription IS NOT NULL""",
                    (nid, device["id"]),
                )
            return nid

    def history(self, device_id, before=2**63 - 1):
        return self.store.rows(
            """SELECT id,title,message,created_at,status,mode,session_id,read_at
            FROM app_notifications WHERE device_id=? AND id<? ORDER BY id DESC LIMIT 50""",
            (device_id, before),
        )

    def inbox(self, device_id, mode, session):
        where = "device_id=? AND mode=? AND session_id=?"
        args = (device_id, mode, session)
        notes = self.store.rows(
            f"""SELECT id,title,message,created_at,status,mode,session_id,read_at
            FROM app_notifications WHERE {where} ORDER BY id DESC LIMIT 50""",
            args,
        )
        unread = self.store.rows(
            f"SELECT count(*) n FROM app_notifications WHERE {where} AND read_at IS NULL",
            args,
        )[0]["n"]
        return {"notifications": notes, "unread": unread}

    def send_pending(self, hardware_active, transport=None):
        if not public_key() or not hardware_active():
            return False
        from pywebpush import webpush

        rows = self.store.rows("""SELECT p.client,n.id,n.title,n.message,c.subscription FROM app_push p
            JOIN app_notifications n ON n.id=p.notification_id JOIN app_clients c ON c.token=p.client
            JOIN registered_devices d ON d.id=c.device_id LEFT JOIN app_settings s ON s.device_id=d.id
            WHERE p.status='Queued' AND n.mode='hardware' AND c.permission='granted'
            AND c.subscription IS NOT NULL AND coalesce(s.enabled,1)=1 LIMIT 20""")
        for row in rows:
            if not hardware_active():
                break
            try:
                response = (transport or webpush)(
                    subscription_info=json.loads(row["subscription"]),
                    data=json.dumps(
                        {
                            "id": row["id"],
                            "title": row["title"],
                            "message": row["message"],
                            "binding": digest(row["client"]),
                        }
                    ),
                    vapid_private_key=os.environ["AQUAVISION_VAPID_PRIVATE_KEY"],
                    vapid_claims={"sub": os.environ["AQUAVISION_VAPID_SUBJECT"]},
                    ttl=300,
                    timeout=5,
                    requests_session=_push_http(),
                )
                status = "Sent" if 200 <= response.status_code < 300 else "Failed"
            except Exception as exc:
                status = "Failed"
                if getattr(getattr(exc, "response", None), "status_code", None) in (
                    404,
                    410,
                ):
                    self.store.write(
                        "UPDATE app_clients SET subscription=NULL WHERE token=? AND subscription=?",
                        (row["client"], row["subscription"]),
                    )
            self.store.write(
                "UPDATE app_push SET status=? WHERE client=? AND notification_id=? AND status='Queued'",
                (status, row["client"], row["id"]),
            )
        return bool(rows)


def _push_http():
    import requests

    class PushSession(requests.Session):
        def request(self, method, url, **kwargs):
            kwargs["allow_redirects"] = False
            return super().request(method, url, **kwargs)

    return PushSession()
