# 51: Tab-complete for the real world

Research only. Not a plan or a decision. Marks: **verified** = I opened the source. **unverified** = a search summary only. **Estimate** = my own judgement. Model names are the names that the sources use.

The idea: a person starts a task with the hands. The live mode sees the pattern and shows a ghost of the next steps (on a screen, or in the Quest over the real arm). The person says "yes", "just the next one", or "no". Then the arm finishes. The action is the command.

## Summary (read this first)
1. **Nobody has built the whole idea.** I found parts: robots that infer the goal from a person's action and act with no request (no preview, no confirmation), Quest previews that a person confirms (but from a spoken command), and benchmarks for finishing a task that a person started. No system joins "infer from the person's hands" + "ghost preview lined up on the real arm" + "accept all or only the next step". That join is new.
2. **The closest real result:** a 2026 paper on a low-cost arm (myCobot 280). A person builds "2 + 3 =" with blocks. The robot looks at a picture before and after the person's move, and places "5". The reasoning was right in 20 of 20 solvable cases, and the execution in 19 of 20. When no answer was possible, it waited correctly in only 12 of 20 (it often "tidied" instead).
3. **How often does a VLM guess the goal from 1–3 steps?** It depends on how many goals the scene allows. A small, staged table with clear features (colour, two marked zones): about 80–95 % after two steps (estimate, from the papers below). An open scene ("tidy the table") or a task with long plans: 35–75 %. After one step, every model is **overconfident**: it picks one goal when several fit.
4. **The hard part is ambiguity, not the arm.** One red block moved left fits "sort by colour", "move the red ones" and "clear the middle". So the design must show doubt: one ghost when sure, two choices when not, and "just the next one" as the safe default.
5. **A wrong guess is free if nothing moves before "yes".** Code completion lives with a low accept rate (about 27 % for Copilot in 2022, unverified). A rejected ghost costs the person nothing: they do one more step, and the new step removes the doubt.
6. **The new safety need:** the person's hands are on the table. The arm must not start while a hand is in the work area, and must pause when a hand comes in. That is a new safety rule, so its pull request stays open for the builder.

## 1. Existing work

