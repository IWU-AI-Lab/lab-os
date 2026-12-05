# /// script
# requires-python = ">=3.12"
# dependencies = ["pymeshlab==2025.7.post1"]
# ///
"""Make the light 3D arm models (issue #608): a low-poly copy of each STL mesh that an arm's URDF
names, in a `light/` folder next to it. The light model loads the same URDF with these meshes, so
it moves exactly as the full model. Run it again only when a full mesh changes:

    uv run scripts/make_light_models.py

MeshLab's quadric edge collapse (pymeshlab). It is not a lab-os dependency: uv installs it for
this script only."""

from pathlib import Path

import pymeshlab

REPO = Path(__file__).resolve().parent.parent
# each folder of full meshes → the part of the triangles that the light copy keeps
FOLDERS = {REPO / "models/so101/assets": 0.05, REPO / "models/xarm/meshes/stls": 0.04}
MIN_TRIANGLES = 300  # a small part keeps its shape
# metres: a part whose size changes more keeps its full mesh (the xArm's link5, a small mesh with
# many faces on the same edges, falls to a sliver)
MAX_CHANGE = 0.002


def size(ms: pymeshlab.MeshSet) -> tuple[float, float, float]:
    box = ms.current_mesh().bounding_box()
    return box.dim_x(), box.dim_y(), box.dim_z()


def main() -> None:
    for folder, keep in FOLDERS.items():
        out = folder / "light"
        out.mkdir(exist_ok=True)
        for stl in sorted(folder.glob("*.stl")):
            ms = pymeshlab.MeshSet()
            ms.load_new_mesh(str(stl))
            ms.load_new_mesh(str(stl))  # the second copy becomes the light one
            ms.meshing_merge_close_vertices()
            before = ms.current_mesh().face_number()
            ms.meshing_decimation_quadric_edge_collapse(
                targetfacenum=max(MIN_TRIANGLES, int(before * keep)),
                preservenormal=True,
                planarquadric=True,
                qualitythr=0.3,
            )
            light = size(ms)
            ms.set_current_mesh(0)
            if max(abs(a - b) for a, b in zip(size(ms), light, strict=True)) <= MAX_CHANGE:
                ms.set_current_mesh(1)
            ms.save_current_mesh(str(out / stl.name), binary=True)
            after = ms.current_mesh().face_number()
            print(f"{stl.relative_to(REPO)}: {before} → {after} triangles")


if __name__ == "__main__":
    main()
