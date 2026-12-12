import math
import time
import uuid
from pathlib import Path
from threading import Event, Lock, Thread

import cv2

from vision.detect import Detector


def upload_source(file):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png", ".mp4", ".avi", ".mov"}:
        raise ValueError("Select a JPG, PNG, MP4, AVI or MOV file")
    directory = Path("data/uploads")
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / (uuid.uuid4().hex + suffix)
    file.save(dest)
    return dest


class Camera:
    def __init__(self, source, config):
        self.lock = Lock()
        self.config = config
        self.stop = Event()
        self.switch(source)

    def configure(self, c):
        with self.lock:
            self.config = c

    def close(self):
        self.stop.set()
        thread = getattr(self, "thread", None)
        if thread:
            thread.join(timeout=2)
        with self.lock:
            self.last = 0
            self.jpg = None

    def switch(self, source):
        self.close()
        self.stop = Event()
        with self.lock:
            self.label = (
                "USB camera " + str(source)
                if isinstance(source, int)
                else (
                    "Uploaded "
                    + (
                        "image"
                        if source.suffix.lower() in (".jpg", ".png", ".jpeg")
                        else "video"
                    )
                    if isinstance(source, Path)
                    else "ESP32-CAM stream"
                )
            )
            self.jpg = None
            self.last = self.fps = 0.0
            self.items = []
        self.thread = Thread(target=self.run, args=(source, self.stop), daemon=True)
        self.thread.start()

    def observation(self):
        with self.lock:
            online = self.jpg is not None and time.monotonic() - self.last < 1.5
            items = self.items if online else []
            return dict(
                online=online,
                source=self.label,
                fps=round(self.fps, 1) if online else None,
                seen=bool(items) if online else None,
                error=min((i["error"] for i in items), default=None),
                tracks=[i["id"] for i in items],
            )

    def run(self, source, stop):
        cap = None
        detector = Detector()
        last = 0
        still = isinstance(source, Path) and source.suffix.lower() in (
            ".jpg",
            ".png",
            ".jpeg",
        )
        fixed = cv2.imread(str(source)) if still else None
        delay = 0.1
        try:
            while not stop.is_set():
                if still:
                    frame = fixed.copy() if fixed is not None else None
                else:
                    if cap is None:
                        if isinstance(source, int):
                            cap = cv2.VideoCapture(source)
                            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                        else:
                            cap = cv2.VideoCapture(
                                str(source),
                                cv2.CAP_FFMPEG,
                                [
                                    cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                                    1800,
                                    cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                                    1500,
                                ],
                            )
                        if isinstance(source, Path):
                            fps = cap.get(cv2.CAP_PROP_FPS)
                            delay = 1 / max(
                                1.0,
                                min(
                                    12.0,
                                    fps if math.isfinite(fps) and fps > 0 else 10.0,
                                ),
                            )
                    ok, frame = cap.read()
                    if not ok:
                        frame = None
                if frame is None:
                    with self.lock:
                        if stop.is_set():
                            return
                        self.last = 0
                        self.jpg = None
                    if isinstance(source, Path):
                        return
                    if cap:
                        cap.release()
                        cap = None
                    stop.wait(0.7)
                    continue
                h, w = frame.shape[:2]
                if w > 640:
                    frame = cv2.resize(
                        frame, (640, round(h * 640 / w)), interpolation=cv2.INTER_AREA
                    )
                with self.lock:
                    cfg = self.config
                items = detector.detect(frame, cfg)
                ok, jpg = cv2.imencode(
                    ".jpg",
                    detector.annotate(frame, items, cfg),
                    [cv2.IMWRITE_JPEG_QUALITY, 75],
                )
                now = time.monotonic()
                with self.lock:
                    if stop.is_set():
                        return
                    self.items = items
                    self.jpg = jpg.tobytes() if ok else None
                    self.last = now
                    self.fps = 1 / (now - last) if last else 0
                last = now
                stop.wait(delay)
        finally:
            if cap:
                cap.release()

    def stream(self):
        stop = self.stop
        last = 0
        while not stop.is_set():
            with self.lock:
                frame, ts = self.jpg, self.last
            if frame and ts != last and time.monotonic() - ts < 1.5:
                last = ts
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            stop.wait(0.08)
