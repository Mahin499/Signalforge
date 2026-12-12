import subprocess
import sys
import time

import cv2
import numpy as np
import pytest

from backend.config import Config
from dataset.collect import format_yolo_labels
from vision.capture import Camera
from vision.detect import Detector


def opening(x=160, nested=False):
    f = np.zeros((240, 320, 3), np.uint8)
    cv2.ellipse(f, (x, 120), (52, 23), 0, 0, 360, (255, 180, 30), 3)
    if nested:
        cv2.ellipse(f, (x, 120), (42, 18), 0, 0, 360, (255, 180, 30), 2)
    return f


def test_opening_track_and_removal():
    d = Detector()
    first = d.detect(opening(nested=True), Config())
    assert len(first) == 1 and first[0]["error"] < 0.01
    next_frame = d.detect(opening(168), Config())
    assert next_frame[0]["id"] == first[0]["id"]
    assert not d.detect(np.zeros((240, 320, 3), np.uint8), Config())
    assert not d.detect(opening(), Config().updated({"roi_w": 0.25, "tap_x": 0.15}))


def test_multiple_buckets_distinct_ids_and_annotation():
    d = Detector()
    f = np.zeros((240, 640, 3), np.uint8)
    cv2.ellipse(f, (160, 120), (52, 23), 0, 0, 360, (255, 180, 30), 3)
    cv2.ellipse(f, (460, 120), (52, 23), 0, 0, 360, (255, 180, 30), 3)
    cfg = Config()
    items = d.detect(f, cfg)
    assert len(items) == 2
    assert len({item["id"] for item in items}) == 2
    annotated = d.annotate(f.copy(), items, cfg)
    assert annotated.shape == f.shape


def test_image_and_disconnect(tmp_path):
    img = tmp_path / "frame.png"
    cv2.imwrite(str(img), opening())
    c = Camera(img, Config())
    try:
        for _ in range(50):
            if c.observation()["online"]:
                break
            time.sleep(0.04)
        assert c.observation()["seen"] and c.observation()["source"] == "Uploaded image"
        assert next(c.stream()).startswith(b"--frame")
    finally:
        c.close()
    assert not c.observation()["online"] and c.observation()["error"] is None


def test_video_playback_and_eof_disconnect(tmp_path):
    video = tmp_path / "clip.avi"
    writer = cv2.VideoWriter(
        str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (320, 240)
    )
    assert writer.isOpened()
    for x in (156, 160, 164):
        writer.write(opening(x))
    writer.release()

    c = Camera(video, Config())
    try:
        for _ in range(60):
            if c.observation()["online"]:
                break
            time.sleep(0.03)
        obs = c.observation()
        assert obs["online"] and obs["source"] == "Uploaded video"
        assert obs["seen"] is True and obs["tracks"]
        for _ in range(80):
            if not c.observation()["online"]:
                break
            time.sleep(0.05)
        assert not c.observation()["online"]
    finally:
        c.close()


def test_dataset_labels_and_optional_evaluator_cli(tmp_path):
    lines = format_yolo_labels([(64, 48, 128, 96)], width=320, height=240)
    assert lines == ["0 0.400000 0.400000 0.400000 0.400000"]
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "models.evaluate",
            str(tmp_path / "missing.pt"),
            str(tmp_path / "missing.jpg"),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    assert "Supply a local custom model and image" in proc.stderr


@pytest.mark.parametrize(
    "updates",
    [
        {"median_window": 2},
        {"pulses_per_litre": 0},
        {"full_cm": 15},
        {"empty_cm": 29},
        {"hysteresis_kpa": 50},
        {"roi_x": 1},
        {"roi_x": 0.6, "roi_w": 0.5},
        {"tap_x": 0.01},
        {"camera_url": "ftp://192.168.1.80/stream"},
        {"camera_url": "http://user:pass@192.168.1.80/stream"},
        {"threshold_kpa": float("nan")},
        {"max_fill_s": False},
        {"unknown_setting": 1},
    ],
)
def test_calibration_validation(updates):
    with pytest.raises(ValueError):
        Config().updated(updates)
