import json
import os
import re
import sqlite3
import time
from urllib.request import Request, urlopen

DEFAULT_PREFERENCES = {
    "supply": True,
    "filling": True,
    "bucket_full": True,
    "session_complete": True,
    "faults": True,
}

EVENT_PREFERENCE_MAP = {
    "SUPPLY_ARRIVAL": "supply",
    "SUPPLY_LOSS": "supply",
    "SUPPLY_INTERRUPTED": "supply",
    "FILLING": "filling",
    "BUCKET_FULL": "bucket_full",
    "ALL_BUCKETS_FILLED": "session_complete",
    "SENSOR_ERROR": "faults",
    "REMOVED": "faults",
    "CAMERA_ERROR": "faults",
    "MOTOR_ERROR": "faults",
    "COMMUNICATION_ERROR": "faults",
    "EMERGENCY_STOP": "faults",
}

SMS_TEMPLATES = {
    "SUPPLY_ARRIVAL": (
        "AquaVision: Water Authority supply is now available.",
        "AquaVision: ജല അതോറിറ്റി വിതരണം ഇപ്പോൾ ലഭ്യമാണ്.",
    ),
    "FILLING": (
        "AquaVision: Automatic bucket filling has started.",
        "AquaVision: ഓട്ടോമാറ്റിക് ബക്കറ്റ് നിറയ്ക്കൽ ആരംഭിച്ചു.",
    ),
    "BUCKET_FULL": (
        "AquaVision: Bucket {bucket} has been successfully filled.",
        "AquaVision: ബക്കറ്റ് {bucket} വിജയകരമായി നിറച്ചു.",
    ),
    "ALL_BUCKETS_FILLED": (
        "AquaVision: All available buckets have been filled. Water collection completed.",
        "AquaVision: ലഭ്യമായ എല്ലാ ബക്കറ്റുകളും നിറച്ചു. ജലശേഖരണം പൂർത്തിയായി.",
    ),
    "SUPPLY_LOSS": (
        "AquaVision: Water supply has been interrupted. Valve closed.",
        "AquaVision: ജലവിതരണം തടസ്സപ്പെട്ടു. വാൽവ് അടച്ചു.",
    ),
    "SUPPLY_INTERRUPTED": (
        "AquaVision: Water supply has been interrupted. Valve closed.",
        "AquaVision: ജലവിതരണം തടസ്സപ്പെട്ടു. വാൽവ് അടച്ചു.",
    ),
    "REMOVED": (
        "AquaVision: Bucket removed unexpectedly during filling.",
        "AquaVision: നിറയ്ക്കുന്നതിനിടെ ബക്കറ്റ് അപ്രതീക്ഷിതമായി നീക്കം ചെയ്തു.",
    ),
    "SENSOR_ERROR": (
        "AquaVision: Sensor failure detected. Filling stopped.",
        "AquaVision: സെൻസർ തകരാർ കണ്ടെത്തി. നിറയ്ക്കൽ നിർത്തി.",
    ),
    "CAMERA_ERROR": (
        "AquaVision: Camera or bucket alignment fault detected.",
        "AquaVision: ക്യാമറയിലോ സ്ഥാനക്രമത്തിലോ തകരാർ കണ്ടെത്തി.",
    ),
    "MOTOR_ERROR": (
        "AquaVision: Conveyor motor fault detected. Movement stopped.",
        "AquaVision: കൺവെയർ മോട്ടോർ തകരാർ കണ്ടെത്തി. ചലനം നിർത്തി.",
    ),
    "COMMUNICATION_ERROR": (
        "AquaVision: Controller communication lost. Outputs stopped.",
        "AquaVision: കൺട്രോളറുമായുള്ള ബന്ധം നഷ്ടപ്പെട്ടു.",
    ),
    "EMERGENCY_STOP": (
        "AquaVision: Emergency stop engaged. Outputs halted.",
        "AquaVision: അടിയന്തര സ്റ്റോപ്പ് സജീവമാക്കി. പ്രവർത്തനം നിർത്തി.",
    ),
}


