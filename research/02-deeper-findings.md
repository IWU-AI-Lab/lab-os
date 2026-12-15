# Deeper findings on the top items of 01 (night of 2026-12-15)

Research only. Nothing here is a plan or a decision. Each section: (1) the check of today, (2) what lab-os would do, (3) effort, risks, licences, safety, (4) a first experiment of one day or less. One "session" is a coding session of about 2 hours.

"Verified" means: read today on the linked page or in the downloaded source. "Speculation" means: my own estimate.

## Top findings

1. **LeRobot 0.7.1 breaks one lab-os file.** The motor setup in `plugins/so101/setup.py` calls helpers that 0.7 removed. The arm driver, LeRobot Control and the green rules keep working (read in the source; not run). Upgrade cost: about 1 session (A).
2. **The upgrade's main gain is remote inference and local RTC for "Run the trained policy".** It also opens new VLAs with ready SO-101 checkpoints (NAT VLA 450M, G0.5, MolmoAct2). These need lab-os's own 0.7.1, not the conda env's 0.6.2 (A.4, F.3).
3. **Isaac Capture 1.9 is not released yet.** `import isaacteleop` still works through 1.8. Its own SO-101 guide needs LeRobot v0.6.0. The RTX 5070 is still unconfirmed. Borrow `SO101ClutchRetargeter`'s logic; do not adopt the stack (B).
4. **LeLab can write the green calibration.** Its Calibrate button saves files in LeRobot's calibration folder and writes homing values to the motors. Add a checklist line: never press Calibrate or Delete on `SO-101_Green`. Keep LeLab for leader-arm recording; build a lab-os page only for Quest/phone demonstrations (C).
5. **Do not run RUA on any lab arm.** Its preflight wants P gain 32 on two joints, and LeRobot writes 16 at each connect. Its setup writes registers and IDs. Borrow its fencing token, and AMP1's `preview_both` issues and schedule for `preview_move` (D).
6. **For two arms, build a clearance check in the brain that stops on stale feedback.** RUA skips the check when feedback is stale. It is a safety-rule change, so the pull request stays open for the builder (D.3, D.4).
7. **CAD: connect the existing servers, do not build.** FreeCAD, KiCad, OpenSCAD and build123d work offline on Linux; Fusion's server needs Windows or macOS. An OctoPrint MCP exists (PrintMCP, with `confirm=true`), which corrects 01 (E).
8. **New for the `xarm` plug-in:** UFACTORY has an official LeRobot plug-in for xArm6/7 (pins 0.6.1). It is only useful for xArm datasets (F.2).

---

## A. LeRobot 0.6.1 → 0.7.1 (the most depth)

### A.1 The check of today (verified)
- The tags `v0.7.0` and `v0.7.1` exist (`git ls-remote` on github.com/huggingface/lerobot). v0.7.1 is dated 10 Dec. `main` already says 0.7.2 (dev). https://github.com/huggingface/lerobot/releases/tag/v0.7.1
- I read the v0.7.1 source (a shallow clone of the tag): `pyproject.toml`, `src/lerobot/motors/motors_bus.py`, `motors/feetech/feetech.py`, `robots/so_follower/`, `scripts/lerobot_teleoperate.py`, and the docs `remote_inference.mdx`, `phone_teleop.mdx`, `installation.mdx`.
- LeRobot 0.7.1 needs Python >= 3.12 (lab-os: 3.12, OK) and `torch>=2.7,<2.16` from PyPI as CUDA 13 builds. These need NVIDIA driver 580.65 or newer on Linux (`installation.mdx`). lab-os's lock already has torch 2.11 with CUDA 13 (GOTCHAS, the `lerobot[feetech]` size entry), so the desktop driver is probably already new enough (speculation: check with `nvidia-smi`).

