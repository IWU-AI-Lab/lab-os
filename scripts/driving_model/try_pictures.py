# /// script
# requires-python = "==3.12.*"
# dependencies = [
#     "clip-anytorch==2.6.0",
#     "efficientnet-pytorch==0.7.1",
#     "numpy",
#     "pillow",
#     "setuptools<81",
#     "torch==2.9.1",
#     "torchvision==0.24.1",
# ]
# ///
"""Test OmniVLA-edge on pictures of a low robot camera indoors (issue #661,
docs/dev/driving-model.md). For each picture and goal: does the path go to the object?

    uv run --script scripts/driving_model/try_pictures.py ~/tum

The folder has two sets of the TUM RGB-D dataset (CC BY 4.0), each unpacked:
https://cvg.cit.tum.de/rgbd/dataset/freiburg2/rgbd_dataset_freiburg2_pioneer_360.tgz and
.../rgbd_dataset_freiburg2_pioneer_slam.tgz (2.3 GB)."""

import argparse
import math
import time
from pathlib import Path
from statistics import median

from omnivla_edge import CONTEXT, DrivingModel
from PIL import Image, ImageOps

FOCAL = 520 / 640  # the dataset's camera, in picture widths
STEP = 10  # pictures between two of the model's pictures: 1/3 s at 30 a second
SIDE_DEG = 8.0  # an object further to the side than this needs a path to that side
NEAR_DEG = 15.0  # the path's end may miss the object's direction by this much

# (set, picture, the goal, the object's place from the left edge (0 to 1), by eye)
CASES = [
    ("360", 0, "blue pole", 0.29),
    ("360", 0, "fire extinguisher", 0.78),
    ("360", 180, "desk", 0.14),
    ("360", 180, "chair", 0.60),
    ("360", 240, "chair", 0.52),
    ("360", 240, "plant", 0.81),
    ("360", 360, "desk", 0.36),
    ("360", 360, "chair", 0.91),
    ("360", 540, "fire extinguisher", 0.31),
    ("360", 540, "blue pole", 0.63),
    ("360", 600, "fire extinguisher", 0.36),
    ("360", 600, "blue pole", 0.70),
    ("360", 720, "chair", 0.36),
    ("360", 720, "desk", 0.83),
    ("360", 780, "fire extinguisher", 0.41),
    ("360", 780, "chair", 0.87),
    ("slam", 880, "door", 0.21),
    ("slam", 880, "teddy bear", 0.91),
    ("slam", 1520, "door", 0.23),
    ("slam", 1520, "fire extinguisher", 0.66),
    ("slam", 2000, "teddy bear", 0.77),
    ("slam", 2160, "plant", 0.83),
    ("slam", 2320, "fire extinguisher", 0.53),
    ("slam", 2320, "door", 0.75),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--device", default="", help="cuda or cpu")
    parser.add_argument("--moving", action="store_true", help="also give the 5 pictures before")
    args = parser.parse_args()
    model = DrivingModel(args.device)
    rows, seconds = [], []
    print("set   picture  goal                mirrored  object  path   length  right")
    for name, number, goal, x in CASES:
        folder = args.folder / f"rgbd_dataset_freiburg2_pioneer_{name}/rgb"
        files = sorted(folder.glob("*.png"))
        before = range(CONTEXT - 1, -1, -1) if args.moving else (0,)
        pictures = [Image.open(files[max(0, number - STEP * n)]).convert("RGB") for n in before]
        model.goal(goal)
        for mirrored in (False, True):  # a mirrored picture needs the mirrored path
            seen = [ImageOps.mirror(p) for p in pictures] if mirrored else pictures
            start = time.perf_counter()
            path = model.path(seen)
            seconds.append(time.perf_counter() - start)
            deg = math.degrees(math.atan((x - 0.5) / FOCAL)) * (-1 if mirrored else 1)
            side = abs(deg) <= SIDE_DEG or path.right_deg * deg > 0
            right = side and abs(path.right_deg - deg) <= NEAR_DEG
            rows.append((goal, deg, path.right_deg, side, right, mirrored))
            print(
                f"{name:5} {number:7}  {goal:18}  {'yes' if mirrored else 'no':8}"
                f"  {deg:+5.0f}°  {path.right_deg:+4.0f}°  {path.length_m:4.2f} m"
                f"  {'yes' if right else 'no'}"
            )
    sides = [r for r in rows if abs(r[1]) > SIDE_DEG]
    bias = sum(r[2] for r in rows) / len(rows)
    print(f"\nright: {sum(r[4] for r in rows)} of {len(rows)}")
    straight = sum(abs(r[1]) <= SIDE_DEG for r in rows)
    print(f"right, when the path is always straight: {straight} of {len(rows)}")
    print(f"to the correct side: {sum(r[3] for r in sides)} of {len(sides)}")
    print(f"median error: {median(abs(r[2] - r[1]) for r in rows):.0f}°")
    print(f"median error of always straight: {median(abs(r[1]) for r in rows):.0f}°")
    print(f"mean direction (0 is fair, each picture is there mirrored too): {bias:+.1f}°")
    first, *rest = seconds
    print(f"one answer on {model.device}: {median(rest) * 1000:.0f} ms (first {first:.1f} s)")


if __name__ == "__main__":
    main()
