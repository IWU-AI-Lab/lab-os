# The live mode: design (research draft, 2026-12-15)

Research only. Not a plan or a decision. The builder agreed the direction in a chat on 2026-12-15; the planning session decides the jobs. Evidence: `round3/21`, `round3/22`, `round4/31` (vision), `32` (proof), `33` (executor).

## The goal
- Talk to lab-os and it acts at once, as OpenAI's Skydive does on a desktop. You can steer it, or change the task, while it works.
- Robots: fast moves and **80–90 % zero-shot** on a set of demo tasks (pick the pen; put it in the cup; stack two Duplos). Below that, a trained VLA does as well.
- The current slow AI task loop stays. The live mode is a second mode.

## What makes it parallel
Today each step is a new model request: send a picture, wait for the answer, run one move, wait for its end, send everything again. The live mode keeps **one session open**:
- Frames and audio flow in all the time, with no request.
- The model sends an action as an event (a non-blocking tool call). The action runs in the background. The model keeps watching and listening.
- When a person speaks, the server cancels pending calls; the brain cancels or changes the running action.
- The local layers below run all the time and never wait for the model.

## The layers
| Layer | Where | What | Time limit, every time |
|---|---|---|---|
| 0. World state | Brain, local | Joints and servo load (read each tick), the gripper's held state, the object list with IDs, the live transcript. One clock. | Always fresh |
| 1. Reflexes | Brain; the Raspbot's own watchdog | "Stop", "wait", "never mind" (local match on the transcript), contact or slip from the servo load → brake | ≤ 300 ms |
| 2. Motion executor | Brain, one per robot | A goal that a new goal replaces at the next tick. Ruckig re-plans from the current command each tick; warm-start IK for table goals. Floor check on the whole planned path before a goal is taken; soft limits on each command. Events: taken, progress, retargeted, arrived, braked, refused. | ≤ 50 ms intent → first motion |
| 3. Live model | Cloud (or local later) | Takes the streams, decides, sends intents: `pick(3)`, `place(cup)`, `stop`, `drive_to(2)`, hub actions | ~1–1.5 s (the only time that can vary) |

**The rule:** the model is never in the motion path or the safety path.

## Vision (the model that sees also acts)
- The builder's lab tests: a VLM that sees the pictures understands the scene far better than the object detector. The detector (YOLOE) stays as a hint only.
- Large models now point well (PixMo-Points2 F1: Gemini 4 Argon 89.0, GPT-6 Astra 83.4, Opus 5.5 82.6). **Molmo3-4B** (open, Apache-2.0) gets 86.4; it needs an 8-bit copy on the RTX 5070 and cannot run during training.
- The live model's frames are small (1 fps, about 70 tokens). So it decides from the stream, and a separate `point()` tool looks at the full corrected still picture, cropped to the table. Back ends: Molmo3 on the lab desktop, or a cloud model.
- **3D:** the existing table maps (about 0.5 cm on the table). Above the table: point in the stand and the wrist picture and intersect the rays (estimate 0.5–1 cm); Duplo height is known. One-camera depth models are about 12 % wrong: good enough for the Raspbot, not for a grasp. The Kinect does not work this near. No depth camera (the builder: too expensive).
- **Object list, not a tracker, first:** IDs drawn on the frames (numbered marks), filled and checked by `point()` before each grasp and after each place. Add a tracker (EdgeTAM) later, for identical Duplos, objects that people move, and moving targets.
- **Grasp check, in order:** gripper closed position, gripper servo load, the stand camera (the object left its place), a wrist picture. The servo reading decides; vision can only veto (a false "missing" caused extra grasps in another SO-101 project).

