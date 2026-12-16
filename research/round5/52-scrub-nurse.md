# The scrub nurse: the arm gives you the next part before you ask (round 5, 2026-12-15)

Research only. Not a plan or a decision. It builds on the live mode design (`round4/40-design.md`) and on palm delivery (round 2, `12-sci-fi.md` §1 on the `impromptu-research` branch). It does not repeat them.

**Marks.** `verified` = I opened the source (the page, the PDF or the GitHub API) on 2026-12-15. `unverified` = a search summary or a second-hand page only. "Estimate" = my own calculation; the text says how.

## Summary
1. **The hard part is not the prediction. It is the timing and the consent.** With a known build plan, the next part is known. The system must know *when* a step is done, have the part ready, and give it only when the person shows an open palm. Research shows that early, unwanted help is the main failure (a "premature handover" in 2606.12475).
2. **Anticipation helps even when it is often wrong, if the robot only gets ready and does not commit.** Huang and Mutlu (HRI 2016): the gaze prediction was right only 56 % of the time, and the robot still answered 2.5 s faster on average than a reactive robot.
3. **A robot helper does not always make a person faster.** In a Duplo-like tower study, robot help made the task slower than working alone. But 67 % of the people preferred the proactive robot (2605.13380). Present the demo as "it knows what you need", not as "it is faster".
4. **Do not let the model guess the next step from pictures alone.** VLMs are weak at it: 41–43 % on IKEA next-step prediction (Gemini 3 Flash, Gemini 3.1 Pro), and 40.5 % F1 for LEGO state detection (GPT-4o). Give the model the plan. Ask it only "is step k done?", with a reference photo of each step.
5. **On an SO-101, take the parts from a tray with taught places, not with vision.** The lab's vision pick of a 3.2 cm brick is about 10 % single-shot (`docs/plan/ideas.md`). A taught joint pose repeats well, because the sag is the same at the same pose. Vision then only watches the build and the hand.
6. **The closest existing work:** an ABB GoFa project that predicts the next assembly step with an LLM or VLM and puts the parts near the person (0 stars, no licence); a Kinova study with 15.9 % less task time; an event-driven helper on a small desktop arm (MyCobot 280). Nobody hands the part into an open palm, with no training and no force sensor, on a low-cost arm, from a live model. That combination is new for lab-os.

---

## 1. Existing work

