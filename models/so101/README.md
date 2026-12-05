# SO-101 robot model

Used by the 3D view (`/models/so101/…`, drawn by `web/arm/arm-model.js`) and later by inverse kinematics (step 4).

| | |
|---|---|
| Source | [TheRobotStudio/SO-ARM100](https://github.com/TheRobotStudio/SO-ARM100), `Simulation/SO101/` |
| Commit | `a758567c3978dfeefe282ede0500085a48fe8f78` (downloaded 2026-10-24); the leader's files from `141aea7bcac2744d92998e30268c413202a56f96` (downloaded 2026-12-02; the follower's files are the same there) |
| License | Apache-2.0 (`LICENSE`, copied from that repository) |
| Files | `so101_new_calib.urdf` (the follower) + the 13 STL meshes it references (`assets/`), unmodified. `so101_leader_new_calib.urdf` (the leader: a handle and a trigger in place of the jaw; issue #449) + its 3 own meshes (`Handle_SO101.stl`, `Trigger_SO101.stl`, `Wrist_Roll_SO101.stl`), unmodified |

`new_calib` matches LeRobot's current calibration convention. Joint names (`shoulder_pan` … `gripper`) are the ones lab-os uses for every arm. The joint limits are mirrored in `lab_os.robots.fake.SO101_LIMITS_RAD`; a test keeps them in sync.

The 3D views draw the leader (`so101-leader` in `config/devices.yaml`) from its own URDF: `loadArmModel("so101-leader")`.

The light model (issue #608) uses the same URDFs with the low-poly copies in `assets/light/` (about 5 % of the triangles), made by `scripts/make_light_models.py`.

To update: download the new URDFs + their referenced STLs from the same folder, record the new commit here, run `uv run scripts/make_light_models.py`, re-run the tests.
