import json
import os
import time
from threading import Event, Thread
from urllib.request import Request, urlopen

TEMPLATES = {
    "SUPPLY_ARRIVAL": ("Water supply has arrived.", "ജലവിതരണം ആരംഭിച്ചു."),
    "SUPPLY_LOSS": ("Water supply has stopped.", "ജലവിതരണം നിലച്ചു."),
    "FILLING": ("Automatic filling has begun.", "ഓട്ടോമാറ്റിക് നിറയ്ക്കൽ ആരംഭിച്ചു."),
    "BUCKET_FULL": ("Bucket reached the target level.", "ബക്കറ്റ് ലക്ഷ്യനിരപ്പിലെത്തി."),
    "ALL_BUCKETS_FILLED": (
        "All available buckets have been processed.",
        "ലഭ്യമായ ബക്കറ്റുകൾ എല്ലാം പരിശോധിച്ചു പൂർത്തിയാക്കി.",
    ),
    "SENSOR_ERROR": ("Sensor fault. Filling stopped.", "സെൻസർ തകരാർ. നിറയ്ക്കൽ നിർത്തി."),
    "REMOVED": ("Bucket removed during filling.", "നിറയ്ക്കുന്നതിനിടെ ബക്കറ്റ് നീക്കം ചെയ്തു."),
    "CAMERA_ERROR": ("Camera or alignment fault.", "ക്യാമറയിലോ സ്ഥാനക്രമത്തിലോ തകരാർ."),
    "MOTOR_ERROR": ("Conveyor fault.", "കൺവെയറിൽ തകരാർ."),
    "COMMUNICATION_ERROR": (
        "Controller communication lost.",
        "കൺട്രോളറുമായുള്ള ബന്ധം നഷ്ടപ്പെട്ടു.",
    ),
    "EMERGENCY_STOP": ("Emergency stop engaged.", "അടിയന്തര സ്റ്റോപ്പ് സജീവമാക്കി."),
}


class Notifier:
    def __init__(self, store, transport=None, language="en"):
        self.store = store
        self.transport = transport
        self.language = language
        self.wake = Event()

    @classmethod
    def from_env(cls, store):
        token = os.getenv("TELEGRAM_BOT_TOKEN")
        chat = os.getenv("TELEGRAM_CHAT_ID")

        def deliver(message):
            data = json.dumps({"chat_id": chat, "text": message}).encode()
            req = Request(
                "https://api.telegram.org/bot" + token + "/sendMessage",
                data=data,
                headers={"Content-Type": "application/json"},
            )
            with urlopen(req, timeout=5) as response:
                if json.load(response).get("ok") is not True:
                    raise ValueError("Delivery rejected")

        instance = cls(
            store,
            deliver if token and chat else None,
            os.getenv("TELEGRAM_LANGUAGE", "en"),
        )
        store.write(
            "UPDATE notifications SET status='unconfirmed' WHERE status='sending'"
        )
        if instance.transport:
            Thread(
                target=instance.worker, daemon=True, name="telegram-delivery"
            ).start()
        return instance

    def enqueue(self, eid, kind, detail, mode):
        if kind not in TEMPLATES:
            return
        self.store.write(
            "INSERT OR IGNORE INTO notifications VALUES(?,?,?)",
            (eid, time.time(), "queued" if self.transport else "disabled"),
        )
        self.wake.set()

    def drain(self):
        rows = self.store.rows("""SELECT e.* FROM notifications n JOIN events e ON e.id=n.event_id
             WHERE n.status='queued' ORDER BY e.id LIMIT 25""")
        for row in rows:
            with self.store.lock, self.store.db:
                changed = self.store.db.execute(
                    "UPDATE notifications SET status='sending' WHERE event_id=? AND status='queued'",
                    (row["id"],),
                ).rowcount
            if not changed:
                continue
            key = "REMOVED" if "removed" in row["detail"].lower() else row["kind"]
            text = TEMPLATES[key][int(self.language == "ml")]
            try:
                self.transport(f"AquaVision [{row['mode']}] · {text}")
                status = "sent"
            except Exception:
                # A timeout after server acceptance makes delivery ambiguous.
                status = "unconfirmed"
            self.store.write(
                "UPDATE notifications SET status=? WHERE event_id=?",
                (status, row["id"]),
            )

    def worker(self):
        while True:
            self.drain()
            self.wake.wait(5)
            self.wake.clear()
