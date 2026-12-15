# Next-level abilities for the lab's arms and the Raspbot (round 2, 2026-12-15)

Research only. Nothing here is a plan or a decision. The builder decides what goes into `docs/plan/ideas.md`.

**Marks.** `verified` = I opened the page, the arXiv abstract or HTML, or the GitHub API on 2026-12-15. `unverified` = a search summary only. "Speculation" = my own estimate. The lab GPU is the RTX 5070 with 12 GB (`docs/plan/log.md`).

## Top ideas

1. **The lab's own world model (LeWorldModel, 15M parameters):** train it on the lab's own arm and Raspbot video. It gives a live "surprise" signal when something unexpected happens, and a "stuck" signal for the Raspbot.
2. **Feel without sensors:** a learned model of what the servos read in free air. The difference is touch: touch-down on an object's top, weight, a bump, a slip.
3. **"Check yourself":** so101-white finds out by itself that the stand camera moved or that the gripper changed, and it measures the camera again with no printed sheet.
4. **AI tasks write their own training data:** each successful AI task becomes a demonstration. A small local policy learns the skill and then works with no internet and no cost per call.
5. **Coach mode:** a trained policy drives; you take over with the Quest when it goes wrong. Each takeover is saved as a correction, and the policy trains on it.
6. **Night school:** at night, with no motion, the lab studies the day's failed AI tasks. In the morning it shows measured causes and proposed fixes for the builder to approve.
7. **The Raspbot as the arm's moving eye:** one AI task drives both robots. The car goes to a side view that the arm's cameras do not have, and an AprilTag on the arm's base gives positions in the arm's frame.

---

## What the AI can and cannot do today (read before the ideas)

From `docs/guides/ai-control.md`, `src/lab_os/tools/robot_pick.py`, `src/lab_os/plugins/so101/driver.py`, `docs/dev/driving-model.md`, `docs/plan/ideas.md` and `docs/dev/GOTCHAS.md`:

