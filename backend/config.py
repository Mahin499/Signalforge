import math
from dataclasses import asdict, dataclass, replace
from urllib.parse import urlparse


@dataclass(frozen=True)
class Config:
    empty_cm: float = 62
    full_cm: float = 30
    minimum_cm: float = 25
    maximum_level: float = 100
    litres_per_cm: float = 0
    median_window: int = 3
    outlier_cm: float = 6
    interval_ms: int = 200
    pressure_gain: float = 1
    pressure_offset: float = 0
    threshold_kpa: float = 45
    hysteresis_kpa: float = 8
    pressure_window: int = 4
    debounce_s: float = 0.6
    pulses_per_litre: float = 450
    max_fill_s: float = 120
    motor_timeout_s: float = 8
    tap_x: float = 0.5
    tap_y: float = 0.5
    tolerance: float = 0.12
    roi_x: float = 0.05
    roi_y: float = 0.05
    roi_w: float = 0.90
    roi_h: float = 0.90
    mqtt_host: str = "127.0.0.1"
    mqtt_port: int = 1883
    camera_url: str = "http://192.168.1.80:81/stream"
    webcam_index: int = 0

    def updated(self, changes):
        if not isinstance(changes, dict) or changes.keys() - asdict(self).keys():
            raise ValueError("Unknown calibration field")
        for key, value in changes.items():
            original = getattr(self, key)
            if isinstance(original, str):
                if not isinstance(value, str) or not value.strip() or len(value) > 240:
                    raise ValueError(f"Invalid {key}")
            elif type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"Invalid {key}")
            elif (
                type(original) is int
                and key in INTEGER_FIELDS
                and type(value) is not int
            ):
                raise ValueError(f"{key} requires an integer")
        c = replace(self, **changes)
        for key, (low, high) in LIMITS.items():
            if not low <= getattr(c, key) <= high:
                raise ValueError(f"{key} must be between {low} and {high}")
        if (
            not c.minimum_cm < c.full_cm < c.empty_cm
            or c.hysteresis_kpa >= c.threshold_kpa
        ):
            raise ValueError("Check distance ordering and pressure hysteresis")
        if c.median_window % 2 == 0:
            raise ValueError("Median window must be odd")
        if c.roi_x + c.roi_w > 1.000001 or c.roi_y + c.roi_h > 1.000001:
            raise ValueError("ROI must fit the frame")
        if not (
            c.roi_x <= c.tap_x <= c.roi_x + c.roi_w
            and c.roi_y <= c.tap_y <= c.roi_y + c.roi_h
        ):
            raise ValueError("Tap must lie inside the ROI")
        url = urlparse(c.camera_url)
        if (
            url.scheme not in ("http", "https")
            or not url.hostname
            or url.username
            or url.password
        ):
            raise ValueError("Use an HTTP camera URL without credentials")
        return c


INTEGER_FIELDS = {
    "median_window",
    "interval_ms",
    "pressure_window",
    "mqtt_port",
    "webcam_index",
}
LIMITS = {
    "minimum_cm": (20, 100),
    "empty_cm": (25, 300),
    "full_cm": (21, 200),
    "maximum_level": (50, 100),
    "litres_per_cm": (0, 10),
    "median_window": (1, 11),
    "outlier_cm": (0.5, 50),
    "interval_ms": (100, 500),
    "pressure_gain": (0.01, 20),
    "pressure_offset": (-200, 200),
    "threshold_kpa": (5, 600),
    "hysteresis_kpa": (0.5, 100),
    "pressure_window": (1, 20),
    "debounce_s": (0.1, 5),
    "pulses_per_litre": (1, 20000),
    "max_fill_s": (3, 1800),
    "motor_timeout_s": (1, 60),
    "tap_x": (0, 1),
    "tap_y": (0, 1),
    "roi_x": (0, 0.95),
    "roi_y": (0, 0.95),
    "roi_w": (0.05, 1),
    "roi_h": (0.05, 1),
    "tolerance": (0.01, 0.4),
    "webcam_index": (0, 8),
    "mqtt_port": (1, 65535),
}
