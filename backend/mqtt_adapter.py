import json
import os
import time
import uuid
from threading import RLock

import paho.mqtt.client as mqtt

from backend.control import Sample, valid

ROOT = "aquavision/"
CHANNELS = {"pressure", "flow", "distance", "status", "bucket_presence", "motor"}
FRESH_S = 1.6


class Hardware:
    def __init__(self, config, client=None):
        self.lock = RLock()
        self.cache = {}
        self.boot = None
        self.session = uuid.uuid4().hex[:16]
        self.sequence = 0
        self.connected = False
        self.pending = {}
        self.last_sent = 0
        self.intent = None
        self.problem = ""
        self.client = client or mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id="aquavision-host-" + self.session,
        )
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.client.on_message = self.on_message
        self.client.will_set(
            ROOT + "system/host", json.dumps({"online": False}), qos=1, retain=True
        )
        if os.getenv("MQTT_USERNAME"):
            self.client.username_pw_set(
                os.environ["MQTT_USERNAME"], os.getenv("MQTT_PASSWORD")
            )
        self.client.reconnect_delay_set(1, 10)
        self.client.connect_async(config.mqtt_host, config.mqtt_port, keepalive=5)
        self.client.loop_start()

    def clear(self):
        self.cache.clear()
        self.pending.clear()
        self.boot = None
        self.intent = None
        self.session = uuid.uuid4().hex[:16]

    def on_connect(self, client, userdata, flags, reason, properties):
        with self.lock:
            self.clear()
            self.connected = not reason.is_failure
            if self.connected:
                client.subscribe(
                    [
                        (ROOT + "telemetry/+", 0),
                        (ROOT + "system/fault", 1),
                        (ROOT + "system/ack", 0),
                    ]
                )
                client.publish(
                    ROOT + "system/host", '{"online":true}', qos=1, retain=True
                )

    def on_disconnect(self, client, userdata, flags, reason, properties):
        with self.lock:
            self.connected = False
            self.clear()

    def on_message(self, client, userdata, msg):
        self.ingest(msg.topic, msg.payload, msg.retain, time.monotonic())

    def ingest(self, topic, payload, retain, t):
        with self.lock:
            key = topic.removeprefix(ROOT)
            try:
                if len(payload) > 1500 or not topic.startswith(ROOT):
                    return
                d = json.loads(payload)
                if not isinstance(d, dict):
                    raise ValueError()
                if key == "telemetry/status" and d.get("online") is False:
                    self.clear()
                    self.problem = "Controller reported offline"
                    return
                if retain:
                    return
                if key == "system/ack":
                    if (
                        d.get("session") == self.session
                        and d.get("boot") == self.boot
                        and type(d.get("seq")) is int
                    ):
                        if (
                            self.pending.pop(d["seq"], None) is not None
                            and d.get("ok") is not True
                        ):
                            self.problem = "Controller rejected actuator command"
                    return
                if key == "system/fault":
                    if d.get("boot") == self.boot and isinstance(d.get("reason"), str):
                        self.problem = d["reason"][:100]
                    return
                channel = key.removeprefix("telemetry/")
                if key != "telemetry/" + channel or channel not in CHANNELS:
                    return
                boot = d["boot"]
                stamp = d["ts_ms"]
                if (
                    not isinstance(boot, str)
                    or not 1 <= len(boot) <= 32
                    or type(stamp) is not int
                    or not 0 <= stamp <= 0xFFFFFFFF
                ):
                    raise ValueError()
                if channel == "status":
                    if d.get("online") is not True:
                        raise ValueError()
                    if boot != self.boot:
                        self.clear()
                        self.boot = boot
                if boot != self.boot:
                    return
                if channel in self.cache:
                    diff = (stamp - self.cache[channel][2]) & 0xFFFFFFFF
                    if not 0 < diff < 0x80000000:
                        return
                if channel in ("pressure", "distance"):
                    v = d["value"]
                    if v is not None and not valid(
                        v, 0, 1200 if channel == "pressure" else 600
                    ):
                        raise ValueError()
                elif channel == "flow":
                    v = d["pulses"]
                    if type(v) is not int or not 0 <= v < 2**53:
                        raise ValueError()
                elif channel == "bucket_presence":
                    if type(d["present"]) is not bool:
                        raise ValueError()
                elif channel == "status":
                    if not all(
                        type(d[k]) is bool for k in ("estop", "valve")
                    ) or not isinstance(d["fault"], str):
                        raise ValueError()
                elif channel == "motor":
                    if not all(
                        type(d[k]) is bool for k in ("moving", "obstruction")
                    ) or (
                        d["slot"] is not None
                        and (type(d["slot"]) is not int or not 0 <= d["slot"] <= 2)
                    ):
                        raise ValueError()
                self.cache[channel] = (t, d, stamp)
            except (ValueError, KeyError, TypeError, UnicodeError):
                channel = key.removeprefix("telemetry/")
                self.cache.pop(channel, None)
                self.problem = "Malformed controller telemetry"

    def read(self, t):
        with self.lock:
            healthy = self.connected and all(
                k in self.cache and t - self.cache[k][0] < FRESH_S for k in CHANNELS
            )
            if not healthy:
                return Sample()
            if any(t - ts > 1.2 for ts in self.pending.values()):
                self.problem = "Actuator acknowledgement timeout"

            def data(k):
                return self.cache[k][1]

            st, m = data("status"), data("motor")
            return Sample(
                pressure=data("pressure")["value"],
                distance=data("distance")["value"],
                pulses=data("flow")["pulses"],
                slot=m["slot"],
                moving=m["moving"],
                valve=st["valve"],
                present=data("bucket_presence")["present"],
                connected=True,
                obstruction=m["obstruction"],
                estop=st["estop"],
                device_fault=st["fault"] or self.problem,
            )

    def send(self, path, body, track=False):
        if not self.connected or self.boot is None or "status" not in self.cache:
            return
        self.sequence += 1
        data = dict(
            boot=self.boot,
            session=self.session,
            seq=self.sequence,
            ref_ms=self.cache["status"][2],
            **body,
        )
        result = self.client.publish(
            ROOT + path, json.dumps(data, separators=(",", ":")), qos=0, retain=False
        )
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            self.problem = "Command transport unavailable"
        elif track:
            self.pending[self.sequence] = time.monotonic()

    def apply(self, ctrl, t):
        with self.lock:
            intent = (ctrl.valve, ctrl.move)
            if intent == self.intent and t - self.last_sent < 0.45:
                return
            if len(self.pending) > 12:
                self.pending.clear()
                self.problem = "Actuator acknowledgements unavailable"
            self.send("system/heartbeat", {})
            # Both commands carry a full mutually exclusive intent. Either packet safely
            # replaces the previous state. The receiver rejects older sequence numbers.
            payload = {"open": intent[0], "target": intent[1], "slot": ctrl.target}
            path = "command/conveyor" if intent[1] is not None else "command/valve"
            self.send(path, payload, track=True)
            self.intent, self.last_sent = intent, t

    def acknowledge(self):
        with self.lock:
            self.problem = ""
            self.pending.clear()
            self.send("system/heartbeat", {})
            self.send("command/emergency_stop", {"engaged": False}, track=True)

    def emergency(self):
        with self.lock:
            self.send("command/emergency_stop", {"engaged": True}, track=True)
            self.intent = None

    def close(self):
        with self.lock:
            self.send("command/valve", {"open": False, "target": None, "slot": 0})
            self.client.publish(
                ROOT + "system/host", '{"online":false}', qos=1, retain=True
            )
        self.client.disconnect()
        self.client.loop_stop()
