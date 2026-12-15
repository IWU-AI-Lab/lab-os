# Sci-fi and pop-culture inspiration → real features for lab-os (research of 2026-12-15)

Research only. Nothing here is a plan or a decision. A cloud agent wrote it overnight with no questions to the builder.

**How to read the marks.** "Verified" means that I (or a helper agent in this session) saw the fact on the live page or in the GitHub API on 2026-12-15, and the link follows. "Search only" means that only search-result summaries gave the fact. "Speculation" is my own opinion. Some hosts were blocked in this session (for example `developer.chrome.com`).

**Form of each item:** the inspiration (what the scene shows) → the real feature for lab-os → what exists today → cost and effort (sessions of about 2 hours) → magic (1–5) and practical (1–5) → the first step.

## Top findings

(First save. The sections are being written.)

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