def normalize_phone(country_code, mobile_number):
    """Validate and normalize country code and phone number into canonical E.164 format."""
    cc = re.sub(r"[\s\-()]+", "", str(country_code or "+91").strip())
    if not cc.startswith("+"):
        cc = "+" + cc
    if not re.fullmatch(r"\+[1-9]\d{0,3}", cc):
        raise ValueError("Country code must start with + followed by 1 to 4 digits")

    raw = re.sub(r"[\s\-()]+", "", str(mobile_number or "").strip())
    if not raw:
        raise ValueError("Mobile number is required")
    if raw.startswith("+"):
        if not raw.startswith(cc):
            raise ValueError("Mobile number country prefix does not match country code")
        local = raw[len(cc) :]
    else:
        local = raw.lstrip("0") if cc == "+91" and len(raw) == 11 and raw.startswith("0") else raw

    if not re.fullmatch(r"\d{7,14}", local):
        raise ValueError("Mobile number must contain 7 to 14 digits")
    if cc == "+91" and len(local) != 10:
        raise ValueError("Indian (+91) mobile numbers must be 10 digits")
    full = cc + local
    if not 8 <= len(full) - 1 <= 15:
        raise ValueError("Total phone number length must be 8 to 15 digits")
    return cc, full


def validate_device_payload(data, partial=False):
    """Validate create/update payload for registered mobile devices."""
    if not isinstance(data, dict):
        raise ValueError("JSON object required")
    out = {}
    if not partial or "device_name" in data:
        name = str(data.get("device_name", "")).strip()
        if not 1 <= len(name) <= 60:
            raise ValueError("Device name must be 1 to 60 characters")
        out["device_name"] = name
    if not partial or "owner_name" in data:
        owner = str(data.get("owner_name", "")).strip()
        if not 1 <= len(owner) <= 60:
            raise ValueError("Owner name must be 1 to 60 characters")
        out["owner_name"] = owner
    if not partial or "phone_number" in data or "mobile_number" in data or "country_code" in data:
        cc, full = normalize_phone(
            data.get("country_code", "+91"),
            data.get("mobile_number", data.get("phone_number", "")),
        )
        out["country_code"] = cc
        out["phone_number"] = full
    if not partial or "notification_language" in data:
        lang = str(data.get("notification_language", "en")).strip().lower()
        if lang not in ("en", "ml"):
            raise ValueError("Notification language must be 'en' or 'ml'")
        out["notification_language"] = lang
    if not partial or "notifications_enabled" in data:
        enabled = data.get("notifications_enabled", True)
        if type(enabled) is not bool:
            raise ValueError("notifications_enabled must be a boolean")
        out["notifications_enabled"] = enabled
    if not partial or "preferences" in data:
        prefs = dict(DEFAULT_PREFERENCES)
        raw_prefs = data.get("preferences")
        if raw_prefs is not None:
            if not isinstance(raw_prefs, dict):
                raise ValueError("preferences must be a JSON object")
            for k, v in raw_prefs.items():
                if k not in DEFAULT_PREFERENCES or type(v) is not bool:
                    raise ValueError(f"Invalid notification preference: {k}")
                prefs[k] = v
        out["preferences"] = prefs
    return out


def format_sms(event_type, language="en", detail=""):
    """Build localized SMS copy for an AquaVision control or fault event."""
    key = "REMOVED" if "removed" in detail.lower() else event_type
    pair = SMS_TEMPLATES.get(key)
    if pair is None:
        return None, None
    idx = 1 if language == "ml" else 0
    bucket = 1
    match = re.search(r"(\d+)", detail or "")
    if match:
        bucket = int(match.group(1))
    return key, pair[idx].format(bucket=bucket)


