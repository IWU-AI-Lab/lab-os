"""How the Raspbot moved, from its camera's pictures (issue #657). The car has no gyroscope and no
wheel encoders, so the brain compares two pictures: the same corners (OpenCV's ORB features) are at
another place after a move.

Three moves, each with its own fit, because a turn and a step to the side look almost alike:
- a turn on the spot: every corner moves by the same angle. The most common angle wins.
- forward and back: the corners move away from the picture's middle. What is left is the turn.
- sideways: the corners move left or right, nearer things more. A turn also moves the picture's
  outer corners up and down, so the fit can tell the two apart.

Angles are degrees, and right is positive. A place in the picture is (x, y) from the middle,
divided by the focal length. Nothing here knows the car or the network."""

import math
import threading
from dataclasses import dataclass, field

import numpy as np

DEFAULT_FOCAL = 0.866  # the focal length, as a part of the picture's width: 60 degrees wide
FEATURES = 700
MIN_CORNERS = 15  # fewer corners that agree: the pictures do not help
VOTE_DEG = 1.2  # corners agree on a turn inside this many degrees
NEW_KEY_DEG = 16.0  # a turn this far from the key picture: the new picture is the next key
NEW_KEY_SIDE = 0.25  # the same for a move to the side (a part of the distance)
NEW_KEY_SCALE = 1.25  # and for forward and back


@dataclass(frozen=True)
class View:
    """One picture: its corners (from the middle, as a part of the width) and what each looks
    like."""

    xy: np.ndarray
    desc: np.ndarray | None


@dataclass(frozen=True)
class Fit:
    """How the car moved from one picture to the next."""

    turn_deg: float = 0.0  # right is positive
    side: float = 0.0  # to the right, as a part of the distance to what it sees
    ahead: float = 0.0  # forward, the same
    corners: int = 0  # how many corners agree


_tools = threading.local()  # OpenCV's objects are for one thread


def _orb():
    import cv2

    if not hasattr(_tools, "orb"):
        _tools.orb = cv2.ORB_create(nfeatures=FEATURES, fastThreshold=8)
        _tools.contrast = cv2.createCLAHE(3.0, (8, 8))  # raspbot1's picture is dark
    return _tools.orb, _tools.contrast


def view(jpeg: bytes) -> View:
    """A JPEG's corners. A broken or empty picture has none."""
    import cv2

    nothing = View(np.zeros((0, 2)), None)
    if not jpeg:
        return nothing
    grey = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_GRAYSCALE)
    if grey is None or min(grey.shape) < 64:
        return nothing
    orb, contrast = _orb()
    points, desc = orb.detectAndCompute(contrast.apply(grey), None)
    h, w = grey.shape
    xy = np.array([p.pt for p in points], float).reshape(-1, 2)
    return View((xy - [(w - 1) / 2, (h - 1) / 2]) / w, desc)


def _pairs(a: View, b: View) -> tuple[np.ndarray, np.ndarray] | None:
    """The corners that are in both pictures, or None when there are too few."""
    import cv2

    if a.desc is None or b.desc is None or min(len(a.desc), len(b.desc)) < MIN_CORNERS:
        return None
    found = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(a.desc, b.desc)
    found = [m for m in found if m.distance <= 64]
    if len(found) < MIN_CORNERS:
        return None
    return a.xy[[m.queryIdx for m in found]], b.xy[[m.trainIdx for m in found]]


def _most(values: np.ndarray, width: float) -> np.ndarray:
    """Which values are in the fullest window of this width."""
    order = np.sort(values)
    counts = np.searchsorted(order, order + width, side="right") - np.arange(len(order))
    low = order[int(np.argmax(counts))]
    return (values >= low) & (values <= low + width)


def fit_turn(a: View, b: View, focal: float = DEFAULT_FOCAL) -> Fit | None:
    """The turn on the spot from picture `a` to picture `b`, or None."""
    pairs = _pairs(a, b)
    return None if pairs is None else _turn_of(pairs, focal)


