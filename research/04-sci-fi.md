# Sci-fi and pop-culture inspiration → real features for lab-os (research of 2026-12-15)

Research only. Nothing here is a plan or a decision. A cloud agent wrote it overnight with no questions to the builder.

**How to read the marks.** "Verified" means that I (or a helper agent in this session) saw the fact on the live page or in the GitHub API on 2026-12-15, and the link follows. "Search only" means that only search-result summaries gave the fact. "Speculation" is my own opinion. Many hosts were blocked in this session (most vendor sites, arXiv, `developer.chrome.com`, `developer.apple.com`), and `gh api` was refused for repositories outside lab-os. So GitHub facts come from the GitHub web pages (stars and licences; last-commit dates are mostly missing), and most prices are "search only". Check prices again before you buy.

**Form of each item:** the inspiration (what the scene shows) → the real feature for lab-os → what exists today → cost and effort (sessions of about 2 hours) → magic (1–5) and practical (1–5) → the first step.

## Top findings

1. **The builder's "tap a phone, then another screen" gesture needs no app:** an NFC sticker with an https URL opens on iPhones (XS and later) and Android phones; stickers cost about $0.20 (section 15, search only for the Apple fact).
2. **E.D.I.T.H. is buildable in 2026.** Meta's Wearables toolkit now has a display module for the $799 Ray-Ban Display (verified on GitHub, developer preview). The cheapest pair is Even G2 ($599, HUD, no camera) plus a $25 ESP32S3 camera (OpenGlass → omiGlass). Build a fake `/glasses` page first (section 1).
3. **The replicator is mostly existing work:** CADAM (GPL-3.0, 5.5k stars) turns text into parametric OpenSCAD; `mcp-3D-printer-server` (286 stars) drives OctoPrint, Klipper and Bambu (Developer Mode). A person presses Print (section 10).
4. **The MAGI vote is a real research area** (MADRA, SAFER, VerifyLLM; llm-council 27.6k stars). Use it as advice in front of AI moves, never as the safety layer (section 7).
5. **Do not buy a Leap Motion:** ROLI bought Ultraleap and the controller is end of life (search only). MediaPipe 1.4.0 (2026-12-11), already in lab-os, covers the Iron Man and Minority Report gestures (section 2).
6. **Real Steel's "Mirror" is a small step:** lab-os already has webcam hand teleop; the pose model drives both arms with the same clutch and freeze (section 9).
7. **A projected table around the arm** (Folk Computer as a reference, Apache-2.0) shows the AI's next target before a move: magic and a safety gain (section 4).
8. **Cheap hologram = Pepper's ghost** (under $30, any web page). Looking Glass Go is sold out; LED fans have no live control (section 3).

---

## 1. E.D.I.T.H. (Spider-Man: Far From Home) → the lab's own AI glasses

**The inspiration.** Tony Stark leaves Peter Parker a pair of sunglasses. A voice AI lives in them, shows text in the lens, sees what Peter sees, and answers "who is that?".

