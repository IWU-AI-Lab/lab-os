# 32: Proof that the live mode works on real robots

Topic: who already drives a robot arm or a mobile robot with a live (streaming) multimodal model, zero-shot, with tools or skills? What did they measure? Is 80–90 % zero-shot on simple table tasks realistic for lab-os?

Marks: **verified** = I opened the source (page, paper or README through `gh api`). **unverified** = a search summary or a news page only. **Estimate** = my own calculation or judgement. Model names are the names that the sources use (many are 2026 models).

Round 3 already covered Hi Robot, π0.5 + RTC, Helix, GR00T, the Gemini ER 2 streaming page, ARMS, DeRail, Causeway and LeRobot 0.7 (`round3/22-realtime-robots.md`). I do not repeat them.

## Summary (read this first)

1. **Nobody has published a success rate for a streaming model that drives a real arm.** The live projects that exist (an SO-101 with Gemini Robotics ER 2 streaming, a Gemini Live voice agent for an SO-101 in simulation) publish demos and code, but no trials. The proof of the live mode on real robots is not public yet. lab-os would be among the first to measure it.
2. **The high zero-shot numbers come from slow, strong models on good arms.** AMP1 (Apple, 2026-11): Claude Opus 5.5 with high reasoning, 104 of 108 real trials (96.3 %) on a Franka, but 280 s for each successful task (211 s of it is reasoning). MotorMind: 95 % on a real xArm6. With GPT-6 Astra: 80 % on the easiest level of a real benchmark (3 trials per task).
3. **On low-cost arms, the good results come from geometry, not from the model.** On a real SO-101, a VLM with uncalibrated 2D pixel offsets got 3–4 of 10. The same VLM with calibrated hand-eye geometry got 10 of 10. A hackathon team (ST3215 servos, the same as the SO-101) got 3 of 3 and 5 of 6 with Claude through "one tool per intention" skills and touch from the servo readings.
4. **Small and fast models lose much success.** AMP1 in simulation: Opus 5.5 82.8 %, Haiku 5.5 51.6 %, Opus 4.5 35.2 %. The first Gemini Robotics-ER got 25 % zero-shot on a real ALOHA (65 % with a few examples). The fast live models (Gemini Live, gpt-realtime) are in the fast class. Expect fewer successes from them than from the slow task loop's model, unless the skills carry the precision.
5. **80–90 % on "pick the pen, put it in the cup" is realistic** if the skills do the geometry, check the grasp with the servos and retry. The live model only points, chooses and corrects. **Stacking two Duplos is harder**: it needs 2–3 mm precision, and the lab's arm sags about 1.5 cm. Estimate: 50–70 % on the first try, more with retries.
6. **What lifts success most (from the evidence):** (1) accurate geometry from a point to a 3D grasp, (2) the model's strength, (3) recovery and retries with a physical grasp check, (4) examples or memory of good runs, (5) pointing aids. Depth helps little in the papers (−1.7 points without it in AMP1), but stacking needs heights.
7. **A faster loop does not make a static pick more accurate.** It helps success in three ways: the model sees a fresh frame, a person can correct at once, and the robot can react to disturbances and moving objects. In the static tests, more frequent reasoning did not raise success (StreamVLA: 96.8 % against 96.6 %). Feedback after each skill beat feedback after each motion (52 % against 36 %) in a controlled study.

## 1. Who drives a real robot with a live or tool-using model

