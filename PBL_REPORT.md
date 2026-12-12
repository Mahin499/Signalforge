# AquaVision · SignalForge project report

Households with intermittent municipal supply must supervise extra storage containers even where a mechanical float valve fills a rooftop tank. This prototype investigates sequential collection in three ordinary buckets using one stationary filling head. The original objectives and abstract are in the Project abstract folder.

## Engineering question

Can one fixed sensing head manage several containers, retain progress during a supply interruption and close the water path when the software loses trustworthy observations? The project combines four independent observations: upstream pressure, flow pulses, camera alignment and acoustic distance. A fifth input, local bucket presence, protects the valve if the laptop image becomes misleading.

## Implementation

The acquisition loop applies a moving average and hysteretic, debounced threshold to pressure. Opening the valve starts a delivery confirmation window. Flow is the calibrated difference between pulse counts divided by elapsed time. For a valid distance d, empty distance E and target F, the water height is E − d and the displayed fill percentage is clamp(100 × (E − d)/(E − F), 0, 100). A median filter rejects short fluctuations. The raw cutoff closes the valve promptly when the target is crossed. An invalid echo during filling latches a fault.

The camera extracts thresholded edges and saturated rim boundaries inside the calibrated ROI. Closed contours with plausible area and elliptical geometry generate candidate openings. Centroid association provides tracking IDs; the tap-centre error decides alignment. The dataset tool saves frames and manually drawn labels for evaluation with known buckets. [OpenCV contour processing](https://docs.opencv.org/4.x/d4/d73/tutorial_py_contours_begin.html)

The finite-state machine verifies supply, indexes the conveyor, checks local presence and camera alignment, validates distance and permits filling. After a target or interruption, movement waits for closure and zero flow. Completed carrier positions are persisted in SQLite. The controller sketch enforces a second set of checks using local measurements, expiring host commands and a watchdog-supervised safety task. [Espressif watchdog reference](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/system/wdts.html)

## Evaluation

| Experiment | Observed software result |
| --- | --- |
| Three initially empty 3 L simulated buckets | All three slots reached the target. The automated test requires 9.0 L within 0.10 L of pulse-integrated volume and verifies that the conveyor remains stopped afterward |
| Missing, already-full and half-full carriers in one run | The absent carrier was skipped, the full one stayed closed, and the partially filled one received 1.5 L within 0.05 L |
| Interrupted pressure during filling | The valve closed, the carrier remained pending, and alignment and level were rechecked on return |
| Disconnect, motor obstruction, invalid echo, removed bucket, no flow and leakage | Tests reached a latched fault with both requested outputs off |
| Known elliptical opening in generated test frames | Nested outlines produced one detection, a translated opening retained its ID and an absent opening produced no observation |
| Actual MQTT transport, software-only endpoints | A private Mosquitto broker carried telemetry and a safe-off acknowledgement. Terminating the broker invalidated the host readings |
| Reboot and emergency stop | The hardware slot ledger survived reopening the database. The persisted emergency latch required acknowledgement and a new start |

The deployment fits a local Python process, a browser dashboard and SQLite. CPU OpenCV processes frames up to 640 px wide. Historical traces are bounded and the optional learned-model evaluator is separately installed. Empirical field data are required for arrival predictions, detection accuracy, measurement error and water-saving estimates. No household water savings have been measured.

## Next physical experiment

Use the independent reservoir and measure pulse calibration against a graduated vessel. Record the distribution of echo errors with splashing, the camera's false accept/reject rates under varied lighting, carrier stop offsets, flow after closure and local response to a lost heartbeat. Capture timestamps from the ESP32 serial log and host event history. The commissioning sequence and hardware assumptions are in [the hardware guide](docs/hardware.md).

