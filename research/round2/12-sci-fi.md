# Science fiction as the starting point for real features (round 2, 2026-12-15)

Research only. Nothing here is a plan or a decision. This file does not repeat round 1's `research/04-sci-fi.md`. It names a round-1 item only where it found a much better approach.

**Marks.** `verified` = I opened the page or the GitHub API on 2026-12-15. `unverified` = a search summary or one third-party source only. "Speculation" = my own opinion.

## Top ideas

1. **Palm delivery (DUM-E, done right):** hold out an open hand, and the arm puts the object in it. It lets go when it feels you pull. No "let go" sentence, no fixed pose.
2. **Show me once (Real Steel's shadow mode):** move the bricks with your own hands one time in front of the stand camera. The AI writes a program from it, says it back, and repeats it on new positions.
3. **Aim and say (E.D.I.T.H. + the Psycho-Pass Dominator):** point a phone, glasses or the Quest at a robot or a screen, and "this one" means that device. Ray-Ban Display web apps now get the camera and the microphone.
4. **One hologram for everyone (a holo-briefing):** the three Quests see the same AR ghost arm, the driver's hand ray and the AI's target. The real arm is the shared anchor, so it works with no internet.
5. **Connor's preconstruction (Detroit: Become Human):** before an AI move, two or three ghost plans play over the real arm. You pick one or drag a waypoint, and your correction becomes a note for the robot's memory.
6. **Surrogate eyes (Avatar, AV-ALOHA):** your head turns the Raspbot's camera. In the crazy version, one SO-101 holds a camera and follows your head while the other follows your hand.
7. **The Primer (The Diamond Age):** lab-os teaches a new student how it works, with the real robots as the textbook and notes fixed in space next to each device. It still works for the next student after May 2027.

---

## 1. Palm delivery: the arm puts the object in your hand

**Inspiration.** DUM-E in Iron Man hands Tony a tool before he asks. Baymax holds out a lollipop at the right height. The builder's own hint after round 1: "the arm **putting an object in a person's hand**".

**What a person can do that they could not before.** Today "Hand me the cube" moves to one fixed `handover` pose and waits for the sentence "let go" (`src/lab_os/hub/arm_desk.py`, `config/handover.yaml`). With this feature:
- A person holds out an open palm anywhere in the arm's reach. The open palm is both the request and the consent.
- The arm brings the object to a point about 3 cm in front of the palm and stops there. The person closes the last distance. This is how people hand things to each other.
- The person closes their fingers and pulls a little. The arm feels the pull in its servo load and opens the gripper. No voice is needed, so it works in a loud room and with visitors who do not speak English.

**How it uses what lab-os has.**
- Hand position: MediaPipe hands (lab-os already uses them on `/webcam`) on the stand camera's corrected picture. Then `table_point` / the table map gives the palm's x and y in cm (`src/lab_os/tools/table_map.py`, `arm_camera.py`). The wrist camera checks the last few cm, as `pick_at` does for the cube.
- The object: `find_object` (YOLOE) and `pick_at`, as today.
- The release: the SO-101 driver already reads `Present_Load` for each servo (`src/lab_os/plugins/so101/driver.py`, line 278). A short "tug test" reads the gripper and wrist load while the arm holds still.
- The persona says one sentence ("Here you go"). The safety layer stays as it is: the soft limits, the floor, the speed cap, STOP and one controller at a time.

**Crazy version.** DUM-E's real trick: the arm knows *what* you need *before* you ask. A "workbench watcher" sees which step of a task you just finished (before and after pictures, as in the event-driven paper below). It brings the next part to the edge of your reach and waits for your open palm. Then add GazeWAM-style reach prediction: the arm yields and pauses when your hand moves toward the space that it is about to use.

**Evidence.**
- Active contact sensing for robot-to-human handover: the robot makes small probing motions and reads the person's forces. Release only after a firm grasp. 97.5 % success, 12 people, 30 objects (arXiv 2605.04610, 2026-05). `verified` https://arxiv.org/abs/2605.04610
- Adaptive handover that follows the receiver's hand pose (AI hand pose estimation). It reduced workload and stress against a fixed handover pose. RO-MAN 2026 (arXiv 2604.22378). `verified` https://arxiv.org/abs/2604.22378
- Intent-Handover: a VLM picks the part of the object that the person should get and predicts the receiving hand pose. IROS 2026 (arXiv 2503.03579 v2). `unverified` (search summary) https://arxiv.org/abs/2503.03579
- Event-driven proactive help: a monitor takes before and after snapshots when a person's action ends. A VLM planner decides to act or to wait, with a fixed set of primitives and objects by ID (arXiv 2603.23950, 2026-03). `verified` https://arxiv.org/abs/2603.23950. This fits lab-os's `pick_at` / `place_at` primitives directly.
- A warning for the crazy version: "Speak When You See It" (arXiv 2611.30895, 2026-11) shows that many proactive assistants succeed by timing, not by vision. Trigger on visible evidence only. `verified` https://arxiv.org/abs/2611.30895
- Motor current as a force sensor on an arm with no torque sensors (Kinova Jaco, 2016): the release threshold must match the object's weight. `unverified` https://tams.informatik.uni-hamburg.de/publications/2016/pri-handover.pdf

**Cost and effort.** $0. Hand position on the table: 2 sessions. Approach and stop short: 2 sessions on the fake arm. Tug release: 1–2 sessions, plus one lab test. The crazy version: 4–6 sessions more.

**Main risk.** The arm moves toward a person's hand. That is a change to how lab-os treats motion near people (`SAFETY.md` → "Visitors"), so the pull request stays open for the builder. Keep a low speed cap for the last 10 cm, stop 3 cm short of the palm, and stop at once when the hand leaves the picture. A second risk: the STS3215 load reading may be too coarse for a light cube. The first experiment measures it.

**First experiment (one day or less).** (a) Record 2 minutes of stand-camera video with a hand held out at different places. Log the palm's x and y in cm and "open" or "closed" for each frame. (b) Ask the builder first, because a real arm holds torque: with so101-white holding the cube still, log the gripper and wrist `Present_Load` while a person tugs 10 times. If the pull stands clearly above the noise, the release works.

**Label.** `Better approach to: Dum-E tool tray (round 1, 04 §11)`. That idea moved tools to a fixed pose. This one delivers to the moving hand and needs no words.

---

## 2. Show me once: the arm repeats what your hands did

**Inspiration.** In Real Steel, the robot Atom has a "shadow function": it copies Charlie's moves and remembers them. In The Matrix, a skill loads in one go ("I know kung fu").

**What a person can do that they could not before.** Today a person teaches the arm by driving it (Quest, leader arm, webcam), or by recording 50 demonstrations and training for hours. With this feature, the person does the task **with their own hands, one time**, in front of the stand camera: for example, put the red brick on the blue plate, then stack the yellow brick on it. lab-os says back: "You put the red brick on the blue plate, then the yellow brick on the red brick. Shall I do it?" Then it does the same task on new positions, because each step finds its objects again. A visitor teaches the robot in 20 seconds and sees it work. The builder gets a named skill ("tidy the bricks") with no training run.

**How it uses what lab-os has.**
- Keyframes: MediaPipe hands on the stand camera. The moments where the hand stops (speed minima) mark grasp and release, as in SeeDo.
- What moved where: `find_object` (YOLOE) on the before and after picture of each keyframe.
- The program: the brain's AI task loop (`AI Control → Task`, issue #567) gets the keyframe pictures and writes a program from the existing primitives: `pick_at` and `place_at` (with `below_cm` for a stack and `turn_deg` for a turn, issue #709).
- The memory: the program goes into the robot's memory (`config/local/arm-memory/<robot>/`, issue #569) as a named program that the person can read and delete.
- All motion goes through the existing tools, with every check.

**Crazy version.** (a) Turn-taking: you place one brick, and the arm places the next one in the same pattern (the event-driven idea from item 1). (b) Tasks that are not pick-and-place, such as pouring, wiping or drawing a curve. Record the wrist path with the Quest's hand tracking (lab-os already reads it in Arm Control). Retarget the path to the SO-101 in the object's frame, as DemoDiffusion and HOST do, with a person's approval of the preview (item 5).

**Evidence.**
- SeeDo ("VLM See, Robot Do", IROS 2025): human demo video → MediaPipe hand speed for keyframes → a VLM → a program of pick-and-place primitives, in simulation and on a real arm. Code: `ai4ce/SeeDo`, 93 stars, last push 2026-07-23, no licence file. `verified` https://ai4ce.github.io/SeeDo/ and the GitHub API.
- DemoDiffusion (ICRA 2026): one human demonstration → kinematic retargeting → a pretrained diffusion policy corrects it. 83.8 % average over 8 real tasks, against 52.5 % for plain retargeting. `verified` https://arxiv.org/abs/2506.20668
- HOST (arXiv 2607.20033, 2026-07): a new skill from one human video in about 29 s on average, 62 % success. It beat a baseline fine-tuned on 50 robot demonstrations for each task. `verified` https://arxiv.org/abs/2607.20033
- CapPro (arXiv 2610.19746, 2026-10): one human video adapts a VLA to a new task with no robot demonstrations. `verified` https://arxiv.org/abs/2610.19746
- SO-101 projects found: only simulation or unfinished work (`Catnip-harvest/video2sim-so101`, `guptabhishekumar/handrobot`, a cobot-teaching pull request). `unverified` (search summary). No one has the "one bare-hand demo → program → real SO-101" loop. lab-os has every part of it except the keyframe step.

**Cost and effort.** $0. Keyframes and the before/after pictures: 2 sessions. The AI writes the program and says it back: 2 sessions. A saved, named skill: 1 session. The crazy version (b): 5+ sessions.

**Main risk.** Spatial words ("on", "next to", "turned") are the weak point of VLMs. SeeDo names it as its main limit. Keep the first version to "pick X, place on or at Y", and always say the plan back before any motion.

**First experiment (one day or less).** Record three 20-second videos of hands that move bricks in front of the stand camera. Extract the keyframes with MediaPipe hand speed (an offline script). Give the keyframes to an AI task on `lab-os serve --simulate` with the goal "Do what the person did". Count how many of the three programs are right.

**Label.** `New`. (Round 1's "Teach it in 5 minutes" records 5 episodes with the leader arm and trains a policy. This uses one bare-hand demonstration and no training.)

---

## 3. Aim and say: point at a device, and "this one" means it

**Inspiration.** E.D.I.T.H. (Spider-Man: Far From Home): Peter looks at a target, and the AI acts on what he looks at. The Dominator gun (Psycho-Pass): aim it at someone, and it shows that person's status. Iron Man throws a screen to another wall.

**What a person can do that they could not before.** Today a person names a robot or a screen by its name ("open Monitor on the Newline"). With this feature:
- **Phone (no new hardware).** Aim the phone's camera at the green arm. The phone shows that arm's status card and its controls (only when the phone has **May drive**). Aim at the Newline and tap "Send": the page on the phone opens there. This is the builder's Relay gesture with no stickers. It works across the room, not only at touch distance.
- **Quest.** In AR, look at a robot and say "go to ready" or "stop that one". The head direction selects the robot. lab-os knows where each robot is in the headset after you line up its 3D model (already built for the arm).
- **Glasses.** On Meta Ray-Ban Display, a lab-os web page shows the selected device's status in the 600 × 600 display. During an AI task it shows what the AI sees now: its last picture with its marks, and its next step sentence. A Neural Band gesture can send STOP (an extra stop only).

**How it uses what lab-os has.**
- Screens identify themselves: in "aim mode", each hub page draws a small ArUco tag in a corner for a few seconds. The phone sends one frame to the brain, and OpenCV ArUco (already used for the table map) says which screen it is. Robots: the YOLOE detector plus colour (the white arm, the green arm and the Raspbot look different), or one printed tag on each base.
- The Command Center's device list, "May drive", "Open on…" and the phone remote (quick job 124) do the rest. Permission to drive never travels with an aim: an aimed phone without May drive only watches and can press STOP.

**Glasses: the real developer access today** (the part that round 1 did not check).

| Glasses | What a developer gets (2026-12) | Fit for this idea |
|---|---|---|
| **Meta Ray-Ban Display** ($799 with the Neural Band at launch, `unverified` for today's price) | **Web Apps** (developer preview since 2026-05-14): plain HTML/CSS/JS in a Chromium runtime on the glasses, loaded by an https URL in Developer Mode. **Camera and microphone through `getUserMedia()`**, motion sensors, wrist orientation from the Neural Band, a 600 × 600 additive display, an offline app shell through a Service Worker after one online install. `verified`: https://wearables.developer.meta.com/docs/develop/webapps/build/overview/ and https://wearables.developer.meta.com/docs/develop/webapps. The native **DAT** display API: text, images, lists, buttons, video, 600 × 600, a phone app is the source of truth, Bluetooth limits. `verified`: https://wearables.developer.meta.com/docs/develop/dat/display-overview/ | **The best fit.** A lab-os page can run on the glasses with no phone app. It needs a trusted https certificate (see the risk). |
| **Even Realities G2** | Even Hub: a WebView on the phone draws to the glasses. Inputs: temple touchpads, the R1 ring and the **IMU (head orientation)**. The four-microphone array as 16 kHz PCM. **No camera**: `captureImageFromCamera()` uses the phone's camera. Network: `fetch` and WebSockets, but only to origins in the app's whitelist, and plain http "only for local dev". `verified`: https://hub.evenrealities.com/docs/build/device-apis and `/docs/build/networking` (read with curl; WebFetch got only the page shell) | A HUD only. Head tilt could select between two devices. No "look at it". |
| **Android XR display glasses** | A "projected activity" in a phone app; the glasses' outward camera is `DEFAULT_BACK_CAMERA` in that context; UI with Jetpack Compose Glimmer. Libraries are alpha or preview. `unverified` (search summary of developer.android.com) | Kotlin and a phone app; no shipping glasses confirmed in this search. Wait. |
| **Brilliant Labs Halo** | Lua apps on the glasses over BLE; `brilliant_sdk` (BSD-3-Clause, 140 stars, push 2026-12-10) and `halo-firmware` (push 2026-12-12). `verified` (GitHub API). Shipping in small batches after many delays. `unverified` | Talks to a PC with no phone, but a small display and an early product. |
| **MentraOS** (Mentra Live, Even G2) | Apache-2.0, 2.5k stars, push 2026-12-15 `verified` (GitHub API). Apps run through Mentra's cloud (round 1). | Against the offline rule. |

**Crazy version.** One "attention" signal for the whole lab. Whatever a person looks at, aims at or points at becomes the subject of the next sentence for every assistant: "What is wrong with *that*?", "Put *this* there". On the glasses, the AI's view floats in the corner of your eye while your hands hold the leader arm.

**Evidence (research).**
- GAMMA (arXiv 2601.05336, 2026-01): eye tracking on Project Aria glasses + a VLM select and set up robot skills. It maps gaze into the robot's workspace with ArUco markers, and it notes that a 2D gaze point is a ray, not a point. `verified` https://arxiv.org/abs/2601.05336
- Touch Projector (CHI 2010): aim a phone's live video at a distant screen and touch it there. Zoom and a brief freeze of the picture made it precise. `verified` (DBLP and abstract) https://dblp.uni-trier.de/rec/conf/chi/BoringBBGB10.html
- In-browser AprilTag, if the brain is not used: `arenaxr/apriltag-js-standalone`, BSD-3-Clause, push 2026-11-17. `verified` (GitHub API)
- The Quest Browser may give pages the passthrough cameras through `getUserMedia` (Browser 40.1). `unverified`: one GitHub spike that did not test on hardware, https://github.com/CravApp/quest-face-masks/pull/3. The head-direction version does not need it.

**Cost and effort.** Phone and screens: $0, 3 sessions (aim mode, ArUco on the brain, "Send" through "Open on…"). Quest head selection: 2 sessions. Glasses page: 2–3 sessions, plus $799 if the lab buys a pair.

**Main risk.** The Ray-Ban Display runtime needs https on every URL. lab-os's https port uses its own certificate, which the glasses may refuse. A Tailscale certificate needs internet (the offline rule). Test it in the shop before you buy. Developer Mode and the developer preview can change.

**First experiment (one day or less).** Add a test route that draws an ArUco tag full screen. Open it on the Newline and a desk monitor. From a phone, send one camera frame to the brain and log which screen OpenCV finds, at 1 m, 3 m and 5 m.

**Label.** `Better approach to: E.D.I.T.H. glasses (round 1, 04 §1) and the NFC sticker tap (round 1, 04 §15)`. Round 1 chose glasses by price, and it needed stickers for Relay. Here one recognition step serves the phone, the Quest and the glasses, and it needs no stickers. The builder rejected the stickers.

---

## 4. One hologram for everyone: the Quests share one AR scene

**Inspiration.** The holo-table briefing in Star Wars and The Avengers: everyone in the room sees the same floating model and points at it.

**What a person can do that they could not before.** `builder-vision.md` starts with this scene: "A visitor puts on the Quest and controls an arm. Everyone else can see what the visitor does." Today the others see a flat Quest view on the Newline. With this feature, two more visitors wear the lab's other Quests in AR and see, over the real arm: the driver's ghost arm, the driver's hand ray and target ring, the AI's next target (item 5) and the soft-limit box. Each person sees it from their own place in the room. A teacher can point at a joint, and the visitors see the pointer in space.

**How it uses what lab-os has.** Each headset already lines up the 3D arm with the real arm by hand (Arm Control, "the 3D arm in the headset, which you can move onto the real arm"). **When every headset lines up with the same physical arm, they share a frame: the arm's base.** The brain sends every shared object in arm-base coordinates over the WebSocket that each page already has (`docs/dev/protocol.md`). So it needs no Meta account features and no internet. "Many screens, no lag" (issue #454) already gives each page its own queue. Watching headsets stay view-only, as every page without May drive does.

**Crazy version.** Three visitors, three robots, one scene: one drives so101-white, one drives the Raspbot, one is the AI's "supervisor" who approves the AI's plan ghosts (item 5). Everyone sees all three. Or Pacific Rim's two-pilot "Drift" (round 1) with each pilot's hand visible to the other.

**Evidence.**
- The Quest Browser has an experimental "shared spaces" feature: add `shared` to `requestSession`, then request a `shared` reference space. It is room-sized, it is lost when the last headset leaves, and it is behind a `chrome://flags` switch (Browser v39). `verified`: https://github.com/cabanier/shared-spaces (46 stars, last push 2025-06-03) and https://www.uploadvr.com/quest-web-browser-experimental-colocation-webxr/
- Meta's shared spatial anchors need internet and Meta's servers. `unverified` (search summary of Meta's MR Motif guide). That is why the arm-as-anchor method above is the main path. The flag is a shortcut only when internet is present.
- Persistent anchors in the Quest Browser: 8 for each site, lost when the site's history is cleared. `unverified` (search summary of Meta's WebXR mixed reality page)

**Cost and effort.** $0 (three Quests exist). 3–4 sessions: shared objects in arm-base coordinates, a "watch in AR" mode, the driver's ray and target for the watchers.

**Main risk.** Hand alignment differs by 1–3 cm between headsets, so a pointer can look a little off. A short line-up step on the arm's base for each headset fixes most of it. The lab's three Quests use one Meta account (`docs/dev/GOTCHAS.md`). That matters only for Meta's own feature, not for the arm-as-anchor method.

**First experiment (one day or less).** Line up two Quests on so101-white. Have the brain send one sphere at a fixed arm-base point (for example 20 cm in front of the base). Check that both people point at the same spot on the table.

**Label.** `New` (no shared AR in `ideas.md`, round 1 or `FEATURES.md`; checked with grep).

---

## 5. Connor's preconstruction: see the plans before the arm moves, and correct them

**Inspiration.** In Detroit: Become Human, the android Connor "preconstructs" a move before he acts. Blue ghost paths show the options and how likely each one is to work, and the player picks one.

**What a person can do that they could not before.** Today an AI move is described in words and in AI Control's side view ("Say before moving" idea, `preview_move`, `pick_at` steps). With this feature, during an AI task in AR, the plan plays as a ghost arm over the real arm: the path, the grasp and the place. When the AI is unsure, it shows two or three ghost plans with one line each ("from the left: the cup handle is in the way"). The person picks one with a pinch, or drags a waypoint. The person's correction becomes a note in the robot's memory ("Approach the cup from the right"), so the next task starts better.

**How it uses what lab-os has.** `preview_move` (already a tool, `src/lab_os/tools/program.py`) gives the planned joints. The AR ghost arm exists. The AI task loop (issue #567) and the robot memory (issue #569) exist. Item 4 lets the visitors see the same ghosts. The person's pick is the existing approval idea ("Say before moving"), now placed in space.

**Crazy version.** The ghost shows the predicted *result*, not only the path: the cube where it will land, from a small world model on the lab GPU. And ARISE's loop: each waypoint edit is also training data for a trained policy.

**Evidence.**
- ARISE (arXiv 2612.00146, 2026-11-30): AR shows each planned action chunk as a registered gripper path. Operators edit future waypoints before the robot goes on. Mean success went from 10.6 % to 91.9 % in two update rounds on three real tasks. `verified` https://arxiv.org/abs/2612.00146
- ERUPT (arXiv 2510.02464): an XR toolkit to see a planned robot path as a virtual robot, then deploy it to the real one. Code `parasollab/erupt`, BSD-3-Clause, 0 stars, push 2026-12-11. `verified`
- MRPilot (2026): mixed-reality review of LLM robot plans gave lower workload and higher trust than a chat interface (20 people, VR simulation). `unverified` (ResearchGate summary)

**Cost and effort.** $0. The plan ghost in AR: 2 sessions. Two or three options with one line each: 2 sessions. Drag a waypoint and save the correction as a note: 2–3 sessions.

**Main risk.** It slows the AI down. Make it a choice for each task ("Show plans first"), and keep it for teaching and visitors.

**First experiment (one day or less).** On the fake arm in the headset emulator (`iwer`, already used in tests), animate the ghost along a `preview_move` result in a second colour before the arm follows it.

**Label.** `Better approach to: "Say before moving" (ideas.md) and round 1's "move preview" MCP App and projected table`. Those show one plan as words, a picture or light on the table. This shows the options in space, and the person's correction teaches the robot.

---

## 6. Surrogate eyes: your head moves the robot's camera

**Inspiration.** Avatar and Surrogates: you are inside another body and look around with your own head. Iron Man flies a suit from far away.

**What a person can do that they could not before.** Today the Raspbot's camera turns with a stick (`src/lab_os/plugins/raspbot/page.py`), and the arm's cameras are fixed. With this feature, in the Quest's Raspbot window, you hold the clutch and turn your head. The Raspbot's pan-tilt camera (the `look` tool exists, `src/lab_os/plugins/raspbot/moves.py`) follows your head. You look under a table or behind a box as you would with your own eyes, from another room.

**How it uses what lab-os has.** The Raspbot driver's `look(pan, tilt)`, the VR Raspbot window (`src/lab_os/plugins/raspbot/web/xr/raspbot.js`) and the clutch rules (`SAFETY.md` → "Dead-man rule"). To reduce motion sickness, the window places each picture where the camera looked when it took it. Your head turns at once, and the picture catches up. This uses the same idea as Vision in Action.

**Crazy version (two SO-101s).** One SO-101 becomes the eyes: its wrist camera follows your head, while the other SO-101 follows your hand. You do a precise task (a peg in a hole) with a moving viewpoint that no fixed camera gives. Both sets already have wrist cameras.

**Evidence.**
- AV-ALOHA ("Active Vision Might Be All You Need", arXiv 2409.17435): a 7-DoF arm with a stereo camera follows the operator's head in VR. It beat fixed cameras on tasks with poor visibility. `verified` https://arxiv.org/abs/2409.17435
- Vision in Action (arXiv 2506.15666, 2025): head-driven active perception. It names the head-to-picture delay as the cause of motion sickness. `unverified` (search summary)
- ActiveGlasses (arXiv 2604.08534, 2026-04): a 6-DoF "perception arm" repeats the human's head motion at deployment. `verified` https://arxiv.org/abs/2604.08534

**Cost and effort.** $0. Raspbot head look: 2 sessions. The two-arm crazy version: 4–6 sessions, plus a clearance check between the arms.

**Main risk.** The crazy version: nothing checks that the two arms stay apart (`ideas.md` → "The AI drives both arms at the same time", "Watch out"). A head-driven arm is a new kind of input, so its pull request stays open for the builder. The Raspbot version moves only the camera servos.

**First experiment (one day or less).** On the fake Raspbot in `--simulate`, send head yaw and pitch from the headset emulator to `look` at 5 Hz while the clutch is held. Then measure the delay from a head turn to the new picture on the real raspbot1 (a camera move only).

**Label.** `New` (no head-driven camera in `ideas.md`, round 1 or `FEATURES.md`; checked with grep).

---

## 7. The Primer: lab-os teaches how it works, with the real robots

**Inspiration.** The Young Lady's Illustrated Primer in Neal Stephenson's The Diamond Age: a book that teaches one child, changes its lessons for her, and uses the world around her. A real human actor ("ractor") sometimes speaks through it. Also Death Stranding: players leave signs in the world for the people who come later.

**What a person can do that they could not before.** The builder graduates in May 2027, and "a future student will inherit" lab-os (`AGENTS.md`). Today a new student reads the guides. With this feature, a student says "teach me lab-os" or "teach me inverse kinematics". The persona runs a lesson on the Newline and the robots:
- It lights up the device that it talks about (the "Find me" button idea in `ideas.md`, or the device's card on the Newline).
- It plays a safe motion: the wave, a named pose, or `pose_view` with marks.
- It asks the student to do one step ("Press STOP now").
- It checks the result in the brain's state, and it adapts the next step.
In the Quest, notes float next to each device, written by the builder and the assistant ("This arm's wrist roll slips: see issue #…"). The lab's knowledge stays in the lab after the builder leaves.

**How it uses what lab-os has.** The personas and voice, the project read tools (`read_doc`, `search_docs`), the Devices panel, the wave and the named poses (the motions that the hub's assistant may already start), `SAFETY.md` and `docs/guides/lab-checklist.md` as the source of the safety lesson. The notes use WebXR anchors (method 1 of the "AR labels in the Quest" idea) and the device list.

**Crazy version.** The "ractor": the builder joins a lesson from a phone (the phone remote exists) and speaks through the persona. The last lesson ends with the student recording demonstrations and training their own policy on the green set through LeLab.

**Evidence.**
- Pedagogical VLA (arXiv 2601.13876, 2026-01): robot science demonstrations with explanations aligned to learning goals, and a halt when students enter the workspace. `verified` https://arxiv.org/abs/2601.13876
- A low-cost arm driven by a multimodal LLM to teach undergraduates (ASEE 2026, work in progress). `unverified` (search summary) https://peer.asee.org/59104
- Stanford's Smart Primer (narrative tutoring for children) is the closest research to the book. `unverified` (search summary). I found no real Primer for robotics.

**Cost and effort.** $0. A lesson format (YAML: say, highlight, safe action, check) and a player: 3 sessions. The first three lessons (safety and STOP, drive with the Quest, an AI task): 2 sessions. Notes in space: 2–3 sessions.

**Main risk.** It can become a long guide that nobody runs. Start with the one lesson that every new person needs: STOP and the dead-man rule.

**First experiment (one day or less).** Write the STOP lesson as five steps in a YAML file. Run it by hand with the persona on `--simulate`, and time how long a new person needs.

**Label.** `New`.

---

## Cut list

- **The night shift (Edge of Tomorrow: the AI repeats a failed task 100 times in simulation overnight).** The builder rejected "train in MuJoCo, run on the arm", and wants no unattended physical action. lab-os's simulate mode has no physics.
- **Tachikoma memory sync (Ghost in the Shell: robots share what they learned).** Already built: the robot memory (issue #569) and "Continue the last task" (issue #694).
- **Connor's crime-scene reconstruction as a "flight recorder".** "What the AI did", the kept pictures (issue #674) and the call logs already cover most of it.
- **NieR: Automata's Pod "Proposal:" lines (the assistant suggests things unasked).** A weak gain, and close to the vision's "Status and health" part.
- **Project Hail Mary's Rocky (talk in tones).** A sound set is round 1's 06 B3. Nothing more useful came out of it.
- **Murderbot's feeds, Psycho-Pass's crime coefficient.** Themes, not features. A risk score for people is wrong for a lab.
- **Baymax's scan ("On a scale of 1 to 10").** Close to the "Troubleshooting suite" in `ideas.md`.
- **Iron Man 3's "House Party Protocol" (every robot performs together).** A show with no use after the show.
- **R2-D2 plugs into a terminal (the arm taps a phone screen to use an app).** A gadget.
- **Minority Report's precogs as eye-tracked reach prediction (GazeWAM, arXiv 2612.06653).** The Quest 3 has no eye tracking. I moved the reach-prediction part to item 1's crazy version.
- **Death Stranding's signs as their own idea.** Merged into item 7.
- **Even G2 as the glasses for item 3.** No camera, so no "look at it" (Even Hub docs, `verified`). It can show a HUD only.
- **Snap Specs, XREAL Aura, Android XR glasses.** Too expensive or not for sale yet.
- **Ready Player One haptic suits, Surrogates' full bodies.** Far above a student budget.

## Method

- **Read:** `BRIEF.md`; round 1's `04-sci-fi.md` in full; `00-morning-digest.md`; the headings of `03`, `05` and `06` and the parts of `05` about F5 and P5; `docs/plan/builder-vision.md`, `vision.md`, `SAFETY.md`; parts of `FEATURES.md`; the headings of `ideas.md` and grep for each candidate (gaze, head tracking, colocation, handover, one demonstration, lessons, anchors, tutor). Code: `hub/arm_desk.py`, `ai/robot_memory.py`, `plugins/so101/driver.py`, `plugins/raspbot/` (`look`), `tools/program.py` (`preview_move`), `web/secure-address.js`.
- **Searches (about 25):** Meta DAT display access; Meta Web Apps; Even Hub APIs; Android XR glasses projected activity; Brilliant Labs Halo status; Ray-Ban Display price; gaze and glasses for robot commands; one-shot imitation from human video (also through the arXiv API, sorted by date); SO-101 human video projects; VLM video to robot program; robot-to-human handover (hand pose, release, contact sensing); proactive and anticipatory assistance; AR preview of robot plans; active vision with head tracking; Quest WebXR persistent anchors, shared spaces and shared anchors offline; Quest passthrough camera through getUserMedia; Touch Projector; Primer-like tutors; LLM tutors with real robots; OpenAI Skydive.
- **Pages opened (WebFetch, curl or GitHub API):** Meta `display-overview`, `webapps`, `webapps/build/overview`; ppc.land on the two Meta SDK paths; Even Hub `device-apis` and `networking` (curl); arXiv 2601.05336, 2604.08534, 2612.06653, 2506.20668, 2607.20033, 2610.19746, 2604.22378, 2605.04610, 2611.30895, 2603.23950, 2612.00146, 2510.02464, 2409.17435, 2601.13876; the UploadVR colocation article; the `cabanier/shared-spaces` README; the CravApp pull request; TechCrunch on Skydive. GitHub API: `ai4ce/SeeDo`, `brilliantlabsAR/brilliant_sdk`, `brilliantlabsAR/halo-firmware`, `Mentra-Community/MentraOS`, `meta/meta-wearables-dat-android`, `even-realities/everything-evenhub`, `cabanier/shared-spaces`, `parasollab/erupt`, `arenaxr/apriltag-js-standalone`, `damianofalcioni/js-aruco2`, `google-ai-edge/mediapipe`.
- **Sites that failed:** WebFetch on `hub.evenrealities.com` returned only the page shell; curl with a browser user agent worked. No other site failed.
- **OpenAI "Skydive" exists.** It launched on 2026-12-14 in the ChatGPT macOS app for Pro subscribers. It is voice-controlled computer use, about 17× faster than OpenAI's earlier voice and computer use, and about 26× in its fastest mode. TechCrunch mentions no API. `verified` https://techcrunch.com/2026/12/14/openais-skydive-offers-high-speed-voice-controlled-computer-use/. Round 1's "not confirmed" note is now out of date.
