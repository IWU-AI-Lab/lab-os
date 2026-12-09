"""A camera's lens (issue #691): how it bends the picture, measured from pictures of the printed
ChArUco sheet, and the corrected picture, where straight table edges are straight.

OpenCV's two lens models, with OpenCV's formulas and names for the numbers: "normal"
(k1, k2, p1, p2, k3) and "fisheye" (k1 … k4). `fit` measures both and keeps the one with the smaller
error. OpenCV's own calibration assumes a flat sheet. A sheet held by hand bends 1 to 3 mm, and that
moved the stand camera's centre by 140 pixels (docs/dev/GOTCHAS.md, 2026-12-08). So `fit` also
measures how much the sheet bends in each picture.
"""

import functools
from dataclasses import dataclass

import numpy as np

NORMAL, FISHEYE = "normal", "fisheye"
BEND_CM = np.array([0.2, 0.2, 0.1])  # how much a sheet usually bends: along it, across it, twisted
BEND_PX = 0.5  # the picture noise that the bend is weighed against
MIN_VIEWS = 8
MIN_VIEW_CORNERS = 8
SAME_PX = 1.5  # two pictures of the sheet that differ by less are one


class NoFit(Exception):
    """The pictures don't give a lens or a camera's place. The message says why."""


@dataclass(frozen=True)
class Lens:
    """`rays` are (x, y) at distance 1 in front of the camera (x right, y down)."""

    model: str
    width_px: int
    height_px: int
    focal_px: tuple[float, float]
    centre_px: tuple[float, float]
    terms: tuple[float, ...]

    def __post_init__(self):
        for k in ("focal_px", "centre_px", "terms"):  # a list from YAML: the lens is a cache key
            object.__setattr__(self, k, tuple(float(v) for v in getattr(self, k)))

    def pixels(self, rays: np.ndarray) -> np.ndarray:
        """Where rays (n × 2) are in the camera's own picture."""
        return bend(rays, self.terms, self.model) * self.focal_px + self.centre_px

    def rays(self, px: np.ndarray) -> np.ndarray:
        """The rays of pixels (n × 2) of the camera's own picture."""
        want = (np.asarray(px, dtype=float).reshape(-1, 2) - self.centre_px) / self.focal_px
        got, h = want.copy(), 1e-5
        for _ in range(30):  # Newton's method, each pixel on its own
            at = bend(got, self.terms, self.model)
            jx = (bend(got + (h, 0.0), self.terms, self.model) - at) / h
            jy = (bend(got + (0.0, h), self.terms, self.model) - at) / h
            e = at - want
            det = jx[:, 0] * jy[:, 1] - jy[:, 0] * jx[:, 1]
            det = np.where(np.abs(det) < 1e-6, 1e-6, det)
            step = np.stack(
                [
                    (e[:, 0] * jy[:, 1] - e[:, 1] * jy[:, 0]) / det,
                    (e[:, 1] * jx[:, 0] - e[:, 0] * jx[:, 1]) / det,
                ],
                -1,
            )
            got = got - np.clip(step, -0.3, 0.3)
            if np.abs(step).max() < 1e-10:
                break
        return got

    def works(self) -> bool:
        """The lens has one ray for each pixel of the picture, up to its corners."""
        edge = _edge(self.width_px, self.height_px)
        rays = self.rays(edge)
        if not np.isfinite(rays).all() or np.abs(self.pixels(rays) - edge).max() > 0.5:
            return False
        out = np.linspace(0.05, 1.0, 40)[:, None, None]
        r = np.linalg.norm(bend((out * rays).reshape(-1, 2), self.terms, self.model), axis=1)
        return bool((np.diff(r.reshape(len(out), -1), axis=0) > 0).all())

    @property
    def view(self) -> tuple[float, float, float]:
        """The corrected picture (the same size): its focal length and centre, so that it keeps
        every pixel of the camera's picture."""
        return _view(self)

    def view_matrix(self) -> np.ndarray:
        """Rays → pixels of the corrected picture."""
        f, cx, cy = self.view
        return np.array([[f, 0, cx], [0, f, cy], [0, 0, 1.0]])

    def to_corrected(self, px: np.ndarray) -> np.ndarray:
        """Pixels of the camera's own picture → of the corrected one."""
        f, cx, cy = self.view
        return self.rays(px) * f + (cx, cy)

    def sees(self, px: np.ndarray) -> np.ndarray:
        """Which pixels of the corrected picture the camera saw (not its black border)."""
        f, cx, cy = self.view
        rays = (np.asarray(px, dtype=float) - (cx, cy)) / f
        at = self.pixels(rays)
        inside = (at >= 0).all(-1) & (at <= (self.width_px, self.height_px)).all(-1)
        return inside & (np.linalg.norm(rays, axis=-1) <= _far(self) * 1.01)

    def fits(self, width: int, height: int) -> bool:
        """A picture of this size has the shape that the lens was measured with."""
        return abs(height / width - self.height_px / self.width_px) <= 0.02

    def correct(self, frame: np.ndarray) -> np.ndarray:
        """The corrected picture of a frame of any size with the lens's shape. Black where the
        camera sees nothing."""
        import cv2

        h, w = frame.shape[:2]
        mx, my = _maps(self, w, h)
        return cv2.remap(frame, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)

    def correct_jpeg(self, jpeg: bytes, width_px: int | None = None) -> bytes | None:
        """The corrected picture of a JPEG, `width_px` wide (default, and at most: its own width).
        None: it has another shape than the lens's pictures."""
        import cv2

        frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        if frame is None or not self.fits(frame.shape[1], frame.shape[0]):
            return None
        out = self.correct(frame)
        h, w = out.shape[:2]
        if width_px and w > width_px:
            size = (width_px, round(h * width_px / w))
            out = cv2.resize(out, size, interpolation=cv2.INTER_AREA)
        _, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return buf.tobytes()


