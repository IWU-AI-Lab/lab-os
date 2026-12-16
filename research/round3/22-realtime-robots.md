# 22: Robots that you talk to and steer while they work

Topic: the builder's want 2. Say "pick up the pen". While the arm moves, say "wait, never mind, make the coffee". The arm changes to the new task at once. The person can wait for the task or not. The model gets the feedback that it needs.

Marks: **verified** = I opened the source. **unverified** = a search summary or a secondary page only. "Estimate" = my own calculation.

## Summary (read this first)

1. **Every system that steers well has two layers.** A slow model (1–10 Hz) understands the words and picks the sub-task. A fast layer (50–200 Hz) moves the robot and never waits for the slow model. A new command changes the slow layer's output. The fast layer goes on moving until the new output arrives, then blends into it. Hi Robot, Helix, GR00T and Gemini Robotics all use this split.
2. **No system reacts to speech in under 300 ms from end to end.** The fast parts react in 20–100 ms. The language part adds about 0.5–3 s. Skydive's 1–3 s is the same class. The way to get a fast *feel* is a reflex: the arm slows or holds at once on speech, and the slow model then decides what comes next.
3. **LeRobot 0.7 (2026-11-05) already has the two layers for a learned policy.** `/subtask` changes the policy's instruction during a run. `/autosteer` with an external planner lets a VLM pick the sub-tasks. A Python client lets another program (lab-os) send each action to its own robot code. lab-os pins LeRobot 0.6.1, so it does not have this yet.
4. **A learned policy follows only the tasks that it was trained on.** No open VLA does useful work on an SO-101 without the lab's own demonstrations. The lab's SmolVLA knows one task ("pick up the cube", about 30 % success). So the first fast layer is the brain's own skills (`pick_at`, `place_at`, `go_to_pose`, `run_program`). These need no training.
5. **The main change in lab-os is a soft cancel.** Now the only way to end a running move is STOP (an instant freeze that ends the whole task). If a tool's call is cancelled, `_follow` calls `loop.stop()`, which counts as a STOP. A redirect needs a new "brake to rest, keep the task" path in the teleop loop. STOP stays as it is.
6. **"Make coffee" is not possible on an SO-101 today.** The realistic lab version is "put the pen in the cup … no, stack the blocks". The first experiment measures the redirect, not the success of the pick.

## 1. The state of the art (to December 2026)

### 1.1 The systems

| System | Slow layer (Hz) | Fast layer (Hz) | Reaction to a new command | Open? |
|---|---|---|---|---|
| **Hi Robot** (Physical Intelligence, ICML 2025) | VLM from PaliGemma-3B. Runs once each second, **and at once when the user speaks**. 47 ms prefill + 13.2 ms per token on an RTX 4090. | π0 VLA, action chunks at 50 Hz; 73 ms per inference on an RTX 4090. | No end-to-end number. Estimate: speech-to-text + ~0.1–0.3 s for a short sub-task sentence + the next chunk (~0.1 s). | Paper only. No code or weights. |
| **π0.5 + Real-Time Chunking (RTC)** (PI, NeurIPS 2025) | (none; one VLA) | 50 Hz, chunk of 50 actions; π0.5 needs 76 ms (97 ms with RTC) on an RTX 4090. | RTC keeps the motion smooth up to +200 ms of extra delay and works above 300 ms. Motion 20 % faster than synchronous inference. | Method is in LeRobot (`--inference.type=rtc`, π0, π0.5, SmolVLA). PI's own robot code is not open. |
| **π0.6 / π*0.6, π0.7** (PI, 2025–2026) | π0.7 is "steerable": prompts can carry language, sub-goal images, speed and quality labels. | – | No number found. | No weights. A waitlisted "Pi API" beta from 2026-10-13. |
| **Figure Helix** (2025) | System 2: 7B open-weight VLM, 7–9 Hz, on the robot's own GPU. | System 1: 80M policy, 200 Hz. Helix 02 adds System 0 at 1 kHz for balance. | S2 writes one latent vector into shared memory; S1 always uses the newest one. No reaction number. | Closed. |
| **NVIDIA GR00T N1 → N1.7** | N1: VLM at 10 Hz on an L40. | N1: action module at 120 Hz. N1.7: ~40 Hz end to end on an RTX PRO 6000; inference needs a 16 GB+ GPU. | No number found. | Open: Apache 2.0 code, NVIDIA Open Model License weights; 8.5k GitHub stars; in LeRobot as `groot`. |
| **Gemini Robotics 2** (DeepMind, 2026-07-30) | ER 2 plans and checks. **ER 2 streaming** (`gemini-robotics-er-2-streaming-preview`): Live API WebSocket, 16 kHz audio + JPEG at **at most 1 frame/s**, text out. | The VLA and On-Device 2 are for trusted testers only. | A new prompt during a model turn cancels the turn and its tool calls (barge-in). Only BLOCKING tool calls. No latency number. | API preview. No weights. |
| **VITA-E** (2025) | Two VLA copies, "Active" and "Standby"; a VLM gives special tokens as commands. | – | "Nearly real-time" interruption; no number in the abstract. | Project page; code not confirmed. |
| **ARMS / "Watch, Recall, Act"** (2026-09) | π0.5 woken by a fast visual trigger. | Two arms; a free arm serves the new job. | Median trigger-to-decision **under 200 ms** on one 80 GB GPU. A hard interrupt (stop the current task) dropped success from 45 % to 30 %. | Data promised; model code not stated. |

