"""Find any object by its name in a camera's picture (issue #568, stage 3 of the AI arm control).

The brain's object detector (YOLOE, `lab_os.object_labels`) finds the objects that the words in
config/labels.yaml name. `find_object(label)` keeps the matches for the label and gives each one's
place in the picture (pixels) and, for a camera with a table map (`lab_os.tools.table_map`), its
place on the table in cm from the arm's base. A camera with no table map gives picture places
only, and says so. Nothing here names a robot: the robot tools (an arm's, the Raspbot's) take the
picture and call `look`.

The place on the table: the box's lower edge is where the object touches the table (nearest the
camera). The middle is half the object's depth further from the camera. The depth is the smaller
of its width on the table and the table distance from the box's lower edge to its upper edge (a
tall object's upper edge is far beyond it; a flat object's is its far edge). So a cube, a cup and
a pen that lies across the camera's view come out right; a long thing that points at the camera
is longer than that.

The wrist camera (issue #691) looks down from near the object, and turns with the gripper, so the
box's lower edge is not where the object touches the table. Its box's middle is the object's middle,
half its size above the table.
"""

import io
import math
import re

from lab_os.object_labels import BUILD
from lab_os.tools.table_map import TableMap

MAX_LABEL_CHARS = 60
MAX_FOUND = 10  # matches in one answer, the surest first
NEAR_PX = 10  # a point this many pixels further up the picture, for the direction away
_ARTICLES = ("a", "an", "the", "some")


class NotFound(Exception):
    """The label can't be looked for (no word for it, no model). The message says why."""


def _words(text: str) -> list[str]:
    out = re.sub(r"[^a-z0-9 ]+", " ", text.lower()).split()
    while out and out[0] in _ARTICLES:
        out = out[1:]
    return out


