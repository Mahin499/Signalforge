# Controller protocol and broker

The desktop subscribes to aquavision/telemetry/+ and the acknowledgement and fault topics. Hardware mode uses the configured broker and MJPEG endpoint. The camera sends images over HTTP. The controller sends JSON over MQTT 3.1.1. Configure a private prototype LAN and distinct broker accounts.

## Run Mosquitto on Windows

Install the Windows x64 package. [Eclipse Mosquitto downloads](https://mosquitto.org/download/)

From the project root, choose a private adapter address assigned to the laptop. The script creates accounts for the host, controller and camera, writes a project-local configuration, and starts the broker in the foreground. It prompts for missing passwords through mosquitto_passwd. Use those passwords in the ignored .env and device secrets.h files.

~~~powershell
.\scripts\broker.ps1 -ListenAddress 192.168.1.2
~~~

Set the dashboard MQTT host to the same interface address and port 1883. A separate existing broker can also implement the ACLs in docs/mosquitto.acl. Choose a free port if another service owns the listener. The sample uses password-authenticated MQTT on the isolated prototype LAN. [Mosquitto protocol guide](https://mosquitto.org/man/mqtt-7.html)

## Device messages

Prefix all topic suffixes below with aquavision/. Each live reading has boot (random boot ID, string) and ts_ms (unsigned milliseconds of ESP32 uptime). Ordering and freshness use per-topic uptime and host monotonic receipt time. SQLite timestamps use host Unix time in seconds. Nonfinite or unavailable sensor values are JSON null. Invalid types, out-of-order messages and old retained values cannot authorize actuation.

| Suffix | Additional fields | Meaning |
| --- | --- | --- |
| telemetry/status | online, estop, valve (booleans), fault (string) | Controller availability, physical stop contact, valve enable, local latched reason |
| telemetry/pressure | value | Raw calibrated transducer pressure in kPa |
| telemetry/flow | pulses | Cumulative rising edges since boot, integer |
| telemetry/distance | value | Round-trip acoustic distance in cm |
| telemetry/bucket_presence | present | Local independent presence switch, boolean |
| telemetry/motor | moving, obstruction, slot | Motor enable and fault booleans, slot 0–2 or null between indexes |
| system/fault | reason | Local fault transition, human-readable string |
| system/ack | session, seq, ok | Controller accepted or rejected the command envelope; actual outputs remain subject to local interlocks |
| system/host | online | Retained host availability including offline Last Will |
| camera/status | online, ts_ms and port when online | Camera broker availability with retained offline Last Will. The host verifies frame freshness directly |

Example telemetry and Last Will messages follow.

~~~json
{"boot":"ab1234ef9876abcd","ts_ms":10520,"value":42.7}
~~~

~~~json
{"online":false}
~~~

The controller's retained offline Last Will is on telemetry/status. Live snapshots publish at 200 ms by default. The host requires a complete fresh set within 1.6 s. Sensor or camera loss closes outputs and latches a fault. A new boot clears previous samples. Lost pulse-counter intervals remain unmeasured.

## Host messages

All heartbeat and command envelopes include boot, a random 16-character session, increasing seq, and ref_ms copied from the latest controller status uptime. The controller checks the current boot, session, sequence and age. A new host session stops outputs and requires acknowledgement. The host renews intent approximately twice per second. A 1.3 s device lease limits enable time without renewal. Missing application acknowledgements for 1.2 s fault the host. Local range, pressure, stop, presence and mutual exclusion rules continue running independently.

| Suffix | Additional fields | Action |
| --- | --- | --- |
| system/heartbeat | none | Renew host lease and identify the session |
| command/valve | open, target, slot | Complete output intent. Fill only at verified slot |
| command/conveyor | open, target, slot | Complete output intent. Move forward to absolute target 0–2 |
| command/emergency_stop | engaged | True latches the stop. False requests acknowledgement while outputs are off |

~~~json
{"boot":"ab1234ef9876abcd","session":"172eb3fd820a4751","seq":28,"ref_ms":10520,"open":true,"target":null,"slot":0}
~~~

Set open false and target null to stop both outputs. Movement requires open false. The slot field identifies the intended fill position. QoS 0 and retain false apply to live actuator commands, acknowledgements, readings and heartbeats. The host refreshes complete intent instead of queuing commands for reconnect. The ESP32 rejects stale or replayed envelopes. Acknowledgement is separate from measured flow, valve enable and position feedback.

After communication loss, re-establish physical connectivity, release the emergency stop, clear the underlying fault and acknowledge. The operator explicitly starts a new validation sequence. Hardware activation on the laptop does not itself request movement or valve opening.