- **The arm:** an AI moves so101-white through `move_to`, `pick_at`, `place_at` and `run_program`. `find_object` (YOLOE + colour) finds objects; the stand camera's table map is a flat homography from a printed ChArUco sheet. `pick_at` has a wrist-camera correction (#692). The brain logs every call with before and after pictures (`logs/ai-tools/`). AI Tasks run the loop in the brain, with memory notes (#569) and **Continue** (#694).
- **Why picks fail:** sag of up to 3.5°, a −4.7° shoulder offset that the builder found by hand (log 2026-11-24), height parallax, and jaws that close above a piece (GOTCHAS 2026-11-24). `ideas.md` puts single-shot picks of 3.2 cm bricks near 10 %. The servo load is read (`read_health`, `load_pct`), but it is used only to skip the sag trim above 80 %.
- **The Raspbot:** no encoders and no gyroscope. The brain measures moves in pictures. OmniVLA-edge was tested and rejected (22 of 48 paths right, #661).
- **Trained policies:** SmolVLA on 50 green-arm episodes gave about 30 % (`FEATURES.md`). The policy runs through the `lerobot` conda env's `lerobot-rollout`.
- **Rules that shape every idea:** no unattended physical trials (`builder-vision.md`, "Prometheus"); the green arms' calibration is read-only; one controller at a time; the floor 0.8 cm above the table.

## Numbers that set the bar (SO-101 and similar, 2026)

| Result | Source |
|---|---|
| SmolVLA on SO-101 pick-place: 90 % in distribution, 50 % out of distribution; ACT 70 % / 40 %. 50 demonstrations. | SmolVLA paper, Table 4. `verified` https://arxiv.org/html/2506.01844 |
| Independent SO-101 test, 100 demonstrations per task, 4 tasks: π0.5 56 %, Wall-X 51 %, ACT 34 %, SmolVLA 32.5 %. Recovery after a failure: 31 %, 21 %, 6 %, 3 %. Over 90 % of failures show grasp instability and repetition loops. | Qiu & Yu. `verified` https://arxiv.org/html/2606.08881v2 |
| A hobbyist's ACT on SO-101: 40 % → 96.7 % (29/30) in three rounds of "evaluate, diagnose, collect more data where it fails". 118 episodes. Only the data changed. | `atomictan/lerobot-so101` (Apache-2.0, 2 stars, push 2026-09-01). `verified` |
| HIL-SERL on SO-101: 70 % autonomous grasp after about 3 h (about 600 episodes) with human interventions. | `ggand0/hil-serl-so101` (MIT, 15 stars, push 2026-04-26). `verified` |
| SO-101 handover with logged causes of failure: 53 % → 74 % → 94 %. Contact from joint lag and load: 10/10 in a blind test. Tip error 13.5 → 6.8 mm after a touch test on a printed grid. | `mahesaputranata/so101-touch-and-memory` (no licence, 0 stars, push 2026-12-15). `verified` |
| Small VLAs: TurboVLA 0.2B, 97.6 % LIBERO, 31 ms, 0.9 GiB on an RTX 4090. XS-VLA 0.24B on one RTX 3090. Neither has an SO-101 result. | `verified` abstracts https://arxiv.org/abs/2607.27205, https://arxiv.org/abs/2607.04171 |

The lesson: on a $250 arm, **data that targets the failures** and **recovery** count more than a bigger model. Every idea below works on one of these two.

---

## 1. The lab's own world model: a surprise meter for the arm and a stuck sense for the Raspbot

**Inspiration.** The builder: "see if we can implement our own" world model. LeWorldModel (LeWM, 2026-03, LeCun and Balestriero's group) is the first JEPA that trains stably end to end from pixels with two loss terms and one hyperparameter.

**What a person can do that they could not before.**
- **See when something unexpected happens, as a number.** AI Control and Diagnostics show a live "surprise" line for each camera. It jumps when the cube slips out of the jaws, when a hand comes into the picture, when a person bumps the camera, or when the car hits a chair leg. The person sees *when* it went wrong, not only *that* it went wrong.
- **The AI looks only when it must.** Today the model decides when to take a picture, and each picture costs money (#674). A surprise spike tells the AI task loop "look now" (cheaper and faster than a picture after every step).
- **The Raspbot knows that it is stuck.** It has no encoders. When it commands "forward 20 cm" and the picture does not change as the model predicts, the brain says "stuck" at once instead of after a time limit.
- **A research result for "surprise an expert".** No published LeWM experiment runs on a real SO-101 (I found only simulation and one LeRobot dataset in LeWorldModel++).

**How it uses what lab-os has.**
- **Data that already exists:** the green set's 50-episode training dataset (read a copy; never write in LeRobot's cache), the AI-tool logs with joints and before/after pictures (`logs/ai-tools/`), Raspbot AI-task drives, and Quest teleop sessions. Missing: a 30 Hz recorder of frames + joints during teleop and AI tasks (one session).
- **Actions:** the shared joint names (6 numbers) for the arm; `raspbot_turn` / `raspbot_drive` amounts for the car.
- **Where it shows:** AI Control's "What the AI did" (a mark on the step where surprise jumped), Diagnostics (a line per camera), and the AI task loop's recovery step (`ai/recovery.py`).
- **Models:** the `local` setup in `config/models.yaml` is the place for a local model. The GPU-busy indicator idea applies: do not run it during training.

**The smallest recipe that fits the lab (numbers from the paper).**
- LeWM: about 15M parameters; a ViT-tiny encoder (about 5M, 12 layers, hidden size 192, one 192-number vector for each frame); a predictor with action conditioning; batch 128 of 4-frame clips at 224 × 224; frame-skip 5; 10 epochs. "Trainable on a single GPU in a few hours". Planning with CEM takes under 1 s, 48× faster than DINO-WM. PushT planning success 96 % (ViT-tiny), against 78 % for PLDM. `verified` https://arxiv.org/html/2603.19312v3
- Surprise: in its violation-of-expectation test, a teleported object gives a clear surprise spike in all three environments (p < 0.01). A colour change gives a weaker, not significant rise. `verified` (same page).
- **Data gap (speculation, from the paper's numbers):** LeWM's PushT set is 20,000 episodes × 196 steps. One hour of lab teleop at 30 fps is about 108,000 frames, or about 21,600 training steps at frame-skip 5: about 35× less. So start with a **frozen pretrained encoder** and train only the predictor. jepa-wms (Meta FAIR) ships DINO-WM and JEPA-WM checkpoints with a DINOv2 ViT-S/14 encoder at 224 × 224, also for DROID. `verified` README, https://github.com/facebookresearch/jepa-wms (535 stars, push 2026-04-11). V-JEPA 2.1 has an 80M ViT-B/16 checkpoint (MIT, 5,003 stars). `verified` https://github.com/facebookresearch/vjepa2
- **Code to start from:** `lucas-maes/le-wm` (MIT, 4,711 stars, push 2026-05-26; installs with `uv`) on top of `galilai-group/stable-worldmodel` (MIT, 2,340 stars, push 2026-10-02). `verified`. LeWorldModel++ adds a LeRobot v3 dataset loader and real-robot inference code (MIT, 1 star, push 2026-09-21). `verified` https://github.com/pickxiguapi/LeWorldModel-pp
- **A hobbyist's replication (an early warning):** "SmolWM" (about 25M parameters, one GPU "over lunch", SO-100 stacking video). Wrong-action detection reached AUROC about 0.94 on PushT. On real stacking video, raw prediction error failed, because fast real motion also scores high; error *relative to the normal clip* separated tampered video at AUROC about 0.96. Latent planning toward synthetic goals did not work. `verified` https://doktormike.gitlab.io/posts/smolwm-world-model/index.html

**Crazy version.** "Imagine before you move." Before `pick_at` closes the jaws, the world model rolls the planned action forward and a small probe says "this grasp will slip" (ContactGuard's pre-contact abort, 2026-08). Then the Raspbot drives to a photo: "go to where this picture was taken", by planning in the latent space (LeWM's TwoRoom task). The Quest shows the predicted result as a ghost, which joins the sci-fi report's "Connor's preconstruction".
- ContactGuard: a latent world model trained on unlabelled trajectories plus a probe trained on a small labelled set; it aborts before contact. `verified` abstract https://arxiv.org/abs/2608.13438
- Foresight: failure detection from action-conditioned world-model latents, with only final success/failure labels; validated on a ReactorX-200 arm (a low-cost arm) and a Franka. `verified` abstract https://arxiv.org/abs/2606.23085

**Evidence of the limits.** "Beyond the Happy Path" (2026-11): five pretrained action-conditioned world models predict object motion in failures at most 10.4 % better than a copy of the first frame; two are worse. So use the model to **detect** a failure (high error), not to **predict** the result of an untried move. `verified` https://arxiv.org/abs/2611.33925

**Cost and effort.** $0. The 30 Hz recorder: 1 session. Train LeWM and a frozen-encoder predictor on the green dataset and the recordings, offline: 2–3 sessions plus GPU nights. The surprise line on Diagnostics and AI Control: 2 sessions. Raspbot "stuck": 1–2 sessions. The crazy version: 6+ sessions, research quality.

**Main risk.** Too little lab data for a stable model, and false spikes from normal fast motion (SmolWM saw this). Use the relative-error method, and calibrate the threshold on normal clips.

**First experiment (one day or less).** Copy the green set's 50-episode dataset to a scratch folder (read only). In its own uv project, train the le-wm code on the stand-camera frames and joint actions for a few hours. Then splice 10 clips (jump the cube between frames, or swap in another episode's action) and measure whether surprise separates them (AUROC). Nothing moves.

**Label.** `Better approach to: V-JEPA 2-AC planning ("imagine, then move", round 1 03 C2)`. That plan needed 8–12 sessions, a 300M predictor on a large frozen encoder and Franka data. LeWM is 15M parameters, trains in hours on one GPU, and its first use (surprise) needs no planning.

---

## 2. Feel without sensors: a learned "free-air" model of the servos

**Inspiration.** Two SO-101 hobby projects from November and December 2026, and CoPRE (2026-09), all show the same thing: a raw load threshold does not work, but the difference from a learned "free-air" model does.

**What a person can do that they could not before.**
- **Touch-down instead of guessing the height.** The last 1.5 cm of `pick_at` goes down at about 2 cm/s, and the arm stops when it feels the object's top. The jaws then close at a known height. This attacks "the jaws closed above the piece" (GOTCHAS 2026-11-24) and the 1–1.5 cm height errors. The floor rule stays: this stops on the object, above the floor.
- **"How heavy is it?"** The arm holds the object at one pose and says "about 40 g" or "heavier than the last one". It can sort a full cup from an empty one, or say "I dropped it" when the weight goes to zero during a move.
- **A bump anywhere on the arm stops the move.** A hand or a cable that pushes the arm is felt as contact, not only at the gripper.
- **Slip.** The gripper's position error changes while it holds still: "the cube is slipping".

**How it uses what lab-os has.** The driver already reads `Present_Load` for each servo (`plugins/so101/driver.py`, `read_health`). LeRobot's Feetech table also has `Present_Current` (round 1 01, `verified` there). The brain knows the commanded and the measured joints and the kinematics (`lab_os.kinematics`). The model learns from the arm's own free-air moves (every AI move is logged). It feeds `pick_at`, `arm_status` (a `contact` and `held_g` field), the sag trim (`_trim` already skips at 80 % load), Diagnostics, and the sci-fi report's "Palm delivery" (its tug release).

**Crazy version.** "Feel the table, then fix yourself." The arm touches 9 points on the printed grid with touch-down and fits its own joint offsets, as the builder did by hand for the −4.7° shoulder (log 2026-11-24). One hobbyist halved the real tip error this way (13.5 → 6.8 mm). Then: "find it in the dark": the arm sweeps slowly and finds a cube by touch when the cameras cannot see it.

**Evidence.**
- `mahesaputranata/so101-touch-and-memory`: version 1 (load change in a fast move) failed, because free-air motion and friction looked like contact. Version 2 slows the last approach to 2 cm/s, compares the commanded and measured tip position, and uses a one-class anomaly model on the tip lag and the wrist load: 10/10 blind, 12/12 contacts, 1/20 false alarms. `verified` (README). LeRobot 0.7.0, a Quest 3, a desk webcam: the same parts as lab-os.
- `krishaanth5831/torque-tactile-sensing`: touch from servo readings, with a heat map of where on the arm the push is. Its own warning: accuracy numbers come from a simulation calibrated to the real arm. No licence. `verified`
- CoPRE: predicts the free-air torque from history and command, then flags contact from the residual. 74.1 % recall on an ARX arm (baselines 0 %), 3.3 % false-alarm time; it detects 3.5 N pushes 90 % of the time. MIT code, 6 stars. Not tested on SO-101. `verified` https://copre-arm.github.io/ and https://arxiv.org/abs/2609.27381
- Feetech `Present_Load` is the PWM duty, so it means torque mainly when the joint holds still, and it scales with the supply voltage. `unverified` (search summary of a GitHub pull request).

**Cost and effort.** $0. Log free-air moves and fit the model: 2 sessions. Touch-down in `pick_at` on the fake arm, then one lab check: 2 sessions. Weight and slip: 1–2 sessions. The crazy version's grid touch needs the jaws to reach the paper, which is below today's floor: that is a safety-rule change, so its pull request stays open for the builder.

**Main risk.** The STS3215 readings are coarse. A light cube may not show above the noise. Touch-down on a soft or light object can push it away before the arm feels it.

**First experiment (one day or less).** Ask the builder first (a real arm moves). With so101-white, run 20 slow `move_to` descents in free air and 20 onto a brick top, and log the joint error and load at 10 Hz. Fit a one-class model on the free-air runs, and count detections and false alarms on the brick runs.

**Label.** `Better approach to: "Hidden sensor data the hardware already has" (servo load for grasp and collision) and stage 2 of "SO-101 AI/VLA control robustness" (servo load in arm_status and pick_at)`. Those ideas read the raw load. The raw load fails in motion; a learned free-air model passed a blind test on the same arm.

---

## 3. "Check yourself": the arm finds and fixes its own camera and gripper numbers

**Inspiration.** Every lab-os accuracy problem so far was a number that changed without anyone seeing it: a camera bumped, a joint 4.7° off, a plate under the arm. One SO-101 project measured that Gemini's picture points were 25–50 mm off after the camera moved (round 1 digest).

**What a person can do that they could not before.**
- Press **Check Yourself** on Diagnostics (or say it to the assistant). so101-white moves through 8 safe poses in about a minute. Then it reports, for example: "The stand camera moved about 2 cm since the table map. I measured it again. The gripper closes 1.5 mm less than in October. The elbow needs 20 % more load than last month at the same pose."
- **No printed sheet** to measure the stand camera again. The arm itself is the calibration target.
- **A warning before a demo.** The brain compares the stand camera's picture with its picture from the time of the table map, every few minutes, with no motion. When the background moved, the hub says "The stand camera moved: Check Yourself before an AI task."

**How it uses what lab-os has.**
- `tools/table_map.py` already finds ChArUco markers with OpenCV; `tools/lens.py` and `tools/arm_camera.py` have the lens numbers. A small ArUco on the fixed jaw (paper, $0) gives a point that the kinematics also know. OpenCV's `solvePnP` from 8+ pairs of (point from the kinematics, pixel in the picture) gives the camera's place; the table homography follows.
- The gripper check closes on nothing and on a 30 mm block, and compares the readings with the first check. The servo check compares `read_health` load and temperature at a fixed pose with the earlier values (wear and friction).
- **The rules:** it writes only lab-os's own numbers for so101-white (`config/local/`, the table map, `joint_offsets_deg` only after the builder approves). For the green arms, it only reports. It never writes the training files in LeRobot's cache and never recalibrates the green arms.

**Crazy version.** The brain checks itself during every AI task, with no extra motion: each pick's wrist-camera correction (`last_look`) is a measurement of the error between the table map and the truth. When the error drifts over a day, the brain fits the correction by itself and shows it for approval (this joins idea 6). With idea 2, touches on the grid fit the joint offsets too.

**Evidence.**
- `so101-touch-and-memory`: "the arm visits 9 points; you click the tip": 1.4 mm mean fit, 3.4 mm on unused points (in progress). `verified`
- HECK (2026-11): camera self-calibration from the robot's model and joint readings, with an RL policy that picks informative poses; 76 % of 25 camera placements under 2 cm, against 40 % for a checkerboard routine with the same number of views. It needs a depth camera, so lab-os takes only the idea of "the arm is the target". `verified` https://arxiv.org/abs/2611.41721
- Kalib: markerless hand-eye calibration that tracks a point on the robot with a foundation model and uses the joint readings. `unverified` (search summary) https://arxiv.org/abs/2408.10562
- EasyHeC (differentiable rendering, RA-L 2023), push 2026-10-28. `verified` (GitHub search).

**Cost and effort.** $0 (a printed ArUco). "Camera moved" warning with no motion: 1 session. Check Yourself poses and `solvePnP`: 2–3 sessions on the fake arm, then one lab check. Gripper and servo trends: 1 session.

**Main risk.** The arm's own kinematic errors (sag, offsets) go into the camera fit. Use poses with little sag, keep the old map, and accept the new one only when its error on spare points is smaller.

**First experiment (one day or less).** Glue a 2 cm ArUco on so101-white's fixed jaw. Ask the builder, then move to 10 poses with `move_to` and save the stand camera's pictures. Offline, fit `solvePnP` and compare the result with today's ChArUco table map on 5 spare points.

**Label.** `New`. (Stage 3 of "SO-101 AI/VLA control robustness" makes the table map more exact with the ChArUco sheet; it does not find out that the camera moved, and it still needs the sheet.)

---

## 4. AI tasks write their own training data: an offline skill from the frontier model's successes

**Inspiration.** CAPEX (2026-09): a frontier model is the demonstrator. Its successful runs train ACT and Diffusion Policy, which then run with no model calls.

**What a person can do that they could not before.**
- Say "practise picking the cube 100 times" in a supervised session. A person stays in the room but does other work. The AI task picks the cube, puts it at a new random place (this is the reset), and repeats. Only the attempts that the robot's own numbers mark as `holding` and `placed` are kept.
- That night, ACT trains on the kept attempts. The next day, **"Pick the cube" works with no internet, no API key and no cost**: the builder's "another room, no internet" check (`builder-vision.md`).
- The trained skill is also much faster than a frontier loop (AMP1's frontier loop takes about 280 s per task, `ideas.md`).

**How it uses what lab-os has.** AI Tasks (`ai/task_loop.py`) with `pick_at` and `place_at`; the recorder from idea 1 (frames + joints at 30 Hz, in LeRobot dataset format); the result fields `holding`, `missed`, `placed`, `not_placed` as success labels; the Finished Tasks list for cost; AI Task Cost Limit; the existing "Run the trained policy" path. The new skill becomes one more tool for AI tasks, as stage 5 of "SO-101 AI/VLA control robustness" (Harness VLA) proposes, but with data that nobody had to teleoperate.

**Crazy version.** The lab's frontier models teach a local model every skill that they can do: sort by colour, stack two bricks, hand over (the sci-fi report's "Palm delivery"). The local policy library grows each night, and the AI task can call `run_skill("stack")` offline. Then CAPEX's main trick: the model's stated confidence decides how many waypoints run before it looks again, which cuts calls.

**Evidence.**
- CAPEX: with GPT-6 Astra, successful demonstrations rose 4.3× (12.5 % → 53.6 % of 360 simulated starts); the cost per successful demonstration fell from $9.15 to $1.83. On a real bimanual YAM: 95 % (40/42) against 45 %, $0.65 per success. Policies trained on its data approach those trained on matched human demonstrations (ACT 0.50 vs 0.50 in simulation after 100k steps; on a real Franka, small samples: Diffusion Policy 8/30 vs 6/30). An open local model (Qwen3.8-27B) succeeded on only 5 of 350 starts. Code "coming soon". `verified` https://arxiv.org/html/2609.33007 and https://capex-paper.github.io/
- ACT reached 96.7 % on one SO-101 task with 118 episodes (`atomictan/lerobot-so101`). `verified`. So about 100–150 kept attempts for one skill is a fair target (speculation).
- ORCAs (2026-12): coding agents write task programs that generate 1,000 demonstrations per task in about 110 min, in simulation; policies on them reach 85 % on two real tasks. `verified` abstract https://arxiv.org/abs/2612.00846

**Cost and effort.** API cost: about $0.60 for a long `sol` task today (`ai-control.md`), so 150 attempts cost about $60–100 (speculation). Supervised arm time: about 6–10 hours for one skill (speculation, at 3–4 min each). Code: the recorder (shared with idea 1), a "practise" task mode with a random reset place, and an export filter: 3–4 sessions. Training: one night on the 5070 for ACT (speculation).

**Main risk.** The frontier model's pick rate on the lab's arm. If only 1 in 5 attempts succeeds, the data is slow to collect. A second risk: ACT learns only the positions that it saw. Spread the reset places over the table on purpose.

**First experiment (one day or less).** On `lab-os serve --simulate`, run 10 practise attempts with a random reset place and check that the kept episodes export as a LeRobot dataset with frames, joints and a success label. No real arm.

**Label.** `New`. ("Our own recording and training page" and LeLab record human demonstrations; this uses the AI's own successful attempts.)

---

## 5. Coach mode: take over with the Quest, and each correction trains the policy

**Inspiration.** LeRobot's `lerobot-rollout --strategy.type=dagger` (human-in-the-loop data collection) and the RL work on top of it (HIL-SERL, Max-Q selective imitation).

**What a person can do that they could not before.**
- A trained policy (ACT or SmolVLA, from idea 4 or from LeLab demonstrations) drives so101-white. A visitor or a student in the Quest watches. When the arm is about to fail, they hold the clutch: the policy pauses, and they correct the move with their hand. They let go: the policy goes on.
- Each correction is saved as a short episode. At night the policy trains on its own corrections. **The policy improves exactly where it fails**, and a visitor's few minutes in the Quest become useful data.
- The Command Center shows "Policy v3: 82 % in the last 20 tries. 6 corrections today."

**How it uses what lab-os has.** Quest teleop with the clutch and relative mode (Arm Control), "one controller at a time", STOP, the soft limits, the AI tools' path, the recorder from idea 1. **Why lab-os does this better than LeRobot's own mode:** LeRobot's DAgger mode needs a leader arm *with motors* that moves to match the robot when you pause, so that no jump goes into the data (`so100_leader` / `so101_leader`). lab-os's Quest clutch is relative: control starts from where the arm is, so there is no jump and no motorized leader. lab-os's own leader (`so101-white-leader`) is not built yet, and the green leader belongs to the training set.

**Crazy version.** Real RL on the real arm with a person as the coach. Max-Q selective imitation reached 99 % on a real USB insertion in about 30 minutes of human-in-the-loop training (20 demonstrations), where HIL-SERL needed about 5 hours. Also a "what to teach next" map: the Newline or the Quest shows the table places where the policy fails most, and asks for 5 demonstrations there (atomictan's 40 % → 96.7 % method, done by the brain).

**Evidence.**
- LeRobot docs: HIL data collection with `--strategy.type=dagger`; ACT and Diffusion Policy with standard inference, π0 / π0.5 / SmolVLA with real-time chunking; only the corrections are recorded by default. `verified` https://github.com/huggingface/lerobot/blob/main/docs/source/hil_data_collection.mdx
- LeRobot HIL-SERL guide: "train a policy with RL on a real robot in just a few hours"; gamepad, keyboard or leader arm for interventions. `verified` https://github.com/huggingface/lerobot/blob/main/docs/source/hilserl.mdx
- SO-101 HIL-SERL: 70 % after about 3 h. `verified` (`ggand0/hil-serl-so101`). A second SO-101 project found 16 silent bugs in LeRobot's RL stack and saw RL improve as a sudden jump after about 26,000 flat transitions. `verified` (`atomictan/lerobot-so101`).
- Max-Q selective imitation (2026-08): ACT QChunk-MCBC 99 % at 0.5 h against HIL-SERL 100 % at 5.0 h on a real USB task. No code link. `verified` https://arxiv.org/html/2608.15088
- The original HIL-SERL paper: near 100 % on most tasks in 1–2.5 h of real training. `unverified` (search summary) https://arxiv.org/abs/2410.21845

**Cost and effort.** $0. A policy runner through lab-os's safety layer for so101-white (if "Run the trained policy" stays green-only): 2–3 sessions. Pause on clutch, record the correction: 2 sessions. A nightly fine-tune job and the score on the Command Center: 2 sessions. The RL crazy version: 6+ sessions and research risk.

**Main risk.** A new way to drive the arm (a policy, then a person, then the policy) must keep "one controller at a time" exact at each switch. A policy that resumes from a state it never saw can make a sudden move: cap its speed for the first second after a hand-back.

**First experiment (one day or less).** On the fake arm, run a scripted "policy" that drifts off target. Hold the clutch in the headset emulator (`iwer`), correct it, and check that only the correction is saved as an episode, with no jump at the start.

**Label.** `New`.

---

## 6. Night school: the lab studies the day's failed AI tasks, then proposes fixes

**Inspiration.** The builder's "Prometheus" question: "Can experience improve the next attempt and eventually the method used to learn from mistakes?" with "No unattended physical trials" (`builder-vision.md`). This idea moves nothing at night.

**What a person can do that they could not before.**
- In the morning, the hub shows a short report: "Yesterday: 14 AI tasks, 9 done. 4 of the 5 failures were picks 1–2 cm short on the left side of the table. The wrist camera saw the cube 1.4 cm further left each time. Proposed fix: a correction of the table map on the left side. Approve?" The builder taps **Approve** or **Reject**.
- Failures stop repeating for the same cause, and the builder does not have to read logs.
- The same night, the world model (idea 1) and the policies (ideas 4 and 5) train on the day's data.

**How it uses what lab-os has.** The inputs exist: `logs/ai-tools/*.jsonl` with every call, its arguments, its result and before/after pictures; `logs/ai-tasks.jsonl` (Finished Tasks); `pick_at`'s `last_look`, `off_by_cm` and `holding` / `missed`; the robot memory (`config/local/arm-memory/<robot>/`). The robot memory rule stays: "the brain writes no note by itself". Night school only **proposes** a note or a number, with its evidence, and a person approves it.

**How it decides (three steps).**
1. **Label each attempt with the robot's own numbers first** (`missed`, gripper width, the load from idea 2, a surprise spike from idea 1). Use a vision model only where those numbers say nothing, and crop the picture to the gripper first.
2. **Find the cause with numbers, not words:** for example, the place where the cube really was in the after-picture against `table_cm`, grouped by table area, object or time of day.
3. **Propose a fix only when the numbers support it,** and refuse values out of range (CarryOn's admission check).

**Crazy version.** The lab improves its own method. Night school also proposes changes to the AI's instructions or to a tool ("pick_at should look again with the wrist camera from 4 cm, not 6 cm") as a pull request for the builder, with the failed episodes as test cases. Then it replays the logged pictures through the changed code to show which old failures the change would catch.

**Evidence.**
- CarryOn (2026-10): reflection on earlier failures refines reusable recovery skills; recovery success rose from 13 % to 80 %, and an admission check rejects bad formats and out-of-range numbers. `verified` abstract https://arxiv.org/abs/2610.21453
- ProTracer (2026-09): proprioceptive signals mark the moments that matter and become text for a VLM; it finds the earliest moment of failure with no training. `verified` abstract https://arxiv.org/abs/2609.21369
- FailBench (2026-09): the best of 13 VLM judges reaches only 0.77 balanced accuracy, near chance on contact tasks, and tends to say "success" when unsure; cropping to the relevant region helps. This is why step 1 uses the robot's numbers first. `verified` https://arxiv.org/abs/2609.03611
- LeRobot now scores datasets with reward models (`lerobot-score`: ROBOMETER 4B on Qwen3-VL-4B, TOPReward on Qwen3-VL-8B, SARM). These can rank the day's episodes offline on the 5070 (speculation for the VRAM of the 8B one). `verified` https://github.com/huggingface/lerobot/blob/main/docs/source/reward_scoring.mdx
- Measured improvement from logged causes on an SO-101: 53 % → 94 % (`so101-touch-and-memory`), and 40 % → 96.7 % from targeted data (`atomictan`). `verified`

**Cost and effort.** API cost for one nightly analysis: small (text and a few cropped pictures; speculation, under $1 a night). The night job and the cause finder for picks: 3 sessions. The morning card with Approve / Reject: 2 sessions. The crazy version (replay through changed code): 3–4 sessions.

**Main risk.** A wrong cause, approved quickly, makes picks worse. Show the evidence (the pictures, the numbers) on the card, and keep each change easy to undo.

**First experiment (one day or less).** Take the AI-tool logs from one past lab day. Write an offline script that lists every `pick_at` with `missed` or a large `last_look` correction, and plots the correction by table position. If the corrections lean one way, the idea has a real signal.

**Label.** `New`. (Robot memory #569 keeps notes that the model writes during a task. Night school works across all the day's tasks, offline, with measured causes and human approval.)

---

## 7. The Raspbot as the arm's moving eye: one AI task, two robots

**Inspiration.** A 2026-11 paper: one arm carries a camera as an "observer" and moves it to see what the working arm cannot. It beat a fixed camera by 30 points.

**What a person can do that they could not before.**
- Say "Stack the red brick on the blue one, and check from the side." The AI task drives so101-white and raspbot1 together. The car drives to a side view, and its camera answers what the arm's cameras cannot: "Is the brick really on top?", "How tall is the stack?", "Is the cube in the jaws or behind them?"
- The Raspbot's camera points are given in the arm's frame. An AprilTag on the arm's base tells the brain where the car's camera is, even though the car has no encoders and its moves are inexact.
- When something hides the object from the stand camera (a cup, the arm itself), the car goes around and finds it.

**How it uses what lab-os has.** The Raspbot tools (`raspbot_drive`, `raspbot_turn`, `raspbot_look`, `raspbot_camera`); OpenCV's ArUco module already in `table_map.py` (it has AprilTag dictionaries); `tools/lens.py` to measure the car's lens once; `table_point` for the arm. New: an AI task with **two robots** (today "the model gets only the tools of the robot's skills", one robot per task). STOP already stops both.

**Crazy version.** A full team task: the car scouts the room for a named object with `raspbot_find_object`, carries it on a small tray to the arm's table, and the arm picks it from the tray while the car's camera watches the grasp from the side. It joins round 1's "the Raspbot brings the cube to the arm" (05 F3) with the side view that makes the pick reliable.

**Evidence.**
- Active observation (2026-11): an observer arm with a camera, an open-vocabulary detector, no task-specific training; 94 % grasp success against 76 % for a reactive viewpoint and 64 % for a fixed camera, over 50 trials per object; recovery from heavy occlusion in 1.8 s. `verified` https://arxiv.org/abs/2611.30658
- Observer viewpoints chosen for the task help more than extra fixed cameras (See2Act, Recovering the View). `unverified` (search summaries) https://arxiv.org/abs/2606.23625
- Round 1 found no student project of a mobile robot that works with an arm (05, point 8).

**Cost and effort.** $0 (a printed AprilTag). AprilTag pose from the car's picture, and car points in the arm's frame: 2 sessions. Two robots in one AI task: 2–3 sessions. A tape line around the table for the car (the line-tracker idea in `ideas.md`): 1 session.

**Main risk.** The car must drive on the arm's table to see from a useful height, and it can fall off the edge. Use the tape line and a low Max Speed. A second risk: two robots in one task is a new kind of control; each robot keeps its own one-controller rule.

**First experiment (one day or less).** Put an AprilTag on so101-white's base plate. Take 10 still pictures with raspbot1's camera from different places on the table (no driving: carry the car by hand). Offline, compute the car camera's pose from the tag, and compare `table_point`-style cube positions from the car with the stand camera's positions.

**Label.** `New`. (The sci-fi report's "Surrogate eyes" moves a camera with a person's head; here the AI chooses the viewpoint for the arm's task.)

---

## Cut list

- **VLA-JEPA and FastWAM in the policy comparison.** Round 1 (03 C1) already has them. Nothing better found.
- **MuJoCo Playground sim-to-real.** The builder rejected it.
- **A bigger VLA on the 5070 (π0.5, GR00T N1.7, MolmoAct 2 5B).** Round 1 showed that training does not fit 12 GB. The SO-101 benchmark shows that π0.5 still fails 44 % with poor recovery. Data that targets failures (ideas 4–6) is the better use of time.
- **TurboVLA (0.2B, 0.9 GiB) and XS-VLA (0.24B).** Good LIBERO numbers, no SO-101 result, and I found no LeRobot integration. Watch, do not build.
- **Full HIL-SERL as its own idea.** 70 % after 3 h on SO-101, and a second project found 16 silent bugs. It is the crazy version of idea 5.
- **AutoSERL (one demonstration, automatic interventions).** It needs predefined recovery points and RL on Franka-class arms. Too early for the SO-101.
- **Cosmos 3, Genie-style and Navigation World Models for the Raspbot.** Round 1 found Cosmos 3 Nano needs about 96 GB. I did not open a navigation-world-model page; its size (about 1B) alone puts it out of reach (unverified).
- **HECK camera self-calibration as it is.** It needs a depth camera. Idea 3 takes its "the arm is the target" part.
- **Tactile pads on the gripper.** Round 1 (03 H1). Idea 2 gets touch for $0 first.
- **The Raspbot learns to drive from the builder (Donkeycar style).** Already in `ideas.md` ("The Raspbot works alone").
- **Drive to a photo with a world model, as its own idea.** SmolWM's latent planning toward synthetic goals failed, and LeWM's planning was shown only in simulation. It stays in idea 1's crazy version.
- **ContactGuard and Foresight as separate ideas.** Both need a working world model first. Merged into idea 1.
- **A VLM alone as the success judge for overnight learning.** FailBench shows 0.77 at best and a bias toward "success". Idea 6 uses the robot's numbers first.
- **OpenRUA (a coding agent as a zero-shot policy).** lab-os's AI Tasks with `run_program` already do this.

## Method

- **Read in the repo:** `BRIEF.md`; round-2 `12-sci-fi.md` in full; round 1's `00-morning-digest.md` and `03-next-level.md` in full, and a grep of `01`, `02`, `05`, `06`, `07` for world model, JEPA, servo load, touch, calibration, HIL, Raspbot and arm. `docs/plan/ideas.md` headings plus the sections on the Raspbot alone, SO-101 robustness, Raspbot navigation, the digital twin, Jetsons, two arms, faster AI control and hidden sensor data. `docs/plan/builder-vision.md`; grep of `vision.md`, `FEATURES.md`, `SAFETY.md`. `docs/guides/ai-control.md` (tools, limits, finding, picking, putting down, AI Tasks); `docs/dev/driving-model.md`; `src/lab_os/tools/robot_pick.py` (head), `plugins/so101/driver.py` (functions, `read_health`), `tools/robot.py` (`_trim`), `tools/table_map.py`; grep of `docs/plan/log.md` for "AI task", "pick_at", "driving model", "#661" and the GPU; grep of `docs/dev/GOTCHAS.md` for picks, grasps and load.
- **Searches (about 16, most "extended"):** small JEPA world models on one GPU; LeWorldModel; LeWM on a real SO-100/101; world-model failure detection; SO-101 servo load contact; SmolVLA SO-101 results; small VLAs under 1B; HIL-SERL on SO-101; distilling frontier agents into policies; markerless camera-to-robot calibration; proprioceptive contact detection for low-cost arms; a mobile camera for a fixed arm; robots that learn from failures with a VLM; action-conditioned world models on low-cost arm data; GitHub searches for hand-eye calibration.
- **Pages opened:** arXiv HTML of 2603.19312v3 (LeWM, full text with curl), 2606.08881v2, 2506.01844, 2608.15088, 2609.33007; arXiv API abstracts of 2611.41721, 2606.23085, 2608.13438, 2609.33007, 2609.03565, 2612.00846, 2607.01651, 2608.15088, 2611.12732, 2610.10515, 2611.30658, 2609.27381, 2603.06987, 2610.33565, 2610.21453, 2609.03611, 2609.21369, 2611.33925, 2611.41489, 2607.04171, 2607.27205, 2506.01844; the SmolWM blog; copre-arm.github.io; capex-paper.github.io. GitHub API and READMEs: lucas-maes/le-wm, pickxiguapi/LeWorldModel-pp, facebookresearch/vjepa2, facebookresearch/jepa-wms, gaoyuezhou/dino_wm, galilai-group/stable-worldmodel, copre-arm/copre, krishaanth5831/torque-tactile-sensing, mahesaputranata/so101-touch-and-memory, UD-Y/servosense, OmarAds2002/so101-residual-grasp, ggand0/hil-serl-so101, atomictan/lerobot-so101. LeRobot docs on `main` through the GitHub API: the docs folder list, `hilserl.mdx`, `hil_data_collection.mdx`, `reward_scoring.mdx`, `sarm.mdx`, `robometer.mdx`, `topreward.mdx`.
- **Sites that failed:** none. WebFetch on the arXiv abstract page of LeWM gave only the abstract, so I used curl on the HTML version. The CAPEX code and the Max-Q code are not released.
- **"OpenAI's skydive":** my topic does not touch it. The round-2 sci-fi report confirmed it with a TechCrunch article (2026-12-14).
