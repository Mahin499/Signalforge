"""Capture an image and hand-label a bucket bounding box with the OpenCV ROI tool."""

import argparse
from pathlib import Path
from uuid import uuid4

import cv2


def format_yolo_labels(boxes, width, height, class_id=0):
    """Convert pixel (x, y, w, h) boxes to normalized YOLO label lines."""
    return [
        f"{class_id} {(x + bw / 2) / width:.6f} {(y + bh / 2) / height:.6f} {bw / width:.6f} {bh / height:.6f}"
        for x, y, bw, bh in boxes
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="0", help="Camera index or video path")
    ap.add_argument("--output", type=Path, default=Path("dataset"))
    args = ap.parse_args()
    cam = cv2.VideoCapture(int(args.source) if args.source.isdigit() else args.source)
    for name in ("images", "labels"):
        (args.output / name).mkdir(parents=True, exist_ok=True)
    print(
        "Space freezes a frame. Draw each bucket box and press Enter. Esc ends selection. N saves a negative frame. Q exits."
    )
    try:
        while cam.isOpened():
            ok, frame = cam.read()
            if not ok:
                break
            cv2.imshow("AquaVision collection", frame)
            key = cv2.waitKey(40) & 255
            if key == ord("q"):
                break
            if key not in (32, ord("n")):
                continue
            boxes = (
                []
                if key == ord("n")
                else cv2.selectROIs("Label buckets", frame, False, False)
            )
            if key == 32 and not len(boxes):
                continue
            h, w = frame.shape[:2]
            labels = format_yolo_labels(boxes, w, h)
            name = uuid4().hex
            if not cv2.imwrite(str(args.output / "images" / (name + ".jpg")), frame):
                raise OSError("Image save failed")
            (args.output / "labels" / (name + ".txt")).write_text(
                "\n".join(labels), encoding="utf-8"
            )
    finally:
        cam.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