| Project | Model | Live or step by step | Robot | Tasks | Zero-shot success | Time per task | Reaction to a new command | Failure causes | Code |
|---|---|---|---|---|---|---|---|---|---|
| **GeminiRobotics-SO101** (Ekumen) | `gemini-robotics-er-2-streaming-preview` (Live API) | Live session, but BLOCKING tools; a fresh frame goes back inside each tool result | Real SO-101 + MuJoCo; one top camera; ArUco table mat; a 25 mm ArUco tag on the jaw | Pick and place ("pick up the cube and place it on the left") | **Not published** | Not published | Not published | Its error types: perception, hardware, `transport_gate` (unverified grasp), `retry_exhausted` after 3 missed grasps | Apache-2.0, 7 stars, last commit 2026-10-28 |
| **HALO** | Gemini Live (voice) + `gpt-oss:20b` planner + `qwen2.5vl:3b` (or Gemini 3.1 Flash-Lite) | Live voice with barge-in; the planner runs skills asynchronously; control at 50–100 Hz never waits for the LLM | SO-101, **MuJoCo only** | Pick, place, track | Not published | – | – | – | No licence, 5 stars, last commit 2026-03-14 |
| **so101-geometric-agentic** | `gpt-6.3-astra` as a supervisor after a SmolVLA run | Step by step, a background thread | Real SO-101, one camera, no depth camera | Sponge into a pen holder | SmolVLA alone 2/10; with the VLM and uncalibrated 2D offsets 3–4/10; with calibrated geometry **10/10** (8/8 recoveries in one try) | VLM median **11.95 s** (min 3.42 s, stalls over 60 s) | – | Without calibration: no metric 3D from 2D pixels | MIT, 0 stars, last commit 2026-12-14 |
| **Hacklab hackathon, 1st place** (Berlin, 2026-11-22) | Claude Opus / Sonnet through MCP; also Gemini 3.8 Flash, Grok, Codex, Gemma | Step by step | Real ElRobot arm with **ST3215 servos** (the SO-101's servo family), wrist + overview cameras | Sort items into boxes; wipe a spill | Opus **3/3 in 104 s**; Sonnet 3/3 in 189 s; Sonnet 5/6 in 296 s (a shoulder overload at the edge of reach); Gemma "not usable" (guessed pixels, reported false success) | 104–296 s per sort | – | Physical: tissue pack lifts with the sheet; reach | MIT, 3 stars, last commit 2026-11-26 |
| **Roboglot** | `gpt-6-astra` | Step by step, one verb per turn | Real SO-101 | "Wave to the camera" | 1 run, success | 78.8 s; LLM calls 3.3–8.2 s each = **79 % of the run**; the arm moved 15 % | Frames were **5.6–12.5 s old** when the LLM got them | The arm left the camera view (the model said so) | Apache-2.0, 305 stars, last commit 2026-12-16 |
| **so101-language-sorter** (a course project, Japan) | Claude Fable 5.1, GPT-6 Astra or a small rule model; colour detection finds objects | Step by step; the model only decides the target cup | Real SO-101; poses taught with the leader arm on a 3×3 grid, no IK | Sort objects into 3 cups by a spoken rule | **9/9** with each model | 5.3 s per decision (0.18 s for the small model) | – | Only ambiguous rules differ | No licence, 0 stars |
| **so101-vlm-agent** | Qwen3.8-27B + a LoRA **trained in simulation** (not zero-shot) | Step by step, discrete skills | Real SO-101, 3 cameras | Ball into a container | 6/9 (one ball); 1/4 (two balls) | 61–164 s | – | "Depends heavily on camera calibration" | Apache-2.0, 4 stars |
| **clapboardbench** (Robocurve) | `claude-opus-5`, `gemini-robotics-er-2-preview` | Step by step, **one joint-level motion per call** | Real bimanual YAM arms | Lift a clapperboard stick and let it snap | Opus 2/6 pass; ER 2 0/5 | 0:48–29:03 min | – | Too many small motions | MIT, 3 stars |
| **Gemini 4 Argon** (Google blog) | `gemini-4-argon` | Step by step, HTTP motion primitives (`grasp`, `place`, `move_until_contact`) | Real SO-101, Spot, Franka | SO-101 pick and place, self-improving | No rate. SO-101 times 58.9 s → 22.9 s → 17.4 s over three iterations | 17–59 s | – | "Grazed box rim on drop" | Prompts only |

Sources (all verified unless marked): [Ekumen-OS/GeminiRobotics-SO101](https://github.com/Ekumen-OS/GeminiRobotics-SO101) README and `ARCHITECTURE.md`; [andrei-ace/HALO](https://github.com/andrei-ace/HALO); [Uljh/so101-geometric-agentic](https://github.com/Uljh/so101-geometric-agentic); [iambodha/Hacklab-Robotics-Hackathon-2](https://github.com/iambodha/Hacklab-Robotics-Hackathon-2) and its `docs/TALK_TO_THE_ARM.md`; [rokbenko/roboglot](https://github.com/rokbenko/roboglot); [Indy-ai86/so101-language-sorter](https://github.com/Indy-ai86/so101-language-sorter); [daniiarabdiev/so101-vlm-agent](https://github.com/daniiarabdiev/so101-vlm-agent); [robocurve/clapboardbench](https://github.com/robocurve/clapboardbench) run index; [Gemini 4 Argon for Robotics](https://developers.googleblog.com/gemini-4-argon-for-robotics).

**Other live robot projects with no measurements:** Reachy Mini apps on Gemini Live (`gamepop/reachy-mini-gemini`, 17 stars) and on Qwen Omni Realtime; a Unitree Go2 agent on the OpenAI Realtime API (`wso2-incubator/unitree-go2-realtime-agent`, 20 stars). They talk and move heads or legs. They do not manipulate. Gemini Robotics 2 On-Device reportedly ran on an SO101 at its 2026-07 launch (unverified, [HN thread](https://news.ycombinator.com/item?id=47779094) and news); it is for trusted testers only.

**Mobile robots:**
- **OK-Robot** (Meta/NYU, 2024): Hello Robot Stretch, open-vocabulary pick and drop in 10 real homes. **58.5 %** of 171 tasks; **82.4 %** in decluttered homes. The top failures: wrong object from memory 9.3 %, a hard grasp pose 8.0 %, hardware 7.5 %. Step by step, not live. MIT, 622 stars, last commit 2024-02-27. ([ok-robot.github.io](https://ok-robot.github.io), unverified: search summary of the site and paper.)
- **Anthropic, "Claude plays robotics"** (2026): on a real Unitree Go2, "no model completed an office hallway loop using vision alone"; models often stopped about 1 m short. ([anthropic.com/research/claude-plays-robotics](https://www.anthropic.com/research/claude-plays-robotics), verified.)
- For the Raspbot: no paper shows a live model that drives a small car reliably by vision alone. The car needs local reflexes (stop at an obstacle) more than the arm does. Estimate.

## 2. Papers with zero-shot success rates (VLM + skills, mostly not live)

| System | Year | Model | Robot | Real zero-shot success | What else they found |
|---|---|---|---|---|---|
| **VoxPoser** | 2023 | GPT-4 + OWL-ViT/SAM | Franka | **18 %** on CoPa's 10 tasks; **10 %** on ReKep's 7 tasks | Needs 85 hand-made prompt examples; with 3 it "almost completely" fails (CoPa paper) |
| **Code as Policies** | 2022 | (in MOKA's test) GPT-4V | Franka | **72.5 %** of 8 subtasks (my average) | – |
| **MOKA** | 2024 | GPT-4V, marks on the image | Franka, 5 Hz | **74 %** (my average of 8 subtasks) | **93.8 %** with 2 in-context examples; 87.5 % after distillation into Octo |
| **CoPa** | 2024 | GPT-4V, 2 RealSense depth cameras | Franka | **63 %** (10 tasks × 10) | Without coarse-to-fine part grounding: 46 %; with the VLM giving numbers directly: 37 %; "put spoon into cup" 60 % |
| **ReKep** | 2024 | GPT-4o, keypoints | Franka-class arms, RGB-D | **44.3 %** automatic, **68.6 %** with annotated keypoints | Tracking at 20 Hz, re-solve at ~10 Hz. Under disturbances 26.7 % (VoxPoser 6.7 %). Most errors: the point tracker (occlusion), then the VLM choosing wrong keypoints |
| **Gemini Robotics-ER** | 2025-03 | ER 1.0, code generation | ALOHA 2 | **25 %** average (banana handover 30 %) | **65 %** with in-context examples; simulation 53 % (Gemini 2.0 Flash: 27 %) |
| **ZeroDex** | 2026-06 | `gemini-robotics-er-1.6-preview` | xArm + Inspire hand | Trash 10/10; cluttered pick and place 4/5 | Up to 4 retries after a verification; failures from joint limits, collisions, unstable grasps |
| **MotorMind** | 2026-09 | A frozen general VLM (not named) | xArm6 | **95 %** average (abstract) | Asynchronous monitoring; a stronger VLM gives more |
| **LLM4Robot-Bench** | 2026-10 | GPT-6 Astra | Real + sim (16 tasks, 3 trials each) | **80 %** at level 1 (contact + alignment), 47.6 % level 2 (force), 0 % level 3 | Failures: spatial reasoning, contact choice, force |
| **Robocurve "Bitter Lesson"** | 2026-10 | 9 frontier models | Real YAM arms, end-effector poses | Models "rarely complete" tasks within the action budget | The mean score doubles about every 53.9 days (Jul–Oct 2026) |
| **AMP1** (Apple) | 2026-11 | Opus 5.5, high reasoning (real); Gemini 4 Argon 85.6 % (sim) | Franka FR3, 3 cameras (DROID-like) | **104/108 (96.3 %)**; π0.5 27.8 % | **280 s per success** (69 s motion + 211 s reasoning). No grasp skills given; the model writes them in a Python session. Error recovery: 87.0 % → 96.3 %. Sim: no depth 81.1 % (vs 82.8 %), no depth and no calibration 75.8 %, text instead of images 36.8 %; Haiku 5.5 51.6 % |
| **Astranomy** (NVIDIA) | 2026-10 | GPT-6 Astra | **Simulated** DROID Franka, sim paused during inference | **74.8 %** on RoboLab-120 (π0.5 28.0 %) | 13.4–18.6 s per call; agentic mode costs about $36 per episode |
| **Claude plays robotics** (Anthropic) | 2026 | Opus 4.x, Mythos Preview, GPT-5.4, Gemini 3.1 | Sim Franka (LIBERO), Go2, G1 | Direct joint or end-effector control: **0–5.5 %** full task success | A cursor (pointing) tool raised one model from **6 % to 32 %**. Depth "roughly neutral". Gains on control tasks came mainly from retries |

Sources: CoPa [arXiv 2403.08248](https://arxiv.org/html/2403.08248v1) (verified); MOKA [arXiv 2403.03174](https://arxiv.org/html/2403.03174) (verified); ReKep [arXiv 2409.01652](https://arxiv.org/html/2409.01652) (verified); Gemini Robotics [arXiv 2503.20020](https://arxiv.org/html/2503.20020v1) (verified); ZeroDex [arXiv 2606.19340](https://arxiv.org/html/2606.19340v2) (verified); MotorMind [arXiv 2609.38078](https://arxiv.org/abs/2609.38078) (verified, abstract only); LLM4Robot-Bench [arXiv 2610.34527](https://arxiv.org/abs/2610.34527) (verified, abstract); Robocurve [arXiv 2610.25287](https://arxiv.org/abs/2610.25287) (verified, abstract) and [AlphaSignal](https://alphasignal.ai/news/robocurve-finds-gpt-6-astra-controlling-robot-arms-without-specialized-training) (unverified secondary); AMP1 [arXiv 2611.09892](https://arxiv.org/html/2611.09892v1) (verified, first 100k characters); Astranomy [project page](https://research.nvidia.com/labs/srl/projects/astranomy/) (verified); Anthropic (verified, link above). A news claim of 19/20 pick and place with GPT-6 Astra on YAM arms ([cryptobriefing](https://cryptobriefing.com/astra-agent-controls-humanoid-robot/)) is unverified; I give it no weight.

**Read the table with care:** most real tests use a Franka (sub-millimetre repeatability) and 9–10 trials per task. None uses a streaming model. The simulation tests pause the world while the model thinks, so they hide the cost of a slow model.

## 3. The honest answers

### 3.1 Is 80–90 % zero-shot realistic on simple table tasks with a low-cost arm?

**Yes for "pick the pen, put it in the cup", with conditions. Not yet proven for "stack two Duplos".**

The evidence for yes:
- On a real SO-101: 10/10 (sponge into a holder, calibrated geometry) and 9/9 (sorting into cups, taught poses). Both have small samples and simple, large targets.
- On the same servo family: 3/3 and 5/6 sorting runs with Claude and skills that do the geometry and read touch from the servos.
- On good arms: 96.3 % (AMP1), 95 % (MotorMind), 80 % (LLM4Robot-Bench level 1).

The evidence against, or the conditions:
- **The model class.** All the high numbers use the strongest, slowest models (Opus 5.5 high reasoning, GPT-6 Astra). A live model is a fast model. AMP1's Haiku 5.5 got 51.6 % where Opus 5.5 got 82.8 %. The first Gemini Robotics-ER got 25 % on a real robot. No paper measures Gemini Live or gpt-realtime on manipulation.
- **The arm.** The lab's single-shot brick pick is about 10 % today (`docs/plan/ideas.md`, "SO-101 AI/VLA control robustness": sag ~1.5 cm, parallax 1–1.5 cm). A VLM cannot fix a 1.5 cm error by "looking harder". The SO-101 projects that work all fixed the geometry first.
- **The task.** A pen is thin (8–12 mm) and rolls. A wide cup forgives errors. Stacking a Duplo needs the studs to line up within about 2–3 mm and a press down. LLM4Robot-Bench drops from 80 % to 47.6 % when force matters.

**Estimate for lab-os, live mode, Gemini Live class model, with the planned layers:**

| Task | First try | With up to 3 retries |
|---|---|---|
| Pick a thick marker | 70–85 % | 85–95 % |
| Put it in a wide cup | 75–90 % (given the pick) | 85–95 % |
| Stack two Duplos (4×2) | 40–60 % | 60–80 % |

These are estimates, not measurements. They assume calibrated 3D geometry (the stage 3 work), a servo grasp check (stage 2) and retries (stage 4) of the robustness idea in `docs/plan/ideas.md`. Without those, expect the 10–40 % that the SO-101 projects got before they fixed the geometry.

### 3.2 What lifts success most?

Ranked by the strength of the evidence:

1. **Accurate geometry from a point to a 3D grasp.** so101-geometric-agentic: 3–4/10 → 10/10 by hand-eye calibration (6 touch points, 2.76 mm residual), a ray–plane cut at half the object height, and a jaw offset. AMP1: −7 points without depth and calibration. Ekumen puts an ArUco tag on the jaw for closed-loop alignment. This is stage 3 in `docs/plan/ideas.md` (the ChArUco 3D lift, `table_point` with `z_cm`); the evidence makes it the first thing to build. A cheaper method for it: the point-touch hand-eye self-calibration of so101-geometric-agentic (`hand_eye/04_calibrate_hand_eye_touch.py`), which also fits the joint zero offsets.
2. **The model's strength.** AMP1: Opus 5.5 82.8 %, Haiku 5.5 51.6 %, Opus 4.5 35.2 % on the same harness. The design must keep the model swappable and the success test must name the model.
3. **Recovery and retries with a physical check.** AMP1: 87.0 % → 96.3 % with error recovery. kabilankb/so101-gap: "Missed grasps are caught by the gripper reading and usually succeed on retry." Ekumen: up to 3 grasp tries, then stop. VLCP (simulation): closed-loop replanning 3.5 % → 35.1 %. Anthropic: most gains on control tasks came from retries. This is stage 2 (servo load) and stage 4 (recovery) of the ideas entry.
4. **Examples and memory.** MOKA 74 % → 93.8 % with 2 examples; Gemini Robotics-ER 25 % → 65 % on the real robot; AMP1 memory cut failures 4.6× on bimanual tasks. A live session can hold a few good examples in its system prompt. Stage 4 already plans the per-arm memory folder.
5. **Pointing aids.** Anthropic's cursor tool: 6 % → 32 %. CoPa's coarse-to-fine part grounding: 46 % → 63 %. The hackathon drew a pixel grid on every image and a "DROP line" for the box.
6. **Depth: small, except for heights.** AMP1: −1.7 points without depth. Anthropic: "roughly neutral", "confusing on the physical robot". ReKep: most errors came from the point tracker, not from depth. But a flat-table model needs a known object height (so101-geometric-agentic's limit), and a stack changes heights. For the Duplos, depth or a known stack height per layer matters. The lab has a Kinect (`docs/plan/log.md`); its version is not known.
7. **Visual verification: it helps, and it can hurt.** Code-as-Monitor: +28.7 % success and −31.8 % time under disturbances. But so101-gap's failures "come mostly from the VLM verification": a green cube in a green box looked missing, and the extra grasps knocked out placed cubes. Ekumen's rule is good: the servo aperture decides the grasp; vision can only veto.

### 3.3 Does a faster, streaming loop raise success, or only speed?

**For a static table task, mostly speed.** For a person who corrects the robot, and for anything that moves, also success.

Evidence that speed alone does not raise success:
- StreamVLA (real AgileX Piper + sim): "always reason" 96.8 % against the gated version 96.6 % (LIBERO-Long); the gated version is 48 % faster. ([arXiv 2602.01100](https://arxiv.org/html/2602.01100), verified.)
- AMP1 reached 96.3 % with 211 s of reasoning per task on a live robot. Slowness did not cost success on a still table.
- The controlled study of agentic robotics (simulation, 631 configurations): feedback after each **skill** 52 %, after each **motion** 36 %, after each **episode** 25 %. More frequent was not better; the right unit was. The authors say the limit is "not the access to sufficient information" but turning feedback into the right change. ([project page](https://graph-robots.github.io/agentic-self-learning/), verified; [arXiv 2611.09030](https://arxiv.org/abs/2611.09030), abstract verified.)
- A 2026 failure-prediction study found early detection, but none of four interventions reliably raised success (unverified, search summary: "recovery, not detection, is the bottleneck").

Evidence that a faster loop raises success:
- Disturbances: ReKep re-solves at ~10 Hz and keeps 26.7–46.7 % under disturbances, against 6.7 % for VoxPoser. Code-as-Monitor: +28.7 % with real-time constraint checks. OmniManip: more than 15 % lower success without the closed loop (unverified, search summary of [arXiv 2501.03841](https://arxiv.org/pdf/2501.03841)).
- Moving objects: RoboLive (2026-12, a 20 Hz harness around a frozen VLM) "succeeds where all baselines fail" on grasping moving objects; the step-by-step agents were "too slow". ([arXiv 2612.15093](https://arxiv.org/abs/2612.15093), verified, abstract only.)
- Stale pictures: Roboglot's frames were 5.6–12.5 s old when the model saw them. Anthropic measured 15–60 s per turn for high reasoning. A live session sees the scene as it is now.
- The person: the biggest real lift in round 3's sources was a human correction during the task (YAY Robot, Hi Robot). The live mode makes that cheap.
- A warning from round 3: ARMS lost success with a hard interrupt. A redirect must brake softly, not stop and restart.

**What this means for the design (estimate):** success will come from layer 2 (the skills, the geometry, the grasp check, the retries). The live model (layer 3) gives speed, steering and fresh eyes. Measure success per skill, with the live model and with the slow task loop on the same skills, so the two effects stay apart.

## 4. The open projects to copy from

| # | Project | Stars | Licence | Last commit | What to copy | Watch out |
|---|---|---|---|---|---|---|
| 1 | [Ekumen-OS/GeminiRobotics-SO101](https://github.com/Ekumen-OS/GeminiRobotics-SO101) | 7 | Apache-2.0 | 2026-10-28 | The closest match: SO-101 + ER 2 streaming. The Live session code (`agent/live_session.py`: a fresh frame inside each tool result, sent as base64 because `google-genai` ≤ 2.32.0 fails on raw bytes); a 6-tool surface; clean model frames apart from the annotated operator stream; grasp states (`closed_empty`, `closed_unverified`) from the servo aperture; lift check; 3 tries, then stop; ArUco homography and a jaw tag | It drives the arm with its own LeRobot code, outside lab-os's STOP and limits. Use the ideas inside lab-os's tools. No success rate published |
| 2 | [iambodha/Hacklab-Robotics-Hackathon-2](https://github.com/iambodha/Hacklab-Robotics-Hackathon-2) | 3 | MIT | 2026-11-26 | Lessons from the same servos: "one tool call per intention" (`pick_at` = open, hover, descend, close to stall, lift, verify); touch from servo load and lag; "held" check by asking the jaws to close a little more; guarded descent that stops at contact; a pixel grid on every image and `pixel_to_table`; every threshold in one robot profile | Step by step, not live. Tuned for Claude over two days |
| 3 | [Uljh/so101-geometric-agentic](https://github.com/Uljh/so101-geometric-agentic) | 0 | MIT | 2026-12-14 | The only real SO-101 before/after on geometry: point-touch hand-eye self-calibration with joint zero offsets, ray–plane at half height, jaw offset, a 16 cm clearance path; 10-trial protocol from the same start pose | New and unreviewed. A flat table and known object heights |
| 4 | [apple-aiml-research/ml-amp](https://github.com/apple-aiml-research/ml-amp) (AMP1) | 231 | Apple licence (GitHub shows NOASSERTION) | 2026-12-01 | The harness ideas: preview a motion and get a refusal with a reason; check the result with cameras and robot state after each motion; clear an arm error and replan; a memory folder per robot | The code is for simulation (Isaac, H100 GPUs). Copy the design, not the code. Check the licence first |
| 5 | [graph-robots/graph-as-policy](https://github.com/graph-robots/graph-as-policy) | 250 | Apache-2.0 | 2026-11-11 | Skills in the Agent Skills format ([open-robot-skills](https://github.com/graph-robots/open-robot-skills)); feedback per skill in object frames (the best setting of its study); an SO-101 colour-sort example (`kabilankb/so101-gap`) with a gripper-reading retry | Mostly simulation; heavy installs (SAM3, cuRobo) |

Also useful, not in the top 5: [Hebbian-Robotics/rua](https://github.com/Hebbian-Robotics/rua) (162 stars, MIT, 2026-12-16; typed jobs checked against live robot state, SO-101; I read only its README); [rokbenko/roboglot](https://github.com/rokbenko/roboglot) (305 stars, Apache-2.0; careful per-turn timing logs on a real SO-101); [IliaLarchenko/robot_MCP](https://github.com/IliaLarchenko/robot_MCP) (92 stars, Apache-2.0, last commit 2025-08-12; "Claude is the best and GPT is not so good, Gemini is in between", the author's opinion, no numbers). Not to copy: VoxPoser (842 stars, MIT), ReKep (1002, no licence), CoPa (113, no licence), MOKA (103, MIT): all 2024–2025, Franka + RealSense, no commits since early 2025. ReKep is already in `docs/plan/ideas.md` as "not for us".

## 5. How lab-os can prove it (one paragraph)

Use the protocol of the SO-101 projects: a fixed start pose, 10 trials per task, the same objects, and a log of success, time, number of retries and the failure class (point wrong / geometry wrong / grasp slipped / place missed / model error). Run each task three ways on the same skills: the slow task loop, the live mode with a fast model, and the live mode with one spoken redirect during the move. Name the model and the date in each row, because the models change every few weeks (Robocurve: the score doubles in about 54 days). Start on the fake arm; ask before any real move.

## Method

**Repo (read only):** `git show origin/main:docs/plan/ideas.md` (grep for ArUco, retry, servo load, depth, ReKep, Gemini), `git grep` of `docs/plan/log.md` and `docs/plan/current-focus.md` for depth cameras. Round 3 files `21-skydive-assistant.md` and `22-realtime-robots.md` (to avoid repeats).

**GitHub (`gh api`):** repository searches sorted by stars for: gemini robot arm, gemini live robot, realtime api robot arm, so101 llm, so-100 gemini, lerobot gemini, gemini robotics er, openai realtime robot, qwen omni robot, so-arm100 agent, so101 agent, so101 vlm, lekiwi llm, llm robot arm mcp, voxposer, rekep, copa, moka, ok-robot. READMEs read: Ekumen GeminiRobotics-SO101 (+ `ARCHITECTURE.md`), HALO, roboglot, robot_MCP, clapboardbench (+ run index), so101-geometric-agentic, so101-language-sorter, so101-voice-manipulation, rua, so101-gap, so101-vlm-agent, Hacklab hackathon (+ `docs/TALK_TO_THE_ARM.md`), graph-as-policy, ml-amp. Stars, licence and last commit for each project in section 4.

**Web searches:** Gemini Live SO-101 zero-shot; VLM zero-shot keypoint skill library 2026 (extended); SO-100/101 VLM zero-shot (extended); Gemini Robotics-ER code generation success; OK-Robot failure analysis; Code-as-Monitor; training-free VLM manipulation 2026 (extended); closed-loop vs open-loop replanning ablation (extended); live multimodal robot arm voice 2026 (extended); Reddit/HN Gemini Live robot arm (extended); Robocurve GPT-6 Astra; Waddle Labs; VLM monitoring frequency ablation (extended); Graph-as-Policy controlled study.

**Pages opened:** arXiv 2503.20020 (Gemini Robotics), 2409.01652 (ReKep), 2403.08248 (CoPa), 2403.03174 (MOKA), 2606.19340 (ZeroDex), 2609.38078 (MotorMind, abstract), 2509.19571 (Agentic Scene Policies, abstract; no numbers, not used), 2612.15093 (RoboLive, abstract), 2607.14695 (Reflex, abstract; no success-vs-delay data, not used), 2602.01100 (StreamVLA), 2610.25287 (Robocurve, abstract), 2610.34527 (LLM4Robot-Bench, abstract), 2609.38537 (Galbot GPT-6 Astra study, abstract: hybrid control best, 39.86 s per call), 2609.31770 (XLeRobot elevator, abstract; times only), 2610.28259 (abstract; sim only), 2611.09892 (AMP1, html first part), 2611.09030 (abstract), 2607.04517 (not the paper I looked for; not used). Also: anthropic.com/research/claude-plays-robotics; developers.googleblog.com/gemini-4-argon-for-robotics; blog.google Gemini Robotics ER 2 (no real-robot rates); research.nvidia.com Astranomy; web.mit.edu "Robot-Use Agents" essay (no numbers); graph-robots.github.io/agentic-self-learning; apple-aiml-research.github.io/ml-amp; alphasignal.ai Robocurve news.

**Failed or empty:** ai.google.dev robotics-streaming redirected (round 3 already read it). robocolosseum.ai/leaderboard returned only a title (no rows). A search result claimed a frozen MolmoAct2 on an SO-101 went from 26/50 to 38/50; I could not find the paper, so I did not use it. Search summaries for a speech + gesture arm at 85–90 % and a Gemini API humanoid at ~90 % pick and place: not opened, not used. I watched no videos (HALO, robot_MCP and Ekumen have demo videos; I used their READMEs).