**The real feature.** A glasses client for lab-os: a small heads-up display (HUD) with the robot state (the arm's name, Following / Frozen, the gripper %, "STOP not confirmed" in red), the glasses' camera as a first-person view for "what am I looking at?", and the microphone to the persona. It is the "JARVIS glasses" moment of the old Google Glass idea in `docs/plan/ideas.md`, with hardware from 2026.

**What exists today.** Prices and SDK facts are "search only" unless a link says "verified". Most vendor sites were blocked in this session; GitHub pages opened.

| Glasses | Price (US, 2026) | Display | Camera | Developer access | Fit |
|---|---|---|---|---|---|
| **Meta Ray-Ban Display** + Neural Band | $799 (search only) | Yes (one eye) | Yes | Wearables Device Access Toolkit (DAT), Swift and Kotlin, on a phone app. Verified: the Android repo has a `mwdat-display` module for the Ray-Ban Display, camera streaming, photo capture and "experimental" audio streaming; "in developer preview"; 417 stars. https://github.com/facebook/meta-wearables-dat-android | Closest to E.D.I.T.H. Needs a phone app. |
| **Even Realities G2** | $599; R1 ring about $249 (search only) | Yes (green text, 576×288 canvas, search only) | **No** | Even Hub (2026-04): web apps in TypeScript with a CLI and a simulator, self-serve, free (search only). Verified: an MIT agent-skill set for Claude Code and Codex, 87 stars. https://github.com/even-realities/everything-evenhub | The best HUD per dollar. No first-person view. |
| **Mentra Live** / Mentra Display | Live $449 (search only) | Live: no. Display: yes | Live: yes | MentraOS, TypeScript SDK; the cloud calls your app server, so a local server needs a tunnel or a self-hosted cloud. Verified: Apache-2.0, 2.5k stars, supports Mentra Live and Even G2 (G1, Vuzix Z100 and Mach1 support ended). https://github.com/Mentra-Community/MentraOS | Open. The cloud path is a poor fit for "works offline". |
| **Brilliant Labs Halo** (Frame is gone from the store) | $349–$399, shipping slipped through 2026 (search only) | Yes | Yes | Lua on the glasses, pushed over Bluetooth from **any computer** (Python `brilliant-ble`, or Web Bluetooth). Verified: `halo-firmware` updated 2026-12-12 (73 stars), `brilliant_sdk` monorepo updated 2026-12-10 (140 stars). https://github.com/brilliantlabsAR | The only one that talks to a PC with no phone and no cloud. Buy only when it ships. |
| **Rokid Glasses** | $522 sale, $739 list (search only) | Yes | Yes | Phone SDK public; on-glasses SDK limited; $40 dev cable (search only) | Medium. |
| **Snap Specs** (consumer) | $2,195, ships early 2027 (search only) | Yes (full AR) | Yes | Lens Studio. A Lens with internet access loses camera frames and audio (search only). | Too expensive; the privacy rule blocks "camera to the brain". |
| **XREAL Project Aura** (Android XR) | No price; dev kits by invitation (search only) | Yes | Yes | Android XR SDK with a free glasses emulator (search only) | Not for sale yet. |
| **OpenGlass → omiGlass** (DIY) | under $25 of parts (verified) | **No** | Yes (XIAO ESP32S3 Sense) | Verified: MIT, 4.3k stars, "moved to Omi; not supported anymore". https://github.com/BasedHardware/OpenGlass | The cheapest first-person camera, local only. |
| Vuzix Z100 | Reported discontinued for consumers end of 2025 (search only) | Yes | No | Ultralite SDK | Skip. |

**Cost and effort.** Two routes (speculation):
- **Cheap route, about $30 + $599:** an omiGlass-style ESP32S3 camera on a 3D-printed frame (first-person view and microphone, all on the lab Wi-Fi) plus Even G2 for the HUD text. 4–6 sessions.
- **One-device route, $799:** Meta Ray-Ban Display with a small Android app (DAT). The app relays to the brain over the LAN. 6–10 sessions (Kotlin is new to the project).

**Magic 5 / Practical 3.** Builder's own example; the HUD is useful while the hands hold a leader arm.

**First step.** Follow "fake robot first": build a **fake glasses page** (`/glasses`) that draws a 576×288 green HUD from the brain's existing state messages, and sends a webcam frame on "what am I looking at?" to the existing `camera_snapshot` / vision path. Add the message type to `docs/dev/protocol.md`. Port it to real glasses only after the page is useful. Never let the glasses send motion: STOP and status only (`SAFETY.md`).

---

## 2. J.A.R.V.I.S.'s holographic workshop (Iron Man 2) and Minority Report gestures → grab the arm's 3D model in the air

**The inspiration.** Tony Stark pulls a 3D model out of a table, spins it with both hands, enlarges it, and throws a part into the bin. In Minority Report, Anderton moves video clips on a glass wall with gloved hands.

**The real feature.** A "workshop" scene in the VR hub. The SO-101's 3D model (or a part that the assistant made in CAD) floats in passthrough. A pinch grabs it, two hands turn and scale it, a throw makes it fade out. The same gestures work on the desktop, the Newline and phones through a webcam. The ideas "Hand gestures for the hub" and "Hand gestures for the Command Center" already exist; this gives them a scene with a purpose.

**What exists today.**
- **MediaPipe** `@mediapipe/tasks-vision` 1.4.0 (2026-12-11, Apache-2.0). Verified on the npm registry. lab-os already uses the hand landmarker for webcam teleop, so the gestures cost no new library.
- **Quest 3 WebXR:** `immersive-ar` passthrough, hand joints, planes and anchors (search only). The `iwer` emulator 2.9.2 (MIT) tests on a desktop (verified on npm).
- **Reference code:** `AdaRoseCannon/handy-work` (WebXR hand poses, 107 stars, push 2025-12-15), `collidingScopes/3d-model-playground` (236 stars), `stas4000/minority-report-gesture-graph` (MIT, 4 stars: a pinch grabs, two hands zoom, a fist turns). Verified on GitHub.
- **Ultraleap / Leap Motion: do not buy.** ROLI bought Ultraleap (about 2025-11); resellers list the Leap Motion Controller 2 as end of life (search only).

**Cost and effort.** $0 (the Quests and webcams exist). 2–3 sessions for the VR scene; 2 more for the webcam version.

**Magic 5 / Practical 3.** Very strong for visitors (`docs/plan/builder-vision.md`: "Start with a visitor"). Useful later for the CAD ideas ("look at the part before you print it").

**First step.** In the VR hub, add one window with the SO-101's existing 3D model in passthrough: pinch to grab, two hands to scale and turn, throw to dismiss. Never connect this model to the real arm: it is a picture, not a controller (`builder-vision.md`: "A projection in a concept does not establish a live robot connection").

---

## 3. Holograms (J.A.R.V.I.S., Star Wars' R2-D2 projecting Leia) → a cheap real "hologram" of the persona

**The inspiration.** A floating blue figure delivers a message; J.A.R.V.I.S. shows parts as glowing light. The builder wants to explore projectors and holograms (`builder-vision.md`).

**The real feature.** The persona's core (or the arm's live 3D model, with its real joint angles) shown as a "hologram" next to the robot, for visitors.