def _turn_of(pairs: tuple[np.ndarray, np.ndarray], focal: float) -> Fit | None:
    (ua, va), (ub, vb) = pairs[0].T / focal, pairs[1].T / focal
    up = np.degrees(np.arctan2(va, np.hypot(1, ua)) - np.arctan2(vb, np.hypot(1, ub)))
    turn = np.degrees(np.arctan(ua) - np.arctan(ub))
    turn = turn[np.abs(up) < 3.0]  # a turn moves nothing up or down
    if len(turn) < MIN_CORNERS:
        return None
    same = _most(turn, VOTE_DEG)
    if same.sum() < max(MIN_CORNERS, 0.2 * len(turn)):
        return None
    return Fit(turn_deg=float(turn[same].mean()), corners=int(same.sum()))


def _turn_back(u: np.ndarray, v: np.ndarray, turn: float) -> tuple[np.ndarray, np.ndarray]:
    """Where the corners are without this turn (radians)."""
    z = np.cos(turn) - u * np.sin(turn)
    return (u * np.cos(turn) + np.sin(turn)) / z, v / z


def fit_ahead(a: View, b: View, focal: float = DEFAULT_FOCAL) -> Fit | None:
    """The turn during a move forward or back, or None. Without a turn, each corner moves straight
    away from the picture's middle (or to it), however far away its thing is."""
    pairs = _pairs(a, b)
    if pairs is None:
        return None
    (ua, va), (ub, vb) = pairs[0].T / focal, pairs[1].T / focal
    size = np.hypot(ua, va)
    keep = size > 0.04  # the middle itself says nothing
    ua, va, ub, vb, size = ua[keep], va[keep], ub[keep], vb[keep], size[keep]
    tells = np.abs(va) / size > 0.25  # a corner on the horizon fits every turn

    def off(turn: float, pitch: float) -> np.ndarray:
        u, v = _turn_back(ub, vb, turn)
        return (u * va - (v + pitch) * ua) / size

    def scale(turn: float) -> np.ndarray:
        u, v = _turn_back(ub, vb, turn)
        return (u * ua + v * va) / size**2

    best, count = 0.0, 0
    for turn in np.radians(np.arange(-25, 25.1, 0.5)):
        s = scale(turn)
        n = int(((np.abs(off(turn, 0.0)) < 0.006) & tells & (s > 0.5) & (s < 2)).sum())
        if n > count:
            best, count = float(turn), n
    if count < MIN_CORNERS:
        return None
    turn, pitch, d = best, 0.0, 1e-4
    for limit in (0.01, 0.006, 0.004, 0.004):
        r, s = off(turn, pitch), scale(turn)
        use = (np.abs(r) < limit) & (s > 0.5) & (s < 2)
        if (use & tells).sum() < MIN_CORNERS:
            return None
        slopes = [(off(turn + d, pitch) - r) / d, (off(turn, pitch + d) - r) / d]
        step = np.linalg.lstsq(np.column_stack(slopes)[use], -r[use], rcond=None)[0]
        turn, pitch = turn + float(step[0]), pitch + float(step[1])
    bigger = float(np.median(scale(turn)[use]))
    return Fit(math.degrees(turn), ahead=1 - 1 / bigger, corners=int((use & tells).sum()))