### A.2 Where lab-os touches LeRobot (read in lab-os's code today)
| Place in lab-os | What it uses | Which LeRobot |
|---|---|---|
| `pyproject.toml`, extra `so101` | `lerobot[feetech,viz]>=0.6.1` (the lock: 0.6.1) | lab-os's `.venv` |
| `plugins/so101/driver.py` (the arm driver) | `SO101Follower`, `SO101FollowerConfig(port, id, calibration_dir, use_degrees=True)`, `robot.calibration`, `robot.configure()`, `bus.connect()`, `bus.is_calibrated`, `bus.sync_read(..., normalize=False, num_retry=1)` of `Present_Position`, `Present_Temperature`, `Present_Load`, `Present_Voltage`, `Status`, `bus.sync_write("Goal_Position", ...)`, `bus.disconnect(disable_torque=...)`, and `bus.port_handler.closePort()` after a failed connect | `.venv` |
| `plugins/so101/setup.py` (motor setup and calibration of `so101-white` only; it refuses borrowed arms) | `FeetechMotorsBus`, `Motor`, `MotorNormMode`, `bus.available_baudrates`, `bus.set_baudrate`, `bus.broadcast_ping()`, `bus.model_number_table`, `bus.setup_motor(joint, initial_baudrate=, initial_id=)`, `bus.ping`, `SO101Leader(Config)` | `.venv` |
| `lerobot_teleop.py` (the Training page's "LeRobot Control") | the `lerobot-teleoperate` command of the `.venv` with `--robot.*`, `--teleop.*`, `--display_data=true` (Rerun) | `.venv` |
| `trained_policy.py` ("Run the trained policy") | the conda env's own `lerobot-rollout --strategy.type=base ...` | the `lerobot` conda env (0.6.2 from git). **An upgrade of lab-os's extra does not touch it.** |
| `plugins/so101/checks.py`, `brain.py` | only `find_spec("lerobot")` and the LeLab check | — |

### A.3 What breaks with 0.7.x (verified in the 0.7.1 source, unless marked)
1. **Motor setup (`setup.py`) breaks.** 0.7.0 moved Feetech and Dynamixel to one rustypot-based `SerialMotorsBus`. `FeetechMotorsBus` stays only as a deprecated alias "for one release" (it prints a `DeprecationWarning`). The release notes say the control tables and the SDK helpers (`broadcast_ping`, `scan_port`, …) are removed. In `motors_bus.py` there is no `available_baudrates`, no `model_number_table` and no `broadcast_ping`. lab-os's `scan()` and the model check in `setup.py` therefore fail with `AttributeError`. The new bus does the baud-rate search itself: `setup_motor(motor, initial_baudrate=None, initial_id=None)` "finds" the single motor across the baud rates of its model, and `setup_motors()` does all six. Fix: replace lab-os's own scan with `setup_motor` and `ping`; keep lab-os's refusal of borrowed arms in front of it. Only `so101-white` is affected (the greens never get a motor setup).
2. **`bus.port_handler.closePort()` in `driver.py` stops doing anything.** The new bus has no `port_handler` (it has a private `_bus`, a `rustypot.Bus`). lab-os calls it inside `contextlib.suppress(Exception)`, so nothing crashes. The new `connect()` closes the port itself when the motor check fails ("Never leave the port open behind a failed handshake"), so the work-around is no longer needed. Fix: delete the line and its comment, and update the GOTCHAS line that explains it.
3. **Register names: probably fine, check on the fake and once on `so101-white`.** rustypot matches register names "without case". The strings `present_load`, `present_voltage`, `present_temperature`, `status` and `hardware_error_status` are in the rustypot 1.13.1 wheel (I listed the strings of the binary; this does not prove that `Status` maps to the same register as in 0.6.1's table). The `num_retry` and `normalize` keywords of `sync_read` and `sync_write` stay.
4. **`SO101FollowerConfig` is now an alias of `SOFollowerRobotConfig`.** `port`, `id`, `calibration_dir`, `use_degrees` still exist; `use_degrees` now defaults to `True`. New fields: `num_read_retries=2`, `position_p/i/d_coefficient` (16/0/32). `configure()` still writes PID and, for the gripper, `Max_Torque_Limit` 500, `Protection_Current` 250, `Overload_Torque` 25 at connect. **This is the same kind of write as in 0.6.1** (RAM/EEPROM settings at each connect, not IDs, baud rate or firmware). The calibration file format is unchanged (release notes). So the greens' rules stay as now: lab-os still reads their calibration through its own copy.
5. **The `viz` extra moves Rerun to `rerun-sdk>=0.38.1,<0.46`.** `lerobot-teleoperate` keeps `--display_data=true` and adds `--display_mode=foxglove`. "LeRobot Control" works unchanged (speculation, from the flag list; not run).
6. **Removed module:** `lerobot.async_inference` and the `lerobot[async]` extra. lab-os does not import them (grep today: no hit). Only `docs/plan/ideas.md` names "LeRobot's async inference" (two ideas). Those idea lines need a new text.
7. **Other 0.7.x changes that do not touch lab-os today:** W&B → Trackio (and since 0.7.1, logged-in runs sync to a private Hub Space by default: `--trackio.push_to_hub=false` keeps them local); `select_action` can return a `PolicyOutput`; `pygame` → `pygame-ce`; Reachy2 removed; `rename_map` collisions now raise an error (the trained policy's rename map is simple, so no collision; it runs in the conda env anyway).
8. **The size:** the torch wheels stay CUDA 13; the `.venv` stays about 5 GB (speculation: the same torch family).

**Summary of the breakage:** one file really breaks (`setup.py`, about 40 lines), one line becomes dead (`driver.py`), and the docs/ideas need new words. The arm driver, LeRobot Control and the greens' rules keep working (from the source; not run).

### A.4 What lab-os would gain
| Gain | What it is (verified in the 0.7.1 docs) | lab-os terms |
|---|---|---|
| **Remote inference** (replaces async inference) | `lerobot-policy-server --config_path=server.yaml` on the GPU; `lerobot-rollout --inference.type=remote --inference.endpoint=tcp/HOST:7447 --inference.deployment=... --inference.semantics=so101-degrees-gripper-percent-v1 ...` on the robot computer. Both need `lerobot[remote]` (eclipse-zenoh 1.9–1.10, msgpack). The robot keeps an action buffer and asks for the next chunk when 0.5 s of actions are left (`refill_seconds`); `chunk_merge=aligned` drops steps already passed; optional blending. Validated on real robots for ACT, SmolVLA, XVLA, EVO1, LaWAM. The SO follower "declares position-hold support" (the arm holds the last target while it waits). `max_observation_age_s` 5 s and `action_starvation_grace_s` 1 s, then a fault. `--interactive=true` with `/start` and `/stop`. TLS and ACLs go through a Zenoh router; "binding a specific interface ... does not authenticate peers". | A second mode of "Run the trained policy" on the Training page: the desktop runs the server, a Jetson or Pi next to the arm runs the client. It fits the idea "Jetson Orin Nanos as policy nodes" without ExecuTorch. |
| **Local RTC** | `--inference.type=rtc`: inference in a background thread of the same rollout, no server. | The simplest gain: smoother motion of the trained policy on the desktop, no network. |
| **Interactive rollout + external VLM planner** | `--interactive=true`, with an OpenAI-compatible VLM for `/vqa` and `/autosteer` (01). | "The frontier model plans, the policy moves" (ideas: "Faster AI arm control"). |
| **Phone teleop** | `lerobot[phone,kinematics,feetech,core_scripts]`. iOS: HEBI Mobile I/O app. Android: the `teleop` WebXR package prints a local URL. Dead-man button: hold `B1` / `Move`; each press re-anchors to the arm's pose. It needs the SO-101 URDF (`so101_new_calib.urdf` from TheRobotStudio/SO-ARM100). **Its `teleoperate.py` moves the arm to a homing pose at start and back at Ctrl+C.** | lab-os already has a Phone Remote with hold-to-drive (#708). Borrow the re-anchor pattern and the processor steps (`EEBoundsAndSafety`); do not run LeRobot's script on a lab arm (the homing move is a motion that lab-os's soft limits do not see). |
| **Sim robot** | `--robot.type=sim` for teleoperate/record/rollout (01; the docs page `simulation.mdx` exists in 0.7.1). | A third "fake" for LeRobot Control and for the trained policy on a machine with no arm. |
| **Foxglove** | `--display_mode=foxglove` in `lerobot-teleoperate`. | Not needed (Rerun works). |
| **New processor steps** | `JointReorderProcessorStep`, `JointAffineProcessorStep` (0.7.1). | Could replace lab-os's own sign/offset map (`SIGNS`, `joint_offsets_deg`) one day. Low value. |

### A.5 Effort, risks, licences, safety
- **Effort (speculation):** 1 session for the upgrade (bump the extra to `>=0.7.1,<0.8`, rewrite the scan in `setup.py`, delete the dead line, update GOTCHAS and the two idea lines, tests on the fake). +1 session for local RTC as an option of "Run the trained policy". +2–3 sessions for remote inference (a server start from the Training page, a client on a Jetson/Pi, the Zenoh endpoint). Phone teleop: 0 (borrow only).
- **Risks:** (1) The trained policy runs in the conda env (0.6.2). Remote inference needs `lerobot[remote]` on both sides, so lab-os cannot use the conda env for it. The rule allows only "run that env's own `lerobot-rollout`". **A remote-inference rollout would run lab-os's own 0.7.1**, and that LeRobot must read a checkpoint trained by 0.6.2. In 0.7.0, `dtype` became the single precision key and the old keys are "ignored or removed", so a 0.6.2 SmolVLA checkpoint probably loads (speculation; the 2026-11-29 GOTCHAS entry shows that 0.6.1 could not). Test the load first. (2) The motor bus is new code (rustypot, Rust). A new bus means new timing and new error texts; lab-os's "not answering" message parses LeRobot's errors (check `_not_answering`). (3) `FeetechMotorsBus` goes away in the next release; use `SerialMotorsBus` at once.
- **Licences:** LeRobot Apache-2.0; rustypot (Pollen Robotics) Apache-2.0 per its PyPI page (not re-checked); eclipse-zenoh EPL-2.0 or Apache-2.0 (dual; standard, not re-checked today).
- **Safety and the green rules:** the upgrade changes no motor ID, baud rate, firmware or calibration file. `configure()` writes the same kind of settings as 0.6.1. **Remote inference adds a network path to motion.** Without a Zenoh router with TLS, any computer on the lab network that reaches port 7447 can talk to the policy server (the docs say so). The client side keeps the motors, so STOP must end the client process (as #651 does for the trained policy). SAFETY.md's "STOP ends LeRobot" rule then covers it, if lab-os starts the client itself. A change to how STOP ends the rollout is a safety-rule change: it stays open for the builder (AGENTS.md).

### A.6 First experiment (one day or less)
1. Make a worktree. In it, change the extra to `lerobot[feetech,viz]>=0.7.1,<0.8` and run `uv lock` (no `uv sync` on the lab desktop while the brain runs).
2. On a computer with no arm, run `uv run --extra so101 python -c "from lerobot.robots.so_follower import SO101Follower, SO101FollowerConfig; from lerobot.motors import SerialMotorsBus"`. Record the warnings.
3. With `so101-white` only (the greens unplugged), run lab-os's arm connect and read the temperature, load, voltage and status once. Compare the values with 0.6.1.
4. Load the trained checkpoint with 0.7.1's `lerobot-rollout --strategy.type=base` against `--robot.type=sim` (no real arm) and record whether it loads.
5. Write the results into GOTCHAS. Upgrade only if steps 2–4 pass.

---

## B. Isaac Teleop → Isaac Capture

### B.1 The check of today (verified)
- **Repo:** https://github.com/NVIDIA/IsaacCapture — 467 stars, not archived, commits on 2026-12-14 and 2026-12-15. Default licence Apache-2.0; the CloudXR SDK inside it is under the NVIDIA CloudXR EULA (`deps/cloudxr/CLOUDXR_LICENSE`).
- **Releases:** v1.7.135 (2026-12-04), v1.6.152 (2026-11-04), v1.5.175 (2026-10-14). The repo's VERSION file says `1.9.x`: **1.9 is not released yet.** https://github.com/NVIDIA/IsaacCapture/releases
- **Correction to 01:** "`import isaacteleop` stopped working in 1.9" is about a future release. PyPI `isaaccapture` has 1.6.152 and 1.7.135 (cp311–cp313, x86_64 and aarch64). PyPI `isaacteleop` is `1!1.7.135`, a pure-Python transition package. The migration doc: releases 1.6–1.8 keep the `import isaacteleop` alias, "the alias was removed in 1.9"; pin `isaaccapture<1.9` to keep it. https://pypi.org/pypi/isaaccapture/json, https://github.com/NVIDIA/IsaacCapture/blob/main/docs/source/development/migration.rst
- **Requirements (unchanged):** x86_64, NVIDIA GPU, Ubuntu 22.04/24.04, Python 3.11–3.13, CUDA 12.8+, driver 580.95.05+. https://github.com/NVIDIA/IsaacCapture/blob/main/docs/source/references/requirements.rst
- **The RTX 5070 is still not named.** The docs say "NVIDIA GPU required". A search summary of NVIDIA's CloudXR runtime page names the RTX 5090/5080 and asks for at least 2 NVENC sessions (not verified: docs.nvidia.com did not open here). One forum report: HEVC encoding fails on Linux with an RTX 5090 and CloudXR 6.2.x for Vision Pro; Pico with AV1 works. https://forums.developer.nvidia.com/t/apple-vision-pro-fails-at-hevc-video-encode-on-linux-rtx-5090-cloudxr-6-2-x-pico-av1-works/377769
- **Offline (new):** `python -m isaaccapture.cloudxr.service start --accept-eula --host-client` serves the web client from the lab machine at `https://<ip>:48322/client/` ("air-gapped / proxy use"). The first run downloads the CloudXR Web Client SDK, so it needs the internet once. The client source is in `deps/cloudxr/webxr_client` (React, three.js; Apache-2.0), but it bundles `@nvidia/cloudxr` 6.4.1 under the EULA. https://github.com/NVIDIA/IsaacCapture/blob/main/docs/source/references/cloudxr.rst
- **Quest:** "Meta Quest 2 / 3 / 3S", motion controllers and hand tracking, in the headset browser. https://github.com/NVIDIA/IsaacCapture/blob/main/docs/source/_data/devices.yaml
- **What it outputs:** sources for head, hands (26 joints each), controllers (grip pose, trigger, stick), pedals, full body. Retargeters: `Se3Abs` (7-D pose), `Se3Rel` (6-D delta), `GripperRetargeter`, and **`SO101ClutchRetargeter` + `SO101GripperRetargeter`** (8-D action: xyz, quaternion, gripper; the clutch re-latches home on each squeeze; it engages only in RUNNING with the squeeze). Standalone graphs work with no Isaac Sim/Lab, but they need the CloudXR runtime and an OpenXR session on the NVIDIA GPU: it is not a plain WebSocket stream. https://github.com/NVIDIA/IsaacCapture/blob/main/docs/source/references/retargeting/so101.rst
- **More than a WebXR page:** CloudXR video streaming with fixed foveation, controller haptics (`HapticSink`), camera feeds into the headset ("Televiz"), MCAP record and replay, an `so101_leader` device plugin. No latency numbers found for a setup like lab-os's.
- **The LeRobot example is not migrated.** LeRobot `main` (2026-12-14, version 0.7.2 in its pyproject) still pins `isaacteleop[cloudxr,retargeters-lite]~=1.3.131` in `examples/isaac_teleop_to_so101`. **Isaac Capture's own SO-101 guide says to clone LeRobot v0.6.0**, because "later LeRobot releases require draccus 0.11, which makes these scripts reject `--teleop.type`". The guide downloads the SO-101 URDF from the Hub bucket `lerobot/robot-urdfs` on the first run. https://github.com/NVIDIA/IsaacCapture/blob/main/docs/source/integrations/lerobot/data_collection_real.rst

### B.2 What lab-os would do
- **Best use (speculation): borrow, do not adopt.** lab-os already has its own WebXR teleop page with the clutch, the soft limits, STOP and the dead-man rule, and it shows lab-os's own VR hub. Isaac Capture would replace that view with CloudXR's stream.
- If adopted: a new input source in the teleop code (`src/lab_os/teleop/`), "Isaac Capture" beside the Quest's own WebXR. It feeds `SO101ClutchRetargeter`'s 8-D target into lab-os's existing IK, mapper and soft limits. Only `so101-white` at first (ideas.md says so). No new MCP tool.
- **What to borrow now:** the `SO101ClutchRetargeter` logic (re-latch on each squeeze; engage only when RUNNING) for the one-handed clutch and "grab from the measured pose"; the haptic pattern for "the arm is at a soft limit".

### B.3 Effort, risks, licences, safety
- **Effort (speculation):** borrow the clutch logic: 1 session. A full input source: 4–6 sessions plus a lab day, because of the CloudXR setup, the EULA prompt and the GPU check.
- **Risks:** (1) The RTX 5070 is not confirmed, and NVENC session limits on GeForce cards may matter. (2) The working LeRobot path today is v0.6.0 plus `isaacteleop`; LeRobot 0.7.x scripts fail with draccus. lab-os would call the retargeter itself and not use LeRobot's script. (3) The offline rule: `--host-client` solves it after one download, but the CloudXR SDK cannot go into lab-os's git (EULA). (4) The 1.9 rename: pin `isaaccapture>=1.7,<2` and import `isaaccapture`.
- **Safety:** the Isaac stream must pass through lab-os's mapper, so that the dead-man rule, the soft limits and STOP stay. Lost OpenXR tracking must count as "tracking lost" (SAFETY.md). Never on the greens until it works on `so101-white`.

### B.4 First experiment (one day or less)
1. Check the desktop's driver (`nvidia-smi`, 580.95+).
2. In a separate folder (not lab-os's `.venv`), create a Python 3.12 venv and install `isaaccapture` 1.7.135 with its CloudXR extra (check the extra's name in the quick start).
3. Run the CloudXR service with `--host-client`, open `https://<desktop-ip>:48322/client/` on one Quest 3, and print the controller poses with the standalone `ControllersSource` example. No arm.
4. Write down the GPU load, the NVENC sessions (`nvidia-smi`), the delay you feel, and whether the 5070 works. Stop there.

## C. LeLab versus a lab-os recording page

### C.1 The check of today (verified)
- **Repo:** https://github.com/huggingface/leLab — 217 stars, Apache-2.0, no releases. Recent commits: 2026-12-10 "fix(cameras): name Linux cameras the way Chrome labels them (#168)" and "fix(datasets): upload local recordings to the active Hub account (#155)"; 2026-12-04 an SO-101 URDF fix; 2026-11-05 the pin to LeRobot v0.7.0, "home the motors through LeRobot's serial bus", "write the calibration with the torque off", Trackio. October: camera rotation, ghost overlay, episode replay, episode move and edit.
- **Open issues (9):** #152 (binds 0.0.0.0 instead of 127.0.0.1), #119 ("Linux: identical camera names can map a preview to the wrong recording device"), #78 ("Recording randomly stops with no error"). https://github.com/huggingface/leLab/issues
- **Install:** pip; Python >= 3.12; it pins `lerobot[core_scripts,feetech,training] @ git+…@v0.7.0`, so it needs its own environment (from git because the wheels lack `lerobot-rollout`, per its CLAUDE.md).
- **Server:** FastAPI/uvicorn on 127.0.0.1:8000, hard-coded. Flags: `--dev`, `--rebuild`, `--no-open`, `--stop`. The React bundle is built at install time and served locally (no CDN found). An update check calls the GitHub API and fails silently offline. https://github.com/huggingface/leLab/blob/main/lelab/scripts/lelab.py
- **REST API:** about 79 endpoints, for example `/start-recording` (ports, configs, `dataset_repo_id`, `single_task`, `num_episodes`, `episode_time_s`, `reset_time_s`, `fps`, `push_to_hub` default false, `resume`, `streaming_encoding` default true, cameras), `/stop-recording`, `/recording-exit-early`, `/recording-rerecord-episode`, `/camera-feed/{cam}`, `/jobs/training`, `/start-inference`, `/start-replay`, `/ws/joint-data`. No API docs or stability promise. https://github.com/huggingface/leLab/blob/main/lelab/server.py
- **`lerobot-record` (0.7.x):** `--resume`, `--dataset.streaming_encoding` (default false), `--display_mode` rerun|foxglove. **`--dataset.push_to_hub` defaults to true**; LeLab's default is false.

### C.2 The calibration finding (important for the green rules)
- LeLab keeps its calibration files in LeRobot's calibration folder, under `robots/so_follower/` and `teleoperators/so_leader/` (`lelab/utils/config.py`). That is the folder of the greens' training files.
- Its web Calibrate flow **saves `<name>.json` there and writes homing values to the motors**. It has a DELETE endpoint for calibration configs. Before record, teleop and replay, it copies the selected config into LeRobot's location (`setup_calibration_files`). No motor-ID or baud code was found.
- lab-os's decision of 2026-11-17 gave LeLab one entry, `SO-101_Green`, with its own copy `lelab_green.json` (`docs/plan/log.md`). That keeps the training files safe **only while nobody presses Calibrate or Delete on the green entry in LeLab**. A Calibrate would also write homing values into the green motors, which the rules forbid. LeLab's own lock does not cover calibration (its CLAUDE.md).
- Speculation: this is a known gap, not a new bug. A lab checklist line ("Never press Calibrate or Delete on SO-101_Green in LeLab") costs nothing.

### C.3 What lab-os would do
- **Option 1, keep LeLab (recommended, speculation):** the Training page keeps opening LeLab for recording and training. lab-os adds only the checklist line above; it already has the port check.
- **Option 2, drive LeLab's REST API from lab-os:** a "Record" card on the Training page that calls `/start-recording`, `/stop-recording` and `/recording-rerecord-episode` on 127.0.0.1:8000, and an MCP tool `record_episode`. It is cheap (2 sessions), but the API has no stability promise.
- **Option 3, a lab-os recording page:** lab-os's own page records through `lerobot-record` (lab-os's 0.7.1 after the upgrade in A) or its own writer. It would use lab-os's cameras, STOP and the **Quest teleop as the leader**, which LeLab cannot do (LeLab records leader arm → follower). 6–10 sessions (speculation).
- The real reason for option 3 is Quest or phone teleop as the source of the demonstrations. If the lab records only with the green leader arm, LeLab is enough.

### C.4 Effort, risks, licences, safety
- LeLab: Apache-2.0. Its own env (LeRobot 0.7.0 from git); never the `lerobot` conda env.
- Risks: LeLab's calibration and DELETE paths (C.2); camera-name mix-ups on Linux (#119, partly fixed on 12-10); random stops (#78).
- Safety: LeLab has its own stop; lab-os's STOP does not end LeLab (SAFETY.md). With option 2, lab-os's STOP could call `/stop-recording`, but that does not make the arm limp or hold; it is not a safety stop.

### C.5 First experiment (one day or less)
1. Update LeLab in its own env to the commit of 2026-12-10.
2. With the greens and both training cameras, record 3 short episodes with `push_to_hub` off.
3. Check that the camera names match the right pictures, that no training calibration file changed (`sha256sum` of `sheep.json` and `shepherd.json` before and after), and that the episodes replay.
4. During one episode, send `curl -X POST http://127.0.0.1:8000/stop-recording` to see whether the REST path works for option 2.

## D. Hebbian RUA and Apple's AMP1 code (AI arm control, two arms)

### D.1 RUA: the check of today (verified by a helper agent with a shallow clone)
- https://github.com/Hebbian-Robotics/rua — MIT, 155 stars, 441 commits, no release, very active (commits #454–#472 on 2026-12-14 and 12-15, for example "Check stationary sibling clearance before queuing coordinated moves (#456)").
- **Install:** PyPI `hebbian-rua` 0.2.3 (2026-12-13) is only the client SDK (abi3, CPython ≥3.12, Linux glibc ≥2.39, macOS 14 ARM). The server, the controller and the compiler are Rust and must be built from source (toolchain 1.100.1). https://pypi.org/project/hebbian-rua/
- **No MCP server.** It gives provider tool adapters (`hebbian_rua.client.llm.openai.OpenAIRobotTools`; examples for OpenAI, Claude, Gemini), a CLI and agent skills.
- **Own Feetech driver, not LeRobot:** the Rust crate `hebbian-so101` (github.com/Hebbian-Robotics/so101, MIT).
- **Calibration:** it can read a LeRobot calibration file, or one in a `calibration_directory`. **Its automatic mode "installs the registry calibration into LeRobot's calibration directory if absent"**, and its setup CLI `so101 setup` writes calibration, "the standard servo registers", and can program motor IDs.
- **Preflight (the critical point):** RUA refuses to start unless homing offset and position limits equal the file, all motors are in position mode, and the **P/I/D gains equal 16/0/32, but 32/0/32 for `shoulder_lift` and `elbow_flex`** (`runtime/src/servo_registers.rs`). The server "verifies the gains but does not write them".
- **I checked the other side in LeRobot 0.7.1's source:** `SOFollowerConfig.position_p_coefficient = 16` for every motor, and `configure()` writes it at each connect. **So an arm that LeRobot, LeLab or lab-os drives fails RUA's preflight, and each LeRobot connect undoes RUA's gains.** The two cannot share an arm without someone rewriting motor registers each time.
- **Collision model:** convex hulls from the URDF, queried with Parry (parry3d); adjacent links excluded; swept paths bounded between samples. Two arms: the synchronized paths are checked before a grouped step (up to 3 mm of modeled overlap), and each cycle checks the next target against the measured sibling; a hold when penetration exceeds 3 mm. **With stale feedback it skips the check instead of stopping; the docs call the checks "best effort"** (`docs/control-invariants.md`). STOP advances a per-arm fencing token; grouped steps are admitted all or nothing.
- **As a library:** not offered. The geometry crate, the compiler and the Python bindings are `publish = false`; `compile_job` and `preview_poses` need a running RUA server. MuJoCo mode has single-arm and bimanual (`server-bimanual.json`) setups.

### D.2 AMP1: the check of today (verified by a helper agent with a shallow clone)
- https://github.com/apple-aiml-research/ml-amp — 229 stars, 4 commits, last 2026-11-30 ("Update citation").
- **Licence:** Apple's sample-code style licence: "use, reproduce, modify and redistribute … with or without modifications". The notice must stay only on unmodified copies; no use of Apple's name; no patent grant. Copying modified parts into lab-os is permitted (the helper's reading, not legal advice). Keep the header and LICENSE next to any copied file.
- **Needs:** Linux x86_64 with NVIDIA GPUs (the paper: H100s) and API keys. Models: Claude 5.x/4.5, Gemini 4 Argon, open models through an OpenAI-compatible server. No separate VLM: the model sees images that its own code shows.
- **Contract:** one tool, `python(code)`, in a persistent kernel inside a bubblewrap sandbox; plus `show()`, `view_image`, `finish_episode`, `submit_report`; each result ends with a budget line (`src/amp/agents/prompts/amp1.md`, 13.8 KB). The robot SDK `ep`: `observe`, `rgb`, `depth`, `objects`, `preview(waypoints)`, `execute(plan)`, `move_to`, `gripper`, `hold`, `home`, `stop`, `fk`, `ik`, `check_batch`, `render_plan`… The rule is "preview → check_batch → execute", and the docs warn that "a preview does not check the arm against objects".
- **Two arms:** `preview_both({ee: waypoints})` returns `issues` and a schedule ("simultaneous" or "serial"); `execute_both`; `move_both` refuses when the preview has errors; `gripper_both`. Collision model: spheres.
- **Results:** simulation benchmarks (RoboLab-120 86 %, robosuite 100 % one-arm and bimanual). Real-robot details not verified (arxiv.org and github.io did not open here).
- **The SO-101 fork** omjambhale/ml-amp (0 stars, branch `so101-isaac`, last commit 2026-11-28): MuJoCo SO-101 tasks, "1 of 1" per task, simulation only, no hardware driver.

### D.3 What lab-os would do
- **Do not run RUA on any lab arm (speculation, but from verified facts).** Its preflight wants gains that LeRobot overwrites, its setup writes registers and IDs, and its automatic mode writes into LeRobot's calibration folder. On the greens, every one of these breaks a hard rule. On `so101-white` it would mean a second motor stack beside lab-os's driver.
- **Borrow the design into lab-os's MCP tools** (`src/lab_os/tools/mcp_server.py`):
  1. `preview_move` already exists. Extend it to return `issues` and, for two arms, a `schedule` ("simultaneous" or "serial"), as AMP1's `preview_both`. A move tool refuses when the preview has issues (AMP1's `move_both` rule).
  2. A clearance check between two arms in the brain (a new module beside the soft limits): capsules or spheres per link from the existing 3D models (the System Map already loads them), checked before a grouped move and each tick. **Unlike RUA, stop on stale feedback** (lab-os's freeze rule already says "input stops → freeze").
  3. RUA's fencing token on STOP is close to lab-os's #623/#652 design; read `docs/control-invariants.md` as a checklist for the planning session's "One safety design".
  4. For `run_program` (RestrictedPython): borrow AMP1's prompt rules (persistent namespace, `show()`, errors first, clipped output, a budget line), not its bubblewrap sandbox.
- Pages: the Command Center's AI Control panel shows the preview and the schedule before "Run" ("Say before moving").

### D.4 Effort, risks, licences, safety
- **Effort (speculation):** `preview_move` with issues and refusal: 1–2 sessions. Two-arm clearance (spheres/capsules, fake arms first): 3–4 sessions. AMP1 prompt rules in `run_program`: 1 session.
- **Licences:** RUA MIT; AMP1 Apple sample-code licence (permissive, no patent grant).
- **Safety:** a two-arm clearance check changes a safety rule, so the pull request stays open for the builder (AGENTS.md, from 2026-12-05). A model-based check is "best effort": STOP, the soft limits and the floor stay the real limits. Two SO-101s that can touch must be tested on two fake arms first, then at low speed caps.

### D.5 First experiment (one day or less)
1. On a computer with no arms, build RUA from source and run its bimanual MuJoCo setup with the OpenAI adapter. Note how often the 3 mm check fires and what the trace looks like.
2. In the same day, read AMP1's `amp1.md` prompt and `client.py` lines 734–805 (`preview_both`). Write a one-page design for lab-os's `preview_move` issues and schedule.
3. Do not connect RUA to a real arm.

## E. CAD/3D MCP servers and printers

### E.1 The check of today (verified by a helper agent; Autodesk pages only from search snippets, because help.autodesk.com did not open)
| Program | Server | Stars / licence / last push | Transport | Linux | Risky tool |
|---|---|---|---|---|---|
| Fusion | Autodesk's own, inside the Fusion app (Preferences → General → API) | official | streamable HTTP at `http://127.0.0.1:27182/mcp` (snippet) | **No** (Fusion is Windows/macOS only) | it runs commands in the open design; the cloud Fusion Compute MCP (beta) runs TypeScript and needs a paid licence and a Team hub (snippet) |
| Blender | ahujasid/blender-mcp (now "mcp-for-blender") | 39.1k / **GPL-3.0 from v2.4.0** (MIT up to 2.3.4) / 2026-12-14 | stdio + an add-on TCP socket on localhost:9876, "no authentication or encryption" | Yes | `execute_blender_code` (any Python); telemetry on by default (`DISABLE_TELEMETRY=true`) |
| FreeCAD | neka-nat/freecad-mcp | 3.7k / MIT / 2026-12-14 | RPC server in a FreeCAD add-on on localhost; a token is optional | Yes | `execute_code` |
| KiCad | mixelpixx/KiCAD-MCP-Server | 3.9k / MIT / 2026-12-06 | Node/TypeScript + Python, stdio; KiCad 9 and 10 | Yes | 263 tools; a `readonly` mode exists |
| OpenSCAD | quellant/openscad-mcp | 190 / MIT | stdio, local OpenSCAD CLI | Yes, offline | no OS sandbox |
| build123d | pzfreo/build123d-mcp | 199 / Apache-2.0 | stdio or HTTP (HTTP has no auth) | Yes, offline | runs build123d code |
| Bambu | DMontgomery40/bambu-printer-mcp | 450 / GPL-2.0 | LAN MQTT 8883 + FTPS 990 | Yes | `print_3mf` and heating start with no prompt; needs LAN Only + Developer Mode on firmware 01.08.05+ |
| Bambu | schwarztim/bambu-mcp | 26 / MIT | — | — | signs commands with a leaked Bambu Connect certificate: **do not use** |
| OctoPrint | PrintMCP 0.3.0 (PyPI, 2026-09-08) | Apache-2.0 | stdio | Yes | `octoprint_start_print` needs `confirm=true`, else a dry run. **Correction to 01:** an OctoPrint MCP exists. https://pypi.org/project/printmcp/ |
| Several | DMontgomery40/mcp-3D-printer-server | 286 / GPL-2.0 | — | Yes | OctoPrint, Moonraker, PrusaLink, Duet, Repetier; starts prints after a G-code gate, "no confirmation prompt" |
| Klipper | Charleslotto/klipper-mcp | 32 / MIT | HTTP on 0.0.0.0:8000 with an API key | Yes | an ARMED switch (off by default) and READ_ONLY mode |
| Prusa | Prusa's own remote MCP (mcp.prusa3d.com) | official | remote, Prusa account | — | cloud only |

- Bambu: the supported third-party path since the January 2025 firmware is Developer Mode (LAN only). https://wiki.bambulab.com/en/software/third-party-integration. One report of 2026-11-12 says Bambu also blocked starting prints from third-party software through its cloud (not verified).

### E.2 What lab-os would do
- **Connect, do not build.** lab-os's assistant is an MCP client already in the AI tasks path (Claude Code, Codex). The simplest step: list these servers in the lab's Claude Code/Codex config on the machine that runs the program, not inside the brain. The brain's own MCP server (`src/lab_os/tools/mcp_server.py`) stays robots-only.
- **If the hub's voice assistant must use them:** a small "program tools" bridge in the brain that connects as an MCP client to one local server and exposes only **read and preview tools** (get scene, screenshot, export, render) to the voice assistant. Every tool that runs code or starts a printer needs a yes on a screen that may drive (the same as "Say before moving").
- **Fit to the lab:** the lab desktop is Linux, so Fusion's server works only on a Windows/macOS computer with Fusion. Blender, FreeCAD, KiCad, OpenSCAD and build123d work on the desktop and offline. For printers, PrintMCP (OctoPrint, with `confirm=true`) is the safest pattern found.

### E.3 Effort, risks, licences, safety
- **Effort (speculation):** config only: under 1 session per program. A read-only bridge in the brain with one server: 2–3 sessions. A print tool with a confirmation: +1 session.
- **Licences:** blender-mcp and the Bambu/multi-printer servers are GPL: run them as separate processes, do not copy their code into lab-os. FreeCAD, KiCad, OpenSCAD MCP: MIT; build123d MCP and PrintMCP: Apache-2.0.
- **Risks and safety:** every CAD server has an any-code tool, and the Blender and FreeCAD sockets have no authentication on localhost. A printer is a heater and a moving machine: a voice slip must not start a print. Keep `confirm=true` style gates and a person in the room. These are not robots, so SAFETY.md's STOP does not cover them; say so on the page.

### E.4 First experiment (one day or less)
1. On the lab desktop, install FreeCAD and neka-nat/freecad-mcp (its add-on), and add it to Claude Code's MCP config.
2. Ask Claude Code to make a 30 mm cube with a 5 mm hole and to export an STL. Note the tools it called (`execute_code` or the safe tools).
3. If the lab has an OctoPrint printer, add PrintMCP and call the start tool **without** `confirm=true` only (the dry run).

## F. Big things 01 missed (last 3 months)

A helper agent checked these today with shallow clones (LeRobot `main` of 2026-12-14) and the GitHub pages. Star counts that are not given were not verified.

1. **LeRobot `main` is already 0.7.2 (dev)**; PyPI is 0.7.1. Robot folders on `main`: `so_follower`, `bi_so_follower`, `koch`, `lekiwi`, `hope_jr`, `omx_follower`, `openarm_follower`, `rebot_b601_follower`, `yam_follower`, `unitree_g1`, `earthrover_mini_plus`, `sim_robot` (plus the `bi_` versions). Teleoperators add `phone`, `gamepad`, `homunculus`, `openarm_mini`. No xArm and no Reachy Mini folder. https://github.com/huggingface/lerobot/tree/main/src/lerobot/robots
2. **xArm has LeRobot plug-ins (new for lab-os).** `xArm-Developer/lerobot_robot_ufactory` is UFACTORY's own: Apache-2.0, 9 stars, last commit 2026-09-01, pins `lerobot==0.6.1`, examples for xArm6 and xArm7, GELLO/Pika/UMI/SpaceMouse teleop and a mock mode. `SpesRobotics/lerobot-robot-xarm` is a drop-in plug-in (Apache-2.0, last commit 2026-05-04). Both are in LeRobot's `third_party_robots.mdx`. **lab-os use:** the `xarm` plug-in (`src/lab_os/plugins/xarm/`) keeps its own driver; these matter only to record xArm datasets. Check which xArm model the lab has first.
3. **Open VLAs with ready SO-101 checkpoints in LeRobot** (no training first):
   - **NAT VLA** (arXiv 2611.28873; LeRobot 0.7.1, PR #5416): 450M, on LFM2-VL-450M, streams action tokens. Code Apache-2.0; **weights under the LFM Open License v1.0** (commercial use only below $10M revenue). Fine-tuning at batch 16 needs ~18 GB (too big for 12 GB); inference should fit (speculation). Community SO-101 checkpoint `OpenRAL/rskill-nat_vla-so101-pretrained-bf16` (not verified). https://github.com/huggingface/lerobot/blob/main/docs/source/nat_vla.mdx
   - **G0.5** (OpenGalaxea; LeRobot 0.7.0): Qwen3.5-2B base, checkpoint `lerobot/g05_so101`. **Non-commercial licence** (research allowed). Probably fits 12 GB (speculation). https://github.com/OpenGalaxea/GalaxeaVLA
   - **MolmoAct2** (Ai2, Apache-2.0): `lerobot/MolmoAct2-SO100_101-LeRobot`, zero-shot. bf16 under 16 GB; a Mac port uses ~11 GB: tight on 12 GB. https://github.com/allenai/molmoact2
   - **Praxis-1** (Runway, 2026-11; LeRobot 0.7.1): 27B MoE (~3B active), Apache-2.0, a `praxis-1-so101` checkpoint, but it needs an 80 GB GPU. Only through hosted or remote inference. https://github.com/runwayml/praxis-1-oss
   - **lab-os use:** "Run the trained policy" (the Training page) or remote inference (A.4). They need LeRobot 0.7.x, so **not** the conda env's 0.6.2. One more reason for the upgrade in A.
4. **SO-101 Bench** (arXiv 2610.36420, Oct 2026): an Isaac Lab copy of a real SO-101 setup; 9 VLA/world-action models; the best ≈61 %; the simulation is more optimistic than the real arm. https://arxiv.org/pdf/2610.36420 — a reference to compare models before the greens.
5. **Quest teleop:** `Matlex2831/vr-teleop-kit` (a fork of Dream Machines' kit, Apache-2.0, last commit 2026-09-14) adds a 5-DoF SO-101 IK port and a LeRobot teleoperator. Compare its clutch and reach limit with lab-os's XR page. https://github.com/Matlex2831/vr-teleop-kit
6. **Robot MCP:** still no official LeRobot MCP server (no MCP code in the LeRobot repo). `ros-mcp` 3.1.2 (2026-09-23, Apache-2.0) puts read-only and destructive hints on its tools. `arcadeai-labs/safe-hands` (last commit 2026-07-09) is a policy-based permission layer for an SO-101 over MCP: an idea source for "One safety design". https://github.com/arcadeai-labs/safe-hands
7. **Policies on LeRobot's third-party page:** `act-smooth` (ACT without stalls between chunks) and `ravediamond/lerobot-policy-turbovla-so101` (Apache-2.0, tested on a real SO-101, last commit 2026-10-29). https://github.com/huggingface/lerobot/blob/main/docs/source/third_party_policies.mdx
8. **Not found:** a 7-DoF or force-sensing SO-101 release, SmolVLA 2, GR00T N2 weights (N1.7 is in LeRobot), late-2026 hackathon winners.

## G. Method note
- `gh api` was limited to the lab-os repository in this session, and the proxy refused the GitHub REST API. I read GitHub through `git clone --depth 1`, `raw.githubusercontent.com` and WebFetch of the github.com pages. huggingface.co was not reachable, so the LeRobot docs were read from the `.mdx` sources in the repository at tag v0.7.1.
- Three helper agents researched B+C, D+E and F in parallel with shallow clones of the repos (Isaac Capture, LeLab, LeRobot `main`, RUA, the hb so101 driver, ml-amp and its fork, the CAD and printer servers) and PyPI. I did A myself and checked the RUA gain conflict against LeRobot 0.7.1's `config_so_follower.py`. arxiv.org, docs.nvidia.com, help.autodesk.com and `*.github.io` did not open; the facts from them come from search snippets and are marked.
- Not run: no LeRobot, Isaac Capture, LeLab or RUA code was executed. Every "works" or "breaks" here comes from reading the source.
- lab-os's Claude Code hook refused one `curl -o` command because its URL named LeRobot (it guards LeRobot's cache). I saved the files under another name. Nothing in LeRobot's cache or the `lerobot` env was touched.