### Goal inference from a task in progress
| Work | What they built | Measured | Code |
|---|---|---|---|
| **Event-driven proactive manipulation** (Osaka, NTU, Tokyo; arXiv 2603.23950, 2026-03) | myCobot 280 arm + RealSense. A state machine waits until the person's hand action ends and the scene is still. It sends a picture from before and after to a cloud VLM. The VLM returns pick, place or wait, with object IDs from segmentation. No user confirmation. | Solvable: reasoning 1.00, execution 0.95 (20 trials). Unsolvable: 0.60. **Before/after pictures beat one picture** (0.75 reasoning) and beat a stream of frames during the action (0.75; it picked up objects mid-action). One model call per success. | None found. verified [arXiv](https://arxiv.org/html/2603.23950) |
| **STEP** (arXiv 2608.27225, 2026-08) | A person starts one of 8 block structures (5 blocks) by teleoperation. A multimodal LLM gets the person's actions and one picture, guesses the structure, and plans the rest. Simulation only. | Correct structure at **50 % done**: GPT-5.1 73.3 %, GPT-4.1 71.1 %, GPT-4o 62.2 %, **GPT-4o mini 26.7 %**. 148 s per run. | None. verified [alphaXiv](https://www.alphaxiv.org/abs/2608.27225.md) |
| **WatchAct** (arXiv 2606.26443, 2026-06) | 3,000 human videos + LIBERO tasks. "Task Continuation": finish the unfinished part (an instruction is given). "Nonverbal Cue": infer the task from a point or a gesture. | Plan success: humans 97.1 %; best model Gemini-3.1-Pro 36.8 % overall, **52.4 % Task Continuation, 18.0 % Nonverbal Cue**. GPT-5.4: 36.7 % for 2-action plans, 7.2 % for 6-action plans. Real Franka with GPT-5.4 plans: 24 % in domain. | [GitHub Baiqi-Li/WatchAct](https://github.com/Baiqi-Li/WatchAct), no code licence stated. verified [arXiv](https://arxiv.org/html/2606.26443), [page](https://baiqi-li.github.io/watchact_page/) |
| **Zero-shot goal recognition with LLMs** (arXiv 2605.15333) | Classical goal recognition (Blocks World and 14 other domains) with frontier LLMs, against the landmark method. | Blocks, **10 % of the plan seen**: GPT-OSS 63.1 %, GPT-5.4 53.3 %, GPT-4o 43.5 %, landmarks 44.3 %. Full plan: GPT-OSS 98.9 %, GPT-5.4 77.2 %. "All models show overconfidence when observations are sparse." | verified [arXiv](https://arxiv.org/html/2605.15333) |
| **ProAct-75** (arXiv 2602.03430) | 5,383 videos, 75 tasks with task graphs. Predict the task, the step and the next actions from a sliding window, then choose a helpful robot action. | Best (a trained 7B): task F1 69.2, step F1 33.1. Common errors: similar tasks mixed up, invented future steps. | [GitHub ZhuXMMM/ProAct](https://github.com/ZhuXMMM/ProAct). verified [arXiv](https://arxiv.org/html/2602.03430v2) |
| **TidyBot** (2023) | A person gives a few examples of where things go. An LLM writes general rules ("light clothes in the drawer"). | 91.2 % on unseen objects (benchmark); real robot puts away 85.0 %. | verified [arXiv](https://arxiv.org/abs/2305.05658) |
| **LLMs as general pattern machines** (CoRL 2023) | An LLM continues a robot's motion: the last third of a table-sweeping demonstration, a third loop of a drawing. | Shapes "generally match"; no success rate. | verified [arXiv](https://arxiv.org/html/2307.04721v1) |
| **RoboOmni** (OpenMOSS, arXiv 2510.23763) | A trained omni-modal model infers intent from speech, sounds and the scene, asks to confirm by speech, then acts. LIBERO and a real arm. | Abstract: better than text and speech-to-text baselines; no numbers in the abstract. | 126 stars, no licence shown, last push 2026-03-28. verified [GitHub](https://github.com/OpenMOSS/RoboOmni) |

Older background (unverified, search summaries): Watch-And-Help (ICLR 2021) infers a goal from one demonstration and then helps; EgoPlan-Bench2 next-step accuracy 32–43 % for 2024 models; a KIT handover study reads handover intent with a VLM at 95.1 %.

### Previews and confirmation
- **ORCESTRA** (arXiv 2608.00775, 2026): Quest 3, standalone. A VLM (Qwen3-VL) turns a spoken command into a plan. The headset shows the path as a curve through waypoints; a ghost robot helps placement. The person edits, then confirms or cancels. 15 of 20 trials succeeded (1 of 5 for a large box). No code link. verified [arXiv](https://arxiv.org/html/2608.00775).
- **Rosen et al.** (IJRR 2019): a HoloLens shows the arm's planned motion. People judged collisions 15 % more accurately and 38 % faster than with a 2D screen. unverified [arXiv 1708.03655](https://arxiv.org/pdf/1708.03655).
- **MRPilot** (arXiv 2610.07477): participants wanted to see and choose between candidate plans before the robots act. unverified.
- **Shared autonomy** (Javdani et al., RSS 2015, IJRR 2018): when the goal is unclear, do the part that helps every likely goal. Users liked speed but missed control. unverified [arXiv](https://arxiv.org/abs/1503.07619).

### When to suggest (from code assistants)
- ProAIDE field study (IUI '26, 15 developers, 229 interventions): suggestions at a workflow boundary got **52 % engagement**; mid-task suggestions were dismissed 62 % of the time. verified [abstract](https://arxiv.org/abs/2601.10253).
- "Need Help?" (CHI '25): 80–90 % preferred a proactive assistant, but only half preferred the version that suggested more often. unverified.
- The robot paper above found the same thing: wait until the hand leaves and the scene is still.

### 2026 demos
I found no "autocomplete for physical tasks" demo. Figure's Helix 02 tidied a room at CES 2026 (it is told to tidy). Reflection Robotics' RM-1 learns assembly from one demonstration (learning, not continuing). unverified (news). The Gemini Live API has "proactive audio" (the model may stay silent); I found no video version. unverified [docs](https://cloud.google.com/vertex-ai/generative-ai/docs/live-api/proactive-audio).

### What is new for lab-os
- The trigger is the person's own work, with no words.
- The ghost is lined up on the real arm in the Quest, and everyone else sees it on a screen.
- The person can accept all, one step, or correct with a word or with one more move of the hands.
- It runs on a low-cost arm with the live mode's tools.

## 2. Does it work?

**Guessing the goal (the hard part).** The evidence, from narrow to open:
- Narrow, staged, before/after pictures: 20/20 (the arithmetic blocks). TidyBot rules from a few examples: 91 %.
- Half done, 8 possible structures: 71–73 % for frontier models, 27 % for a small model (STEP).
- 10 % of a plan seen: 44–63 %, with overconfidence (Blocks World).
- Real human video, long plans: 37–52 % (WatchAct). Gestures only: 18–21 %.

These are mostly 2025–mid-2026 models. Gemini 4 Argon and GPT-6 are stronger. **Estimate for lab-os** on a staged table (6–8 coloured cubes, two marked zones or two cups, a strip for a line):

| Steps seen | Top guess right | Notes |
|---|---|---|
| 1 | 50–70 % | Real doubt: colour, shape, place or "all of them" all fit. Show two choices. |
| 2 | 80–95 % | Two moves to two zones nearly fix "sort by colour". |
| 3 | 90–97 % | Lines and alternating patterns need 3. |
| Open table ("tidy") | 40–65 % | Too many fair goals. Not for the demo. |

**Doing the steps.** Round 4 estimated 80–90 % for one pick and place with servo checks and retries. Four steps in a row: about 0.85⁴ ≈ 50–65 % with no help (estimate). The arm re-checks the scene after each step, so one miss does not ruin the rest. Zones and cups (5–10 cm targets) suit the SO-101. Tight patterns (cubes touching, stacks) need 2–3 mm and the arm sags about 1.5 cm: avoid them.

**Speed.** The live model at 1 fps (about 70 tokens a frame) cannot read cube colours and places well enough. So the strong model looks at two full stills. Estimate: hand leaves → scene still 0.5–1 s; strong model 2–5 s; `preview_move` per step < 0.1 s. Ghost visible about 3–6 s after the hand leaves. That is slower than code Tab, but it fits the pause after a person's move.

**Usefulness.** The value is the visible shared intent, not saved time. For visitors it shows that the robot reads the task. For daily use it is weak: sorting six cubes is faster by hand. Say this plainly.

## 3. The design for lab-os
On top of the live mode (`round4/40-design.md`). The model never is in the motion or safety path.

**The flow:**
1. **Watch.** A person turns on "Finish my task" (a mode on the arm's page or by voice). The brain watches the stand camera.
2. **Step event (local).** A hand enters the table area, then leaves, and the picture is still for about 0.5 s. The object list (from `colour_search` / `find_object`, IDs on the picture) changes. The brain keeps the pictures from before and after each step.
3. **Guess (strong model, not the live stream).** Send the first picture and each step's after picture with marked IDs. Ask for JSON: `goal` (one sentence), `confidence`, up to 2 `alternatives`, and `moves` [{id, to_x_cm, to_y_cm}]. Ask it to answer "wait" when no goal fits.
4. **Check.** Turn each move into `pick_at` + `place_at` and run `preview_move` (nothing moves). Drop a guess with a refused move.
5. **Ghost.** Show it only at the pause, and only if confidence passes a mark. Else show two choices ("By colour?" / "By size?"), or nothing.
6. **Accept.** "Yes" or "do it" = all moves. "Just the next one" = one move, then the ghost again. "No" = the ghost goes away; the person does one more step and the guess repeats with more evidence. "No, by size" = a new guess with the hint. A local word match handles "yes", "no", "next one", "stop" (like the layer 1 reflexes), so a reply does not wait for the cloud.
7. **Do.** The executor runs the moves. Before each move: no hand in the area, and the object is still where the plan says. After each move: the grasp check and a new object list. A hand in the area pauses the arm; STOP ends it.

**Ghost on a screen.** The stand camera picture with a numbered outline at each target and an arrow from each object (as `tic_tac_toe.draw` draws on the picture). The goal sentence in one line. Buttons: **Do it**, **Next One**, **No**.

**Ghost in the Quest.** The headset already has a see-through ghost arm in AR (`xr-scene.js`, opacity 0.55), and the person can put it on the real arm with the left Grip (`docs/guides/quest-setup.md`). The table's cm are in the arm's base frame (`table_map.py`), so targets can be drawn on the real table. New: a second, fainter preview arm that plays the planned path in a loop, and an outline cube at each target with its number. Accept with speech, the A button, or (optional) a nod from the head pose. A nod can fire by accident: require a look at the ghost, and keep it off at first.

**Reuse (read on `origin/main`):**
- `tools/robot.py` → `preview_move`: plans moves from where the move before it ends, with every safety check; "nothing moves". New: also return the planned joints of each step, to drive the preview arm.
- `tools/robot_pick.py` (`pick_at`, `place_at`), `tools/colour_search.py`, `tools/find_object.py`, `tools/table_map.py`.
- `teleop/web/arm/arm-model.js` (`setOpacity`, a model per view), `teleop/web/xr-scene.js`, `teleop/web/arm/arm-feed.js`.
- `tools/tic_tac_toe.py` already has "the person moves, the robot answers" with drawn cells. It is the nearest thing in the repo.
- The setting "The Assistant May Move the Arm" and STOP stay as they are.

**New code:** the step detector; the guess prompt and its JSON check; the ghost overlay (screen and XR); the accept words; the "Finish my task" mode.

**Safety rule changes (pull requests stay open for the builder):**
- The hand interlock: no start with a hand in the area, pause when a hand comes in. A new rule.
- Moves allowed by "yes", a button or a nod, with no typed or spoken task. This changes how a move is allowed.
- The ghost, the step detector and the guess move nothing: those can merge.

## 4. The demo (1–2 minutes)
1. Six mixed red and blue cubes, two paper zones, the arm beside them, the monitor shows the stand camera. A visitor wears the Quest; the others watch the monitor.
2. The visitor moves one red cube to the left zone and one blue cube to the right zone. They say nothing.
3. Three seconds later, faint cubes appear in the zones, numbered 1–4, with arrows. A faint arm plays the first move. The line says: "Sort by colour: red left, blue right. 4 moves."
4. The visitor says "yes". The arm sorts the rest. The ghosts become real cubes one by one.
5. Round two: the visitor lays red, blue, red in a line. The ghost proposes blue, then red. The visitor says "just the next one". The arm places one blue cube.
6. Round three (optional): one ambiguous move. lab-os asks "By colour or by size?". The visitor answers with one more move of the hands, and the ghost changes.

**Why it impresses:** no one gives a command. The robot's guess is visible before anything moves, so people trust it. A wrong guess costs nothing. The ghost in the Quest sits on the real table. It is the code editor's grey text, but for things.

## 5. The first experiment (one day, recorded pictures, no arm)
**Set-up.** The stand camera with its corrected picture and table map. Six task kinds: sort by colour into 2 zones; sort into 2 cups; group by size; alternate colours in a line; a 2×3 colour grid; "tidy" into a box. Five layouts each. For each layout, take a picture before and after steps 1, 2 and 3, done by hand. That gives 30 sequences and 120 pictures. Write down the true goal and the true remaining moves.

**Run.** Gemini 4 Argon, GPT-6.x, Opus 5.5 (one run), a local model (Molmo3 or Qwen) on the desktop, and a small rule set (below) as the floor. Same prompt and JSON for each.

**Measure:**
- Top-1 and top-2 goal right after 1, 2 and 3 steps (the builder judges).
- Moves right: the right object, and the target within 2 cm of the true place.
- Calibration: wrong guesses with high confidence; correct "wait" or "two choices" on ambiguous first steps.
- Time per call (median, 90th percentile) and tokens.
- Then on the fake arm: `preview_move` refusals per plan, and the ghost in the Quest preview page (`/xr?preview&passthrough`).

**Pass marks:**
- After 2 steps, staged kinds: top-1 ≥ 85 %; moves right ≥ 90 % of the right guesses.
- Wrong with high confidence ≤ 5 %.
- After 1 step: two choices or "wait" on ≥ 70 % of the ambiguous scenes.
- Median time ≤ 4 s.
If the best model fails after 2 steps, drop the open kinds and keep sorting only.

**The rule set (the offline floor).** The object list already has colours and table places. A short list of patterns (sort colour → zone, alternate colours on a line, group same colours) can be scored against the steps seen: keep the patterns that every step fits. That works with no internet and never invents a move. It answers the builder-vision check ("another room, no internet").

## 6. Risks and the cut version
**Risks:**
- **Ambiguity and overconfidence** after one step. Answer: two choices, "just the next one", and the person's next move as the tie-breaker.
- **Hands on the table.** Answer: the hand interlock, the soft limits and STOP. The SO-101 is weak, but a pinch is possible.
- **The person moves things while the arm works.** Answer: re-check the object list before each move.
- **Too many suggestions** (the "Clippy" problem). Answer: only in "Finish my task" mode, only at a pause, at most one ghost per step.
- **Slow guess** (3–6 s). Answer: a "thinking" mark at once; start the guess as soon as the hand leaves.
- **Precision.** Answer: zones and cups, not stacks or touching cubes.
- **The Quest ghost sits 1–2 cm off** after a manual Grip placement. The screen view is the main view; the Quest is the extra.
- **Internet and the free key** (Google may use the pictures). Answer: the rule set offline; no faces in the stand camera.
- **Multi-step failures** compound. Answer: re-plan after each step; "next one" as the default for visitors.

**The cut version (still worth it):** the screen only, a staged kit (cubes, two zones), one task kind (sort by colour), the strong model on before/after stills (or the rule set), **Do it / Next One / No** buttons and the same three words, one move per accept, the hand interlock. No Quest ghost, no nod, no open scenes. It still shows the core: the person acts, the robot shows what it will do, and a word makes it happen.

## Method
- **Read:** `round5/BRIEF.md`, `round3/BRIEF.md`, `round4/40-design.md`, `round4/32-proof.md` (first 60 lines), and `grep` of round 3–4 files for overlap. On `origin/main`: `docs/plan/ideas.md` (grep: intent, anticipate, autocomplete, proactive, ghost, pattern, imitate; no overlap found), `docs/plan/builder-vision.md`, `tools/robot.py` (`preview_move`), `tools/mcp_server.py`, `tools/robot_pick.py`, `tools/table_map.py`, `tools/tic_tac_toe.py`, `teleop/web/arm/arm-model.js`, `teleop/web/xr-scene.js`, `teleop/web/arm-place.js`, `docs/guides/quest-setup.md` (grep).
- **Searches (web):** VLM goal inference from partial demonstrations; "autocomplete" physical tasks; proactive robot assistance with VLMs; LLMs as pattern machines; Rosen mixed-reality intent; TidyBot; tabletop pattern completion; LLM goal recognition by observability; EgoPlan-Bench2; robots that finish a human's task (2026); collaborative LEGO assembly; MR preview and approval with Quest 3; Watch-And-Help; ARC-AGI-2 (not used); Gemini Live proactivity; "finishes what you started" demos; shared autonomy; Copilot acceptance rate; proactive assistant timing. GitHub: `gh search repos` for intention, proactive robot, autocomplete, SO-101 VLM agent; `gh api` for RoboOmni.
- **Pages opened:** arXiv 2606.26443 (WatchAct), the WatchAct page, 2602.03430 (ProAct), 2603.23950 (two reads), 2605.15333, alphaXiv 2608.27225 (STEP), 2608.00775 (ORCESTRA), 2307.04721, 2305.05658 (abstract), 2205.06537 (abstract; no number in it), 2510.23763 (abstract), 2601.10253 (abstract), RoboOmni README.
- **Failed:** arXiv PDF 2611.17238 (HEIR; over the size limit, not used); 2601.10253 PDF (compressed text; I used the abstract). Several `gh search repos` queries gave no results. I watched no videos.
