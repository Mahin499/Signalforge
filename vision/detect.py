from math import hypot

import cv2
import numpy as np


class Detector:
    """Opening detector for calibrated, unobstructed buckets under controlled lighting."""

    def __init__(self):
        self.tracks = {}
        self.next_id = 1

    def detect(self, frame, c):
        h, w = frame.shape[:2]
        x0, y0 = int(c.roi_x * w), int(c.roi_y * h)
        roi = frame[
            y0 : min(h, round((c.roi_y + c.roi_h) * h)),
            x0 : min(w, round((c.roi_x + c.roi_w) * w)),
        ]
        if not roi.size:
            return []
        smooth = cv2.GaussianBlur(roi, (5, 5), 0)
        edges = cv2.Canny(cv2.cvtColor(smooth, cv2.COLOR_BGR2GRAY), 40, 120)
        hsv = cv2.cvtColor(smooth, cv2.COLOR_BGR2HSV)
        # Saturation helps coloured rims. Luminance edges also preserve neutral rims.
        colour = cv2.inRange(hsv, np.array([0, 65, 35]), np.array([179, 255, 255]))
        edges |= cv2.morphologyEx(colour, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
        contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        candidates = []
        for curve in contours:
            if len(curve) < 12:
                continue
            area = cv2.contourArea(curve)
            if not 0.003 * w * h < area < 0.65 * w * h:
                continue
            (cx, cy), (a, b), _ = cv2.fitEllipse(curve)
            x, y, bw, bh = cv2.boundingRect(curve)
            if (
                min(a, b) < 8
                or not 0.26 < bh / bw < 1.3
                or not 0.80 < area / (np.pi * a * b / 4) < 1.15
            ):
                continue
            if area / (bw * bh) < 0.59 or area / (bw * bh) > 0.88:
                continue
            candidates.append((area, (cx + x0, cy + y0), (x + x0, y + y0, bw, bh)))
        detections = []
        used = set()
        for _, center, box in sorted(candidates, reverse=True):
            if any(
                hypot(center[0] - d["x"], center[1] - d["y"]) < 0.35 * box[2]
                for d in detections
            ):
                continue
            matches = [
                (hypot(center[0] - px, center[1] - py), i)
                for i, (px, py, miss) in self.tracks.items()
                if i not in used
            ]
            gap, tid = min(matches, default=(float("inf"), 0))
            if gap > 0.10 * w:
                tid = self.next_id
                self.next_id += 1
            self.tracks[tid] = (*center, 0)
            used.add(tid)
            err = hypot(center[0] - c.tap_x * w, center[1] - c.tap_y * h) / w
            detections.append(
                dict(id=tid, x=center[0], y=center[1], box=box, error=err)
            )
        for i in list(self.tracks):
            if i not in used:
                px, py, miss = self.tracks[i]
                if miss >= 4:
                    del self.tracks[i]
                else:
                    self.tracks[i] = (px, py, miss + 1)
        return detections

    def annotate(self, frame, items, c):
        h, w = frame.shape[:2]
        pos = (round(c.tap_x * w), round(c.tap_y * h))
        cv2.rectangle(
            frame,
            (int(c.roi_x * w), int(c.roi_y * h)),
            (int((c.roi_x + c.roi_w) * w), int((c.roi_y + c.roi_h) * h)),
            (150, 145, 90),
            1,
        )
        cv2.circle(frame, pos, int(c.tolerance * w), (255, 195, 30), 2)
        cv2.drawMarker(frame, pos, (255, 195, 30), cv2.MARKER_CROSS, 18, 2)
        for item in items:
            x, y, bw, bh = item["box"]
            color = (110, 225, 120) if item["error"] <= c.tolerance else (40, 155, 255)
            cv2.rectangle(frame, (x, y), (x + bw, y + bh), color, 2)
            cv2.circle(frame, (round(item["x"]), round(item["y"])), 3, color, -1)
            cv2.putText(
                frame,
                f"Bucket {item['id']}",
                (x, max(15, y - 6)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                color,
                1,
                cv2.LINE_AA,
            )
        return frame
