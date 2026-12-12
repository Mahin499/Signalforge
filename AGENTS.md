# AquaVision project instructions

Use Python 3.11 and the npm lockfile. Run scripts/test.ps1 before handoff.
Keep the default mode simulated with simulation OFF by default until explicitly started. Tests must use in-memory plants, test databases and fake transports. Never connect automated tests to physical actuators or real SMS gateways.
Treat missing, stale and invalid readings as unavailable, and keep zero readings from inactive simulation visibly marked as inactive simulation values. Every actuator authorization must expire. Latch faults, stop both outputs and require operator acknowledgement.
Keep simulation, webcam and hardware provenance visible in telemetry and historical reports. Measure volume from flow pulses.
Maintain independent ESP32 interlocks, an electrically independent emergency cutout, and a normally closed water path.
Keep credentials (MQTT, Telegram, and optional SMS gateway) in the environment or an ignored local firmware secrets file.
Update IMPLEMENTATION_PLAN.md with verified results and issues. Bench commissioning uses a separate reservoir.

