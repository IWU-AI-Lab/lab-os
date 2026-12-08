"""The real xArm 1S model (issue #473): models/xarm/xarm.urdf with lab-os's joint mapping
(XARM_JOINTS in plugins/xarm/web/model.js). Forward kinematics of the URDF, through the
mapping, against the earlier boxes model (docs/archive/xarm-primitive-model-2026-11-30): each arm
segment points the same way at the same angles, so the signs and the zero offsets are right. No
browser, no arm."""

import math
import re
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from lab_os import REPO_ROOT

URDF = REPO_ROOT / "models/xarm/xarm.urdf"
MODEL_JS = REPO_ROOT / "src/lab_os/plugins/xarm/web/model.js"


def mapping() -> dict[str, tuple[str, int, float]]:
    block = MODEL_JS.read_text().split("const XARM_JOINTS = {", 1)[1].split("};", 1)[0]
    found = re.findall(r'(\w+): \["(\w+)", (-?1), (-?[\d.]+)\]', block)
    return {name: (urdf, int(sign), float(zero)) for name, urdf, sign, zero in found}


def rot(axis, deg) -> np.ndarray:
    x, y, z = np.asarray(axis, float) / np.linalg.norm(axis)
    c, s, t = (
        math.cos(math.radians(deg)),
        math.sin(math.radians(deg)),
        1 - math.cos(math.radians(deg)),
    )
    return np.array(
        [
            [t * x * x + c, t * x * y - s * z, t * x * z + s * y],
            [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
            [t * x * z - s * y, t * y * z + s * x, t * z * z + c],
        ]
    )


def urdf_points(q: dict) -> list[np.ndarray]:
    """The shoulder, elbow, wrist and roll joints (z-up, the model turned -90° about z)."""
    root = ET.parse(URDF).getroot()
    joints = {j.get("name"): j for j in root.iter("joint") if j.get("type")}  # not transmissions
    by_urdf = {u: (name, sign, zero) for name, (u, sign, zero) in mapping().items()}
    R, p, pts = rot([0, 0, 1], -90), np.zeros(3), []
    for name in ("xarm_6_joint", "xarm_5_joint", "xarm_4_joint", "xarm_3_joint", "xarm_2_joint"):
        j = joints[name]
        p = p + R @ np.array([float(v) for v in j.find("origin").get("xyz").split()])
        if name != "xarm_6_joint":
            pts.append(p.copy())
        ours, sign, zero = by_urdf[name]
        axis = [float(v) for v in j.find("axis").get("xyz").split()]
        R = R @ rot(axis, sign * q.get(ours, 0.0) + zero)
    return pts


def boxes_points(q: dict) -> list[np.ndarray]:
    """The boxes model's chain: faces +x, pan about -z, the others about +y."""
    R = rot([0, 0, -1], q["shoulder_pan"])
    pts = [np.array([0, 0, 0.065])]
    for joint, length in (("shoulder_lift", 0.101), ("elbow_flex", 0.095), ("wrist_flex", 0.045)):
        R = R @ rot([0, 1, 0], q[joint])
        pts.append(pts[-1] + R @ np.array([0, 0, length]))
    return pts


ANGLES = [
    (0, 0, 0, 0),
    (30, 0, 0, 0),
    (0, 40, 0, 0),
    (0, 0, 50, 0),
    (0, 0, 0, 60),
    (-45, 30, 60, -20),
    (70, -40, 80, 45),
]


@pytest.mark.parametrize("angles", ANGLES)
def test_each_segment_points_as_in_the_boxes_model(angles):
    q = dict(
        zip(("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex"), angles, strict=True)
    )
    ours, before = urdf_points(q), boxes_points(q)
    for i in range(3):
        a, b = ours[i + 1] - ours[i], before[i + 1] - before[i]
        cos = a @ b / np.linalg.norm(a) / np.linalg.norm(b)
        assert math.degrees(math.acos(min(1.0, cos))) < 2.0, (angles, i)  # the wrist: 1.3° offset
    # the same sizes within a few millimetres (the drawing against the meshes)
    assert np.linalg.norm(ours[2] - before[2]) < 0.006


@pytest.mark.documents
def test_the_mapping_and_the_files():
    assert set(mapping()) == {
        "shoulder_pan",
        "shoulder_lift",
        "elbow_flex",
        "wrist_flex",
        "wrist_roll",
    }
    meshes = re.findall(r'filename="package://xarm_description/([^"]+)"', URDF.read_text())
    assert len(set(meshes)) == 6 and all((URDF.parent / m).is_file() for m in meshes)
    assert (URDF.parent / "LICENSE").read_text().startswith(" " * 20 + "GNU GENERAL PUBLIC LICENSE")
    js = MODEL_JS.read_text()
    assert "packages: XARM_PACKAGES" in js and "function buildXarm" not in js  # archived
    assert (REPO_ROOT / "docs/archive/xarm-primitive-model-2026-11-30/xarm-primitive.js").is_file()
