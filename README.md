# AquaVision

AquaVision is a local water-collection station for SignalForge. A stationary camera, ultrasonic sensor and valve serve three indexed bucket positions. The laptop selects the next bucket and measures delivery. An ESP32 independently gates the physical outputs.

## Start on Windows 11

Use Python 3.11 or uv, Node.js 22.12+ with npm, and PowerShell. Run the following commands from this project directory. The installation script uses uv to obtain Python 3.11 when available, or the installed py -3.11 launcher.

~~~powershell
Set-Location "$env:USERPROFILE\Desktop\Signal Forge"
.\scripts\install.ps1
~~~

Start the backend in the first terminal. This launches simulation mode.

~~~powershell
.\scripts\backend.ps1
~~~

In a second PowerShell terminal in the same directory, start the dashboard.

~~~powershell
.\scripts\frontend.ps1
~~~

Open the [local dashboard](http://127.0.0.1:5173/). The backend listens on 127.0.0.1:5050. On a machine that restricts local script execution, invoke a script in a new PowerShell process with `powershell -ExecutionPolicy Bypass -File .\scripts\backend.ps1` (substitute the desired script). Use Ctrl+C in each terminal to stop the services.

## Demonstrate the station

1. The dashboard starts in `simulation` mode with **Simulation OFF** by default (all current readings at `0` / `Inactive`, SMS status `Not Sent`).
2. Open **Device & SMS Management** to register household mobile phones (default `+91`, English or Malayalam) and inspect the live mobile SMS preview and preserved notification history.
3. Toggle **Simulation ON** in the dashboard header to start a simulated municipal water supply session, fill the three virtual buckets, update live graphs, and send `"Sent (Simulated)"` SMS alerts to enabled registered phones.
4. Open **Digital twin**, interrupt the supply during filling, then restore it. Watch the system recheck the same bucket before resuming. Try removing the active bucket or injecting an invalid echo.
5. Toggle **Simulation OFF** to immediately stop the simulation worker, reset current readings to zero, clear active session graphs, and return SMS status to `Not Sent` while preserving registered phones and historical logs/notifications.
6. Stop the run before switching modes. Webcam uses real OpenCV observations with simulated water sensors. Hardware requires explicit activation, fresh ESP32 telemetry, a live stream, acknowledgement of local faults and a separate Start run.

## Household phone app

Build the phone interface with `npm.cmd --prefix frontend run build`, then start the backend. On the laptop, open **Device & SMS Management**, select a registered phone and scan its pairing QR on the same Wi-Fi. **Open User App** opens the same link in a browser. Each code can be used once within ten minutes. Use **New pairing code** to link another browser. A paired browser can reopen `/user/` without rescanning.

The phone listener uses the laptop's active LAN address on port 5051. The operator controls stay on loopback. If the phone cannot reach the listener, check Wi-Fi client isolation and the laptop's inbound firewall rule for TCP 5051 on the private network. English and Malayalam alerts follow the device's notification language. The app also has an interface language switch.

For installation and background alerts, supply a certificate and private key trusted by the phone through `AQUAVISION_MOBILE_CERT` and `AQUAVISION_MOBILE_KEY`. The certificate must match the LAN IP or local DNS name. For a DNS name, set `AQUAVISION_MOBILE_ORIGIN` to its full HTTPS origin including port. Restart the backend and scan its new QR. Use the browser's install action or Safari's **Share → Add to Home Screen**. Plain HTTP on the LAN supports the live foreground demonstration.

Optional Web Push uses `AQUAVISION_VAPID_PRIVATE_KEY` (PEM path), `AQUAVISION_VAPID_PUBLIC_KEY` (URL-safe P-256 application server key), and `AQUAVISION_VAPID_SUBJECT` (a contact mailto URI). The bundled `vapid --gen` and `vapid --applicationServerKey` commands generate a matching pair when run in a private directory. On a supported phone, choose **Enable background alerts**. A push stays **Queued** until submission, **Sent** means provider acceptance, **Received** requires an authenticated browser acknowledgement, and **Failed** records unsuccessful submission. An acknowledgement requires a connection back to the station. Simulated events use local records only.

## Test

~~~powershell
.\scripts\test.ps1
~~~

This runs Pytest, Vitest, TypeScript checks and the production Vite build. To include the loopback broker integration, set the path to your Mosquitto binary before running the tests. The test launches its own broker on a random loopback port and uses a software fixture.

~~~powershell
$env:AQUAVISION_TEST_MOSQUITTO = 'C:\Program Files\mosquitto\mosquitto.exe'
.\scripts\test.ps1
~~~

Individual commands are also available.

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd test --prefix frontend
npm.cmd run build --prefix frontend
~~~

## Project map

| Path | Responsibility |
| --- | --- |
| backend/ | State machine, validated calibration, filters, SQLite, Flask/Socket.IO, MQTT and Telegram |
| simulation/ | Deterministic supply, conveyor, buckets, sensors and fault injection |
| vision/ | Frame capture, opening detection, tracking and annotations |
| frontend/ | Seven operator views, live telemetry and interactive station drawing |
| firmware/ | Separate Arduino projects for the DevKit controller and AI-Thinker camera |
| dataset/, models/ | Capture and labelling tool, optional custom-model evaluation |
| tests/, scripts/, docs/ | Software verification, Windows entry points and commissioning guides |

Read the [operator guide](docs/operator.md) for camera inputs, Telegram, CSV and optional YOLO evaluation, the [hardware guide](docs/hardware.md) for pin assignments and calibration, and the [MQTT guide](docs/mqtt.md) for broker setup and protocol examples. The [implementation checklist](IMPLEMENTATION_PLAN.md) records the verification evidence and remaining physical checks.