## What the evidence says about 80–90 %
- No one publishes a success rate for a streaming model that drives a real arm.
- The high zero-shot numbers come from slow, strong models: AMP1 (Apple, 2026-11) 96.3 % with Opus 5.5 on a Franka, 280 s a task. In the same harness, Haiku 5.5 got 51.6 %. A fast weak model loses much success.
- On a low-cost arm, geometry decides: on a real SO-101, a VLM with calibrated hand-eye geometry got 10/10, against 3–4/10 without.
- **What lifts success, in order:** accurate point → 3D grasp; the model's strength; recovery with a physical grasp check (87 % → 96 % in AMP1); memory of good runs; pointing aids.
- **Speed does not make a static pick more accurate.** It raises success when a person corrects, when the scene is disturbed, and when objects move.
- **Estimate:** pen and cup 80–90 % if the skills do the geometry, check with the servos and retry. Stacking Duplos 60–80 % with retries (needs 2–3 mm; the arm sags about 1.5 cm).
- **So:** the live model decides fast; the strong model and the geometry carry the success. The bench must compare models on both speed and success.

## The executor: what changes in the code
- Today a move is a fixed list of waypoints and cannot change target. `pick_at` waits at least 3.5 s in fixed holds. The driver does not read the servos during a move. The teleop loop runs on the brain's one event loop at about 48 Hz, and an SO-101 bus call blocks it (a lost reply: about 50 ms).
- The servo bus is fast enough (a 6-servo sync read: about 1 ms). Ruckig fits (MIT; 3 µs per 6-joint re-plan; no aarch64 wheel; its free version sends intermediate waypoints to a cloud API, so do not use that part).
- **New:** one executor thread per robot at 100 Hz that owns the bus, with a fixed deadline.
- **Expected:** intent → first motion ≤ 35–45 ms; brake from 30 °/s in 0.2 s and about 1.3 cm (today 0.5 s). STOP does not change.
- **Every executor pull request changes a safety rule**, so each stays open for the builder.
- Raspbot: speed and heading targets, smoothed; only the car's own watchdog and its front stop work without Wi-Fi.

## Models and cost
- **Live layer:** Gemini 4 Live (free key, 1 fps, non-blocking tools, median 1.31 s from speech to tool call). Free tier: about 65,000 tokens a minute; Google may use the data. An audio-and-video session stops after 2 minutes without context compression and session resumption. Compare `gpt-realtime-2.1` (OpenAI key, still images, about $4–5 an hour) and a smaller GPT model.
- GPT-6.1 (OpenAI key) cannot be the live layer (one request at a time). It can be a slow planner beside it.
- Opus is not the default; it is one option for hard looks.

## The order
1. **The live session with the hub's tools** (no robot): open a page, set up the room, answer, start a task. Actions are instant, so this proves the session, the cancel and the rate limits.
2. **Measure:** a probe that logs the delay at each stage and the token use; pointer accuracy on the 122 picture pairs of 2026-12-08 (the colour patch is the truth).
3. **The executor** on the fake arm with a servo model: 1,000 random new targets and 200 brakes; jerk, times, and limit breaks (must be 0).
4. **Robot tools in the same session**, then `so101-white` with the builder present. Then the Raspbot. TonyBot after it becomes a plug-in.

## Decisions of the builder (2026-12-15)
- **No limit on each move in the live mode.** Today each AI move call may change a joint by at most 30° (`max_joint_change_deg`) and move at most 10 cm (`max_move_cm`). The live mode does not use these limits, because they can make its results worse. STOP, the soft limits, the floor, the speed caps, one controller at a time and the reflexes still apply to every move. This changes a safety rule, so the pull request stays open for the builder.
- **LeRobot stays at 0.6.1 for now.** The executor owns the bus in its own thread, so it does not need 0.7's servo library. Move to 0.7 when the lab trains policies on several tasks; check first that 0.7 loads the lab's checkpoint.
- **The free Gemini key first.** A paid key only when the free tier's limits or its data use become a problem.
- **No depth camera.** Good robot depth cameras cost about $150 or more; the limit is about $70. The stand and wrist cameras together give about 0.5–1 cm.

## Open projects to copy from
- Freefall (Skydive copy, MIT): the Live session code; each tool call is a task that can be cancelled.
- Ekumen-OS/GeminiRobotics-SO101 (Apache-2.0): ER 2 streaming on a real SO-101; a fresh frame in each tool result; grasp states from the gripper aperture; 3 tries.
- Uljh/so101-geometric-agentic (MIT): point-touch hand-eye calibration.
- Hacklab-Robotics-Hackathon-2 (MIT): one tool for each intention, touch from ST3215 servos.
- AMP1 (Apple): the design ideas for recovery.