Sources: Hi Robot [arXiv 2502.19417](https://arxiv.org/html/2502.19417v2) (verified). RTC [arXiv 2506.07339](https://arxiv.org/html/2506.07339v2) (verified); the PI blog page returned HTTP 429. Training-time RTC on π0.6 for espresso and boxes: [arXiv 2512.05964](https://arxiv.org/html/2512.05964v2) (unverified). π0.7 and the Pi API: [deepnoodle](https://deepnoodle.ai/atlas/timeline/2026-04-16-physical-intelligence-pi07), [physicalailab.io](https://physicalailab.io/en/physical-intelligence-pi-models-openpi-api/) (unverified). Helix: [figure.ai/news/helix](https://www.figure.ai/news/helix) (verified); Helix 02 System 0 (unverified, [secondary](https://humanoidroboticstechnology.com/industry-news/figure-launches-helix-02/)). GR00T N1.7: the [Isaac-GR00T README](https://github.com/NVIDIA/Isaac-GR00T) via `gh api` (verified); N1 10 Hz / 120 Hz (unverified, search summary of [arXiv 2503.14734](https://arxiv.org/abs/2503.14734)). Gemini ER 2 streaming: [AI Studio docs](https://aistudio.google.com/docs/robotics-streaming) (verified); On-Device 2 trusted testers: [model card](https://deepmind.google/models/model-cards/gemini-robotics-on-device-2/) (unverified). VITA-E: [arXiv 2510.21817](https://arxiv.org/abs/2510.21817) (verified, abstract only). ARMS: [arXiv 2609.28429](https://arxiv.org/html/2609.28429v1) (verified).

### 1.2 Language corrections and task switching during execution

- **YAY Robot** (Stanford/Berkeley, RSS 2024): a person says a correction ("squeeze the ball"); the high-level policy takes it at once; later the high-level policy is fine-tuned on these corrections. [yay-robot.github.io](https://yay-robot.github.io), [arXiv 2403.12910](https://arxiv.org/abs/2403.12910) (unverified: search summary).
- **OLAF** (2023): verbal corrections become training data, so the robot does not repeat the error. [arXiv 2310.17555](https://arxiv.org/abs/2310.17555) (unverified). **RACER**: I found no source; I give no facts on it.
- **SwitchVLA** (2025): splits demonstrations into contact phases, so a policy can switch task at any phase without a planner. Better than π0 and ACT baselines in sim and on a real robot. [arXiv 2506.03574](https://arxiv.org/abs/2506.03574) (unverified).
- **ReSteer** (RSS 2026): VLAs depend on vision more than on language, so they often go on with the old task after a new instruction. A measure of "steerability" and synthetic switch data raise steerability by 11 % in LIBERO sim. Code said to be open. [arXiv 2603.17300](https://arxiv.org/html/2603.17300), [resteer-vla.github.io](https://resteer-vla.github.io) (unverified).
- **DeRail** (2026-11): "trajectory hijacking": after a switch, π0.5 still moves toward the old task. A training-free fix raised π0.5 switch success from 5.8 % to 54.6 % (CALVIN switch set). Code not yet out. [arXiv 2611.28803](https://arxiv.org/abs/2611.28803) (verified, abstract).
- **Causeway** (2026-09): after the first task changes the scene, the new task can be out of reach of the policy ("task islands"). A training-free fix raised bare-switch success from 3–26 % to 47–65 %; real xArm tests. [arXiv 2609.30913](https://arxiv.org/abs/2609.30913) (verified, abstract).

**What this means for lab-os:** a learned policy alone switches badly (5–26 % in these papers). A planner that cancels the old sub-task and starts a new one from a known state is the reliable route. The brain's skills already start from a known state.

### 1.3 Demos of a voice redirect during a motion

I found **no documented demo** where a person says "never mind" and a robot changes task mid-motion, with a measured delay. Hi Robot shows interjections ("that's not trash") during table bussing. A summary says Gemini Robotics 2 lets users "redirect behavior mid-task" (unverified, [NexusAI](https://www.nexusai-tech.com/ai-apps/gemini-robotics-2-vision-language-action-and-embodied-reasoning-models-for-general-purpose-robots)). I did not watch videos.

## 2. What runs on lab hardware

### 2.1 The hardware

- The brain desktop: **RTX 5070, 12 GB** (`docs/plan/ideas.md`, `docs/plan/log.md`). It is shared with SmolVLA training (~8 GB during training).
- Five Jetson Orin Nanos (`docs/plan/ideas.md` → "Jetson Orin Nanos as on-device policy nodes"; already an idea).
- The builder's laptop is a Mac (this machine is darwin). LeRobot has an MPS page (`metal.mdx`); I did not test it.

### 2.2 LeRobot now (verified with `gh api` on huggingface/lerobot)

- Newest release: **v0.7.1 (2026-12-10)**; v0.7.0 (2026-11-05). 29.5k stars, pushed today. lab-os's `so101` extra pins `lerobot[feetech,viz]>=0.6.1` and the lock has **0.6.1**.
- **The old async inference is gone.** `lerobot[async]` and `lerobot.async_inference` are replaced by `lerobot[remote]`, `lerobot-policy-server` and `lerobot-rollout --inference.type=remote` (Zenoh transport). The tuning values do not carry over.
- **Instruction change during a run** (`/subtask <text>`, in v0.7.0 and v0.7.1): "updates the task for subsequent inference". On an SO follower (it supports "hold") the engine drops queued motion, holds, and asks for a fresh chunk. The docs say: **"Expect a stop during this transition; it is not a guaranteed continuous blend."**
- **External planner** (`--planner.model_id`, any OpenAI-compatible VLM, for example `Qwen/Qwen3-VL-8B-Instruct`): `/autosteer <goal>` asks the VLM for the next sub-task every `--autosteer_interval_s` (default 10 s). `--planner.instructions` limits the VLM to a list of the policy's trained task sentences. The VLM sees the last 4 observation/command pairs and must say if the last command is done, in progress or failed. `/subtask` from a person cancels autosteer. "The planner has been exercised on hardware with local inference only."
- **Python client** (`lerobot.remote_inference.RemoteClient`, `RemoteInferenceEngine`, `dispatch_tick(engine, interpolator, send=..., hold=...)`): another program sends each action to the robot itself. `InferenceEngine.set_task(task)` changes the instruction from any thread (`src/lerobot/inference/base.py`). **This is the hook for lab-os:** `send` can go into the brain's teleop loop, so every action gets the soft limits, the floor and the speed caps.
- Hardware evidence for the policy server: ACT, SmolVLA (also local guided RTC), XVLA, LaWAM, EVO1 (`src/lerobot/remote_inference/README.md`).
- Sources: [inference.mdx](https://github.com/huggingface/lerobot/blob/main/docs/source/inference.mdx), [remote_inference.mdx](https://github.com/huggingface/lerobot/blob/main/docs/source/remote_inference.mdx), [rtc.mdx](https://github.com/huggingface/lerobot/blob/main/docs/source/rtc.mdx), [releases](https://github.com/huggingface/lerobot/releases) (all verified).

### 2.3 The open VLAs on a 12 GB GPU

| Model | Fits the RTX 5070? | Speed | New instruction mid-episode | SO-101 without lab data? |
|---|---|---|---|---|
| **SmolVLA** (450M) | Yes. Lab training used ~8 GB; inference ~0.9 GB (unverified third-party). | 18 ms/step (unverified third party); 120 ms on an Orin Nano with TensorRT (from ideas.md). | Yes, through `/subtask` or `set_task`, if it was trained on several task sentences. | **No.** "SmolVLA is a base model, so fine-tuning on your own data is required" (smolvla.mdx, verified). The lab's checkpoint knows one task. |
| **π0 / π0.5** (openpi, ~3.5B) | Inference needs **> 8 GB** (openpi README, verified): it fits only when no training runs. LoRA fine-tuning needs > 22.5 GB (rented GPU). | 76 ms per chunk on an RTX 4090 (verified, RTC paper); the 5070 is slower (not measured). | Yes. π0.5-DROID has "good language-following". | **No.** The expert checkpoints are for DROID (Franka) and ALOHA. openpi: "may or may not work for you". |
| **GR00T N1.7** (3B) | **No:** "1 GPU with 16 GB+ VRAM" for inference (README, verified). | ~40 Hz on an RTX PRO 6000. | Language-conditioned. | **No:** SO-101 uses the `new_embodiment` tag and needs fine-tuning (groot.mdx, verified). |
| **Praxis-1** (Runway, in LeRobot 0.7.1, has an SO-101 checkpoint) | **No:** needs an 80 GB GPU (praxis.mdx, verified). | 15 Hz commands. | – | Has `praxis-1-so101`, but out of reach. |

**Conclusion:** on lab hardware, only SmolVLA is practical as a learned fast layer. It needs about 50 demonstrations **per task sentence** (the lab's first run: 50 episodes, ~2 h, ~30 % success; `docs/plan/log.md`). For "pen in cup" and "stack blocks" that is two recording sessions and one training run with two task labels.

**Rules for this route:** run the policy server from lab-os's own uv env (`so101` extra raised to `lerobot>=0.7.1`), never the shared `lerobot` conda env. lab-os opens the arm itself (the borrowed-arm checks and the temporary calibration copy stay). The checkpoint `smolvla_cube_v1` was saved by LeRobot 0.6.2 (`docs/dev/GOTCHAS.md`, 2026-11-29); I did not check that 0.7.x loads it.

## 3. The design for lab-os

### 3.1 What the code does now (origin/main, read)

- `src/lab_os/ai/task_loop.py`: one model request at a time. `_chat` asks, runs each tool call in `_do` one after another, then asks again. The model sees new words only when a task starts. `TaskLoop.start` refuses: "A task is running. Wait for it to end, or press STOP." Continue works only after a task ends. `_wait` already cuts off a model request at STOP (checks every `TICK_S` = 0.1 s).
- `src/lab_os/tools/robot.py`: each move is one `Motion` in the teleop loop. `_follow` waits for `motion.done`. **If the tool's asyncio task is cancelled, `_follow` calls `self.loop.stop()`** ("the AI tool went away mid-move: freeze (dead-man)"). `loop.stop()` adds 1 to `stops`, so the task, the request and any program end as "stopped". So today a cancel is a STOP.
- `src/lab_os/teleop/loop.py`: 50 Hz loop. `start_motion` refuses "another move is running". A smooth `Motion` ramps for `RAMP_S` = 0.5 s at the start and end. `_freeze` ends the motion and sends the arm's stop command; after STOP the driver must release and grab again. After an arrival the arm holds `held_goal` (issue #693).
- `src/lab_os/tools/program.py`: a program runs in a worker thread. A line tracer ends it when `why_stop()` says STOP or May drive was taken. Program sessions keep variables between programs.

### 3.2 The two layers

```
 microphone ──► reflex (local, no model) ──► SLOW the arm / HOLD it      ≤ 0.3 s
     │
     └──► live model (slow layer) ──► start / replace / queue a sub-task   1–3 s
                ▲                              │
   events + 1 frame/s ◄── fast layer: one skill or program at a time (50 Hz loop)
                                               │
                              RobotTools → teleop loop → arm  (all safety checks)
```

**The slow layer** is one live model session per robot task. Candidates: Gemini ER 2 streaming (audio + 1 frame/s, barge-in, robot-trained; preview) or the OpenAI or Gemini realtime voice models (compared for the assistant mode in another round-3 topic, and in `docs/plan/ideas.md` → "Voice: an existing framework instead of our own pipeline?"). It gets the person's words as they come, the progress events, and a frame each second. It has these tools: `start(skill, args)` (returns at once with an id), `replace(skill, args)`, `queue(skill, args)`, `pause()`, `resume()`, `cancel()`, `say(text)`, `finish(...)`. The Gemini page allows only BLOCKING calls; that is not a problem, because `start` returns in milliseconds and the progress comes as events.

**The fast layer** runs one sub-task at a time as an asyncio task. A sub-task is a brain skill (`pick_at`, `place_at`, `go_to_pose`, `move_to`, `find_object`), a `run_program` program, or later a SmolVLA policy run through the LeRobot client (each action into the teleop loop; `set_task` for a redirect between trained tasks). Every move goes through `RobotTools.call`, so STOP, the soft limits, the floor, the speed caps and one controller at a time stay.

**The reflex** needs no model. When the arm moves for an AI task and the microphone hears speech, the brain lowers the speed scale (for example to 30 %), like audio ducking. On a hold word ("wait", "stop", "never mind", "no"), the brain brakes the arm to rest at once. The brain already runs openWakeWord on its own CPU in 80 ms chunks (`src/lab_os/ai/wake.py`), so hold words can use the same detector. The live model then decides: resume, replace or queue. STOP on the pages and A/X stays the instant freeze.

### 3.3 How a new command stops a running move cleanly

Add a **soft cancel** to the teleop loop, beside STOP:

1. `TeleopLoop.soft_stop(why="cancelled")`: the running `Motion` gets a brake flag. `Motion.budget` already limits the speed to `sqrt(2·accel·left)` with `accel = top / RAMP_S`. The brake sets `left` to the braking distance from the current speed, so the arm slows to zero in at most `RAMP_S` (0.5 s) along its own path. No direction change, no jerk.
2. At rest, the motion ends with the new result `"cancelled"`. The arm holds where it stopped (`held_goal` = the last command), like an arrival. It does **not** freeze, `stops` does **not** grow, and nobody must release and grab again.
3. `RobotTools._follow` returns `{"result": "cancelled", ...}`. The `CancelledError` path stays a STOP (dead-man). So the fast layer must call `soft_stop` first, wait for the move's result, and only then end its asyncio task.
4. `program.py`: `why_stop` gets a second cause, "cancelled". The tracer raises at the next line; a robot call in progress gets `soft_stop`. The program session keeps its variables, so a "resume" can go on.
5. The next sub-task's first move starts from `held_goal` (`start_motion` already does `read_joints() | held_goal`) with the normal ramp up. The result is brake, then a short rest, then the new move. This is the same "stop during the transition" that LeRobot's `/subtask` has. A true blend (curve into the new path) is a later step.

**Gripper:** a cancel during a grasp must not open the gripper. The fast layer reports "holding an object" (gripper closed and not at its closed limit, from `gripper_open_pct`), and the slow layer must place the object before a new pick.

### 3.4 Wait for it, or not (queue or replace)

The live model chooses one of four ways for each new utterance and says the choice in one short sentence ("Stopping the pen. Stacking the blocks."):

| The person says | Choice | What the fast layer does |
|---|---|---|
| "never mind", "instead", "no, …" | **replace** | soft cancel, put down a held object if needed, start the new sub-task |
| "then …", "after that …", "also …" | **queue** | finish the current sub-task, then start the next |
| "slower", "a bit to the left", "the other cup" | **modify** | soft cancel and start the same skill with new arguments, or change the speed scale |
| "wait" / "go on" | **pause / resume** | brake and hold; resume re-runs the rest of the sub-task |

The queue is visible on the Task panel (the dictionary's names apply). A person can say "cancel the queue".

### 3.5 Feedback without a picture → think → act loop

The fast layer pushes short events into the live session. The model does not ask for them:

- sub-task started / arrived / stopped short (with cm and joints) / cancelled / refused (with the reason): these already exist as tool results in `robot.py`;
- the gripper: closed on an object or empty (`gripper_open_pct` after a close);
- the servo load, when that idea is built (`docs/plan/ideas.md` → "SO-101 AI/VLA control robustness", stage 2: still an idea; the trim already reads load);
- `find_object` results (YOLOE) for the target, after each sub-task;
- one camera frame per second (the Gemini streaming limit). The brain already streams the cameras.

The model reacts when an event or speech arrives, not on a timer. Gemini's docs warn that heartbeats sent before the last turn ends trap the model in a cancel loop.

### 3.6 What changes and what stays in the code

| File | Stays | Changes |
|---|---|---|
| `teleop/loop.py` | STOP, `_freeze`, the dead-man, `held_goal`, 50 Hz, ramps | new `soft_stop()` and a brake flag on `Motion`; result `"cancelled"` |
| `tools/robot.py` | every check, `request()`/`STOPS_BEFORE`, the `CancelledError` → STOP rule | `_follow` returns `"cancelled"`; a `cancel_move()` call; the result note says "cancelled by a new command" |
| `tools/program.py` | RestrictedPython, sessions, STOP and May drive | a cancel cause in `why_stop`; a `Cancelled` end that keeps the session |
| `ai/task_loop.py` | limits (time, cost, rounds), May drive, `_one_call` checks, recovery, memory, history, the call log | a "live" mode: `steer(text)` instead of the refusal; new words cancel an in-flight request (`_wait` already cuts off at STOP); tool calls run as sub-tasks, not inline in `_do`; the event feed |
| `hub/voice.py`, `ai/wake.py` | the wake word, push-to-talk | listen while a live task runs; hold words; speech ducks the speed |
| new `ai/live_task.py` | – | the live session, the sub-task queue, the events |

### 3.7 Which parts touch a safety rule

- **STOP, the soft limits, the floor, the speed caps, one controller at a time: no change.** All moves still go through `RobotTools`.
- **The soft cancel is a new way for an AI move to end.** It is softer than STOP and must never replace STOP. It is in `teleop/loop.py` next to `_freeze`. From 2026-12-05 a pull request that changes a safety rule stays open for the builder (`AGENTS.md`). Treat this pull request as critical.
- **The dead-man rule ("the freeze when input stops") must stay:** a cancelled tool task still freezes. Only a cancel that the brain asks for, through `soft_stop`, brakes and holds.
- **Ducking on speech** only lowers the speed. It is not a safety change, but a person must not use it in place of STOP.
- **A SmolVLA fast layer** adds a new way to drive the arm. It goes through the teleop loop, so the rules stay. The green-arm rules apply: no calibration writes, one program per port, never the conda env.

## 4. The "coffee" test

### 4.1 What "make coffee" needs

- About 10 steps with contact: open a pod machine's lid, put in a pod, close the lid (force), put a mug under the spout, press a button, wait, carry the full mug.
- The SO-101 has 5 joints and a gripper. Vendor pages give **~500 g payload at ~500 mm reach**, depending on the pose (unverified: [roboticscenter.ai](https://roboticscenter.ai/hardware/so-101/specs)). A full mug is ~350–450 g, near the limit at reach. The lab's arms already sag ~1.5 cm under small loads (`docs/plan/ideas.md`).
- Hot liquid near people and electronics is a safety problem. `SAFETY.md` and the builder's rule "keep a person involved in physical work" apply.
- The best long-horizon results (π0.6 espresso, π0.7) use large robots and private data. On SO-101 hardware, standalone VLAs reach 32–56 % on single tasks (Qiu & Yu 2026, from `docs/plan/ideas.md`). The lab's single-shot brick pick is ~10 %.
- **Verdict:** not possible on an SO-101 with today's open models. Do not promise it to visitors.

### 4.2 The realistic lab version

"Put the pen in the cup." While the arm reaches: "No, stack the blocks." Then: "After that, wave."

- It uses existing skills: `find_object` (YOLOE), `pick_at`, `place_at`, `go_to_pose`, the wave.
- It shows replace (pen → blocks), queue (then wave) and pause ("wait … go on").
- Use big, easy objects (a thick marker, a wide cup, 4–5 cm blocks), because the demo is about the switch, not the grasp.

### 4.3 The first experiment (one day, the fake arm)

Run `uv run lab-os serve --fake so101`. No real arm moves.

1. Build only `soft_stop()` + the `"cancelled"` result (3.3, steps 1–3), with tests (not run, per `AGENTS.md`).
2. A small script calls the brain's MCP tools: it starts `pick_at` on a fake target. At a random time 0.3–3 s into the move, it asks for a soft cancel, then starts `go_to_pose`. Run it 50 times. Do the same with STOP for a baseline.
3. Record the brain's `arm_command` messages (already sent at 50 Hz, with joints and the time).
4. Then send the redirect as typed text into a live session (no speech yet), with one cloud model.

**What to measure:**

| Measure | How | Expected (estimate) |
|---|---|---|
| Cancel call → first slower command | `arm_command` times | ≤ 40 ms (1–2 ticks at 50 Hz) |
| Cancel call → at rest | joint change per tick < 0.1° | ≤ 0.5 s (`RAMP_S`) + 1 tick |
| Worst step between two ticks | max joint change per tick | never more than the normal speed budget (`deg_per_s` × speed scale × 0.02 s) |
| The new move starts from where the arm stopped | first command of the new motion vs `held_goal` | difference ≈ 0° (no jump) |
| Task state | the AI Control page and the log | the task goes on; `stops` unchanged; no "release and grab" needed |
| Typed redirect → first new motion command | log times | 1–3 s with a cloud model (most of it is the model's first token) |

**Later, with voice:** add the hold-word reflex. Expected: end of the word "wait" → brake start ≈ 0.25–0.35 s (openWakeWord's 80 ms chunks × a patience of 2–3, plus the network and one tick). A full redirect by speech ≈ 1.5–3.5 s, because speech-to-text adds 0.3–1 s with streaming words (today the hub waits for 2 s of quiet, `src/lab_os/ai/turn.py`). That is the same class as Skydive's 1–3 s.

**Then on `so101-white`** (ask before any real move): repeat step 2 and check by eye and by servo load that the brake has no jerk.

### 4.4 Not new ideas (already in `docs/plan/ideas.md`)

- "Faster AI arm control" → asynchronous action chunks with SmolVLA. **Better approach now:** LeRobot 0.7's policy server + Python client with lab-os as the robot side, and `set_task` for redirects. The old `lerobot.async_inference` is retired.
- "SO-101 AI/VLA control robustness", stage 5 (Harness VLA, a VLA as a retryable primitive) and stage 2 (servo load): this design uses them as the fast layer and the feedback; it does not replace them.
- "Interrupting and queueing in voice conversations" and "Conversation manager": section 3.4 is the robot version of the same component. Build one component for both.

## Method

**Repo (read only, `git show origin/main:`):** `src/lab_os/ai/task_loop.py`, `src/lab_os/tools/robot.py`, `src/lab_os/tools/program.py`, `src/lab_os/teleop/loop.py`, `src/lab_os/trained_policy.py`, `src/lab_os/ai/wake.py`, greps of `src/lab_os/hub/voice.py`, `src/lab_os/ai/turn.py`, `src/lab_os/ai/speech.py`, `pyproject.toml`, `uv.lock`, `config/robots/so101.yaml`, `src/lab_os/cli.py`; `docs/plan/builder-vision.md`; greps of `docs/plan/ideas.md`, `docs/plan/log.md`, `docs/dev/GOTCHAS.md`, `docs/` and `config/` for the GPU.

**Searches (WebSearch):** PI real-time chunking; Figure Helix System 1/2 Hz; Hi Robot interjections; 2026 streaming/interruptible VLAs (extended); ReSteer; Gemini Robotics 2 live voice redirect (extended); GR00T N1.6/N1.7 Hz and SO-101; π0.6/π0.7 (extended); Gemini Robotics streaming barge-in; YAY Robot / RACER / OLAF; voice "never mind" demos (extended); SwitchVLA; SmolVLA async latency; Gemini Robotics On-Device; SO-101 payload.

**Pages opened:** arXiv 2506.07339v2 (RTC), 2502.19417v2 (Hi Robot), 2609.28429 (ARMS), 2510.21817 (VITA-E, abstract), 2611.28803 (DeRail, abstract), 2609.30913 (Causeway, abstract), 2503.14734 (GR00T N1, abstract only, no numbers); figure.ai/news/helix; aistudio.google.com/docs/robotics-streaming. With `gh api`: huggingface/lerobot (releases v0.7.0/v0.7.1; docs `rtc.mdx`, `remote_inference.mdx`, `inference.mdx`, `smolvla.mdx`, `pi05.mdx`, `groot.mdx`, `praxis.mdx`; `src/lerobot/inference/base.py`; `src/lerobot/remote_inference/README.md`), NVIDIA/Isaac-GR00T README, Physical-Intelligence/openpi README.

**Failed:** pi.website RTC blog (HTTP 429). The ReSteer RSS PDF (larger than the 10 MB limit; used the search summary). ai.google.dev redirected to aistudio.google.com (opened there). One scratchpad write of LeRobot docs was refused by the project hook (a false match on the word "lerobot"); I read the docs as command output instead. I watched no videos.
