"""Offline optional evaluation using user-trained bucket weights."""

import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("weights", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    if not args.weights.is_file() or not args.image.is_file():
        parser.error("Supply a local custom model and image")
    from ultralytics import YOLO

    model = YOLO(str(args.weights))
    classes = [i for i, name in model.names.items() if name.lower() == "bucket"]
    if not classes:
        parser.error("The supplied model needs a trained bucket class")
    for result in model.predict(
        str(args.image), classes=classes, imgsz=640, device="cpu", stream=True
    ):
        print(result.to_json())


if __name__ == "__main__":
    main()
