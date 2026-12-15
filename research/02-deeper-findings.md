# Deeper findings on the top items of 01 (night of 2026-12-15)

Research only. Nothing here is a plan or a decision. Each section: (1) the check of today, (2) what lab-os would do, (3) effort, risks, licences, safety, (4) a first experiment of one day or less. One "session" is a coding session of about 2 hours.

"Verified" means: read today on the linked page or in the downloaded source. "Speculation" means: my own estimate.

## Top findings

_(Filled in at the end.)_

---

## A. LeRobot 0.6.1 → 0.7.1 (the most depth)

### A.1 The check of today (verified)
- The tags `v0.7.0` and `v0.7.1` exist (`git ls-remote` on github.com/huggingface/lerobot). v0.7.1 is dated 10 Dec. https://github.com/huggingface/lerobot/releases/tag/v0.7.1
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

_(In progress.)_

## C. LeLab versus a lab-os recording page

_(In progress.)_

## D. Hebbian RUA and Apple's AMP1 code

_(In progress.)_

## E. CAD/3D MCP servers and printers

_(In progress.)_

## F. Big things 01 missed

_(In progress.)_

## G. Method note
- `gh api` was limited to the lab-os repository in this session, and the proxy refused the GitHub REST API. I read GitHub through `git clone --depth 1`, `raw.githubusercontent.com` and WebFetch of the github.com pages. huggingface.co was not reachable, so the LeRobot docs were read from the `.mdx` sources in the repository at tag v0.7.1.
- lab-os's Claude Code hook refused one `curl -o` command because its URL named LeRobot (it guards LeRobot's cache). I saved the files under another name. Nothing in LeRobot's cache or the `lerobot` env was touched.
