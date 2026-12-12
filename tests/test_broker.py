"""Optional transport integration against a private process on a random loopback port."""

import json
import os
import secrets
import shutil
import socket
import subprocess
import time
from pathlib import Path
from threading import Event

import paho.mqtt.client as mqtt
import pytest

from backend.config import Config
from backend.control import Controller
from backend.mqtt_adapter import ROOT, Hardware


def until(check, timeout=6):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.025)
    pytest.fail("Timed out waiting for private broker integration")


def test_private_mosquitto(tmp_path, monkeypatch):
    exe = os.getenv("AQUAVISION_TEST_MOSQUITTO") or shutil.which("mosquitto")
    if not exe:
        pytest.skip(
            "Set AQUAVISION_TEST_MOSQUITTO to enable the private broker integration"
        )
    password = secrets.token_hex(16)
    monkeypatch.setenv("MQTT_USERNAME", "aquavision-host")
    monkeypatch.setenv("MQTT_PASSWORD", password)
    passwd = Path(exe).with_name("mosquitto_passwd" + Path(exe).suffix)
    credentials = tmp_path / "test accounts"
    credentials.write_text(
        f"aquavision-host:{password}\naquavision-controller:{password}\n",
        encoding="ascii",
    )
    subprocess.run(
        [str(passwd), "-U", str(credentials)], check=True, capture_output=True
    )
    acl = Path(__file__).resolve().parents[1] / "docs" / "mosquitto.acl"
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    conf = tmp_path / "mosquitto.conf"
    conf.write_text(
        f"listener {port} 127.0.0.1\nallow_anonymous false\npassword_file {credentials}\nacl_file {acl}\npersistence false\n",
        encoding="ascii",
    )
    process = subprocess.Popen(
        [str(Path(exe).resolve()), "-c", str(conf)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    h = board = None
    try:

        def ready():
            if process.poll() is not None:
                pytest.fail("Private broker exited before startup")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.15):
                    return True
            except OSError:
                return False

        until(ready)
        h = Hardware(Config(mqtt_port=port))
        until(lambda: h.connected)
        subscribed = Event()
        board = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="test-fixture")
        board.username_pw_set("aquavision-controller", password)
        board.on_subscribe = lambda *args: subscribed.set()
        received = []

        def on_command(client, userdata, msg):
            d = json.loads(msg.payload)
            received.append(d)
            assert d["open"] is False and d["target"] is None
            client.publish(
                ROOT + "system/ack",
                json.dumps(
                    dict(boot="fixture", session=d["session"], seq=d["seq"], ok=True)
                ),
            )

        board.on_message = on_command
        board.connect("127.0.0.1", port)
        board.subscribe(ROOT + "command/valve")
        board.loop_start()
        assert subscribed.wait(5)
        data = {
            "status": dict(online=True, estop=False, valve=False, fault=""),
            "pressure": dict(value=150),
            "distance": dict(value=60),
            "flow": dict(pulses=0),
            "motor": dict(slot=0, moving=False, obstruction=False),
            "bucket_presence": dict(present=True),
        }
        for channel, fields in data.items():
            board.publish(
                ROOT + "telemetry/" + channel,
                json.dumps(dict(boot="fixture", ts_ms=100, **fields)),
            ).wait_for_publish(2)
        until(lambda: h.read(time.monotonic()).connected)
        h.apply(Controller(), time.monotonic())
        until(lambda: received and not h.pending)
        assert h.read(time.monotonic()).pressure == 150
        process.terminate()
        process.wait(timeout=5)
        until(lambda: not h.connected)
        assert h.read(time.monotonic()).distance is None
    finally:
        if h:
            h.close()
        if board:
            board.disconnect()
            board.loop_stop()
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