def bend(rays: np.ndarray, d, model: str) -> np.ndarray:
    """OpenCV's lens formulas on rays (… × 2)."""
    x, y = rays[..., 0], rays[..., 1]
    r2 = x * x + y * y
    if model == FISHEYE:
        r = np.sqrt(r2) + 1e-12
        t = np.arctan(r)
        t2 = t * t
        s = t * (1 + t2 * (d[0] + t2 * (d[1] + t2 * (d[2] + t2 * d[3])))) / r
        return np.stack([x * s, y * s], -1)
    s = 1 + r2 * (d[0] + r2 * (d[1] + r2 * d[4]))
    return np.stack(
        [
            x * s + 2 * d[2] * x * y + d[3] * (r2 + 2 * x * x),
            y * s + d[2] * (r2 + 2 * y * y) + 2 * d[3] * x * y,
        ],
        -1,
    )


def _edge(w: int, h: int, n: int = 33) -> np.ndarray:
    a, b = np.linspace(0, w, n), np.linspace(0, h, n)
    sides = [np.c_[a, 0 * a], np.c_[a, 0 * a + h], np.c_[0 * b, b], np.c_[0 * b + w, b]]
    return np.vstack(sides)


@functools.lru_cache(maxsize=8)
def _view(lens: Lens) -> tuple[float, float, float]:
    rays = lens.rays(_edge(lens.width_px, lens.height_px))
    lo, hi = rays.min(0), rays.max(0)
    f = float(min(lens.width_px / (hi[0] - lo[0]), lens.height_px / (hi[1] - lo[1])))
    cx, cy = np.array([lens.width_px, lens.height_px]) / 2 - f * (lo + hi) / 2
    return f, float(cx), float(cy)


@functools.lru_cache(maxsize=8)
def _far(lens: Lens) -> float:
    """The picture's corners: further out, the formula can come back into the picture."""
    return float(np.linalg.norm(lens.rays(_edge(lens.width_px, lens.height_px)), axis=1).max())


