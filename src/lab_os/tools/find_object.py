"""Find any object by its name in the cameras' pictures (issue #568, stage 3 of the AI arm control).

The brain's object detector (YOLOE, `lab_os.object_labels`) finds the objects that the words in
config/labels.yaml name. `look` keeps the matches for the label in one picture and gives each one's
place in the picture (pixels) and, for a camera with a table map (`lab_os.tools.table_map`), its
place on the table in cm from the arm's base. A camera with no table map gives picture places
only, and says so. Nothing here names a robot: the robot tools (an arm's, the Raspbot's) take the
picture.

**An arm looks with all its cameras at the same time** (`find`, issue #692):
- A thing that two cameras see at about the same place (`SAME_CM`) is one match, with both names.
- **The colour is the second way** (`lab_os.tools.colour_search`): in a picture where the detector
  finds nothing, the patches of the name's colour count, if their size on the table fits. The colour
  also checks the detector, which calls the blue cube "green cube" at times.
- A match on the arm itself, with the wrong colour or size, or cut off by the picture's edge (the
  other robots on the table stand there) is not a match: "ignored" says why. A match that the arm
  can't reach is in "out_of_reach", never in "found".

The place on the table: the box's lower edge is where the object touches the table (nearest the
camera). The middle is half the object's depth further from the camera. The depth is the smaller
of its width on the table and the table distance from the box's lower edge to its upper edge (a
tall object's upper edge is far beyond it; a flat object's is its far edge). So a cube, a cup and
a pen that lies across the camera's view come out right; a long thing that points at the camera
is longer than that. A cube's place comes from its colour patch, when it has one: that is exact to
about 0.5 cm, also when only the cube's top has the colour.

The wrist camera (issue #691) looks down from near the object, and turns with the gripper, so the
box's lower edge is not where the object touches the table. Its box's middle is the object's middle,
half its size above the table.
"""

import io
import math
import re
from dataclasses import dataclass, field

import numpy as np

from lab_os.object_labels import BUILD
from lab_os.tools import colour_search
from lab_os.tools.colour_search import Colours, Patch
from lab_os.tools.table_map import TableMap

MAX_LABEL_CHARS = 60
MAX_FOUND = 10  # matches in one answer, the surest first
NEAR_PX = 10  # a point this many pixels further up the picture, for the direction away
_ARTICLES = ("a", "an", "the", "some")
CUBE = "cube"
TOO_LARGE = "it is too large for a cube"
SAME_CM = 2.5  # two cameras' places this near are one thing (or within half its width)
# A colour patch is the cube's top, or its top and its sides: between their heights, in cube sides
# (at most 0.3 cm wrong for the stand camera in both cases)
PATCH_HEIGHT = 0.75
CUT_SIDES = 1.5  # a cut-off cube's patch is at most this many cube sides long
HIDDEN = 0.95  # the stand camera sees less than this part of a cube's side: the arm hides some
EDGE_PX = 3  # this near the picture's edge (640 wide): cut off
COLOUR_EDGE_PX = 10  # the same for a patch of colour (a robot's part in a corner)
ON_ARM_CM = 1.5  # this near the middle of the arm's links, as the camera sees them: on the arm
COLOUR_SHARE = 0.15  # of a box's pixels: it has that colour
DARK = 0.08  # 0-1: under this, a pixel's hue says nothing
JAWS = 0.6  # the wrist camera's jaws are below this part of its picture's height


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


# ---------- all cameras of an arm (issue #692) ----------


@dataclass(frozen=True)
class View:
    """One camera's picture, to look at."""

    camera: str
    jpeg: bytes
    map: TableMap | None  # of this picture


@dataclass(frozen=True)
class Reach:
    """What the arm reaches on the table, and where it is (for a match on the arm itself)."""

    cm: tuple[float, float] | None = None  # from the base: nearest, furthest
    pan_deg: tuple[float, float] = (-180.0, 180.0)
    links_cm: list[tuple[float, float, float]] = field(default_factory=list)

    def has(self, x: float, y: float) -> bool:
        if self.cm is None:
            return True
        lo, hi = self.cm
        low, high = self.pan_deg
        return lo <= math.hypot(x, y) <= hi and low <= math.degrees(math.atan2(y, x)) <= high

    def on_arm(self, x: float, y: float, m: TableMap) -> bool:
        """The camera that stands still sees the arm itself at this place of the table."""
        if m.stand_cm is None:
            return False
        c = np.array(m.stand_cm)
        seen = [
            (c + (np.array(p) - c) * c[2] / (c[2] - p[2]))[:2]
            for p in self.links_cm
            if p[2] < c[2] - 1
        ]
        return any(
            _off_line(np.array((x, y)), a, b) < ON_ARM_CM
            for a, b in zip(seen, seen[1:], strict=False)
        )


