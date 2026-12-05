# xArm 1S robot model

Used by the 3D views (`/models/xarm/…`, drawn by `web/arm/arm-model.js` → `loadArmModel("xarm1s")`; issue #473).

| | |
|---|---|
| Source | [daira-ai/xArm_Lewansoul_ROS](https://github.com/daira-ai/xArm_Lewansoul_ROS), `xarm_description/` |
| Commit | `9b7102121564cc914fd62b2ec2180e6cec2ba7f8` (downloaded 2026-12-02) |
| License | GPL-2.0 (`LICENSE`, copied from that repository) |
| Files | `xarm.urdf` + the 6 STL meshes it references (`meshes/stls/`, 9.5 MB), unmodified (only the files' executable flag removed). The meshes come from a GrabCAD model of the LewanSoul xArm. |

The URDF's links are the base and servos 6 to 2. It has no gripper (servo 1): `arm-model.js` adds the gripper and its fingers from boxes on the wrist's servo horn. The URDF names its meshes `package://xarm_description/…`; the loader maps that package to `/models/xarm`.

lab-os's joint names, signs and zero offsets are in `arm-model.js` (`XARM_JOINTS`), not in the URDF. `tests/test_xarm_model.py` checks them against the earlier boxes model (`docs/archive/xarm-primitive-model-2026-11-30/`).

Do not use [gblike/ros2_lewansoul_xarm](https://github.com/gblike/ros2_lewansoul_xarm): it has gripper meshes, but no license.

The light model (issue #608) uses the same URDF with the low-poly copies in `meshes/stls/light/` (about 4 % of the triangles; `link5.stl` stays full), made by `scripts/make_light_models.py`.

To update: download the new URDF and its STLs from the same folder, record the new commit here, run `uv run scripts/make_light_models.py`, and run the tests.
