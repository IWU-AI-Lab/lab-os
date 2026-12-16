# 33: Layer 2, the motion executor

Topic: can lab-os change a moving target smoothly, at once, every time? Date of the research: 2026-12-15. Code: `origin/main` at `3df1e08b` (read with `git show`; nothing in the repo was changed or run).

Marks: **verified** = I opened the source. **unverified** = a search summary or a secondary page only. **measured** = I ran a small script in the scratchpad (not the repo; the script and the machine are named). **estimate** = my own calculation; the text says how.

The soft cancel (`TeleopLoop.soft_stop`, the result "cancelled", replace / queue / modify / pause) is in round3/22-realtime-robots.md, section 3.3–3.4. This report does not repeat it. Layer 2 below is the general form of it: a brake is a target with zero speed.

## Summary (read this first)

1. **The bus is not the limit.** LeRobot measured a sync read of the six SO-101 positions at p50 1.00 ms, p99 1.09–1.22 ms, and a 30 Hz record tick with 2.1 ms of work (mean). Teleop at 60 Hz ran with no error (verified, LeRobot PR #4672). A sync write of six goals has no answer and is about 26 bytes, 0.3 ms on the wire (estimate). A 100 Hz loop with a read and a write in each tick uses about 2 ms of each 10 ms.
2. **The Python loop is the limit.** The teleop loop runs on the brain's one asyncio event loop: `asyncio.sleep(20 ms)`, then the work, so it ticks about 48 times a second. Under load, ticks were late by up to 25 ms (54 ms before a fix). Every bus call blocks the event loop, and a lost servo reply blocks it for about 50 ms (verified: GOTCHAS 2026-12-02, LeRobot's timeout code).
3. **Today a move cannot change its target.** A `Motion` is a fixed list of waypoints. A new target needs STOP (a freeze that ends the task) or the end of the move. Each step of `pick_at` starts and ends at rest, then waits 0.5 s (`HOLD_S`) + 0.2 s (`SETTLE_S`), and maybe a trim move. Five steps give at least 3.5 s of fixed waits (verified in the code).
4. **The driver does not read the servos during a move.** `read_joints` gives the last command, so the executor does not know the real position or speed. The elbow was up to 3° behind its command (verified: GOTCHAS 2026-12-08, issue #691).
5. **Ruckig fits.** It is MIT-licensed, has Python wheels for Python 3.12 (Linux x86-64, macOS arm64), and MoveIt 2 uses it as the jerk-limited filter of MoveIt Servo. A new 6-joint target from a moving state took a median 2.9 µs and at most 134 µs per call in Python (measured, Apple M3 Pro). That is less than 1 % of a 20 ms tick.
6. **The STS3215's own profile does not fight a host trajectory.** LeRobot writes `Acceleration` = 254 (254 × 8.7 °/s² ≈ 2,210 °/s²) and leaves the speed at 0 (= the top speed, about 270 °/s). A host plan with an acceleration of 300–600 °/s² stays far below that (verified registers; the comparison is an estimate).
7. **Expected numbers with layer 2 in its own thread:** target → first command ≤ 12 ms at 100 Hz, ≤ 22 ms at 50 Hz; first servo motion about 10–20 ms later (estimate). Brake from the lab's AI speed (30 °/s) in 0.2 s and 3° (about 1.3 cm at 25 cm reach). Today's ramp needs 0.5 s and 7.5° (estimate; Ruckig numbers measured for 120 °/s).
8. **Every part of layer 2 touches a safety rule** (the speed caps, the floor, the soft limits, the freeze when input stops). Its pull requests stay open for the builder (`AGENTS.md`, from 2026-12-05).

## 1. The motion path today

### 1.1 From an AI tool to the servos (SO-101)

| Step | What happens | Time | Source |
|---|---|---|---|
| 1. The tool call | `move_to` plans the whole path first: one IK waypoint for each 1 cm (`LINE_STEP_CM`), more where a joint turns more than 5° (`SUBSTEP_DEG`). `pick_at` tries each pick angle with `_reaches` (IK, 120 iterations at most) before it moves. | IK is pure Python, damped least squares, 4 joints. One iteration = 5 forward kinematics + a 4 × 4 solve ≈ 0.14 ms. Up to 80 iterations per waypoint. A 10 cm move: about 5–110 ms, **on the event loop**. | Code (verified). Time: estimate from my own FK script of the same shape (21.8 µs per FK, M3 Pro). |
| 2. The checks | Soft limits (3° inside the real ones), the per-call limit (30° per joint, 10 cm), the floor (0.8 cm in the lab, 20 samples on a joint-space line), May drive, one controller. | < 1 ms | Code, `config/venues/lab.yaml` (verified) |
| 3. The start | `start_motion` starts from `read_joints() | held_goal`. The next tick picks it up. | 0–20 ms | Code (verified) |
| 4. Each tick | `_step_motion`: the furthest joint advances by `budget` degrees; all joints arrive together. Top speed = 60 °/s × the speed scale (lab cap 0.5) = **30 °/s**. Modes: constant speed (`move_to`, `pick_at`: the speed jumps at the start and the end), 0.5 s ramps (`smooth`, named poses), half-cosine steps (`pendulum`, the wave). | — | Code (verified) |
| 5. The driver | `move_joints` clamps to the limits and to 120 °/s × the speed scale, then one `sync_write("Goal_Position")`. No read while driving. | about 0.3 ms on the wire + USB (estimate) | Code (verified) |
| 6. The servo | Position mode, P = 16, I = 0, D = 32 (LeRobot `configure()`); `Acceleration` 254; speed 0 = top speed. Loaded joints hang 2–3.5° low. | The elbow up to 3° behind the command while it moves | LeRobot v0.6.1 code; GOTCHAS 2026-11-12, 2026-12-08 (verified) |
| 7. The end | The last waypoint is sent for 0.5 s more (`HOLD_S`), then the loop holds the goal (`hold_goal`, issue #693), waits 0.2 s (`SETTLE_S`), reads the motors, and maybe makes one trim move (+ 0.2 s). | ≥ 0.7 s per move | Code (verified) |

**Loop timing (measured in the lab, verified in GOTCHAS):** 48 ticks a second with 16 test pages; the slowest tick 27 ms (2026-12-01). With 22 pages: late by up to 54 ms before the `/api/status` fix, up to 25 ms after it; input to command 21 ms normally (2026-12-02). The loop writes "the arm loop was late by … ms" for a tick more than 100 ms late.

**What follows from the code:**
- `run()` sleeps 20 ms after the work, not until a deadline. So the rate is below 50 Hz, and `dt` changes from tick to tick. The motion uses the real `dt`, so the path stays right, but the speed steps follow the jitter.
- The bus calls (`sync_write`, `sync_read` in `stop()` and `read_health()`) run on the event loop. The xArm driver already has its own I/O thread (GOTCHAS 2026-10-29); the SO-101 driver does not.
- LeRobot 0.6.1 (the version in `uv.lock`) uses the pure-Python `feetech-servo-sdk`. Its patched timeout is the packet time + 50 ms, so a lost reply blocks for about 50 ms (verified, LeRobot v0.6.1 `feetech.py`). LeRobot 0.7.0 (2026-11-05) moved to `rustypot` (Rust, releases the GIL during the whole exchange). A lost reply there cost 52 ms (verified, PR #4672 and the v0.7.0 notes).
- STOP is fast. `stop()` reads the positions (about 1 ms) and writes them as the goal. The servo then brakes with its own 2,210 °/s²: from 30 °/s in about 14 ms and 0.2° (estimate). This stays as it is.
- The fake arm (`FakeArm`) arrives at each command at once. It has no servo lag, no sag and no time stamps in its `log`.

### 1.2 The Raspbot

- The brain sends one JSON line per command over TCP (port 8765): `{"drive": [fl, rl, fr, rr]}` (−1 … 1 of the car's cap), `{"stop": true}`, `{"look": [pan, tilt]}`. The wheels get each new speed at once: no ramp in the brain or on the car (verified, `driver.py`, `robots/raspbot/lab_os_raspbot.py`).
- On the car: a watchdog stops the motors 0.5 s after the last command; a check runs every 50 ms. Forward motion stops at 200 mm (ultrasonic), checked in each drive command and every 50 ms. An AI forward drive needs a fresh reading. These are the only reflexes that do not need Wi-Fi (verified).
- In the brain: the pages' desk ticks every 0.1 s (`TICK_S`), and a page's input times out after 0.3 s. An AI move (`moves.Mover`) checks every 20 ms (`STEP_S`), lasts 5 s at most, and stops early by the car's calibrated roll-on. The calibration's defaults: start delay 0.1 s, picture delay 0.3 s; `steer.py` says a picture shows the car "about half a second ago". The AI's drive slows before an object because a fast car came as near as 5 cm (verified, code docstrings).

## 2. The servo bus (STS3215 on the SO-101, 1 Mbps)

| Quantity | Number | Mark |
|---|---|---|
| Sync read, 6 positions | p50 1.00 ms, p99 1.09–1.22 ms (300 reads); mean 0.92 ms with rustypot, 1.00 ms with the old SDK (200 reads) | verified, [LeRobot PR #4672](https://github.com/huggingface/lerobot/pull/4672) and its comments |
| A full record tick (read the follower and leader, write the follower) | mean 2.1 ms, worst 2.4 ms at 30 Hz; 0 of 478 ticks over budget | verified, same |
| Teleop rate | 60 Hz for 20 s on two SO-101 pairs, no error | verified, same |
| Lost reply | 52 ms (rustypot); about 50 ms (0.6.1 patch) | verified |
| Sync write, 6 goals | 4 header + 1 address + 1 length + 6 × 3 + 1 checksum ≈ 26 bytes ≈ 0.26 ms at 10 bits per byte; no answer | estimate |
| Sync read of position + speed + load (registers 56–61, 6 bytes per servo) | about 1.2–1.4 ms | estimate from the 1.00 ms above |
| Wire limit | about 4 ms for a read and a write: up to 250 Hz on the bus alone | estimate |
| Servo top speed | 0.222 s/60° (45 RPM ≈ 270 °/s) at 12 V | verified, [Waveshare ST3215](https://waveshare.com/wiki/ST3215_Servo) |
| Resolution | 4096 steps per turn (0.088°) | verified, same |
| `Acceleration` (address 41) | 0–254, unit 8.7 °/s²; 0 = no limit. LeRobot writes 254 (≈ 2,210 °/s²) and `Maximum_Acceleration` 254 | verified, [Waveshare memory table](https://docs.waveshare.com/Memory_Map_Explanation/ST_Servo_Memory_Map_Explanation); LeRobot v0.6.1 `configure_motors` |
| Running speed (address 46) | 0 = the top speed | verified, Waveshare memory table |
| Dead zone (addresses 26, 27) | 0–16 steps | verified, same |

**Does the servo's own profile fight a host trajectory?** A small risk only. With `Acceleration` 254, the servo reaches 30 °/s in about 14 ms and 120 °/s in about 54 ms (estimate). A host plan at 300–600 °/s² never asks for more, so the servo follows the plan, with its P-loop lag. Do not lower `Acceleration`: a low value adds a second ramp on top of the host's ramp, and the two together add lag. The real fight is the P-loop's lag and the sag (2–3.5°). Only a reading of each tick shows them. Feetech documents no internal trapezoid planner for streamed goals (verified: the memory table says only "acceleration/deceleration"). Measure it (section 5).

**The green arms:** `Acceleration` and the P/D gains are in the servo's RAM, and LeRobot writes them at each connect. Layer 2 does not need to change them. It changes no ID, baud rate, firmware or calibration.

## 3. Online trajectory generation

| Option | Licence, state | Online retarget from position + speed + acceleration | Jerk limit | Hard speed / acceleration limits | Fit for a 50–100 Hz Python loop |
|---|---|---|---|---|---|
| **Ruckig Community 0.19.4** | MIT; 1,490 stars; last push 2026-11-30; used by MoveIt 2 and CoppeliaSim (verified) | Yes: each `update()` plans from the current state; a new target = a new plan | Yes | Yes (position limits only in Pro) | **Yes.** 2.9 µs median, 134 µs at most for 6 joints with a new target every tick (measured, M3 Pro) |
| Reflexxes Type II | LGPL-3.0; last push 2015 (verified) | Yes | No (Type II = acceleration limits) | Yes | No: not kept up |
| toppra | MIT; 955 stars; active (verified) | No: it times a given path offline | Optional | Yes | For a whole path before a move, not for each tick |
| Critically damped 2nd-order filter on the target | — | Yes | No: the acceleration jumps when the target jumps | No: needs a clamp, and a clamp makes a kink | Simple, but no guarantee |
| 3rd-order filter (two in a row) + clamps | — | Yes | Smooth, but not limited exactly | Clamps only | A fallback with no new package |

**Ruckig facts (verified, [README](https://github.com/pantor/ruckig), [benchmark](https://docs.ruckig.com/benchmark.html)):** it plans to a target position, speed and acceleration from any start state, time-optimal. The Python module is `pip install ruckig`. The control interface can be position or velocity: "a stop trajectory or visual servoing can be easily implemented with the velocity interface". Phase synchronization gives straight lines in joint space when the start state allows it. Benchmark: mean below 1 µs per DoF, worst below 25 µs per DoF on an Apple M1. **Limits of the Community version:** intermediate waypoints go to a cloud API (not real time, and lab-os must work offline), so do not use them. The tracking interface and position limits are Pro only. No Linux aarch64 wheel for Python 3.12 is on PyPI (a Jetson or a Pi needs a source build) (verified, PyPI file list).

**MoveIt 2 does the same thing.** `RuckigFilterPlugin` (MoveIt Servo's online smoothing) takes each new command as the target, plans from its own last position, speed and acceleration, and sends the next sample (verified, `moveit_core/online_signal_smoothing/src/ruckig_filter.cpp`).

**A task-space target (pick_at's Cartesian goal).** Two ways:
- **A. IK once for each new target, then plan in joint space.** IK runs only when the target changes (1–10 times a second). The path is not straight in Cartesian space, so the floor check must sample the planned trajectory (below).
- **B. Plan in task space (x, y, z, tool angle: 4 DoF), then IK at each tick from the last joints.** The path is a straight line near the table, like `move_to` now. A warm start needs 1–3 iterations: about 0.15–0.45 ms per tick (estimate from my FK script). If the IK misses by more than 0.5 cm in a tick, brake and report "unreachable".

Recommendation: B for the last centimetres (down to the grasp, the lift, the place) and A for the long moves in free space. The existing IK is fast enough for both. Do not run it on the event loop: today a long `move_to` plans all its waypoints there (up to about 100 ms, estimate).

## 4. The design of layer 2

### 4.1 One executor per robot, in its own thread

1. **Its own thread at a fixed rate** (100 Hz for the SO-101; 50 Hz is enough if the thread is not possible). Sleep until the next deadline (`time.perf_counter`), not for a fixed time. The thread owns the bus: the sync write, a sync read of position + speed + load each tick, and the health reads (temperature, voltage) between ticks. The asyncio side only puts commands in and reads the state.
2. **The input: one "goal" object, replaced at any time.** It has the target (joints, or a gripper point + tool angle), a top speed (≤ the venue's cap), "arrive with zero speed" or a pass-through speed, a deadline and an ID. A new goal replaces the old one at the next tick. Sources: the AI tools (as today), the live model through the tools, a reflex (brake, back off), and a tracked object (the goal moves with it).
3. **Each tick:** take the newest goal → (task space: Ruckig on 4 DoF, then a warm-start IK) → Ruckig on 6 joints from the last commanded position, speed and acceleration → the safety checks (4.2) → write → read → events (4.3).
4. **The state for the next plan:** Ruckig's own output (the command), not the reading. A reading has the servo's lag and noise. Use the reading for the checks and the events only. At the start, or after a freeze, start from the reading with zero speed (as `start_motion` now does with `held_goal`).
5. **A blend instead of a stop between steps.** `pick_at` becomes one chain: above → down → close → lift. Ruckig Community has no local waypoints. So switch to the next target a little before the arrival (for example 1 cm or 50 ms before) with a pass-through speed. Ruckig then makes the change smooth. At the grasp the speed must be zero.
6. **The end of a move:** "arrived" when the reading is within tolerance and the speed is near zero. Then the 0.5 s hold and the 0.2 s wait are not needed. The trim (issue #693) can then be a small new goal with no stop.
7. **A moving target** (an object that a person moves): the tracker gives a place 1–10 times a second, late by 0.3–0.5 s. Estimate its speed with a simple filter, and give Ruckig the target position + that speed. Hold a distance (for example 3 cm above) until the object stands still for 0.5 s, then go down. If no new place comes for 1 s, the goal becomes "brake and hold" (the freeze when input stops, for a live goal).

### 4.2 The safety rules on every tick

| Rule | Today | In layer 2 |
|---|---|---|
| STOP | `stop()`: read, then write "hold here"; the loop freezes | The same, and it ends the goal. STOP never goes through Ruckig. The thread checks the STOP count first in each tick. |
| Speed caps | `deg_per_s` × the speed scale in `Motion`; the driver's 120 °/s × the scale | Ruckig's top speed = the venue's cap. The driver's clamp stays as the net. The executor must stay below it, or the clamp makes a kink. |
| Soft limits | Each target clipped once, before the move | The target is clipped before each plan. Ruckig Community has no position limits, and a brake can overshoot a target that is near. So each command is also clamped. A clamp in a tick = a "limit" event and a brake. |
| The floor | 20 samples on a straight joint-space line, before the move | Sample the **planned trajectory** (Ruckig gives it whole) at 20 points with FK (about 0.5 ms) before a new goal is taken. A goal that fails keeps the old plan and gives "refused: below the floor". Task space (B) checks z on each tick too. |
| The per-call limit (30°, 10 cm) | Each tool call | It means little for a goal that changes. The builder decides: keep it for the slow task loop, and give the live session a limit per second of motion, or a limit on the distance from the last goal that a person saw. |
| One controller at a time | `who_has_control`, `motion_active` | The same: one owner of the goal. Teleop input, the AI tools and a reflex never write the goal at the same time. |
| The freeze when input stops | Teleop: 0.25 s with no input; the AI: a cancelled tool = STOP | A live goal that is not renewed (tracker or model gone) becomes a brake after a set time. A cancelled tool stays a STOP. Only the brain's own brake request (the soft cancel) brakes and holds. |
| Contact | None during a move (only `max_load_pct` 80 % for the trim) | Each tick reads the load. A load over the limit with the error growing = "blocked": brake, hold, report. |

**Which pull requests stay open for the builder:** all of these, because each changes a safety rule: the thread that owns the bus (it is the STOP path), the executor in place of `_step_motion` (the speed caps), the floor and limit checks on the trajectory, the live goal's timeout, the change of the per-call limit, and the contact brake. Only the measurement tools in section 5 (time stamps, a servo model in the fake arm, a script) change no rule.

### 4.3 Events (layer 2 → layer 3 and the pages)

`goal_taken` (ID, the plan's time), `progress` (every 0.25 s: % of the path, the time left), `retargeted` (old and new ID), `arrived` (cm off, measured), `stopped_short`, `braked` (why: cancel, reflex, timeout), `refused` (the rule and a sentence), `blocked` (joint, load), `limit` (joint), `feedback_lost` (2 reads in a row failed: brake). They are short JSON lines on the brain's message bus, beside `arm_command`. The model gets them as events, not as answers it must wait for (round 3, section 3.5).

### 4.4 The Raspbot

- **Targets are speeds:** forward, sideways and turn (3 DoF, the mecanum wheels), not positions. Ruckig's velocity interface fits. It gives a smooth change of speed and heading, with a set acceleration and jerk. Send at 20 Hz (today the desk sends at 10 Hz, and the car's watchdog needs one command each 0.5 s).
- **The brain's picture of the car is late:** pictures about 0.3–0.5 s, a start delay of about 0.1 s, and a roll-on after the stop. `steer.Steering` already corrects for the delay. A live goal ("go to the chair") becomes a heading and a speed that the picture corrects 1–5 times a second.
- **Reflexes over Wi-Fi are not safe.** Only the car's own reflexes act with no network: the watchdog and the 200 mm front stop, both every 50 ms. A smooth ramp on the car would need a change of the car's program (the brake must stay instant). Keep the stop instant, and ramp only the speed-ups. A change of the car's program touches the watchdog and the front stop: it stays open for the builder.

## 5. Expected numbers, and the first experiment

### 5.1 Expected numbers

| Quantity | Today | With layer 2 | How I got it |
|---|---|---|---|
| A new target → the first new command | No new target during a move. A new move: IK planning (5–110 ms) + 0–20 ms to the next tick | ≤ 12 ms at 100 Hz (≤ 10 ms to the tick + < 0.2 ms Ruckig + ~0.3 ms IK + ~1 ms write); ≤ 22 ms at 50 Hz | estimate; Ruckig measured |
| The first motion of the servo | + about 10–20 ms (P loop, acceleration 2,210 °/s²) | the same | estimate, not measured; measure it |
| Intent → motion (layer 2 only) | — | ≤ 35 ms at 100 Hz, ≤ 45 ms at 50 Hz: inside the 50 ms goal | estimate |
| Brake from 30 °/s (the lab's AI speed) | Soft cancel plan (round 3): 0.5 s, 7.5° | a = 300 °/s², j = 3,000 °/s³: 0.2 s, 3° (~1.3 cm at 25 cm) | estimate (Ruckig-style profile: t = 2·√(v/j), distance = v·t/2) |
| Brake from 120 °/s (speed cap off) | 0.5 s, 30° | a = 400, j = 4,000: 0.40 s, 24° | measured, Ruckig, M3 Pro |
| STOP from 30 °/s | ≤ 20 ms to the tick + about 14 ms of servo braking, about 0.2° | the same (unchanged) | estimate |
| Jerk of the commands | `move_to`: the speed jumps 30 °/s in one tick (about 75,000 °/s³); ramps: about 3,000 °/s³ at the corners | ≤ j_max at all times, also at a retarget | estimate from the code |
| Fixed waits in one `pick_at` | ≥ 3.5 s (5 × 0.7 s) | about 0 (the reading says "arrived") | code |
| Ruckig per tick (6 joints, new target) | — | median 2.9 µs, p99 5.2 µs, max 134 µs | measured, M3 Pro |

1° at the shoulder ≈ 0.44 cm at 25 cm reach (estimate: 25 cm × π/180).

### 5.2 The first experiment (fake arm, about one day, no real arm)

Start: `uv run lab-os serve --fake so101`. Nothing real moves. The builder's no-test rule is in force: the experiment is a script that the builder starts, not `pytest`.

1. **Baseline, no code change.** A script subscribes to the arm messages and records each `arm_command` with a monotonic time stamp. It runs 30 `move_to` and 10 `pick_at` calls through the MCP tools, at the lab's speed scale (0.5). Measure: the tick period (median, p99, max), call → first changed command, the speed, acceleration and jerk of the commands (differences / dt), and the fixed waits between steps. Do the same with the 16-page load of the 2026-12-02 bench.
2. **A servo model in the fake arm (no safety change).** A first-order lag (τ about 30–60 ms, a guess), an acceleration limit of 2,210 °/s², a top speed of 270 °/s, and a sag of 2–3° on the shoulder and the elbow. Then `read_measured` means something on the fake arm. Fit τ later on the real arm (step 5).
3. **The executor behind a setting (a branch; the pull request stays open).** Ruckig in a thread at 100 Hz. The script gives a new random reachable goal at a random time 0.3–3 s into each move, 1,000 times, and a brake request 200 times. Measure: goal → first changed command (p50, p99), the jerk at each retarget, the brake time and distance against the prediction, soft-limit and floor breaks (must be 0), and STOP → freeze (must stay ≤ one tick).
4. **Pass marks:** tick period p99 ≤ 12 ms at 100 Hz under the page load; goal → command p99 ≤ 20 ms; jerk ≤ j_max at all times; 0 limit or floor breaks; STOP unchanged.
5. **Later, on `so101-white` (the builder present, a hand at STOP):** read position and speed each tick during slow moves, to measure the servo lag, the first motion after a command, and the P-loop overshoot at a brake. Use small moves at 30 °/s over the table, not near the floor.

## Method

**Code read (origin/main, `git show`):** `src/lab_os/teleop/loop.py`, `teleop/jog.py`, `robots/fake.py`, `robots/base.py`, `plugins/so101/driver.py`, `tools/robot.py` (`_run`, `_follow`, `_trim`, `move_to`, `gripper`), `tools/robot_pick.py` (`pick_plan`, `pick_at`), `tools/robot_rules.py`, `kinematics.py`, `plugins/raspbot/driver.py`, `moves.py`, `steer.py`, `follow.py`, `calibration.py`, `robots/raspbot/lab_os_raspbot.py`, `config/venues/lab.yaml`, `config/robots/so101.yaml`, `pyproject.toml`, `uv.lock`. `grep` in the scratchpad copies of `docs/dev/GOTCHAS.md` and `docs/plan/ideas.md` for tick, jitter, 50 Hz, sync_read, baud, latency, lag, servo, trail, sag, jerk, event loop, Raspbot delays.

**Ideas check:** "Faster AI arm control" and "SO-101 AI/VLA control robustness" (stage 2: servo load in `arm_status`) in `ideas.md` are related. Neither has an online trajectory generator or a bus thread for the SO-101. The servo load reading here is the same as stage 2's idea; layer 2 uses it for the contact brake.

**GitHub (`gh api`):** huggingface/lerobot: the tree, `feetech.py` at `v0.6.1` and on `main`, `so_follower.py` at `v0.6.1`, PR #4672 (body and comments), the v0.7.0 release notes, the issue search. pantor/ruckig: repository facts, README, releases, `examples/01_position.py`. moveit/moveit2: `ruckig_filter.cpp` and `.hpp`. hungpham2511/toppra and Reflexxes/RMLTypeII: repository facts. PyPI JSON for `ruckig` and `lerobot`.

**Web:** searches: "STS3215 sync read 6 servos time ms 1Mbps loop rate LeRobot so101"; "STS3215 memory table acceleration register 41 …"; "Feetech STS3215 streaming goal position jerky acceleration register …". Pages opened: docs.ruckig.com/benchmark.html, the Waveshare ST servo memory table, the Waveshare ST3215 wiki.

**Measured (scratchpad only, Apple M3 Pro, Python 3.12):** `round4/bench33/rk.py` (Ruckig 0.19.4 through `uv run --no-project --with ruckig`: 5,000 updates, 6 DoF, 50 Hz, a new random target every tick; a velocity-interface brake). `round4/bench33/fkbench.py` (my own pure-Python FK of the same shape as `UrdfKinematics.frames`; not the repo's code). The lab desktop's CPU is different: its times will differ.

**Failed or not found:** the STS3215 datasheet PDF (core-electronics) was images only, so I could not read it. I found no measured number for the STS3215's own lag from a goal write to the first motion, and no Feetech document of its internal profile for streamed goals. The GitHub API refused one call with a redirect (`>`) because the guard hook matches the text of LeRobot's repository name; I then read the files with no write.