def fit_side(a: View, b: View, focal: float = DEFAULT_FOCAL) -> Fit | None:
    """The move to the side, the turn and the move forward during it, or None. The distances are a
    part of the distance to the wall: it needs a mostly flat scene."""
    pairs = _pairs(a, b)
    if pairs is None:
        return None
    (ua, va), (ub, vb) = pairs[0].T / focal, pairs[1].T / focal
    keep = np.abs(va - vb) < 0.06
    ua, va, ub, vb = ua[keep], va[keep], ub[keep], vb[keep]
    if len(ua) < MIN_CORNERS:
        return None
    use = _most(ua - ub, 0.1)
    turn = 0.0
    for limit in (0.02, 0.01, 0.006, 0.004, 0.004):
        if use.sum() < MIN_CORNERS + 5:
            return None
        _, v = _turn_back(ub, vb, turn)
        table = np.column_stack([ub * vb, np.ones_like(ub), v])  # the turn, the pitch, forward
        fit = np.linalg.lstsq(table[use], (va - v)[use], rcond=None)[0]
        near = np.abs(va - v - table @ fit) < limit
        turn += float(fit[0])
        u1, _ = _turn_back(ub, vb, turn)
        side = ua - u1 * (1 + fit[2])
        use = near & (np.abs(side - np.median(side[use])) < 0.06)
    if use.sum() < MIN_CORNERS + 5:
        return None
    return Fit(math.degrees(turn), float(np.median(side[use])), -float(fit[2]), int(use.sum()))


FITS = {"turn": fit_turn, "drive": fit_ahead, "side": fit_side}


def find_focal(a: View, b: View, turn_deg: float) -> float | None:
    """The camera's focal length from two pictures with a known turn between them, or None."""
    pairs = _pairs(a, b)
    if pairs is None:
        return None
    low, high = 0.4, 2.5  # 103 to 23 degrees wide
    middle = 0.0
    for _ in range(24):
        middle = (low + high) / 2
        fit = _turn_of(pairs, middle)
        if fit is None or fit.turn_deg * turn_deg <= 0:
            return None
        if abs(fit.turn_deg) > abs(turn_deg):
            low = middle
        else:
            high = middle
    return middle if 0.42 < middle < 2.4 else None


def width_deg(focal: float) -> float:
    """How wide the camera sees."""
    return 2 * math.degrees(math.atan(0.5 / focal))


def direction_deg(x: float, y: float, focal: float, pan: float, tilt: float) -> float:
    """The direction of a place in the picture from the car's front, right positive. `x`, `y`: from
    the picture's middle (right and down), as a part of its width. `pan`, `tilt`: where the camera
    looks (left and up positive)."""
    up = math.radians(tilt)
    ahead = math.cos(up) + math.sin(up) * y / focal
    return math.degrees(math.atan2(x / focal, ahead)) - pan


@dataclass
class Track:
    """Follows one move through the camera's pictures. Each new picture is compared with a key
    picture, not with the one before it, so small errors do not add up. In a fast turn the pictures
    are blurred, and the key picture soon does not match: then the last one that did is the key."""

    kind: str  # "turn", "drive" or "side"
    focal: float = DEFAULT_FOCAL
    first: View | None = None
    last: View | None = None
    # (when the picture came, the turn in degrees, the move to the side, the move forward)
    samples: list[tuple[float, float, float, float]] = field(default_factory=list)
    _key: View | None = None
    _base: tuple[float, float, float] = (0.0, 0.0, 0.0)

    def add(self, v: View, t: float) -> bool:
        """The next picture, which came at `t`. False: it did not help."""
        if self._key is None:
            if v.desc is None or len(v.desc) < MIN_CORNERS:
                return False
            self.first = self._key = v
            fit = Fit()
        else:
            fit = FITS[self.kind](self._key, v, self.focal)
            if fit is None and self.kind == "turn" and self.last is not self._key:
                fit = fit_turn(self.last, v, self.focal)
                if fit is not None:
                    self._key, self._base = self.last, self.samples[-1][1:]
            if fit is None:
                return False
        new = (fit.turn_deg, fit.side, fit.ahead)
        turn, side, ahead = (a + b for a, b in zip(self._base, new, strict=True))
        self.samples.append((t, turn, side, ahead))
        self.last = v
        if (
            abs(fit.turn_deg) > NEW_KEY_DEG
            or abs(fit.side) > NEW_KEY_SIDE
            or not 1 / NEW_KEY_SCALE < 1 - fit.ahead < NEW_KEY_SCALE
        ):
            self._key, self._base = v, (turn, side, ahead)
        return True