**What exists today.**

| Option | Price | Driven by a web page? | Notes |
|---|---|---|---|
| **Pepper's ghost** (a tilted acrylic sheet or a pyramid over a tablet or a Pi screen) | under $30 (speculation) | Yes: a full-screen page with a black background; four mirrored three.js views for a pyramid | The cheapest. Works with the lab's Pi touch screens and old phones. |
| **Projector + gauze/scrim** | used short-throw projector $150–300 (speculation) | Yes | Large and dramatic; needs a dark room. |
| **Looking Glass Go** (6", light field) | $199 sale, $299 list, listed as sold out (search only) | Yes, through `Looking-Glass/looking-glass-webxr` (85 stars, verified) and the Bridge app | The company now aims at signage (86" and 43" displays in 2026, search only). |
| **LED hologram fan** | about $100–150 for 16.5" (search only) | No live control: it plays uploaded videos (speculation) | A rendered clip only. Spinning blades: guard it. |
| Voxon VX2 volumetric display | $6,800 (search only) | – | Too expensive. |

**Cost and effort.** $30 and 1–2 sessions for Pepper's ghost (a `/hologram` page that renders the core or the arm model on black, mirrored).

**Magic 4 / Practical 3.** Cheap, works in silence (`builder-vision.md`: the visitor may have no speakers), and runs on spare screens.

**First step.** Make a `/hologram` page: the arm's 3D model with the live joint angles from the brain, on black, with a "pyramid" switch for four mirrored views. Put a Pi touch screen face-up under a 45° acrylic sheet.

---

## 4. The projected desk (Iron Man's workshop table, Dynamicland) → a projected table around the real arm

**The inspiration.** Light on the work table shows plans, and the hand touches them.

**The real feature.** A short-throw projector above the SO-101's table. It draws the arm's reach circle, its soft limits, the AI's next target ("Say before moving", already an idea) and the blue cube's found position, on the real table. A fingertip on the table is a touch (MediaPipe).

**What exists today.**
- **Folk Computer** (`FolkComputer/folk`): Apache-2.0, 326 stars, 4,542 commits, C + Tcl, a PC or Pi 5 + webcam + projector, AprilTag pages. Verified on GitHub. Newsletters run to 2026-11 (search only). A reference, not a part of lab-os.
- **Lightform is closed** (hardware stopped 2022; search only).
- Short-throw projectors under $500 (Epson EpiqVision Flex CO-FH02, NexiGo PJ40; search only).
- lab-os already finds the cube with the stand camera and knows the arm's joint angles, so the projected overlay reuses existing data.

**Cost and effort.** $150–500 for a projector; 3–5 sessions (a homography from the camera to the projector with AprilTags or ArUco, then one full-screen page).

**Magic 5 / Practical 4.** It shows the AI's intent before the arm moves: a real safety and teaching gain, not only show.

**First step.** Borrow or buy a used short-throw projector. Point it down at the arm's table. Make one full-screen page that draws the reach circle in the camera's coordinates after a 4-tag calibration.

---

## 5. Batman's sonar map (The Dark Knight) → a live 3D map of the room from phones and table cameras

**The inspiration.** Every phone in Gotham sends sound echoes; Lucius Fox sees the city as a glowing 3D wireframe.

**The real feature.** Phones (and the stand and wrist cameras) send pictures to the brain; the GPU builds a growing point cloud of the lab; the hub shows it with a "sonar sweep" look. It fits the existing idea "Hybrid 3D lab digital twin" and the rule "no ceiling camera" (`vision.md`). The ethics of the film (spying on everyone) is the warning: only lab-os's own cameras, only on request, with a visible "camera in use" sign.

**What exists today** (verified on GitHub unless marked):

| Repo | Stars | License | Note |
|---|---|---|---|
| MIT-SPARK/VGGT-SLAM | 1.2k | BSD-2 | v2.0 (2026-01), `main_realtime.py` (2026-06). **The best fit.** |
| facebookresearch/vggt | 14.8k | code permissive; commercial weights need a form | VGGT-Omega 2026-05-18. |
| facebookresearch/map-anything | 4.0k | Apache-2.0 (with Apache weights) | Not streaming. |
| wzzheng/StreamVGGT, CUT3R | 1.0k, 1.5k | CC BY-NC-SA | Streaming; research licence. |

Real phone echolocation exists only as research (BatMapper, MobiSys 2017; ELF-SLAM, arXiv 2210.08493; search only). A Web Audio "chirp and echo" distance demo is a fun 1-session toy (speculation).

**Cost and effort.** $0; 4–6 sessions. The RTX card does the work.

**Magic 4 / Practical 3.**

**First step.** Record 30 s of phone video in the lab. Run VGGT-SLAM on the desktop offline. Show the point cloud on a hub page with three.js and a sweep shader. Make it live only after that looks good.

---

## 6. Ghost in the Shell and Tron's data space → the lab's devices as a living 3D network

**The inspiration.** Hackers fly through a glowing 3D space where each machine is a shape and each message is a light pulse.

**The real feature.** The System Map in 3D: the brain, the plug-ins, the Quests, the Raspbot, the cameras, the phones as glowing nodes; a link pulses on each message; a node turns red when the device is offline. The same view opens in the VR hub.

**What exists today.** `vasturiano/3d-force-graph` (MIT, 6.7k stars, 1.80.3 on 2026-11-27) and `3d-force-graph-vr` 3.1.2 (MIT). Verified on GitHub and npm. One vendored file; it works offline.

**Cost and effort.** $0; 1–2 sessions.

**Magic 3 / Practical 3.** Cheap and visible; it also shows faults ("which link is dead?").

**First step.** Feed the System Map's existing device list into 3d-force-graph on a test page; colour each node by its live state.

---

## 7. Evangelion's MAGI (three AIs vote) → a vote before an AI moves a robot

**The inspiration.** NERV's MAGI is three computers (MELCHIOR, BALTHASAR, CASPER). Each one votes; the screen shows three panels that turn "APPROVE" or "DENY".

**The real feature.** A "MAGI check" in front of the brain's move tools when an AI plans a move (not for teleop). Three different models (for example Claude, GPT and a local model on the RTX) each get the plan, the camera picture and the limits, and vote approve or deny with one reason. The move runs only on a 2-of-3 or 3-of-3 vote. The hub shows three panels. **The vote is advice only**: STOP, the soft limits and one controller at a time stay the real safety layer (`SAFETY.md`).

**What exists today.**
- `karpathy/llm-council`: 27.6k stars, last commit 2025-11-22, no licence on the page (verified). Models answer, rank each other blind, and a "chairman" writes the answer. Copy the idea, not the code.
- Research (search only; arXiv was blocked): MADRA, multi-agent debate for risk-aware robot planning (arXiv 2511.21460); SAFER, a planner LLM plus a safety-judge LLM (arXiv 2503.15707); VerifyLLM, plan checks with LTL logic (arXiv 2507.05118).
- One honest warning from `rachittshah/llmcouncil` (search only): "consensus is not verification." Three models can agree and still be wrong.
- It fits the existing ideas "Say before moving" and "One AI budget for every brain" (the vote costs three calls).

**Cost and effort.** $0 hardware; about 3× the model cost of each AI move. 2–3 sessions.

**Magic 4 / Practical 4.** A strong demo ("the AIs argue, then the arm moves") and a real second opinion for slow AI moves.

**First step.** On the fake arm, wrap the AI move path: send the plan to three model setups that lab-os already has (`fast`, `strong`, `local`), log the three votes, and show them as three panels in AI Control. Start in "log only" mode (the votes do not block) to see how often they disagree.

---

## 8. TARS and CASE (Interstellar) → humor and honesty settings, and a robot that changes shape

**The inspiration.** Cooper says "Humor 75 %"; TARS answers with a joke. TARS is a set of slabs that walk, roll and change shape.

**The real feature.** Each persona gets three settings in ⚙ → Assistant: **Humor %**, **Honesty %** (how blunt) and **Sarcasm %**, written into its system prompt. A voice command sets them ("TARS, humor to 60 percent"). lab-os already has a "TARS" wake word (quick job 90) and the black-hole background idea, so a TARS persona is near.

**What exists today.**
- `metaforismo/TarsGPT`: humor, honesty and sarcasm 0–100 % on a web page or by voice; a Pi 5 TARS replica with a PCA9685 board and MG996R servos; MIT code, CC BY-NC 4.0 printed parts; 26 stars (verified). https://github.com/metaforismo/TarsGPT
- TARS-AI-Community/TARS-AI is the base of most replicas; RIG-TARS kit about $99 (search only).
- ChatGPT has personality presets and Warmth / Enthusiasm sliders (search only, from OpenAI's GPT-5.1 page).
- **Persona vectors** (Anthropic, arXiv 2507.21509): steer a trait inside an open model while it answers. Code `safety-research/persona_vectors`, Apache-2.0, 488 stars (verified). Runs on the RTX with a 7B open model only.

**Cost and effort.** The sliders: $0, 1 session. A TARS replica: about $100–150 of servos and PETG, 6–10 sessions (speculation). Persona vectors: a research demo of 3–4 sessions.

**Magic 4 / Practical 4** (the sliders). **Magic 5 / Practical 2** (the replica).

**First step.** Add the three numbers to the persona config and a sentence for each level in the system prompt. Keep "Honesty" from ever turning off safety messages: a robot state ("STOP not confirmed") is always said plainly.

---

## 9. Real Steel and Pacific Rim → the arms copy your body ("Mirror"), and two pilots share one robot ("Drift")

**The inspiration.** In Real Steel, the boxing robot Atom copies Charlie's moves. In Pacific Rim, two pilots share one giant robot: each pilot drives one half.

**The real feature.**
- **Mirror:** a webcam sees the visitor's whole upper body; the left arm drives one SO-101 and the right arm the other (shoulder, elbow, wrist). lab-os already has webcam **hand** teleop (`/webcam`, MediaPipe) with the clutch and the freeze; Mirror uses the pose model instead of the hand model and feeds the same path. It fits the idea "Two arms at once".
- **Drift:** two visitors drive one arm together. Pilot A (the Quest) owns the shoulder and elbow; pilot B (a webcam or a phone) owns the wrist and gripper. Each joint group has exactly one controller, so "one controller at a time" holds per joint group. This is a **safety-rule change**: its pull request stays open for the builder.

**What exists today.**
- `jaimelopezruiz/so101-markerless-teleop`: MediaPipe body pose → a radial map → its own 5-DOF IK → LeRobot; it waits in a ready pose so the arm does not jump (verified; 0 stars, no licence). Others (search only): `steven-tired/mediapipe-so101`, `filipgluszak/so101-hand-teleop`.
- MediaPipe 1.4.0 has the pose landmarker (verified on npm, 2026-12-11).
- Two pilots: no paper matches exactly; the research names are "shared control" and "dyadic teleoperation" (Frontiers 2025, doi 10.3389/frobt.2025.1621033; search only).
- Humanoids for a real "Atom": Hiwonder AiNex $730–1,000; Unitree R1 $4,900+ with no developer access on the cheap models (search only). Too much for now.

**Cost and effort.** $0. Mirror: 2–3 sessions on the fake arm. Drift: 3–4 sessions plus the builder's review.

**Magic 5 / Practical 4.** No headset needed, so a whole visitor group can try it. Keep the speed caps low and a large clearance between the two arms.

**First step.** Copy `/webcam` to a test page that uses the pose landmarker, maps one human arm to the fake arm's shoulder, elbow and wrist, and keeps the clutch and the freeze unchanged.

---

## 10. The Star Trek computer and the replicator → "Computer, make me a cable clip" → a 3D-printed part

**The inspiration.** "Computer, tea, Earl Grey, hot." The voice asks; the wall makes the thing.

**The real feature.** The persona that answers "OK computer" (already the Lab Assistant's wake word) takes a request for a simple part. An LLM writes parametric CAD code (OpenSCAD or build123d), runs it, fixes errors, and makes an STL. The hub shows a 3D preview with sliders for the sizes. **A person presses Print**; the brain sends the file to the printer. It is the "replicator" version of the existing idea "The assistant works in the engineers' programs" and of `builder-vision.md` ("Help the builder design or create something real").

**What exists today.**
- `Adam-CAD/CADAM`: text or a picture → a parametric OpenSCAD model in the browser (WASM) with sliders; exports STL; GPL-3.0; 5.5k stars (verified). It uses the Claude API and Supabase; it can be self-hosted.
- Research on LLM CAD code (search only): CAD-Coder (NeurIPS 2025, CadQuery), IterCAD (write, run, fix loop with CadQuery or build123d, arXiv 2606.13368).
- Zoo Text-to-CAD: about $0.50 per minute with some free minutes each month (search only; zoo.dev was blocked).
- Printers: `DMontgomery40/mcp-3D-printer-server` (GPL-2.0, 286 stars, verified): Bambu, OctoPrint, Moonraker/Klipper, PrusaLink, also slicing. Bambu's 2025 firmware needs **Developer Mode** (LAN only) for control from other programs (search only). 02-deeper-findings.md also lists PrintMCP for OctoPrint.

**Cost and effort.** $0 if the lab has a printer; a few cents of model calls per part. 3–5 sessions (CAD loop and preview first; the printer later).

**Magic 5 / Practical 4.** A visitor speaks; 20 minutes later they hold the part. Also useful daily (clips, brackets, camera mounts).

**First step.** Make the loop without a printer: a chat tool that writes OpenSCAD, renders an STL with the `openscad` command, sends the error back on failure (3 tries at most), and shows the STL on a hub page with three.js. Never send a print without a person's tap.

---

## 11. Dum-E (Iron Man) → the arm as a workshop helper that hands you tools

**The inspiration.** Tony's clumsy helper arm Dum-E hands him parts (and sprays him with the extinguisher).

**The real feature.** lab-os already does "hand me the cube" (FEATURES.md: find with both cameras, pick, hold out, "let go"). Extend it to a **tool tray**: a few tools in fixed slots marked with ArUco tags ("hand me the hex key", "the small screwdriver"). The arm takes one and holds it out at the handover pose. A light tool only (SO-101 payload is small; speculation: under about 200 g).

**What exists today.** The existing cube pipeline; the ArUco idea in "SO-101 AI/VLA control robustness" (`ideas.md`); OpenCV ArUco. No new library.

**Cost and effort.** $10 for a printed tray; 2–3 sessions.

**Magic 3 / Practical 4.** Small step from what works; a good daily-use test ("Earn daily use", `builder-vision.md`). Sharp tools stay out of the tray.

**First step.** Print a tray with three slots and one tag each; add the slots as named positions; reuse the cube's pick and hand-over on the fake arm.

---

## 12. Portal's turrets and GLaDOS → a camera arm that follows a face and talks

**The inspiration.** The turret opens, finds you with a red laser and says "There you are." GLaDOS comments on everything you do.

**The real feature.** "Look at me" mode: the wrist camera of so101-white (or an xArm) finds the nearest face and turns `shoulder_pan` and `wrist_flex` to keep it in the middle. A GLaDOS-like persona (polite, dry) greets visitors. No laser and nothing aimed: a camera only. Slow speed caps; it stops on STOP like any move.

**What exists today.** OpenCV's YuNet face detector runs on a CPU; `traxrobotics/pi5-face-tracking-turret` (MIT, 1 star, Pi 5 + two SG90 servos + YuNet; verified) shows the loop. lab-os already has closed-loop camera work in "AI Raspbot navigation and closed-loop visual servoing" (`ideas.md`).

**Cost and effort.** $0; 2 sessions on the fake arm with a recorded video.

**Magic 4 / Practical 3.** Visitors love a robot that looks at them. Faces are personal data: process frames on the brain, store nothing.

**First step.** On the fake arm, feed a recorded face video, compute the face's offset from the picture centre, and send small pan and tilt steps through the existing move path.

---

## 13. WALL-E, Baymax, BB-8 → body language: keyframe animations and robot eyes

**The inspiration.** WALL-E and BB-8 say everything with a tilt, a nod or a shake, with no words.

**The real feature.** Named **animations** for the arms: "nod", "shake", "shrug", "wave", "look curious", stored as keyframes over the six shared joint names with times and easing. The persona plays one with its answer ("Yes" + a nod). The Raspbot's camera head can nod and shake too. On a screen, a pair of animated eyes (moods: happy, tired, curious) for the Raspbot or a Pi screen. It helps the "works in silence" demo (`builder-vision.md`).

**What exists today.**
- `FluxGarage/RoboEyes` (GPL-3.0, Arduino OLED eyes with moods; search only): copy the idea in a web page.
- Disney's bipedal character paper (arXiv 2501.05204, search only): artists' motions played by a robot.
- `pollen-robotics/reachy_mini` (Apache-2.0 code, 1.7k stars, verified; Lite $399, Wireless $499, sold out in 2026-11, search only): the most expressive cheap body with a Python SDK. A possible later purchase.
- lab-os already has named poses (home, ready, handover).

**Cost and effort.** $0; 2–3 sessions.

**Magic 4 / Practical 3.**

**First step.** Add an "animation" as a list of named poses with times; play "nod" on the fake arm through the existing pose path with the normal speed caps.

---

## 14. Big Hero 6's microbots → a small table swarm

**The inspiration.** Thousands of microbots join into any shape that Hiro thinks of.

**The real feature.** A few small cubes on the table that the assistant moves together ("make a line", "circle the arm", "push the cube to the arm"). It is a cheap, safe "many robots, one brain" demo.

**What exists today.**
- **Sony toio:** cubes that read their position from a printed mat; `toio/toio.py` (MIT, 36 stars, verified) drives several cubes over Bluetooth from Python. Value pack about $218–242, imported from Japan (search only).
- Crazyflie drone swarm: about $6,100 for 10 (search only). Too much, and drones are outside `SAFETY.md` → "Drones" rules.
- Kilobots, Zooids, Cellulo: research only or unclear prices (search only).

**Cost and effort.** About $230; 3–4 sessions (a `toio` plug-in, then a "formation" tool).

**Magic 4 / Practical 2.** Cute and safe, but a new device kind with little daily use.

**First step.** Check that toio cubes can be bought in the US and that `toio.py` connects from Linux (bleak). Only then buy.

---

## 15. The Expanse's hand terminals → tap the phone on a screen, and the item moves there

**The inspiration.** In The Expanse, characters flick what is on their hand terminal onto a wall screen with one gesture.

**The real feature.** The builder's own wish (`builder-vision.md` → "A gesture the builder wants": "tapping a phone near one device and then near another"). Put an **NFC sticker** on each screen (the Newline, the desk monitor, each Pi screen). Each sticker holds a URL such as `https://<brain>:8443/tap?screen=newline`. When a phone touches the sticker, it opens that URL. The brain knows which phone tapped (the phone is already a device in the Command Center) and moves the phone's current item (a page, a camera picture, a chat answer) to that screen. Permission to control a robot never travels with the item (`builder-vision.md`).

**What exists today.**
- **No app is needed on iPhones:** iPhone XS and later read an NDEF URL tag in the background and open the link (Apple's Core NFC docs; search only, `developer.apple.com` was not opened). The phone must be unlocked once after boot; custom URL schemes are not supported, so use an https URL. Android phones also open URL tags without an app.
- **Web NFC** (`NDEFReader`) in Chrome for Android since Chrome 89 (search only) lets the remote page read tags itself, with no browser jump. It is not in iOS Safari.
- NTAG215 stickers: about $0.18–0.42 each (search only, Walmart and Amazon listings).
- The Newline has its own NFC reader for its Android profiles (`ideas.md` line 292); a phone-to-sticker tap does not need it.

**Cost and effort.** About $10 of stickers; 2–3 sessions (one `/tap` route + "the phone's current item" + the existing "open on" path of the Command Center).

**Magic 4 / Practical 5.** Cheap, works on both phone kinds, and it is exactly the builder's gesture.

**First step.** Write a sticker with a phone app (for example NXP TagWriter) holding `/tap?screen=desk`. Add a `/tap` route that logs the phone's device and the screen. Then make it open the phone's last page on that screen.

---

## 16. Westworld → "Freeze all motor functions" and the hosts' tablet

**The inspiration.** A technician says "Freeze all motor functions" and every robot stops. A tablet shows a host's attributes as sliders.

**The real feature.**
- **A spoken stop phrase:** "freeze", "stop the arm" or "freeze all motor functions" sends the same command as the STOP button. **It is an extra, never a replacement**: the voice path has seconds of delay, so the STOP button and the power plug stay the stop (`SAFETY.md` → "Stop"). It is a safety-rule change: its pull request stays open for the builder. Speculation: a small keyword spotter on the brain (sherpa-onnx open-vocabulary keywords, already in 01) is faster than the full speech-to-text path.
- **The tablet:** a phone or Pi page that shows each robot's "attributes" live: speed cap, soft limits, controller, temperatures, the persona's humor and honesty settings (section 8). Mostly existing data in a new view.

**What exists today.** openWakeWord (already in lab-os; the pre-trained models are CC BY-NC-SA, verified on its GitHub page); `livekit/livekit-wakeword` trains custom phrases (Apache-2.0; 01-existing-work.md).

**Cost and effort.** $0; 1–2 sessions for the phrase, 2 for the tablet page.

**Magic 4 / Practical 4.**

**First step.** Train a "freeze all motor functions" phrase with the existing Wake Word page's method; on the fake arm, measure the time from the end of the phrase to the arm's freeze, and write it in the pull request.

---

## 17. HAL 9000 (2001) → a visible "camera in use" eye

**The inspiration.** HAL's red eye is always watching, and nobody knows what it sees.

**The real feature.** The opposite of HAL: every time an AI takes a camera picture (`camera_snapshot`, `find_object`, a glasses frame), the hub's core and the screen near that camera show a small red "eye" for a moment, and the Recent Actions list says which camera and why. It answers the "camera privacy is still deferred" note in `ideas.md`.

**What exists today.** Phones and laptops already show a camera dot; lab-os has the activity list. No new library.

**Cost and effort.** $0; 1 session.

**Magic 2 / Practical 5.** Small, but it makes every camera feature above (glasses, room map, turret) safer to show to visitors.

**First step.** Emit one event per camera picture with the camera's name and the asker; draw a red dot on the core for 2 seconds.

---

## 18. Her and Cortana → an assistant that remembers and follows you between screens

**The inspiration.** Samantha (Her) remembers everything about Theodore's day. Cortana moves from the ship to the Master Chief's suit and keeps the conversation.

**The real feature.**
- **Memory:** a daily summary of the lab's events and conversations, stored locally (`config/local/`, not in git), so "what did I do with the white arm yesterday?" works. It is the existing idea "Past conversations" with a daily summary.
- **Follow me:** when the wake word wins on another screen, that screen continues the same conversation (lab-os already picks the nearest screen; FEATURES.md → wake word).

**What exists today.** Many small open projects, no clear leader (search only: `DDMalo/Chilluevar`, `melnikaite/voice-assistant`). mem0 and Letta were not verified in this session.

**Cost and effort.** $0 plus model cost; 3–4 sessions.

**Magic 3 / Practical 4.**

**First step.** At midnight, write a 10-line summary of the day's log and chat to `config/local/memory/<date>.md`; give the assistant a read tool for it.

---

## Searched or considered, and skipped

- **Edge of Tomorrow** (exosuits), **Avatar's AMP suit**: no safe student-scale feature beyond "Mirror" (section 9).
- **Ex Machina**, **Black Mirror**: themes (trust, surveillance), not features. Their lesson is in sections 5 and 17.
- **Minority Report's glove**: the Leap Motion path is dead (section 2); MediaPipe replaces it.
- **Holographic LED fans**: no live control (section 3).
- **Crazyflie swarms, Voxon, Snap Specs, Unitree R1**: real, but far above a student budget.
- **Jurassic Park's 3D file browser (FSN)**: fun, but section 6 does the same with live data.

---

## Ranked top 10

The rank weighs magic, practical value, cost and how much of it lab-os already has (speculation, my own judgment).

| # | Feature (inspiration) | Magic | Practical | Cost | Effort (sessions) | Section |
|---|---|---|---|---|---|---|
| 1 | Tap the phone on a screen's NFC sticker, and the item moves there (The Expanse) | 4 | 5 | ~$10 | 2–3 | 15 |
| 2 | "Computer, make me a part" → CAD → preview → a person presses Print (Star Trek replicator) | 5 | 4 | $0 + cents | 3–5 | 10 |
| 3 | The projected table around the real arm: reach, limits, the AI's next target (Iron Man's workshop table) | 5 | 4 | $150–500 | 3–5 | 4 |
| 4 | Mirror: the arms copy a visitor's body from a webcam (Real Steel) | 5 | 4 | $0 | 2–3 | 9 |
| 5 | Grab the arm's 3D model in the air in the VR hub, and by webcam gestures (Iron Man 2, Minority Report) | 5 | 3 | $0 | 2–5 | 2 |
| 6 | The MAGI vote before an AI move, shown as three panels (Evangelion) | 4 | 4 | model cost ×3 | 2–3 | 7 |
| 7 | The lab's AI glasses: a fake `/glasses` HUD page first, then Even G2 + an ESP32S3 camera or Meta Ray-Ban Display (E.D.I.T.H.) | 5 | 3 | $0 → $630–800 | 4–10 | 1 |
| 8 | Humor, honesty and sarcasm settings for each persona (TARS) | 4 | 4 | $0 | 1 | 8 |
| 9 | Body language: keyframe "nod", "shrug", "wave" for the arms and the Raspbot head (WALL-E, BB-8) | 4 | 3 | $0 | 2–3 | 13 |
| 10 | A Pepper's ghost "hologram" of the live arm model on a spare screen (Star Wars, J.A.R.V.I.S.) | 4 | 3 | ~$30 | 1–2 | 3 |

Close behind: the camera-in-use eye (17; small, but it makes 1, 5 and 12 safe to show), the face-following camera arm (12), the spoken "freeze" phrase (16; a safety-rule change), and the tool tray for Dum-E (11).

**Safety notes for the list.** Items 4 and 6 and the "Drift" variant of 9 touch the motion path: they go through the existing safety layer and start on the fake arm. "Drift" and the spoken freeze phrase change safety rules, so their pull requests stay open for the builder (AGENTS.md). The glasses, the hologram and the 3D model never send motion.
