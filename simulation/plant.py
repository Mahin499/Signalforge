import math

from backend.control import Sample


class Plant:
    def __init__(self):
        self.supply = True
        self.present = [True] * 3
        self.levels = [0.0] * 3
        self.position = 0.0
        self.pulses = 0.0
        self.time = 0.0
        self.faults = set()

    def read(self, dt, ctrl, c):
        self.time += dt
        fault = self.faults
        moving = ctrl.move is not None and abs(ctrl.move - self.position) > 0.001
        if moving and "obstruction" not in fault:
            self.position += math.copysign(
                min(dt * 0.7, abs(ctrl.move - self.position)), ctrl.move - self.position
            )
        slot = (
            round(self.position)
            if abs(round(self.position) - self.position) < 0.001
            else None
        )
        present = self.present[slot] if slot is not None else False
        valve = ctrl.valve and present and not moving
        flow = (
            (6.3 + 0.24 * math.sin(self.time))
            if ((valve and self.supply and "no_flow" not in fault) or "leak" in fault)
            else 0
        )
        litres = dt * flow / 60
        self.pulses += litres * c.pulses_per_litre
        if present:
            self.levels[slot] = min(100, self.levels[slot] + litres / 3 * 100)
        distance = (
            c.empty_cm - (c.empty_cm - c.full_cm) * self.levels[slot] / 100
            if present
            else None
        )
        pressure = (
            186 + 3 * math.sin(self.time * 0.72) + 1.2 * math.sin(self.time * 2.6)
            if self.supply
            else 0.0
        )
        return Sample(
            pressure=None if "pressure" in fault else pressure,
            distance=None if "ultrasonic" in fault else distance,
            pulses=int(self.pulses),
            slot=slot,
            present=present,
            seen=present,
            error=0.25 if "alignment" in fault else (0.008 if present else None),
            camera="camera" not in fault,
            connected="connection" not in fault,
            moving=moving,
            valve=valve,
            obstruction="obstruction" in fault,
        )