@functools.lru_cache(maxsize=8)
def _maps(lens: Lens, w: int, h: int) -> tuple[np.ndarray, np.ndarray]:
    """For each pixel of a corrected picture w × h: where it is in the camera's picture."""
    k = w / lens.width_px
    f, cx, cy = lens.view
    u, v = np.meshgrid(np.arange(w) / k, np.arange(h) / k)
    rays = np.stack([(u - cx) / f, (v - cy) / f], -1)
    px = lens.pixels(rays) * k
    px[np.linalg.norm(rays, axis=-1) > _far(lens) * 1.01] = -10
    return px[..., 0].astype(np.float32), px[..., 1].astype(np.float32)


# ---------- measuring it ----------


def turn(w) -> np.ndarray:
    """Rotation vectors (… × 3, radians) → matrices (… × 3 × 3)."""
    w = np.asarray(w, dtype=float)
    a = np.linalg.norm(w, axis=-1)[..., None, None]
    k = w / np.maximum(a[..., 0], 1e-12)
    m = np.zeros((*w.shape[:-1], 3, 3))
    m[..., 0, 1], m[..., 0, 2], m[..., 1, 2] = -k[..., 2], k[..., 1], -k[..., 0]
    m = m - np.swapaxes(m, -1, -2)
    return np.eye(3) + np.sin(a) * m + (1 - np.cos(a)) * (m @ m)


@dataclass(frozen=True)
class LensFit:
    lens: Lens
    error_px: float  # the corners' usual miss (the median picture's)
    poses: np.ndarray  # each picture's sheet: rotation vector, place (cm) in front of the camera
    errors_px: dict[str, float]  # each model's error, for the report


