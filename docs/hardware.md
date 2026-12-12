# Reservoir prototype commissioning

## Mechanical assumptions

One rigid head holds the outlet, downward camera and ultrasonic probe. The overhead tank stays on its existing mechanical float valve. Use a separate test reservoir. This prototype assumes a forward-only indexed loop with three marked carriers. Each carrier position produces its own absolute switch signal at the head. At a stopped index exactly one position input is high. Between positions all three can be low. The conveyor must stop and hold within the calibrated camera region at its fixed motor speed.

Use a compatible ESP32-WROOM-32 DevKit and an AI-Thinker ESP32-CAM with OV2640. The two boards have separate firmware. Pin definitions and the independent local limits are in each sketch's config.h. The controller polls safety inputs on a dedicated FreeRTOS task even when Wi-Fi or MQTT calls block.

## Controller pin map

| Function | ESP32 GPIO | Assumed interface |
| --- | --- | --- |
| Valve enable | 23 | Active-high logic-level driver, external 10 kΩ gate pulldown, normally closed DC valve |
| Conveyor enable | 18 | Active-high motor-driver enable with external 10 kΩ pulldown, direction fixed forward |
| Emergency stop feedback | 19 | Normally closed auxiliary contact to ground, pull-up makes a broken wire trip |
| Local bucket presence | 32 | Active-high 3.3 V output; pulldown makes an open cable read absent |
| Absolute positions 1, 2, 3 | 25, 26, 27 | Three independent active-high 3.3 V switches with pulldowns |
| Ultrasonic trigger | 13 | JSN-SR04T trigger/echo variant, 10 µs trigger; verify 3.3 V input compatibility on your revision |
| Ultrasonic echo | 35 | 5 V echo through level conversion, e.g. 10 kΩ series and 15 kΩ to ground |
| Pressure | 34 | ADC1, assumed 0.5–4.5 V transducer over 0–600 kPa, divider ratio 0.60 gives 0.30–2.70 V |
| Flow pulse | 33 | Open-collector output pulled up to 3.3 V. Level-shift push-pull 5 V outputs |
| Serial debug | 1, 3 | USB UART, 115200 baud |

Check component datasheets against these assumptions. GPIO34–39 are input-only and lack internal pulls. Keep flash pins 6–11 free and avoid boot-strapping pins for external actuator enables. The camera board uses its board-specific camera wiring, including GPIO0 for XCLK. Leave its SD interface unused. [Espressif GPIO reference](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/peripherals/gpio.html) · [Arduino-ESP32 ADC reference](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/adc.html)

Use separate, appropriately rated low-voltage supplies for motor, valve and logic. Include a common signal reference for nonisolated drivers. Fit a reverse-biased flyback diode across the DC valve coil, rated for coil current and supply voltage. Use a motor driver with recirculation protection and current limiting appropriate to stall current. Put a latching emergency-stop contact in the actuator power/enable circuit and its separate feedback contact on GPIO19. Arrange fail-off bias during reset and loss of logic power. A motor timeout detects failure to reach an index. Driver current limiting and physical guarding address stall energy and pinch points. Reported valve and motor states are driver-enable feedback from software. Flow and position sensors verify physical response.

## Sensor calibration

1. Mount the probe above the centre of the water surface, clear of the rim and angled reflections. Keep the outlet jet outside the acoustic cone. Measure the exact sensor revision's blind zone. The example configuration assumes a verified 25 cm minimum with 30 cm to the target surface and 62 cm to an empty bucket.
2. Capture stable empty and target distances for the actual containers. Use compatible buckets for one calibration. Adjust head height to leave margin above the blind zone. Capture splash tests at several fill rates. Missing echoes, implausible changes and subminimum distances inhibit filling.
3. Set the ROI, tap X/Y and alignment tolerance on Calibration. Coordinates are fractions of the frame. Tolerance is radial distance divided by frame width. Inspect the overlay with empty, partially filled and full buckets. Oblique rims, reflections and shadows require testing at the actual head.
4. Calibrate the pressure transducer against known pressures. Enter divider-adjusted zero/span in firmware. Fine-tune host gain, offset, threshold and hysteresis on the dashboard. Pressure announces supply. Pulses following valve opening confirm delivery.
5. Collect a measured reservoir volume and divide pulse count by measured litres for pulses per litre. Optional litres/cm estimates current contents only for a calibrated constant-section bucket. Supply and bucket delivery totals use pulse differences.
6. Match firmware safety limits to the hardware configuration. The dashboard cannot raise compiled limits. Choose a host target distance at or above the local full cutoff, and choose host timeouts at or below the compiled limits. Verify stopping distance and flow cessation before movement.

## Compile and configure

Install the Espressif board index and pinned board/library versions from PowerShell. An Arduino IDE installation commonly bundles the CLI at the path below.

~~~powershell
$cli = 'C:\Program Files\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe'
& $cli core install esp32:esp32@3.3.1 --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
& $cli lib install 'PubSubClient@2.8.0' 'ArduinoJson@7.4.2'
& $cli compile --jobs 2 --fqbn esp32:esp32:esp32 firmware/esp32_controller
& $cli compile --jobs 2 --fqbn esp32:esp32:esp32cam firmware/esp32_camera
~~~

Create an ignored secrets.h in each sketch directory. Define WIFI_SSID, WIFI_PASSWORD, MQTT_HOST, MQTT_USER and MQTT_PASS as local string literals. Use the dedicated controller and camera accounts from the broker guide. The sketches compile with empty credentials for build verification. Select the correct board and serial port in Arduino IDE for a supervised upload. The camera prints its stream URL at 115200 baud. Add that URL on Calibration while the station is stopped in simulation.

## Supervised acceptance

With actuator power isolated, verify safe boot, each input polarity, emergency contact opening and sensor ranges on the serial monitor. With driver outputs connected to indicators, exercise presence loss, pressure loss, blocked index, invalid echo, camera loss, laptop/broker restart and missing heartbeats. Measure actual de-energization delays. Exercise latching and manual acknowledgement. Finally test with the separate reservoir, guards, catch tray and supervised low-volume buckets. Verify valve closure with pulses and motor travel with switches. Record measured tolerances, stop times and delivered-volume errors before household deployment.

The hardware UI may require one acknowledgement for the device latch followed by another for the laptop latch once fresh status confirms clearance. A new Start run action revalidates supply, alignment and level. Physical validation remains a bench task.

