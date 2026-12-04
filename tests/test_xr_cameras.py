"""The Cameras panel in VR (xr/cameras.js): it shows the pictures each time it opens, and a
closed panel asks for no pictures (issue #500). Runs the page's own module with node, with
stand-ins for three.js, the drawing, fetch and Image; skipped without node."""

import json
import shutil
import subprocess

import pytest

from lab_os import REPO_ROOT

MODULE = REPO_ROOT / "src/lab_os/hub/web/xr/cameras.js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node isn't installed")

# three.js and draw.js need a browser: the hooks give the module small stand-ins instead
STUBS = {
    "three": """
export class Group { constructor() { this.scale = { setScalar() {} }; } add() {} }
export class Object3D { constructor() { this.position = { set() {} }; } }""",
    "draw": """
export class CanvasPlane {
  constructor() { this.mesh = { position: { set() {} }, userData: {} }; }
  paint() {}
}
export const C = {}, FONT = {};
export const icon = () => {}, rgba = () => "";""",
    "grab": """
export class GrabBar { constructor() { this.mesh = { position: { set() {} } }; } paint() {} }""",
}
HOOKS = f"""
const STUBS = {json.dumps(STUBS)};
export async function resolve(spec, ctx, next) {{
  if (spec === "three") return {{ url: "stub:three", shortCircuit: true }};
  if (spec === "./draw.js") return {{ url: "stub:draw", shortCircuit: true }};
  if (spec === "./grab.js") return {{ url: "stub:grab", shortCircuit: true }};
  return next(spec, ctx);
}}
export async function load(url, ctx, next) {{
  if (!url.startsWith("stub:")) return next(url, ctx);
  return {{ format: "module", source: STUBS[url.slice(5)], shortCircuit: true }};
}}
"""

SCRIPT = """
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(process.argv[1]));
let feeds = 0;
const cameras = [{ id: "cam-a" }, { id: "cam-b" }];
globalThis.fetch = async () => ({ json: async () => ({ cameras }) });
globalThis.Image = class {
  set src(v) {
    if (v.startsWith("/api/camera-feed/")) feeds++;
    this.naturalWidth = 4; setTimeout(() => this.onload?.(), 5);
  }
  removeAttribute() {}
};
const { CamerasModule } = await import(process.argv[2]);
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const m = new CamerasModule(), seen = {};
const state = () => ({ cams: m.cams.length, ok: m.cams.filter((c) => c.ok).length, feeds });
for (const name of ["first", "second", "third"]) {
  m.open(); await wait(700); seen[name] = state();
  m.close(); const before = feeds; await wait(700); seen[name + "Closed"] = feeds - before;
}
console.log(JSON.stringify(seen));
"""


def test_the_cameras_panel_shows_the_pictures_each_time_it_opens():
    out = subprocess.run(
        [NODE, "--input-type=module", "-e", SCRIPT, HOOKS, MODULE.as_uri()],
        capture_output=True,
        text=True,
        check=True,
    )
    seen = json.loads(out.stdout)
    for name in ["first", "second", "third"]:
        assert seen[name]["cams"] == 2, f"{name} open: {seen[name]}"
        assert seen[name]["ok"] == 2, f"{name} open: {seen[name]}"
        assert seen[f"{name}Closed"] == 0, "a closed panel still asks for pictures"
    assert seen["third"]["feeds"] > seen["second"]["feeds"] > seen["first"]["feeds"] > 0