def pick_views(views: list[tuple[np.ndarray, np.ndarray]]) -> list[tuple[np.ndarray, np.ndarray]]:
    """The pictures (pixels n × 2, corner numbers) that tell something: enough corners, not all on
    one line of the sheet, and not the same picture again."""
    kept: list[tuple[np.ndarray, np.ndarray]] = []
    for px, ids in views:
        if len(ids) < MIN_VIEW_CORNERS or len(set(ids % 4)) < 2 or len(set(ids // 4)) < 2:
            continue
        if any(
            len(i) == len(ids) and (i == ids).all() and np.abs(p - px).mean() < SAME_PX
            for p, i in kept
        ):
            continue
        kept.append((px, ids))
    return kept


def fit(
    views: list[tuple[np.ndarray, np.ndarray]],
    corners_cm: np.ndarray,
    size: tuple[int, int],
    bend_cm: np.ndarray = BEND_CM,
) -> LensFit:
    """Measure a lens from pictures of the sheet: (pixels n × 2, corner numbers) of each, from
    `pick_views`; `corners_cm`: every corner's place on the sheet (n × 3, flat)."""
    if len(views) < MIN_VIEWS:
        raise NoFit(
            f"{len(views)} different pictures show the sheet well enough (need {MIN_VIEWS}, "
            "better 30)"
        )
    best, errors = None, {}
    for model in (NORMAL, FISHEYE):
        cost, got = _fit_model(views, corners_cm, size, model, bend_cm)
        errors[model] = got.error_px
        if got.lens.works() and (best is None or cost < best[0]):
            best = (cost, got)
    if best is None:
        raise NoFit("the pictures don't fit a lens: take more, also near the picture's edges")
    got = best[1]
    return LensFit(got.lens, got.error_px, got.poses, errors)


def _fit_model(views, corners, size, model, bend_cm) -> tuple[float, LensFit]:
    """One lens model: the lens, and for each picture the sheet's place and its bend, by
    Levenberg-Marquardt. A picture's own numbers (9) touch only that picture, so each step solves
    the lens first and then each picture."""
    import cv2

    n, m = len(views), len(corners)
    f0 = float(max(size))
    k0 = np.array([[f0, 0, size[0] / 2], [0, f0, size[1] / 2], [0, 0, 1]])
    flags = cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_K3 | cv2.CALIB_ZERO_TANGENT_DIST
    _, k, d, rs, ts = cv2.calibrateCamera(
        [corners[i].astype(np.float32) for _, i in views],
        [px.astype(np.float32).reshape(-1, 1, 2) for px, _ in views],
        size,
        k0,
        None,
        flags=flags | cv2.CALIB_FIX_ASPECT_RATIO,
    )
    seen, mask = np.zeros((n, m, 2)), np.zeros((n, m))
    for j, (px, i) in enumerate(views):
        seen[j, i], mask[j, i] = px, 1
    own = np.zeros((n, 9))  # each picture's: rotation vector, place, bend
    own[:, :3], own[:, 3:6] = np.reshape(rs, (n, 3)), np.reshape(ts, (n, 3))
    terms = [-0.1, 0, 0, 0] if model == FISHEYE else [*d.ravel()[:2], 0, 0, 0]
    g = np.array([k[0, 0], k[1, 1], k[0, 2], k[1, 2], *terms])
    ng = len(g)
    mid, half = (corners.max(0) + corners.min(0)) / 2, np.ptp(corners, axis=0) / 2
    sx, sy = ((corners - mid)[:, :2] / half[:2]).T
    shape = np.stack([sx * sx, sy * sy, sx * sy])  # the bend's three shapes
    stiff = (BEND_PX / bend_cm) ** 2

    def project(g, own):
        sheet = np.repeat(corners[None], n, 0)
        sheet[..., 2] = own[:, 6:] @ shape
        p = sheet @ np.swapaxes(turn(own[:, :3]), -1, -2) + own[:, None, 3:6]
        return bend(p[..., :2] / p[..., 2:], g[4:], model) * g[:2] + g[2:4]

    def cost(g, own):
        r = (project(g, own) - seen) * mask[..., None]
        e = np.linalg.norm(r, axis=-1)  # over 1 px, a corner counts less (a hand, a blur)
        c = np.where(e > 1, 2 * e - 1, e * e).sum() + (own[:, 6:] ** 2 * stiff).sum()
        return (c if np.isfinite(c) else np.inf), r, np.sqrt(1 / np.maximum(e, 1))

    step_g = np.array([0.01] * 4 + [1e-5] * (ng - 4))
    c, r, w = cost(g, own)
    lam, at = 1e-3, np.arange(6, 9)
    for _ in range(40):
        p0 = project(g, own)
        jg = np.stack([(project(g + s, own) - p0) / s.sum() for s in np.diag(step_g)], -1)
        jo = np.stack([(project(g, own + s) - p0) / 1e-5 for s in np.eye(9) * 1e-5], -1)
        weight = (mask * w)[..., None, None]
        jg, jo = (jg * weight).reshape(n, -1, ng), (jo * weight).reshape(n, -1, 9)
        rr = (r * w[..., None]).reshape(n, -1)
        a = np.einsum("nij,nik->jk", jg, jg)
        bg = np.einsum("nij,ni->j", jg, rr)
        across = np.einsum("nij,nik->njk", jg, jo)
        b = np.einsum("nij,nik->njk", jo, jo)
        b[:, at, at] += stiff
        bo = np.einsum("nij,ni->nj", jo, rr)
        bo[:, at] += own[:, at] * stiff
        while True:
            bi = np.linalg.inv(b + lam * np.einsum("nii->ni", b)[:, None] * np.eye(9))
            s = a + lam * np.diag(np.diag(a)) - np.einsum("nij,njk,nlk->il", across, bi, across)
            dg = -np.linalg.solve(s, bg - np.einsum("nij,njk,nk->i", across, bi, bo))
            do = -np.einsum("nij,nj->ni", bi, bo + np.einsum("nji,j->ni", across, dg))
            c2, r2, w2 = cost(g + dg, own + do)
            if c2 < c or lam > 1e8:
                break
            lam *= 5
        if c2 >= c:
            break
        done = c - c2 < 1e-7 * c
        g, own, c, r, w, lam = g + dg, own + do, c2, r2, w2, lam / 5
        if done:
            break
    each = np.sqrt((r**2).sum((1, 2)) / mask.sum(1))
    lens = Lens(model, *size, tuple(g[:2]), tuple(g[2:4]), tuple(g[4:]))
    return float(c), LensFit(lens, float(np.median(each)), own[:, :6], {})
