from backend.app import create_app
from backend.notify import TEMPLATES, Notifier
from backend.storage import Store


def test_persistent_deduplication_and_malayalam():
    db = Store(":memory:")
    sent = []
    n = Notifier(db, sent.append, "ml")
    eid = db.event("simulation", 1, "SENSOR_ERROR", "Bucket removed unexpectedly")
    for _ in range(3):
        n.enqueue(eid, "SENSOR_ERROR", "Bucket removed unexpectedly", "simulation")
        n.drain()
    assert len(sent) == 1 and "ബക്കറ്റ്" in sent[0] and "[simulation]" in sent[0]
    assert db.rows("SELECT status FROM notifications")[0]["status"] == "sent"


def test_all_templates_and_ambiguous_or_disabled_delivery():
    db = Store(":memory:")
    for lang, idx in (("en", 0), ("ml", 1)):
        sent = []
        n = Notifier(db, sent.append, lang)
        for i, (kind, pair) in enumerate(TEMPLATES.items(), start=1):
            event_kind = "SENSOR_ERROR" if kind == "REMOVED" else kind
            detail = "Bucket removed unexpectedly" if kind == "REMOVED" else kind
            eid = db.event("simulation", float(i), event_kind, detail)
            n.enqueue(eid, event_kind, detail, "simulation")
            n.drain()
            assert pair[idx] in sent[-1]
        assert len(sent) == len(TEMPLATES)

    def fail(_msg):
        raise RuntimeError("network timeout")

    failing = Notifier(db, fail, "en")
    eid_fail = db.event("hardware", 99.0, "EMERGENCY_STOP", "Emergency stop engaged")
    failing.enqueue(eid_fail, "EMERGENCY_STOP", "Emergency stop engaged", "hardware")
    failing.drain()
    assert (
        db.rows("SELECT status FROM notifications WHERE event_id=?", (eid_fail,))[0][
            "status"
        ]
        == "unconfirmed"
    )
    # Must not retry ambiguous unconfirmed deliveries.
    sent_after = []
    Notifier(db, sent_after.append, "en").drain()
    assert sent_after == []

    disabled = Notifier(db, None, "en")
    eid_dis = db.event("simulation", 100.0, "SUPPLY_ARRIVAL", "Water supply arrived")
    disabled.enqueue(eid_dis, "SUPPLY_ARRIVAL", "Water supply arrived", "simulation")
    assert (
        db.rows("SELECT status FROM notifications WHERE event_id=?", (eid_dis,))[0][
            "status"
        ]
        == "disabled"
    )


def test_credentials_not_exposed_in_api(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "secret-bot-token-123")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "secret-chat-999")
    monkeypatch.setenv("MQTT_USERNAME", "secret-mqtt-user")
    monkeypatch.setenv("MQTT_PASSWORD", "secret-mqtt-pass")

    app, _ = create_app()
    client = app.test_client()
    for endpoint in ("/api/settings", "/api/state"):
        body = client.get(endpoint).get_data(as_text=True)
        for secret in (
            "secret-bot-token-123",
            "secret-chat-999",
            "secret-mqtt-user",
            "secret-mqtt-pass",
        ):
            assert secret not in body
