# Operator guide

## Run a demonstration

Launch the backend and frontend from the README and open Overview. A fresh simulation starts filling three empty virtual 3 L buckets at roughly 6.3 L/min. Each displayed value comes from the running plant. For a repeat demonstration, wait for the cycle to finish or stop the run, choose Load three empty buckets on Digital twin, and select Start run. The displayed driver states update on the next sample.

Switch off Water supply available during a fill. Pressure crosses the debounced release threshold, the valve closes and the controller retains slot progress. Switch it back on to observe supply detection, alignment verification, level validation and filling. Remove a bucket during filling to latch a fault. Restore the bucket, acknowledge and start a run. Use the fault switches to exercise no flow, unexpected flow, loss of telemetry, pressure or camera failure and obstruction. Emergency stop latches immediately on the host. Release the relevant fault and acknowledge before starting again.

Each indexed slot is processed once per run. A missing carrier is skipped after a stable absence. Already-full buckets are marked complete without dispensing. The queue shows completed slots. The analytics count of filled buckets includes completed slots with metered delivery.

## Camera and dataset

Stop the current run, open the operating mode selector and select Webcam. In Live camera choose the configured USB camera or upload a JPG, PNG, MP4, AVI or MOV up to 40 MiB. A still image remains explicitly labelled as an uploaded image. A completed video becomes unavailable at EOF. Use Calibration to select the USB index, crop and tap position. Choose the configured webcam again after changing its index. Hardware mode accepts only its configured MJPEG source. In webcam mode the image and its overlays are live or file-derived while actuator feedback and water sensors come from the simulator.

The detector blurs a calibrated ROI, combines Canny edges and HSV saturation boundaries, fits elliptical openings and checks shape/area. It associates centroids across frames and suppresses nested duplicates. Camera tracking IDs describe visible objects. Session completion belongs to indexed carriers. The default operating envelope is a known rim shape and controlled lighting. Measure false positives and removal latency with your own dataset.

~~~powershell
.\.venv\Scripts\python.exe -m dataset.collect --source 0
~~~

Space freezes a frame. Select every bucket in the frame, press Enter for each box, then Esc. N saves a negative example. Images and YOLO-format labels use matching filenames under dataset/images and dataset/labels. Split train/validation by recording session to prevent near-duplicate frame leakage. Class 0 is bucket. The optional offline evaluator accepts locally trained weights with a bucket class.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r models/requirements-optional.txt
.\.venv\Scripts\python.exe -m models.evaluate path\to\custom-bucket.pt path\to\test.jpg
~~~

## Data and notifications

Measurements use centimetres, kPa, pulses, L/min and litres. Water height is empty distance minus filtered distance. Percentage is 100 times height divided by the empty-to-target span, clamped to 0–100. A fresh pulse counter establishes a baseline. Filtered and raw traces, pulse-derived volume and alignment error are visible on Signal laboratory. Stop the run before applying validated calibration changes.

SQLite stores seven days of one-second sensor records and keeps aggregate consumption by minute, run, supply interval and slot. Unknown or unassigned discharge has an empty slot in the CSV. Dates and weeks use the station computer's local time. Week labels follow the SQLite Monday-based week-of-year convention. Analytics is scoped to the selected mode. Prediction requires seven observed complete supply intervals on at least three dates. The arrival window is the empirical 10th–90th percentile and carries the sample count. Unobserved downtime is excluded.

Copy .env.example to .env and set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID. Set TELEGRAM_LANGUAGE to en or ml. Restart the backend to enable delivery. Messages include the operating mode. A worker sends persisted event IDs once. The log shows sent, disabled or unconfirmed. Ambiguous delivery remains unconfirmed to prevent duplicate alerts. Credentials stay on the backend. [Telegram Bot API](https://core.telegram.org/bots/api#sendmessage)

## Local API

GET /api/state returns the latest consistent snapshot, sources, queue, filtered measurements, history and recent events. The Socket.IO station event carries current snapshots. GET /api/settings, /api/analytics, /api/events and /api/export.csv serve configuration, history and exported pulse-derived records. GET /api/camera/stream serves annotated MJPEG in camera modes.

POST /api/control/start, stop, emergency and acknowledge accept an empty JSON object. POST /api/control/mode accepts mode and an explicit confirm boolean for hardware. POST /api/control/calibrate accepts validated configuration fields. POST /api/control/simulation accepts key, boolean value and optional zero-based slot. POST /api/camera/source accepts multipart form data with an optional file in stopped webcam mode. Errors return a JSON error message and an appropriate HTTP status.

