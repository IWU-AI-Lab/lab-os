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
#
# [tool.uv.sources]
# torch = { index = "pytorch-cpu" }
# torchvision = { index = "pytorch-cpu" }
#
# [[tool.uv.index]]
# name = "pytorch-cpu"
# url = "https://download.pytorch.org/whl/cpu"
# explicit = true
# ///
"""How fast OmniVLA-edge is on this computer's processor, with its memory and the temperature
(issue #661). `measure_on_pi.sh` runs it on the car's Pi. It opens no camera and moves nothing: the
pictures are noise, because the time does not depend on what is in a picture."""

import argparse
import os
import time
from pathlib import Path
from statistics import median

import numpy as np
import torch
from omnivla_edge import CONTEXT, DrivingModel
from PIL import Image


def temperature() -> str:
    try:
        return f"{int(Path('/sys/class/thermal/thermal_zone0/temp').read_text()) / 1000:.0f} °C"
    except (OSError, ValueError):
        return "not known"


def megabytes(file: str, key: str) -> int:
    """A line of /proc/meminfo or /proc/self/status."""
    for line in Path(file).read_text().splitlines():
        if line.startswith(key + ":"):
            return int(line.split()[1]) // 1024
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--minutes", type=float, default=3)
    parser.add_argument("--threads", type=int, default=os.cpu_count())
    args = parser.parse_args()
    torch.set_num_threads(args.threads)
    print(f"Temperature before: {temperature()}", flush=True)
    start = time.perf_counter()
    model = DrivingModel("cpu")
    print(f"Start of the model: {time.perf_counter() - start:.1f} s (with a download: longer)")
    start = time.perf_counter()
    model.goal("chair")
    print(f"A new goal: {time.perf_counter() - start:.2f} s", flush=True)
    noise = np.random.default_rng(0).integers(0, 256, (CONTEXT, 480, 640, 3), dtype=np.uint8)
    pictures = [Image.fromarray(p) for p in noise]
    model.path(pictures)  # the first one is slower
    seconds, end = [], time.monotonic() + args.minutes * 60
    while time.monotonic() < end:
        start = time.perf_counter()
        model.path(pictures)
        seconds.append(time.perf_counter() - start)
    tenth = max(1, len(seconds) // 10)
    print(f"One picture: {median(seconds):.2f} s (slowest {max(seconds):.2f} s)")
    print(
        f"At the start {median(seconds[:tenth]):.2f} s, at the end {median(seconds[-tenth:]):.2f} s"
    )
    print(f"Memory of the model: {megabytes('/proc/self/status', 'VmHWM')} MB at most")
    print(f"Memory still free: {megabytes('/proc/meminfo', 'MemAvailable')} MB")
    print(f"Temperature after: {temperature()}")


if __name__ == "__main__":
    main()
