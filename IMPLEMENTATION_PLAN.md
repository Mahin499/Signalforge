# AquaVision implementation plan

## Architecture

A single stationary camera, acoustic head and tap serve three indexed conveyor positions. The upstream pressure transducer establishes supply availability. Cumulative flow pulses measure actual delivery. Empty and target acoustic distances calibrate the water column. Physical occupancy and position feedback supplement camera alignment. A slot ledger prevents revisiting containers in the same run.

A single Python loop reads one adapter, conditions its signals, steps the state machine, writes actuator intent and broadcasts a consistent snapshot. Simulation owns an in-memory plant. Webcam combines that plant with direct OpenCV observations. Hardware owns a fresh MQTT telemetry cache and a live MJPEG reader. Hardware activation and starting a run are separate operator actions. Faults latch. Releasing an emergency stop requires acknowledgement and a new start.

Flask and Socket.IO serve a loopback operator API. SQLite stores mode-tagged, timestamped readings, events, pulse-derived consumption and settings. React subscribes to snapshots and renders seven operator views. Firmware checks locally measured limits on every output request and during operation. Notifications consume persisted event IDs. Prediction uses only observed supply intervals within the selected mode.

## Phases and acceptance checks

- [x] 1. Scaffold project folders, instructions, dependency manifests and Windows scripts. Verify directory inventory and toolchains.
- [x] 2. Build filters, finite-state machine and deterministic three-slot simulator. Exercise a complete cycle and unsafe inputs.
- [x] 3. Add SQLite, runtime, HTTP commands and socket snapshots. Exercise the Flask test client and persisted metrics.
- [x] 4. Build responsive React shell, overview and interactive twin. Typecheck, run Vitest and build.
- [x] 5. Integrate ROI-based OpenCV capture, tracking, calibration and dataset capture. Exercise generated image fixtures and source loss.
- [x] 6. Plot bounded signal history and apply validated calibration. Verify invalid settings are rejected.
- [x] 7. Implement MQTT telemetry validation, command acknowledgements, lease and reconnect handling. Exercise the adapter offline.
- [x] 8. Add deduplicated English and Malayalam Telegram notifications. Exercise delivery using a fake transport.
- [x] 9. Implement ESP32 controller and camera sketches. Verify compilation where a suitable toolchain is available.
- [x] 10. Exercise failure cases, build the dashboard, smoke-test normal entry points and document installation, calibration and remaining bench tests.
- [x] 11. Add global simulation ON/OFF switch (OFF by default), SQLite device registry & SMS notification tables, modular SimulationSMSProvider/RealSMSProvider, Device & SMS Management view with mobile SMS preview, and Socket.IO/REST sync.

## Verification record

- **Python & frontend test suite (`.\scripts\test.ps1`)**:
  - `.venv` Python 3.11.14 (`pytest`): **55 passed, 1 skipped** (`tests/test_broker.py::test_private_mosquitto` skipped because Eclipse Mosquitto / `AQUAVISION_TEST_MOSQUITTO` is not installed on this machine).
  - Covers core control/limits/vision/MQTT/Telegram plus `tests/test_sms_devices.py` (default simulation OFF zero readings, simulation ON dynamic readings + `"Sent (Simulated)"` SMS, newly registered/enabled phone single supply alert, disabled device suppression, simulation OFF worker stop + zero reset + preserved devices/history, repeated toggle single-worker guard, phone validation & duplicate prevention, `SimulationSMSProvider` isolation vs `RealSMSProvider` statuses, and hardware-mode isolation).
  - `frontend` (`vitest run`): **3 passed** (`src/model.test.ts`, including `"Device & SMS Management"` route resolution).
  - `frontend` (`tsc --noEmit && vite build`): TypeScript typecheck and Vite production bundle succeeded.
  - `ruff check .`: Passed with 0 errors.
- **Vision fix verified**: Fixed `cv2.CAP_PROP_FPS()` -> `cv2.CAP_PROP_FPS` in `vision/capture.py` (caught by `test_video_playback_and_eof_disconnect`), ensuring uploaded `.avi`/`.mp4`/`.mov` playback and EOF disconnect detection work cleanly.
- **Live entry-point smoke test**: Launched `.venv\Scripts\python.exe -m backend.app` against a temporary SQLite database and verified HTTP `200` responses on `/api/state` (`mode=simulation`, `state=WAITING_FOR_SUPPLY`, `active=True`, `controller=True`), `/api/settings`, `/api/analytics`, `/api/events`, and `/api/export.csv`.
- **ESP32 firmware compilation (`arduino-cli` with `esp32:esp32@3.3.1`, `PubSubClient@2.8`, `ArduinoJson@7.4.2`)**:
  - `firmware/esp32_controller` (`esp32:esp32:esp32`): compiled cleanly — 949,143 bytes flash (72%), 45,456 bytes global RAM (13%).
  - `firmware/esp32_camera` (`esp32:esp32:esp32cam`): compiled cleanly — 1,052,851 bytes flash (33%), 56,756 bytes global RAM (17%).
- **Known gaps & remaining physical bench tests**:
  - Eclipse Mosquitto is not installed locally, so live broker integration (`tests/test_broker.py`) remains unverified on this host until Mosquitto is installed and `AQUAVISION_TEST_MOSQUITTO` is set.
  - Optional custom YOLO dependencies (`models/requirements-optional.txt`) are not installed in `.venv`; `models/evaluate.py` CLI error handling is tested, while custom `.pt` inference remains optional.
  - No physical sensors, actuators, ESP32 boards, or webcam stream hardware have been bench-tested in this software verification pass; physical commissioning must follow `docs/hardware.md` using a separate reservoir.

