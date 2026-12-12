# Station boundaries

The runtime owns one controller and serializes operator changes with the acquisition loop. Raw samples include pressure, cumulative flow pulses, acoustic distance, local presence, absolute index and camera alignment. Sensor conditioning and control run on monotonic time. Records use wall-clock timestamps. The UI never writes directly to MQTT.

The ESP32 owns the final output decision. A normally closed valve, a hardwired emergency cutout and a motor driver with independent disable are required. The separate overhead tank continues using its mechanical float valve.

