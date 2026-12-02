# The xArm 1S model from boxes (archived 2026-12-02)

From 2026-10-27 to 2026-12-02, lab-os drew the xArm 1S from boxes and cylinders, with the sizes from Hiwonder's drawing. Since issue #473, it uses the real URDF and meshes (`models/xarm/`). `xarm-primitive.js` here is the old code, unchanged. No page loads it.

To bring it back:
1. Paste `xarm-primitive.js` (without its first three comment lines) into `src/lab_os/teleop/web/arm/arm-model.js`, in place of the section "xArm 1S from its URDF".
2. In `loadArmModel`, return `buildXarm(style || "boxes")` for `"xarm1s"`.
3. In `MODEL_CHOICES`, use `{ kind: "xarm1s", style: "boxes", label: "xArm 1S (boxes)" }`.
4. In `teleop/web/xr-scene.js` and `hub/web/xr/modules.js`, ask for the style `"boxes"` for the xArm.
5. Run `uv run pytest`. Change `tests/test_xarm_model.py`: it checks the URDF model.