class SimulationSMSProvider:
    """Local-only SMS provider that records simulated SMS without network access."""

    mode = "simulated"

    def send(self, store, device, message, event_type, session_id, dedup_key):
        now = time.time()
        with store.lock, store.db:
            cur = store.db.execute(
                """INSERT OR IGNORE INTO sms_notifications(
                    device_id, device_name, phone_number, message, event_type,
                    dedup_key, simulation_session_id, notification_mode, status,
                    created_at, sent_at, error_details
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    device["id"],
                    device["device_name"],
                    device["phone_number"],
                    message,
                    event_type,
                    dedup_key,
                    session_id,
                    self.mode,
                    "Sent (Simulated)",
                    now,
                    now,
                    "",
                ),
            )
            if cur.rowcount == 0:
                return None
            row = store.db.execute(
                "SELECT * FROM sms_notifications WHERE id=?", (cur.lastrowid,)
            ).fetchone()
            return dict(row) if row else None


class RealSMSProvider:
    """Optional external SMS gateway provider, disabled by default."""

    mode = "real"

    def __init__(self, enabled=False, gateway_url="", api_key="", sender_id="AquaVision", transport=None):
        self.enabled = enabled
        self.gateway_url = gateway_url
        self.api_key = api_key
        self.sender_id = sender_id
        self.transport = transport

    @classmethod
    def from_env(cls):
        enabled = os.getenv("SMS_PROVIDER_ENABLED", "").strip().lower() in ("1", "true", "yes")
        url = os.getenv("SMS_GATEWAY_URL", "").strip()
        api_key = os.getenv("SMS_API_KEY", "").strip()
        sender = os.getenv("SMS_SENDER_ID", "AquaVision").strip() or "AquaVision"
        return cls(enabled=enabled and bool(url), gateway_url=url, api_key=api_key, sender_id=sender)

    def is_enabled(self):
        return bool(self.enabled and (self.transport is not None or self.gateway_url))

    def _default_transport(self, phone, message):
        payload = json.dumps(
            {"to": phone, "message": message, "sender": self.sender_id}
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = Request(self.gateway_url, data=payload, headers=headers, method="POST")
        with urlopen(req, timeout=5) as response:
            body = json.load(response)
            status = str(body.get("status", "")).lower()
            if status in ("delivered", "sent", "pending"):
                return status
            if body.get("ok") is True or body.get("accepted") is True:
                return "sent"
            raise ValueError(body.get("error") or "SMS provider rejected message")

    def send(self, store, device, message, event_type, session_id, dedup_key):
        now = time.time()
        with store.lock, store.db:
            cur = store.db.execute(
                """INSERT OR IGNORE INTO sms_notifications(
                    device_id, device_name, phone_number, message, event_type,
                    dedup_key, simulation_session_id, notification_mode, status,
                    created_at, sent_at, error_details
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    device["id"],
                    device["device_name"],
                    device["phone_number"],
                    message,
                    event_type,
                    dedup_key,
                    session_id,
                    self.mode,
                    "pending",
                    now,
                    None,
                    "",
                ),
            )
            if cur.rowcount == 0:
                return None
            nid = cur.lastrowid

        if not self.is_enabled():
            store.write(
                "UPDATE sms_notifications SET status='failed', error_details=? WHERE id=?",
                ("Real SMS provider is disabled or unconfigured", nid),
            )
            rows = store.rows("SELECT * FROM sms_notifications WHERE id=?", (nid,))
            return rows[0] if rows else None

        try:
            deliver = self.transport or self._default_transport
            status = str(deliver(device["phone_number"], message)).lower()
            if status not in ("sent", "delivered", "pending"):
                raise ValueError(f"Unconfirmed provider status: {status}")
            sent_at = time.time() if status in ("sent", "delivered") else None
            store.write(
                "UPDATE sms_notifications SET status=?, sent_at=?, error_details='' WHERE id=?",
                (status, sent_at, nid),
            )
        except Exception as exc:
            store.write(
                "UPDATE sms_notifications SET status='failed', error_details=? WHERE id=?",
                (str(exc)[:240], nid),
            )
        rows = store.rows("SELECT * FROM sms_notifications WHERE id=?", (nid,))
        return rows[0] if rows else None


