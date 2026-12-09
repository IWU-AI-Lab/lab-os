"""Find an object by its colour in a camera's picture: the second way of `find_object` (issue #692),
when the object detector doesn't find a thing whose name has a colour ("blue cube").

`patches` gives each patch of one colour, the largest first. `Patch.on_table` measures a patch on
the table (with the camera's table map), so that a pen or a robot's part does not pass for a cube.
The colours and the cubes' size are in config/colours.yaml. Until issue #692 this was a part of
"hand me the cube" (lab_os.hub.arm_desk), which uses `find_object` now.
"""

import io
import math
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from lab_os import config
from lab_os.tools.table_map import TableMap

FILE = "colours.yaml"
BLOCK = 2  # the search looks at blocks of 2 × 2 pixels of a 640-wide picture
WIDTH = 640
# How long a cube's patch is on the table, in cube sides. Only its top can have the colour; a cube
# with its edge to the camera shows more (its patch is longer); the arm can hide a part.
CUBE_LONG = (0.75, 2.1)
CUBE_SHORT = 0.6  # at least
CUBE_RATIO = 2.0  # long : short, at most (a pen's is more, also when the arm hides half)


@dataclass(frozen=True)
class Colour:
    name: str
    hue_deg: tuple[float, float]
    min_saturation: float = 0.35
    min_value: float = 0.2

    def of(self, hsv: np.ndarray) -> np.ndarray:
        """Which pixels have this colour (`hsv`: … × 3, each 0-1)."""
        hue, sat, val = hsv[..., 0] * 360, hsv[..., 1], hsv[..., 2]
        lo, hi = self.hue_deg
        in_hue = (hue >= lo) & (hue <= hi) if lo <= hi else (hue >= lo) | (hue <= hi)
        return in_hue & (sat >= self.min_saturation) & (val >= self.min_value)


@dataclass(frozen=True)
class Colours:
    colours: dict[str, Colour]
    cube_cm: float
    min_area_px: int

    def named(self, name: str) -> Colour | None:
        """The colour that a name starts with ("blue cube" → blue), or None."""
        return self.colours.get(name.split(" ")[0].lower())


def load(file: Path | None = None) -> Colours:
    raw = config.parse_yaml((file or config.shared_path(FILE)).read_text())
    sat, val = float(raw.get("min_saturation", 0.35)), float(raw.get("min_value", 0.2))
    return Colours(
        colours={
            name: Colour(name, tuple(float(h) for h in c["hue_deg"]), sat, val)
            for name, c in raw["colours"].items()
        },
        cube_cm=float(raw["cube_cm"]),
        min_area_px=int(raw.get("min_area_px", 150)),
    )


@dataclass(frozen=True)
class OnTable:
    """A patch measured on the table (cm): its middle, and its sides."""

    x: float
    y: float
    long_cm: float
    short_cm: float


@dataclass(frozen=True)
class Patch:
    """One patch of a colour in a picture."""

    px: np.ndarray  # the middle of each of its blocks: n × 2 (x, y)
    block_px: float  # a block's side
    width_px: int  # the picture's

    @property
    def box(self) -> dict[str, float]:
        (x1, y1), (x2, y2) = self.px.min(0), self.px.max(0)
        b = self.block_px
        return {
            "x": float(x1 - b / 2),
            "y": float(y1 - b / 2),
            "w": float(x2 - x1 + b),
            "h": float(y2 - y1 + b),
        }

    def on_table(self, m: TableMap, height_cm: float = 0.0) -> OnTable | None:
        """The patch's place and size, when it lies `height_cm` above the table. None: a part of it
        is above the horizon."""
        b = self.block_px / 2
        corners = self.px.mean(0) + [[-b, -b], [b, b]]
        try:
            at = m.places(self.px, self.width_px, height_cm)
            block = float(
                np.hypot(*np.diff(m.places(corners, self.width_px, height_cm), axis=0)[0])
            )
        except ValueError:
            return None
        a = np.radians(np.arange(0, 90, 5))
        along = np.outer(at[:, 0], np.cos(a)) + np.outer(at[:, 1], np.sin(a))
        across = np.outer(at[:, 1], np.cos(a)) - np.outer(at[:, 0], np.sin(a))
        sides = np.stack([np.ptp(along, 0), np.ptp(across, 0)]) + block / math.sqrt(2)
        k = int(np.argmin(sides[0] * sides[1]))  # the smallest rectangle around it
        mid = [(v[:, k].min() + v[:, k].max()) / 2 for v in (along, across)]
        c, s = np.cos(a[k]), np.sin(a[k])
        return OnTable(
            float(mid[0] * c - mid[1] * s),
            float(mid[0] * s + mid[1] * c),
            float(sides[:, k].max()),
            float(sides[:, k].min()),
        )


def is_cube(on: OnTable, cube_cm: float) -> bool:
    """The patch's size on the table fits a cube."""
    lo, hi = CUBE_LONG
    return (
        lo <= on.long_cm / cube_cm <= hi
        and on.short_cm / cube_cm >= CUBE_SHORT
        and on.long_cm / on.short_cm <= CUBE_RATIO
    )


def read_hsv(jpeg: bytes) -> np.ndarray:
    """The picture's hue, saturation and brightness (rows × columns × 3, each 0-1)."""
    from PIL import Image

    img = Image.open(io.BytesIO(jpeg)).convert("RGB").convert("HSV")
    return np.asarray(img, dtype=np.float32) / 255.0


def patches(hsv: np.ndarray, colour: Colour, min_area_px: int) -> list[Patch]:
    """Each patch of the colour that is big enough, the largest first."""
    h, w = hsv.shape[:2]
    size = max(1, round(BLOCK * w / WIDTH))
    rows, cols = h // size, w // size
    on = colour.of(hsv[: rows * size, : cols * size])
    on = on.reshape(rows, size, cols, size).mean(axis=(1, 3)) > 0.5
    least = min_area_px * (w / WIDTH) ** 2 / size**2
    found = [p for p in _connected(on) if len(p) >= least]
    found.sort(key=len, reverse=True)
    return [Patch((np.array(p)[:, ::-1] + 0.5) * size, float(size), w) for p in found]


def _connected(on: np.ndarray) -> list[list[tuple[int, int]]]:
    """The connected parts of a mask: (row, column) of each block."""
    todo = {(int(r), int(c)) for r, c in zip(*np.nonzero(on), strict=True)}
    out = []
    while todo:
        first = todo.pop()
        part, edge = [first], deque([first])
        while edge:
            r, c = edge.popleft()
            for near in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                if near in todo:
                    todo.remove(near)
                    part.append(near)
                    edge.append(near)
        out.append(part)
    return out