### 1.1 Robotic scrub nurses
| System | What it does | Results | Source |
|---|---|---|---|
| Gestonurse (Jacob et al., 2012) and the gesture nurse of the same group | Gives an instrument when the surgeon makes a hand gesture | 95 % gesture accuracy. In a simulated incision task, the robot took 191.6 ± 3.3 s, a human nurse 162.7 ± 10.1 s. The robot put instruments in the same place each time (88.9 % less position variance) | unverified (search summaries of the SPIE 2012 paper and a later paper), [SPIE](https://biomedicaloptics.spiedigitallibrary.org/conference-proceedings-of-spie/8316/83160E/Does-a-robotic-scrub-nurse-improve-economy-of-movements/10.1117/12.911930.full) |
| TUM robotic scrub nurse (Wagner et al., Communications Medicine 2024) | Predicts the next instrument from the laparoscope video (ResNet50 + YOLOv8 + a causal time model) | 71.5 % weighted F1 for instrument changes predicted at least 3 s early; 95–96 % for the grasper and irrigator of one trocar, 34 % for scissors. Trained on 62 operations. The paper says robot delivery is slower than a human, so the robot must know early. No user test with surgeons | verified, [PMC11297199](https://pmc.ncbi.nlm.nih.gov/articles/PMC11297199) |
| Voice scrub technician (UTHealth Houston, J. Robotic Surgery 2026-08) | π0.5 fine-tuned on 350 teleoperated runs; Whisper for speech; a bimanual arm hands over and takes back instruments | 81 % of 100 trials end to end; take-back 95 %; needle and suture 50 %; 92 % on seen tray layouts, 70 % on new ones. 7.1 s per successful trial. Speech was right in 99 %. After a good grasp, 81 of 82 trials succeeded: the missed grasp is the main failure | verified (preprint PDF), [Research Square](https://doi.org/10.21203/rs.3.rs-10438744/v1) |
| RoboNurse-VLA (CUHK, 2024–2025) | SAM 2 + Llama 2; voice-commanded instrument handover | "High success" in the abstract. A second-hand summary says 100 %, and 95 % when the hand moves | abstract verified, numbers unverified, [arXiv 2409.19590](https://arxiv.org/abs/2409.19590) |

**Lesson for lab-os:** the surgical systems are reactive (voice or gesture), or they predict from a fixed procedure with a model trained on many recordings. All say that the robot is slower than a person, so it must start early. lab-os has the same problem: a slow arm that must prefetch.

### 1.2 Anticipation in assembly and handover
- **Huang and Mutlu, HRI 2016** (24 people, smoothie orders): the robot predicted the next fruit from the person's gaze, about 1.8 s before the spoken request. Prediction accuracy 56 % (chance 8–12 %). The anticipatory robot still answered 2.5 s faster on average (up to 3.4 s) than the reactive robot. verified, [PDF](https://intuitivecomputing.github.io/publications/2016-hri-huang.pdf). **The design point:** a wrong guess costs little when the robot only moves toward the item.
- **Intent- and progress-aware assembly (arXiv 2411.15711, Kinova Gen3, toy car, 10 people):** assembly state accuracy 94–96 %, next step valid 97–98 % (a graph network trained on labelled states). Task time −15.9 % against a version without plan prediction. Success 91.8 %. With vision only, one task fell to 50 %; with speech and action cues, 96 %. verified, [arXiv](https://arxiv.org/html/2411.15711).
- **Event-driven proactive help (arXiv 2603.23950, Yahboom JetCobot = MyCobot 280, number blocks):** optical flow finds when a person's action ends. A VLM gets a "before" and an "after" picture and decides to act or wait. Right action on solvable scenes 95 %; right wait on unsolvable scenes only 60 %. With the "after" picture only: 60 % and 25 %. verified, [arXiv](https://arxiv.org/html/2603.23950). **The before/after pair is the most important input.**
- **Learning to Assist (arXiv 2606.12475, xArm 6, π0.5):** a learned policy hands over a tool when the person needs it. Without a fix, it made 2.8 ± 3.3 premature handovers in 5 idle minutes; with "steering" to a waiting pose, 0. 11 of 16 people preferred the steered version. Usability (SUS) was below average for both. verified, [arXiv](https://arxiv.org/html/2606.12475).
- **Proactive Robotic Assembly Assistant (GitHub `artuurog/Zero-Programming-Proactive-Human-Robot-Collaboration`):** ABB GoFa, two RealSense cameras, MediaPipe hands + YOLOv8. An LLM (Llama 4 Scout or local Qwen3-4B) predicts the next step from an "action string" while hands work; Gemini Flash-Lite reads the scene when hands are idle. A confirmation counter must pass before the robot moves. It learns a task by watching one assembly. It puts the parts in the person's reach, not in the hand. Inference takes 5–20 s. 0 stars, no licence, last push 2026-11-04, no results in the repo. verified (GitHub API and README). **The nearest design to this idea.** lab-os can copy the two-path idea and the confirmation counter.
- **LIT, robot sous-chef (arXiv 2406.13787, UR5e):** an LLM gives the next-step probabilities, a VLM describes the person, a Bayes filter tracks the step. No numbers, no user test. verified.

### 1.3 Does the model see the progress?
- **IKEA-Bench (Aalto, arXiv 2604.00913, 2026-04):** diagrams against video of real IKEA builds. Gemini 3 Flash: step recognition 65.3 %, verification 68.6 %, progress 65.6 %, **next step 43.1 %**. The best open model (Qwen3.5-27B): 59.4 / 63.7 / 59.3 / 41.2 %. Reason: diagrams and photos share few visual features. verified, [arXiv](https://arxiv.org/html/2604.00913v1). Code: `Ryenhails/IKEA-Bench`, 3 stars, last push 2026-11-09.
- **LEGO Co-builder (arXiv 2507.05515):** 65 LEGO manuals, 35,612 samples. Best state detection F1 40.5 % (GPT-4o). GPT-4o did not see a wrongly placed part. verified, [arXiv](https://arxiv.org/html/2507.05515v2).
- **IndustReal (WACV 2024):** procedure step recognition on a toy car, with 38 error types. Code Apache-2.0, 37 stars, last push 2024-08. verified (GitHub API); results not opened.
- **Gemini Live with an IKEA build** (Android Authority, 2025-11): it helped to sort parts. unverified (the page refused the fetch; search summary only).

**Conclusion:** asking a VLM "what comes next?" from a drawing fails about 6 times in 10. Asking "does this photo match this reference photo of step k?" is an easier task. No paper measures it for Duplo. The first experiment must measure it.

### 1.4 Does a predictive helper speed a person up, and when does it annoy?
- **Duplo-like tower, 18 people (arXiv 2605.13380, DJI RoboMaster, Wizard-of-Oz):** working alone was fastest. Reactive and proactive help did not differ in time. Physical demand fell from 3.2 to 1.6 (7-point scale). 67 % preferred proactive, 78 % found it most useful. The others wanted more control. verified, [arXiv](https://arxiv.org/html/2605.13380).
- **Hoffman and Breazeal (2007):** an anticipatory robot gave better fluency (less time between the human's and the robot's actions), but not less human idle time. unverified (search summary of the T-RO paper).
- **Too much proactivity lowers trust** (a tutoring-robot study, arXiv 2212.10346), and after one wrong action, trust takes long to come back. unverified (search summaries).
- **Round 2's warning still holds:** many proactive assistants succeed by timing, not by vision ("Speak When You See It", arXiv 2611.30895; verified in round 2). Act only on visible evidence.

### 1.5 Safe handover near a hand
- Round 2 found: contact-probing release, 97.5 % (arXiv 2605.04610), and handover that follows the receiving hand, which lowered stress (arXiv 2604.22378). Both verified in round 2.
- **Forces (estimate):** the STS3215 (12 V) stalls at 30 kg·cm = 2.9 N·m (verified: [RobotShop](https://robotshop.com/products/feetech-12v-30kgcm-magnetic-encoding-servo-sts3215)). At 25–30 cm, the shoulder can push with about 10 N. ISO/TS 15066 gives 140 N for the hand region (verified as a table in [arXiv 2311.13814](https://arxiv.org/pdf/2311.13814); the standard itself not opened). **A push from the arm is not the danger. The gripper's pinch is**: with a 5–6 cm jaw lever, about 50 N at stall (estimate). Palm delivery keeps the fingers out of the jaws. That is why "drop over the palm" is safer than "hold it out to be taken".
- **Open palm detection:** MediaPipe's Gesture Recognizer has an `Open_Palm` class, about 17–21 ms a frame on a Pixel 6, in Python and the web. verified, [MediaPipe](https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer). lab-os already ships MediaPipe's hand model (`src/lab_os/web/vendor/mediapipe/hand_landmarker.task`).
- **SO-101 and people:** I found no SO-101 project that hands an object to a person. The SO-101 "handover" datasets on Hugging Face are arm-to-arm (for example `pepijn223/bimanual-so100-handover-cube`). verified (HF API).

---

## 2. Does it work? What is realistic on an SO-101

| Part | Evidence | Realistic on lab-os |
|---|---|---|
| Know the next part | A fixed plan gives it. 2411.15711: 97–98 % valid next step with a plan | ~100 % if the person follows the plan |
| Know that a step is done | Before/after pictures: 95 % right actions (2603.23950); IKEA verification 69 % with diagrams only | Estimate 85–95 % with reference photos and a local "the hand left, the picture is still" trigger. Measure it |
| Take the part | Taught tray places (no vision); the 81/82 after a good grasp (scrub technician) | Estimate 90–98 % with a fixture that holds each brick; the gripper's closed position checks the grasp (as `pick_at` does today) |
| Give it into the palm | No low-cost data. Palm on the table in a marked zone: x, y from the table map, height known | Estimate 85–95 % "lands in the palm" for a 2×2 Duplo dropped from about 2 cm |
| Timing | The arm is slower than a person in every study | Estimate: tray → hover point 4–5 s at the lab's speed cap (0.5); palm → brick in hand about 1.5–2 s. A Duplo step takes a person 3–8 s (estimate). The arm keeps up only if it fetches part k+1 at once after it gives part k |

**Estimate for the full loop (6-step Duplo model, the person follows the plan):** 5 or 6 of 6 parts given without a word in most runs. A wrong step or an unclear picture makes the persona ask one short question. That is a good result, not a failure.

**What is not realistic:** a free build with no plan ("guess what I build next"): the next-step numbers above (41–43 %) say no. A small part such as a resistor or a screw: the SO-101's jaws and its 1–1.5 cm error are too coarse; use a cup or a tray slot that the arm slides out instead.

---

## 3. The design for lab-os (on top of the live mode)

**The co-driver rule:** a rally co-driver calls the next turn early by exactly the time the driver needs. The arm's lead time is its own cycle time (about 5 s). So the system always holds the next part "on deck": above the palm zone, before the person needs it.

**The loop:**
1. **Plan:** a build file (for example `config/builds/duck.yaml`): steps, the part of each step (a tray slot), and a reference photo of each step. The builder makes it by building once in front of the stand camera; lab-os saves the photo at each pause (the "show me once" keyframe method, round 2 §2).
2. **On deck:** after part k leaves the gripper, the arm takes part k+1 from its taught slot and waits at the hover point (12 cm above the palm zone). A wrong guess costs nothing: the part goes back. This is Huang and Mutlu's "move toward, do not commit".
3. **Step watcher (local, layer 0/1):** MediaPipe on the stand camera. The hand leaves the build zone, and the zone's picture stays still for 0.5 s → a before/after pair.
4. **Step check (model):** the pair and the reference photo go to a still-picture call ("is step k done? yes / no / unsure"), as the round 4 `point()` design does. Gemini 4 Live's 70-token frames are too small for this. The live model hears the answer and says a short line only when needed.
5. **Palm signal (layer 1):** `Open_Palm`, palm up, inside the marked palm zone, still for 0.4 s, and step k is done. The open palm is the request and the consent. No palm → the part waits on deck.
6. **Delivery (layer 2):** a new executor goal `deliver_to_palm`: down to about 2 cm above the palm at a low speed cap, open, straight up. **Abort at once** (the arm goes up) when the hand leaves the zone, closes, or turns over, or when a person says "wait" or "stop".
7. **Speech (layer 3):** "skip this one", "I need the blue one", "go back a step", "wait": the live model changes the goal. This is where the live mode earns its place. Without it, the loop still runs on events; it only cannot be steered.

**What it reuses (read on `origin/main`):**
- `src/lab_os/hub/arm_desk.py` (`HandOver`): the find → fetch → hold → "let go" flow, the persona's sentences (`say`), the `holding` state. `deliver_to_palm` replaces its fixed `handover` pose and the "let go" step.
- `config/poses.yaml` and `go_to_pose` (smooth minimum-jerk moves): the tray slots and the hover point are named poses for each arm.
- `src/lab_os/tools/robot_pick.py`: `pick_at`'s grasp check (the gripper position) for the slot pick; `place_at` for the cut version below.
- `src/lab_os/tools/table_map.py`: palm-zone pixel → table cm.
- MediaPipe in `src/lab_os/teleop/web/webcam-hands.js` and the vendored model; the per-arm memory (`src/lab_os/ai/robot_memory.py`) to keep build plans.
- `src/lab_os/plugins/so101/driver.py` `read_health` (`Present_Load`): a contact check during the descent (a load jump → stop and go up).
- The live mode's layers 0–3 and its cancel path, unchanged.

**What is new:** the build file and its recorder; the step watcher; the palm signal; the `deliver_to_palm` goal; a "palm floor" (a second floor over the palm zone); tray fixtures (printed or cardboard).

**What changes a safety rule (each pull request stays open for the builder):**
- An arm that moves down toward a person's hand. Today `SAFETY.md` → "Visitors" says that others stay outside the arm's reach.
- The palm floor and the low speed cap for the last 10 cm.
- The abort rules (hand gone, hand closed → the arm goes up). They depend on a camera, so STOP must stay the main stop.
- With visitors: "no free-form AI control of motion". The demo must be an approved, fixed sequence: the AI only chooses *when*, never *where*.

---

## 4. The demo (about 90 s)
A visitor sits at the table. A card shows a 6-step Duplo duck. The tray with the bricks is on the arm's side, out of the visitor's reach. The arm already holds the first brick above a hand outline on the table.
- The visitor puts a hand on the outline. The brick drops softly into the palm. The persona says nothing.
- The visitor places it. The arm already comes back with the next brick before the visitor looks up.
- At step 4, the visitor says "wait". The arm stops in the air. "OK, go on." It continues.
- The visitor puts a brick on the wrong side. The persona asks: "Should the red one go on the left?"
- After step 6: "Your duck is done."

**Why it impresses:** nobody gives a command, and the robot still gives the right thing at the right time. It is DUM-E and a surgeon's scrub nurse, on a $200 arm, with no training. Visitors feel that it pays attention to them. Do not promise "faster": the studies say a robot helper is often not faster.

## 5. The first experiment (one day, no arm motion)
1. **Record (30 min):** the builder builds the 6-step duck 5 times in front of the stand camera; in 2 runs, one step is wrong and one is out of order. Also 3 minutes of normal building with no palm request (hands open while they place bricks).
2. **Step check (offline script):** run the step watcher; send each before/after pair with the reference photo to Gemini 4 Flash-class, Gemini 4 Live at its live frame size, and Molmo3-4B or Opus 5.5 if time allows.
   - Measure: right "done" calls, false "done" calls, the delay from the true end of the step, the cost per build.
   - **Pass:** at least 95 % right on the correct steps; at most 1 false "done" in 30 steps; delay ≤ 1.5 s; the wrong step found in at least 1 of 2 runs (a bonus, not needed).
3. **Palm signal (offline):** the false palm triggers in the 3 minutes of normal building; the palm's x, y against a marked truth. **Pass:** 0 false triggers; position error ≤ 1.5 cm.
4. **Timing (fake arm, `lab-os serve --fake so101`):** slot → hover → palm with the lab's speed cap. **Pass:** the cycle (slot to hover) ≤ the median step time of the recordings.
5. **Later, with the builder present (it moves a real arm, so ask first):** 20 taught-slot picks on `so101-white`; 20 drops of a 2×2 Duplo onto a palm-sized foam pad. **Pass:** 19/20 each.

## 6. Risks and the cut version
| Risk | What to do |
|---|---|
| A premature delivery (2606.12475) | Two keys: "step done" and the open palm. The part waits on deck, never in motion toward the hand |
| An open hand while building reads as a request | Palm up + inside the marked zone + still for 0.4 s; the experiment counts false triggers |
| The arm is slower than the person | Prefetch; accept it; say "attentive", not "fast" |
| Wrong step check | Ask, do not assert; reference photos, not diagrams |
| The arm hides the build from the stand camera (GOTCHAS 2026-12-08) | The hover point is beside the build zone, not above it |
| The pinch | Drop from above the palm; the jaws never go near the fingers; abort on a closed hand |
| The free Gemini key may use the pictures; a visitor's hand and face are in them | Send only the cropped build zone; the triggers stay local |
| The live session stops after 2 minutes without compression (round 4) | The step check is a separate still call; the build state lives in the brain, not in the session |

**The cut version (still worth it): "next part on deck".** No palm. When the step watcher sees step k done, the arm puts part k+1 on a marked spot at the edge of the person's area (`place_at` to a fixed place), and only when MediaPipe sees no hand in that spot. The person takes it. This keeps the anticipation, the main "wow", and keeps the arm away from the hand. It still needs the builder's check for visitors, but no palm floor and no motion toward a hand. It does not need the live mode: it runs on events with one still-picture call per step, so it can come before the live mode is finished.

---

## Method
- **Read:** `round3/BRIEF.md`, `round5/BRIEF.md`, `round4/40-design.md`, `41-note-for-planning.md`; `31-vision.md` and `32-proof.md` (grep for numbers); round 2 `12-sci-fi.md` (`git show origin/impromptu-research:...`). On `origin/main`: `config/handover.yaml`, `src/lab_os/hub/arm_desk.py`, `src/lab_os/tools/robot_pick.py`, `src/lab_os/plugins/so101/driver.py` (grep), `config/poses.yaml`, `config/venues/lab.yaml`, `SAFETY.md` (grep), `docs/plan/ideas.md` (grep: no scrub, assembly, next-part or palm entry), `docs/dev/GOTCHAS.md` and `docs/plan/log.md` (grep).
- **Searches (WebSearch):** robotic scrub nurse anticipation; Gestonurse delivery time; robotic scrub nurse 2025 VLM; anticipatory handover assembly; Huang Mutlu anticipatory control; Hoffman Breazeal anticipatory fluency; proactive robot LLM next assembly step (extended); VLM assembly progress tracking LEGO; proactive assistance annoyance trust; robot Duplo LEGO handover; robot-to-human release into palm; SO-101 handover to a person; IndustReal; Gemini Live IKEA assembly; LEGO Duplo robot VLM; ISO/TS 15066 hand values; STS3215 torque; human reach time; 2026 anticipatory handover VLM (extended).
- **Opened:** arXiv 2604.00913, 2507.05515, 2411.15711, 2603.23950, 2606.12475, 2605.13380, 2606.08458, 2406.13787, 2606.19358, 2612.15787 (abstract), 2409.19590 (abstract), 2610.08003 (abstract); PMC11297199; the UTHealth preprint PDF and the Huang–Mutlu PDF (text extracted with pypdf); the MediaPipe Gesture Recognizer page; GitHub API for `artuurog/Zero-Programming-Proactive-Human-Robot-Collaboration`, `TimSchoonbeek/IndustReal`, `Ryenhails/IKEA-Bench`; the Hugging Face datasets API ("handover").
- **Failed:** androidauthority.com (HTTP 403); the WebFetch reader could not read two PDFs directly (I extracted them locally); the Gestonurse papers themselves were not opened (search summaries only).
- **Not used:** WorkBenchMark (2606.19358: robot Duplo assembly, 90 % on a real UR5 for 2–multi-brick tiers) and GLOBE (2606.08458, household prediction, no user test) are related but not about a helper for a person.