class SMSService:
    """Coordinates device registry persistence and simulated/real SMS dispatch."""

    def __init__(self, store, real_provider=None):
        from backend.mobile import MobileService

        self.store = store
        self.mobile = MobileService(store)
        self.mode = "simulation"
        self.on_app = None
        self.sim_provider = SimulationSMSProvider()
        self.real_provider = real_provider or RealSMSProvider.from_env()

    def _hydrate_device(self, row, active_session_id=None, sim_active=False):
        d = dict(row)
        d["notifications_enabled"] = bool(d["notifications_enabled"])
        try:
            d["preferences"] = {**DEFAULT_PREFERENCES, **json.loads(d["preferences"] or "{}")}
        except ValueError:
            d["preferences"] = dict(DEFAULT_PREFERENCES)

        total_sim = self.store.rows(
            "SELECT count(*) n FROM sms_notifications WHERE device_id=? AND notification_mode='simulated' AND status='Sent (Simulated)'",
            (d["id"],),
        )[0]["n"]
        last_rows = self.store.rows(
            "SELECT * FROM sms_notifications WHERE device_id=? ORDER BY id DESC LIMIT 1",
            (d["id"],),
        )
        last = last_rows[0] if last_rows else None

        session_msgs = []
        if sim_active and active_session_id:
            session_msgs = self.store.rows(
                "SELECT * FROM sms_notifications WHERE device_id=? AND simulation_session_id=? ORDER BY id ASC",
                (d["id"], active_session_id),
            )

        if sim_active:
            latest_session = session_msgs[-1] if session_msgs else None
            current_status = latest_session["status"] if latest_session else "Not Sent"
            current_msg = latest_session["message"] if latest_session else ""
            current_ts = latest_session["sent_at"] or latest_session["created_at"] if latest_session else None
        else:
            current_status = "Not Sent"
            current_msg = ""
            current_ts = None

        if self.mode == "hardware":
            real = self.store.rows("SELECT * FROM sms_notifications WHERE device_id=? AND notification_mode='real' ORDER BY id DESC LIMIT 50", (d["id"],))
            session_msgs = list(reversed(real))
            if real:
                current_status = real[0]["status"]
                current_msg = real[0]["message"]
                current_ts = real[0]["sent_at"] or real[0]["created_at"]
        session = active_session_id if self.mode == "simulation" else 0
        d.update(self.mobile.preview(d["id"], self.mode, session))
        d.update(
            total_simulated_sent=total_sim,
            latest_sms_status=current_status,
            latest_sms_message=current_msg,
            latest_sms_timestamp=current_ts,
            last_historical_status=last["status"] if last else "Not Sent",
            last_historical_message=last["message"] if last else "",
            last_historical_timestamp=(last["sent_at"] or last["created_at"]) if last else None,
            session_messages=session_msgs,
            connection_state="Virtual SMS target",
        )
        return d

    def list_devices(self, active_session_id=None, sim_active=False):
        rows = self.store.rows("SELECT * FROM registered_devices ORDER BY id ASC")
        return [self._hydrate_device(r, active_session_id, sim_active) for r in rows]

    def get_device(self, device_id, active_session_id=None, sim_active=False):
        rows = self.store.rows("SELECT * FROM registered_devices WHERE id=?", (device_id,))
        if not rows:
            raise LookupError("Device not found")
        return self._hydrate_device(rows[0], active_session_id, sim_active)

    def create_device(self, data, active_session_id=None, sim_active=False):
        clean = validate_device_payload(data, partial=False)
        now = time.time()
        try:
            device_id = self.store.write(
                """INSERT INTO registered_devices(
                    device_name, owner_name, country_code, phone_number,
                    notification_language, notifications_enabled, preferences,
                    created_at, updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    clean["device_name"],
                    clean["owner_name"],
                    clean["country_code"],
                    clean["phone_number"],
                    clean["notification_language"],
                    int(clean["notifications_enabled"]),
                    json.dumps(clean["preferences"]),
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            raise ValueError("Phone number is already registered")
        return self.get_device(device_id, active_session_id, sim_active)

    def update_device(self, device_id, data, active_session_id=None, sim_active=False):
        existing = self.get_device(device_id, active_session_id, sim_active)
        clean = validate_device_payload(data, partial=True)
        merged = {
            "device_name": clean.get("device_name", existing["device_name"]),
            "owner_name": clean.get("owner_name", existing["owner_name"]),
            "country_code": clean.get("country_code", existing["country_code"]),
            "phone_number": clean.get("phone_number", existing["phone_number"]),
            "notification_language": clean.get("notification_language", existing["notification_language"]),
            "notifications_enabled": clean.get("notifications_enabled", existing["notifications_enabled"]),
            "preferences": clean.get("preferences", existing["preferences"]),
        }
        try:
            self.store.write(
                """UPDATE registered_devices SET
                    device_name=?, owner_name=?, country_code=?, phone_number=?,
                    notification_language=?, notifications_enabled=?, preferences=?,
                    updated_at=?
                   WHERE id=?""",
                (
                    merged["device_name"],
                    merged["owner_name"],
                    merged["country_code"],
                    merged["phone_number"],
                    merged["notification_language"],
                    int(merged["notifications_enabled"]),
                    json.dumps(merged["preferences"]),
                    time.time(),
                    device_id,
                ),
            )
        except sqlite3.IntegrityError:
            raise ValueError("Phone number is already registered")
        return self.get_device(device_id, active_session_id, sim_active)

    def delete_device(self, device_id):
        existing = self.store.rows("SELECT id FROM registered_devices WHERE id=?", (device_id,))
        if not existing:
            raise LookupError("Device not found")
        self.store.write("DELETE FROM registered_devices WHERE id=?", (device_id,))

    def list_notifications(self, device_id=None, limit=100):
        if device_id is not None:
            exists = self.store.rows("SELECT id FROM registered_devices WHERE id=?", (device_id,))
            if not exists:
                raise LookupError("Device not found")
            return self.store.rows(
                "SELECT * FROM sms_notifications WHERE device_id=? ORDER BY id DESC LIMIT ?",
                (device_id, limit),
            )
        return self.store.rows(
            "SELECT * FROM sms_notifications ORDER BY id DESC LIMIT ?", (limit,)
        )

    def dispatch_event(self, mode, event_type, detail, session_id=0, dedup_key=""):
        """Send an SMS notification for an event to eligible registered devices."""
        key, _ = format_sms(event_type, "en", detail)
        if key is None:
            return []
        pref_key = EVENT_PREFERENCE_MAP.get(key)
        provider = self.real_provider if mode == "hardware" else self.sim_provider
        unique_key = dedup_key or f"{key}:{detail}"
        devices = self.list_devices()
        delivered = []
        for device in devices:
            if mode != "simulation" or session_id:
                record_id = self.mobile.record(device, mode, session_id or 0, key, detail, unique_key)
                if record_id and self.on_app:
                    self.on_app(device["id"])
            if mode == "hardware" and not self.real_provider.is_enabled():
                continue
            if not device["notifications_enabled"]:
                continue
            if pref_key and not device["preferences"].get(pref_key, True):
                continue
            _, text = format_sms(event_type, device["notification_language"], detail)
            if not text:
                continue
            record = provider.send(
                self.store,
                device,
                text,
                key,
                session_id or 0,
                unique_key,
            )
            if record is not None:
                delivered.append(record)
        return delivered

    def notify_device_current_supply(self, device_id, session_id, dedup_key):
        """Send the current active supply notification once to a newly enabled device."""
        device = self.get_device(device_id)
        if self.mobile.record(device, "simulation", session_id, "SUPPLY_ARRIVAL", "", dedup_key) and self.on_app:
            self.on_app(device_id)
        if not device["notifications_enabled"]:
            return None
        if not device["preferences"].get("supply", True):
            return None
        _, text = format_sms("SUPPLY_ARRIVAL", device["notification_language"], "")
        return self.sim_provider.send(
            self.store,
            device,
            text,
            "SUPPLY_ARRIVAL",
            session_id,
            dedup_key,
        )