def _off_line(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    d = b - a
    t = float(np.clip((p - a) @ d / max(float(d @ d), 1e-9), 0, 1))
    return float(np.hypot(*(p - a - t * d)))


def _no_colour(name: str, colours: Colours) -> str:
    """ "blue cube" → "cube" """
    return name.split(" ", 1)[1] if colours.named(name) and " " in name else name


def _real_name(name: str, box: dict, hsv: np.ndarray, words: list[str], colours: Colours) -> str:
    """A detector's name with the colour that the box really has ("" : none of the colours)."""
    if colours.named(name) is None:
        return name
    x1, y1 = max(0, int(box["x"])), max(0, int(box["y"]))
    part = hsv[y1 : int(box["y"] + box["h"]) + 1, x1 : int(box["x"] + box["w"]) + 1].reshape(-1, 3)
    if not len(part):
        return ""
    bright = part * (1, 1, 0) + (0, 0, 1)  # only its hue and saturation: a cube can be in shadow
    bright[part[:, 2] < DARK] = 0
    share = {c.name: float(c.of(bright).mean()) for c in colours.colours.values()}
    best = max(share, key=share.get)
    if share[best] < COLOUR_SHARE:
        return ""
    real = f"{best} {_no_colour(name, colours)}"
    return real if real in words else ""


def _cut(px: np.ndarray, v: View, size: tuple[int, int], edge_px: float = EDGE_PX) -> bool:
    """One of these pixels is at the edge of what the camera saw."""
    w, h = size
    edge = edge_px * w / 640
    lens = v.map.lens if v.map is not None else None
    around = np.vstack([px + d for d in ((edge, 0), (-edge, 0), (0, edge), (0, -edge))])
    if lens is None:
        return bool((around < 0).any() or (around > (w, h)).any())
    return not lens.sees(around * lens.width_px / w).all()


def _box_px(box: dict) -> dict:
    return {
        "picture_px": {"x": round(box["x"] + box["w"] / 2), "y": round(box["y"] + box["h"] / 2)},
        "box_px": {k: round(v) for k, v in box.items()},
    }


def _sides(box: dict) -> np.ndarray:
    """The middles of a box's sides."""
    x, y, w, h = (box[k] for k in ("x", "y", "w", "h"))
    return np.array([(x, y + h / 2), (x + w, y + h / 2), (x + w / 2, y), (x + w / 2, y + h)])


def _in_box(p: Patch, box: dict) -> bool:
    """Most of the patch is in the box."""
    lo = np.array((box["x"], box["y"])) - p.block_px
    hi = lo + (box["w"], box["h"]) + np.array(2 * p.block_px)
    return bool(((p.px >= lo) & (p.px <= hi)).all(1).mean() > 0.5)


def _cube_from_patch(
    p: Patch, m: TableMap, cut: bool, sure: bool, colours: Colours
) -> tuple[dict, str]:
    """A cube's place from its colour patch, and why it is not a cube. `sure`: the detector says
    that it is a cube; a patch that doesn't fit then gives nothing (a piece of it in shadow)."""
    side = colours.cube_cm
    on = p.on_table(m, side * PATCH_HEIGHT)
    if on is None:
        return {}, "it is above the table"
    got = {
        "table_cm": {"x": round(on.x, 1), "y": round(on.y, 1)},
        "width_cm": round((on.long_cm + on.short_cm) / 2, 1),
    }
    size = f"{on.long_cm:.1f} × {on.short_cm:.1f} cm"
    most = side * (CUT_SIDES if cut else colour_search.CUBE_LONG[1])
    if m.stand_cm is not None and not sure:  # it sees the top, and the sides as far as it slants
        cx, cy, cz = m.stand_cm
        most = min(most, side * (1 + math.hypot(on.x - cx, on.y - cy) / cz))
    if on.long_cm > most:
        return got, f"{TOO_LARGE} ({size})"
    if not cut and not colour_search.is_cube(on, side):
        return ({}, "") if sure else (got, f"its size does not fit a cube ({size})")
    return got, ""


def _look_in(
    detector, v: View, words: list[str], reach: Reach, colours: Colours
) -> tuple[list[dict], list[dict]]:
    """One picture: (the matches, the things that are not one with "why")."""
    good: list[dict] = []
    bad: list[dict] = []
    hsv = colour_search.read_hsv(v.jpeg)
    size = (hsv.shape[1], hsv.shape[0])
    moves = v.map is not None and v.map.camera_cm is not None
    names = list(detector.names)
    kinds = {_no_colour(n, colours) for n in words}
    judged: list[dict] = []  # the detector's boxes with a colour patch

    def keep(one: dict, why: str) -> None:
        place = one.get("table_cm")
        if not why and place and v.map is not None and reach.on_arm(place["x"], place["y"], v.map):
            why = "it is on the robot arm"
        (bad if why else good).append(one | ({"why": why} if why else {}))

    def cube_patches(name: str) -> list[Patch]:
        return colour_search.patches(hsv, colours.named(name), colours.min_area_px)

    for d in sorted(detector.detect(v.jpeg), key=lambda d: d["score"], reverse=True):
        if _no_colour(d["name"], colours) not in kinds:
            continue
        b = d["box"]
        box = {"x": b["x"] * size[0], "y": b["y"] * size[1]}
        box |= {"w": b["w"] * size[0], "h": b["h"] * size[1]}
        name = _real_name(d["name"], box, hsv, names, colours)
        one = {"name": name or d["name"], "how": "detector", "score": d["score"]}
        one |= {"camera": v.camera} | _box_px(box)
        if not name:
            keep(one, "it does not have that colour")
            continue
        if name not in words:  # another colour than the label's
            continue
        if v.map is None:
            keep(one, "")
            continue
        place = table_place(box, v.map, size[0])
        if place is None:
            keep(one, "it is above the table")
            continue
        one["table_cm"] = {"x": place["x"], "y": place["y"]}
        one["near_edge_cm"], one["width_cm"] = place["near_edge"], place["width_cm"]
        patch = None
        if _no_colour(name, colours) == CUBE and colours.named(name):
            patch = next((p for p in cube_patches(name) if _in_box(p, box)), None)
        cut = _cut(_sides(box) if patch is None else patch.px, v, size)
        why = "a part of it is outside the picture" if cut else ""
        if patch is not None:
            judged.append(box)
            got, no = _cube_from_patch(patch, v.map, cut, True, colours)
            if got and not no:
                one |= got
                one.pop("near_edge_cm")
                if moves:  # the wrist camera's place is good enough: a cube's size fits
                    why = ""
            why = no or why
        keep(one | ({"cut_off": True} if cut else {}), why)
    if good:
        return good, bad
    for name in words:  # nothing: the second way, by the colour
        if colours.named(name) is None:
            continue
        for p in cube_patches(name)[:MAX_FOUND]:
            if any(_in_box(p, b) for b in judged):  # the detector's match: said above
                continue
            one = {"name": name, "how": "colour", "camera": v.camera} | _box_px(p.box)
            cut = _cut(p.px, v, size, COLOUR_EDGE_PX)
            why = "a part of it is outside the picture" if cut else ""
            if not why and moves and p.box["y"] + p.box["h"] > JAWS * size[1]:
                cut, why = True, "the jaws may hide a part of it"
            if v.map is None:
                keep(one, why)
                continue
            if _no_colour(name, colours) == CUBE:
                got, no = _cube_from_patch(p, v.map, cut, False, colours)
                one, why = one | got, no or why
            elif (on := p.on_table(v.map)) is not None:
                one["table_cm"] = {"x": round(on.x, 1), "y": round(on.y, 1)}
                one["width_cm"] = round(on.long_cm, 1)
            keep(one | ({"cut_off": True} if cut else {}), why)
    return good, bad


def _same(a: dict, b: dict) -> bool:
    if a["name"] != b["name"] or not a.get("table_cm") or not b.get("table_cm"):
        return False
    near = max(SAME_CM, min(a["width_cm"], b["width_cm"]) / 2)
    return _apart(a, b) <= near


def _apart(a: dict, b: dict) -> float:
    (ax, ay), (bx, by) = ((o["table_cm"]["x"], o["table_cm"]["y"]) for o in (a, b))
    return math.hypot(ax - bx, ay - by)


def _join(a: dict, b: dict, stands: set[str], side: float) -> dict:
    """One match from two cameras' (`stands`: the cameras that stand still). The stand camera's
    place is the steadier one, but not when the arm hides a part of the thing from it."""
    if b["camera"] in stands and a["camera"] not in stands:
        a, b = b, a
    if a["width_cm"] < HIDDEN * (side or b["width_cm"]) and not b.get("cut_off"):
        a, b = b, a
    keep = ("camera", "how", "score", "table_cm", "picture_px", "box_px")
    return a | {
        "cameras": [*a["cameras"], b["camera"]],
        "also": [*a.get("also", []), {k: b[k] for k in keep if k in b}],
    }


def _vetoed(f: dict, ignored: list[dict]) -> bool:
    """A thing that only one camera found by its colour, while another camera sees more of it at
    that place, and it is not one there (a robot's part that the wrist camera sees only a piece
    of). The match goes to "ignored"."""
    if f["how"] != "colour" or len(f["cameras"]) > 1 or not f.get("table_cm"):
        return False
    for o in ignored:
        other = o["camera"] != f["camera"] and o.get("table_cm") and o["name"] == f["name"]
        larger = other and o["why"].startswith(TOO_LARGE)
        if larger and _apart(f, o) <= SAME_CM + o.get("width_cm", 0) / 2:
            ignored.append(f | {"why": f"{o['camera']} sees more of it there, and {o['why']}"})
            return True
    return False


def find(
    detector, views: list[View], label: str, colours: Colours, reach: Reach | None = None
) -> dict:
    """Find `label` in the pictures that an arm's cameras took at the same time. Blocking: run it
    in a thread."""
    label = check_label(label)
    words = words_for(detector, label)
    reach = reach or Reach()
    stands = {v.camera for v in views if v.map is not None and v.map.camera_cm is None}
    found: list[dict] = []
    ignored: list[dict] = []
    for v in views:
        good, bad = _look_in(detector, v, words, reach, colours)
        before, taken = list(found), set()
        for one in good:
            one = one | {"cameras": [v.camera]}
            near = [f for f in before if id(f) not in taken and _same(f, one)]
            if near:
                best = min(near, key=lambda f: _apart(f, one))
                taken.add(id(best))
                side = colours.cube_cm if _no_colour(one["name"], colours) == CUBE else 0.0
                found[found.index(best)] = _join(best, one, stands, side)
            else:
                found.append(one)
        ignored += bad
    found = [f for f in found if not _vetoed(f, ignored)]
    found.sort(
        key=lambda f: (bool(f.get("table_cm")), len(f["cameras"]), f.get("score", 0.0)),
        reverse=True,
    )
    far = [
        f
        for f in found
        if f.get("table_cm") and not reach.has(f["table_cm"]["x"], f["table_cm"]["y"])
    ]
    found = [f for f in found if not any(f is o for o in far)][:MAX_FOUND]
    out = {
        "label": label,
        "cameras": [v.camera for v in views],
        "words": words,
        "count": len(found),
        "found": found,
    }
    if far:
        out["out_of_reach"] = far[:MAX_FOUND]
    if ignored:
        brief = ("name", "camera", "how", "table_cm", "cut_off", "why")
        out["ignored"] = [{k: o[k] for k in brief if k in o} for o in ignored[:MAX_FOUND]]
    none = [v.camera for v in views if v.map is None]
    out["table"] = (
        "table_cm: the object's middle on the table, cm from the arm's base (x forward, y left)"
        if len(none) < len(views)
        else "none"
    )
    if none:
        out["table"] += f"; {', '.join(none)}: no table map, so only the places in the picture"
    out["message"] = _say(label, out["cameras"], found, far)
    return out


# The picture counts more than the detector (issue #694: an AI task believed "no blue cube" while
# the cube was clearly in the picture, and picked a part of a green arm that the detector called a
# cube)
LOOK_YOURSELF = (
    "The detector and the colour miss things. Look at each camera's picture yourself "
    "(camera_snapshot, also the wrist camera). If you see it, call table_point with the pixel "
    "where it touches the table. Give up only after you looked."
)
CHECK_IT = (
    "Check it in the picture: when the place does not fit what you see (for example a part of an "
    "arm), do not use it, and use table_point with what you see."
)


def _at(f: dict) -> str:
    where = " and ".join(f["cameras"])
    p = f.get("table_cm")
    return f"{where}: ({p['x']:g}, {p['y']:g}) cm" if p else f"{where}: only in the picture"


def _say(label: str, cameras: list[str], found: list[dict], far: list[dict]) -> str:
    if found:
        said = "; ".join(f"{f['name']}, {_at(f)}, found by {_how(f)}" for f in found)
        placed = [f for f in found if f.get("table_cm")]
        if len(placed) > 1:
            said += ". These are different places"
            if len({c for f in placed for c in f["cameras"]}) > 1:
                said += ", also between the cameras"
            said += ": look at the pictures before you choose one"
        return f"{said}. {CHECK_IT}"
    if far:
        return (
            f"The arm can't reach the {label}: {'; '.join(_at(f) for f in far)}. Ask the person to "
            "put it nearer."
        )
    return f"no {label} in the picture of {' or '.join(cameras)}. {LOOK_YOURSELF}"


def _how(f: dict) -> str:
    ways = {f["how"], *(a["how"] for a in f.get("also", []))}
    return " and ".join(sorted("its colour" if w == "colour" else "the detector" for w in ways))