def _singular(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def matching_words(label: str, names: list[str]) -> list[str]:
    """The detector's words that `label` names: the same word ("cup"), or each word that has all
    of the label's words in it ("cube" → "blue cube", "red cube", ...). Plurals count too."""
    want = [_singular(w) for w in _words(label)]
    if not want:
        return []
    exact = [n for n in names if [_singular(w) for w in _words(n)] == want]
    if exact:
        return exact
    return [n for n in names if set(want) <= {_singular(w) for w in _words(n)}]


def check_label(label) -> str:
    """The label as given, or NotFound with why it can't be used."""
    if not isinstance(label, str) or not _words(label):
        raise NotFound("give the object's name, for example 'cup' or 'blue cube'")
    if len(label) > MAX_LABEL_CHARS:
        raise NotFound(f"the name is longer than {MAX_LABEL_CHARS} characters")
    return label.strip()


def _picture_size(jpeg: bytes) -> tuple[int, int]:
    from PIL import Image

    with Image.open(io.BytesIO(jpeg)) as img:
        return img.size


def table_place(box_px: dict, m: TableMap, width_px: int) -> dict | None:
    """Where an object with this box (pixels of a picture `width_px` wide) stands on the table:
    {"x", "y"} (its middle), "near_edge" and "width_cm". None: its lower edge is not on the
    table (above the horizon)."""
    x1, y1 = box_px["x"], box_px["y"]
    x2, y2 = x1 + box_px["w"], y1 + box_px["h"]
    cx = (x1 + x2) / 2
    if m.camera_cm is not None:
        return _place_from_above((x1, y1, x2, y2), m, width_px)
    try:
        nx, ny = m.to_table(cx, y2, width_px)
        lx, ly = m.to_table(x1, y2, width_px)
        rx, ry = m.to_table(x2, y2, width_px)
        ax, ay = m.to_table(cx, y2 - NEAR_PX, width_px)  # the direction away from the camera
    except ValueError:
        return None
    width = float(math.hypot(rx - lx, ry - ly))
    try:
        fx, fy = m.to_table(cx, y1, width_px)
        depth = math.hypot(fx - nx, fy - ny)
    except ValueError:  # the upper edge is above the horizon: a tall object
        depth = math.inf
    d = math.hypot(ax - nx, ay - ny) or 1.0
    half = min(width, depth) / 2
    return {
        "x": round(float(nx + (ax - nx) / d * half), 1),  # plain numbers, never numpy's
        "y": round(float(ny + (ay - ny) / d * half), 1),
        "near_edge": {"x": round(float(nx), 1), "y": round(float(ny), 1)},
        "width_cm": round(width, 1),
    }


def _place_from_above(box: tuple, m: TableMap, width_px: int) -> dict | None:
    """`table_place` for the wrist camera's picture."""
    x1, y1, x2, y2 = box
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    try:
        mid = m.to_table(cx, cy, width_px)
        across = math.dist(m.to_table(x1, cy, width_px), m.to_table(x2, cy, width_px))
        along = math.dist(m.to_table(cx, y1, width_px), m.to_table(cx, y2, width_px))
    except ValueError:
        return None
    size = min(across, along)  # as if it lay on the table; it is nearer to the camera
    size /= 1 + size / 2 / m.camera_cm[2]
    x, y = m.raised(*mid, size / 2)
    fx, fy = m.camera_cm[0] - x, m.camera_cm[1] - y
    d = math.hypot(fx, fy) or 1.0
    edge = min(size / 2, d)
    return {
        "x": round(float(x), 1),
        "y": round(float(y), 1),
        "near_edge": {
            "x": round(float(x + fx / d * edge), 1),
            "y": round(float(y + fy / d * edge), 1),
        },
        "width_cm": round(float(size), 1),
    }


def words_for(detector, label: str) -> list[str]:
    """The detector's words that `label` names, or NotFound with every word it has."""
    words = matching_words(check_label(label), list(detector.names))
    if not words:
        raise NotFound(
            f"the object detector has no word for {label!r}. Its words: "
            f"{', '.join(detector.names)}. To add one, put it in config/labels.yaml and run "
            f"`{BUILD}`."
        )
    return words


def look(detector, jpeg: bytes, label: str, camera: str, m: TableMap | None) -> dict:
    """Find `label` in the picture `jpeg` of `camera` with `detector` (`Detector`: its `names`
    and `detect`). `m`: the camera's table map, or None. Blocking (~75 ms): run it in a thread."""
    label = check_label(label)
    words = words_for(detector, label)
    w, h = _picture_size(jpeg)
    hits = [d for d in detector.detect(jpeg) if d["name"] in words]
    hits.sort(key=lambda d: d["score"], reverse=True)
    found = []
    for d in hits[:MAX_FOUND]:
        b = d["box"]
        box = {"x": b["x"] * w, "y": b["y"] * h, "w": b["w"] * w, "h": b["h"] * h}
        one = {
            "name": d["name"],
            "score": d["score"],
            "picture_px": {
                "x": round(box["x"] + box["w"] / 2),
                "y": round(box["y"] + box["h"] / 2),
            },
            "box_px": {k: round(v) for k, v in box.items()},
        }
        if m is not None:
            place = table_place(box, m, w)
            if place is None:
                one["table_cm"] = None
                one["note"] = "its lower edge is above the table in the picture"
            else:
                one["table_cm"] = {"x": place["x"], "y": place["y"]}
                one["near_edge_cm"] = place["near_edge"]
                one["width_cm"] = place["width_cm"]
        found.append(one)
    out = {
        "label": label,
        "camera": camera,
        "words": words,
        "width_px": w,
        "height_px": h,
        "count": len(found),
        "found": found,
    }
    if m is None:
        out["table"] = (
            f"none: {camera} has no table map, so only the places in the picture (pixels)"
        )
    else:
        out["table"] = (
            "table_cm: the object's middle on the table, cm from the arm's base (x forward, y "
            "left), from the camera's table map; near_edge_cm: where it touches the table "
            "nearest the camera"
        )
    if not found:
        out["message"] = f"no {label} in {camera}'s picture"
    return out
