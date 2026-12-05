"""The light 3D arm models (issue #608), in a real browser (headless Chromium): for each arm, the
light model ("stick") and the full model ("mesh") put every joint, link and gripper tip in the same
place for the same joint values, they have about the same size, and the light model has far fewer
triangles. Two arms load at once. The browser: `headless.py`."""

import pytest
from headless import launch
from test_teleop_server import make_app

from lab_os import REPO_ROOT

KINDS = ("so101", "so101-leader", "xarm1s")
POSES = [
    {},
    {"shoulder_pan": 30, "shoulder_lift": -40, "elbow_flex": 50, "wrist_flex": 20},
    {"shoulder_pan": -60, "wrist_flex": -45, "wrist_roll": 90, "gripper": 40},
    {"shoulder_lift": 70, "elbow_flex": -80, "wrist_roll": -120, "gripper": 80},
]

# Each named part's place (every joint and link, and the xArm's fingers), the whole model's box, and
# the triangles, for one model at one pose.
MEASURE = """
async ([kind, poses]) => {
  const { loadArmModel } = await import("/static/arm/arm-model.js");
  const THREE = await import("three");
  // both styles at once: two arms load together
  const [full, light] = await Promise.all(
    ["mesh", "stick"].map((style) => loadArmModel(kind, { style })),
  );
  const measure = (model) => {
    const out = [];
    for (const pose of poses) {
      model.setJoints(Object.fromEntries(model.jointNames.map((n) => [n, pose[n] ?? 0])));
      model.object.updateMatrixWorld(true);
      const places = {};
      model.object.traverse((o) => {
        if (o.name) places[o.name] = o.getWorldPosition(new THREE.Vector3()).toArray();
      });
      // the xArm's gripper parts have no names: each box's far end (the fingers' tips among them)
      const tips = [];
      model.object.traverse((o) => {
        if (o.isMesh && o.geometry.type === "BoxGeometry") {
          const end = new THREE.Vector3(0, o.geometry.parameters.height / 2, 0);
          tips.push(o.localToWorld(end).toArray());
        }
      });
      const box = new THREE.Box3().setFromObject(model.object, true); // precise: from the points
      out.push({ places, tips, box: [box.min.toArray(), box.max.toArray()] });
    }
    let triangles = 0;
    model.object.traverse((o) => {
      const g = o.isMesh && o.geometry;
      if (g) triangles += (g.index ? g.index.count : g.attributes.position.count) / 3;
    });
    return { poses: out, triangles };
  };
  return { full: measure(full), light: measure(light) };
}
"""


def _dist(a, b) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b, strict=True)) ** 0.5


@pytest.fixture
async def page(aiohttp_server):
    app, _ = make_app()
    server = await aiohttp_server(app)
    p, browser = await launch()
    try:
        page = await browser.new_page()
        await page.goto(f"http://127.0.0.1:{server.port}/")
        yield page
    finally:
        await browser.close()
        await p.stop()


@pytest.mark.parametrize("kind", KINDS)
async def test_the_light_model_moves_as_the_full_model(page, kind):
    got = await page.evaluate(MEASURE, [kind, POSES])
    full, light = got["full"], got["light"]
    for pose, a, b in zip(POSES, full["poses"], light["poses"], strict=True):
        # the same joints and links, each in the same place (the gripper's frame included)
        assert set(a["places"]) == set(b["places"]) and len(a["places"]) >= 6, kind
        for name, at in a["places"].items():
            assert _dist(at, b["places"][name]) < 1e-6, (kind, pose, name)
        assert len(a["tips"]) == len(b["tips"]) and (len(a["tips"]) > 4) == (kind == "xarm1s")
        for at, bt in zip(a["tips"], b["tips"], strict=True):
            assert _dist(at, bt) < 1e-6, (kind, pose, "finger tip")
        # the same shape: the whole model's box within 5 mm
        for corner_a, corner_b in zip(a["box"], b["box"], strict=True):
            assert _dist(corner_a, corner_b) < 0.005, (kind, pose, a["box"], b["box"])
    assert light["triangles"] * 10 < full["triangles"], (light["triangles"], full["triangles"])


def test_every_full_mesh_has_a_light_copy():
    for folder in ("models/so101/assets", "models/xarm/meshes/stls"):
        full = sorted(p.name for p in (REPO_ROOT / folder).glob("*.stl"))
        light = sorted(p.name for p in (REPO_ROOT / folder / "light").glob("*.stl"))
        assert full and light == full, folder
