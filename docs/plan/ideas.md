# Ideas backlog

**The single source of truth for ideas.** New ideas land here, **not in code** and not in other docs, unless they're part of the current focus (`docs/plan/current-focus.md`). This keeps the project finishable and nothing gets lost. When an idea becomes the focus, move it into `docs/plan/current-focus.md` and delete it here. When an idea is decided (but not yet scheduled), record the decision in `docs/plan/log.md` and keep or delete the entry here.

**The long-term direction** (an assistant like the films' JARVIS, the lab unplugging it cleanly after May 2027) is in `docs/plan/vision.md`; concrete pieces of it come here as ideas.

Each idea: what it is · why · where it plugs in (slot/module, if known; slots are in `docs/plan/log.md` → "Architecture sketch"). "—" = not recorded yet.

**Not here because they're already decided plans:** the teleop second act (Gemini Robotics-ER "look, then reach" → SmolVLA → bigger VLAs via rented GPU; options table in `docs/archive/focus-2026-10-teleop-demo.md`) and teleop as data collection for the training project. Also offline lite mode, the portable demo kit, and the staged remote-access plan (`docs/plan/log.md` → "Mobility, portability & remote access").

---

## On hold: decided, will be built (2026-10-30)
Not ideas any more: agreed features, paused when the teleop focus closed (the demo is showable, "needs polishing"; tag `demo-2026-10-30`). Pick them up from here; the teleop focus's full context is in `docs/archive/focus-2026-10-teleop-demo.md` (step numbers below refer to it).

### Teleop demo: what's left
- **Hand tracking (step 6)**, the original goal: a visitor's bare hand drives the arm (pinch = gripper, open hand = release). Same pipeline as the controllers; per-user calibration with comfortable thresholds + hysteresis (the glove lessons). **First version built and tried 2026-11-10:** right wrist = the controller, left pinch = clutch, right pinch = gripper (fixed thresholds: 6 cm apart = 0, 1.5 cm = 1; `docs/guides/quest-setup.md`). It works but is hard to steer (builder). Left: tune it from recordings, per-user thresholds, and a one-handed clutch if two hands feel clumsy.
- **Speed and feel (step 7).** Builder, 2026-10-30, SO-101 + Quest at `--speed 0.2` (24 °/s per joint): "much more intuitive if it was much faster". Raise `--speed` step by step to the lab venue's 0.5 (60 °/s); then smoothing, end-to-end delay. (The hand-to-gripper scale: the 1:1 mode, built 2026-11-11, `docs/guides/quest-setup.md` → "1:1 mode".) Above 0.5 is the builder's call (`config/venues/lab.yaml`).
- **Quest display (step 5).** Visitor hint until the first grab; joints that turn red near their limits (= the workspace warning) on the 3D arm, which can now be moved onto the real one (2026-11-10; the lazy-follow HUD mini-arm of decision 2026-10-28 is the other option); the status panel lazy-follows.
- **Visitor polish + portability test (step 8).** Script, casting to a monitor, one run from the laptop away from the lab, tag, 60-second clip. The SO-101 port check uses Linux paths (`/dev/serial/by-id/`, sysfs): a Windows/macOS field laptop needs the USB-ID lookup `xarm1` already uses.
- **`so101-white-leader`.** Build and set it up (spare board `5B41532183`; `python -m lab_os.plugins.so101.setup setup-motors --arm so101-white-leader` after its port is in `config/devices.yaml`). For recording training demonstrations (second act B), not needed for the visitor demo.
- **xarm1 leftovers.** Hand-measured limits (`python -m lab_os.plugins.xarm.driver calibrate`), Keys at `--speed 0.4`, a precise delay measurement, hold-position on stop, Mouse mode tried in a browser. Its HACK stays listed in `docs/plan/current-focus.md`.
- **A real-Quest recording as a test fixture** (`serve --record`, commit a short clip).
- **Check:** in the XR emulator, Shift+WASD moving the arm while the clutch is *released* would be a bug.

### Isaac Teleop as an input to the brain (decided 2026-11-16, after the demo)
- **What:** LeRobot's Isaac Teleop example (`examples/isaac_teleop_to_so101/`, Hugging Face + NVIDIA) reads the Quest through NVIDIA CloudXR. A thin layer runs its controller reader (`XRController.get_action()`: hand position and rotation, grip, trigger) inside the brain as another input source, converts it to our controller message and feeds our teleop loop, so our clutch, IK, floor, speed limits, STOP, dead-man and one-controller rule all stay. Optional second step: their Placo IK (soft full-orientation tracking) as a mapping option behind a switch. Their `teleoperate.py` alone (no recording) is the quick way to feel their mapping first.
- **Why:** the comparison (`docs/dev/existing-work-teleop-ai.md`, 2026-11-16): theirs is the best-engineered and maintained by HF + NVIDIA; ours keeps the brain's safety and pages.
- **Watch out:** CloudXR runtime + EULA; `isaacteleop` is Linux only and needs a newer LeRobot than our pinned 0.6.1 (all in our `so101` extra, never the lerobot conda env); always `HF_LEROBOT_HOME` set to a lab-os folder (it writes into LeRobot's cache: GOTCHAS 2026-11-16); `so101-white` only at first. In the headset you probably see CloudXR's view, not our Quest hub or 3D arm (unconfirmed). Recording training data through the brain is a separate piece ("Our own recording and training page").
- **Plugs into:** teleop inputs (`teleop/loop.py`, `InputState`), the SO-101 kinematics, the `so101` extra.
- **Cost:** about one session (faked first with recorded readings) + a lab day for CloudXR.

### Core plumbing (waits for the lab router)
From the first draft of the core focus (2026-10-30); the builder chose the hub first. Build when the router is here (Milestone 1):
- **Map what exists** → `docs/architecture.md`: the `Arm` protocol + drivers (fake, xArm, SO-101), device registry with off-limits devices, venue profiles, the WebSocket server with control handover + STOP, `docs/dev/protocol.md`, the theme file; which slot each belongs to, what's still teleop-specific.
- **Plug-in description:** done in issue #477 (2026-12-05): each robot kind is a folder in `src/lab_os/plugins/` with a `RobotPlugin` description, its requirements and a read-only `check()` (`docs/dev/add-a-robot.md`).
- **Roll call:** `lab-os roll-call` and in the hub: plugged in? requirements met? off limits? A table + a report file (seed of the troubleshooting suite). Missing robots are normal (decision 2026-10-28). **Read-only**: never moves anything, never opens an off-limits port or camera. Include the checks we already know (Quest plugged in, xArm answers); microphone, network, accounts later.
- **Inputs as plug-ins:** Quest page, desktop control, replay picked in the page instead of command-line flags.
- **Robots report in:** a stand-in "network robot" over a WebSocket on `localhost` first, then real ones over the router. **`xarm1` is the second robot through the core.**
  - **Why it matters now (the builder, 2026-11-12):** the brain desktop's USB is full (6 rear USB-A + 1 front: keyboard and mouse, the 2 green cameras, the 2 green arms, the xArm in the front one; the Quest on USB-C), so the white arm and its cameras can only go in by unplugging the greens. Arms (white, green or xArm) could hang off a Pi, a Jetson, an unused ThinkCentre or the other desktop, with a small lab-os "robot node" running there (deployed by rsync, robots stay thin) and driven from the brain or any screen. Someone reportedly had trouble with arms on a Jetson (to check: the USB-serial driver for the arms' CH340 chips on the Jetson's kernel). The green arms only through the training launcher's rules.

### Offline lite mode: local hearing (speech-to-text)
The offline lite mode is a decided plan (`docs/plan/log.md` → "Mobility, portability & remote access"): the assistant still works with no internet. **Hearing is the part that is missing** (the builder, 2026-12-27; not now, after the UI and UX overhaul).

| Part of a question | With no internet today |
|---|---|
| The wake word | Works: openWakeWord on the brain |
| **Hearing (speech to text)** | **Does not work: `gpt-transcribe` and its backup, Gemini, are both services** |
| The answer | Only by hand: the `local` setup (Ollama, `qwen3:4b`, `docs/dev/chat.md`). Nothing changes to it by itself. How well it uses the hub's tools is not tested |
| Speaking | Works: Kokoro on the brain |

- **What:** a speech-to-text model on the brain. First as the backup when a service cannot hear, before Gemini. It can become the default if it hears as well, as Kokoro did for speaking. The cost is not a reason (an hour of speech costs about $0.27); no internet and privacy are.
- **First step:** a comparison with `gpt-transcribe`, on the builder's own recordings with the robots' names ("Raspbot", "xArm", "SO-101") and with the lab's noise. Measure the errors, the time on the processor and on the graphics card, and the memory. Change nothing until the builder chooses. Look at the ranking again first: new models come every few weeks.
- **Candidates (the web, 2026-12-27; nothing was tested here).** Words wrong, Artificial Analysis AA-WER v2.2, each model's best result. `gpt-transcribe`: 3.3 %.
  - Small enough for the brain, probably: **Parakeet TDT 0.6B v3** (NVIDIA, 4.5 %; probably fast enough on the processor, with `onnx-asr`; lab-os has onnxruntime already), **Whisper Large v3** (3.9 %), **Qwen3-ASR 1.7B** (not in this ranking; near the top of the Open ASR Leaderboard).
  - Better than `gpt-transcribe`, but too large for a 12 GB graphics card (an estimate): Salesforce SOV-Transcribe-1 (2.2 %; it takes a list of special words), Mistral Voxtral Small (2.7 %), NVIDIA Nemotron 3.5 Transcribe (2.8 %).
  - Not a part for lab-os: FluidVoice, a dictation app with these models inside. No way was found to send it sound from another program.
- **Watch out:** the graphics card is shared with training. Whisper can write words when nobody talks (`docs/dev/GOTCHAS.md`, search "push-to-talk press of 0.5 s"): the guard in `src/lab_os/ai/speech.py` must catch it. Check each license. The model's files go in the one list of downloads (`src/lab_os/downloads.py`).
- **Plugs into:** `config/models.yaml` → `voices` (`hear`), `src/lab_os/ai/speech.py`, and `docs/dev/voice-models.md` for the results.

### Add a robot in a window (after the overhaul)
The builder's idea, and the answers of 2026-12-27. It is for a robot of a type that lab-os knows. Since #781 (and #784 for the arms), such a robot needs only an entry in `devices.yaml`.

- **What:** a window **Add a Robot** in the Command Center. A person chooses the type and gives a name and an address. The brain checks them (the name is free, the address or port answers and is not used) and saves the entry. Nobody opens a file.
- **USB:** for an arm, the window shows what is plugged in, and the person selects it. **No search of the network** (decided on 2026-12-21).
- **The next steps:** the window then shows the steps of that type, for example the program on a Raspbot, the camera and the calibration. The plug-in gives the steps, so a new type gets the window with no change to it. Today they are in `docs/dev/add-a-robot.md`.
- **The assistant** can fill in the window and explain a step that fails. **Only a person presses Add.**
- **Change and remove:** also in the window. Not for the green arms (`AGENTS.md` → "Hard rules") and not while the robot moves. A removed robot keeps its calibration, in case it comes back.
- **A restart stays necessary:** the brain connects to its robots only at its start. The window has a **Restart** button. It warns first: an SO-101 arm goes limp when the brain stops.
- **A new type of robot** stays a job for a coding agent: somebody must write its driver.
- **To settle in the issue:** where the brain saves the entry. `config/devices.yaml` is in git, so a change there by the window can stop a `git pull`. The place's `local/` folder has no such problem, but only that computer then knows the robot.

### Troubleshooting suite
Was "Up next" after teleop (decision 2026-10-24); the builder chose the core first (2026-10-30). Its roll call / health checks start in the core focus; the rest waits here: microphone (level meter, noise, record + play back), cameras (live view, "is it sending images?"), robots (live joints; a test wiggle only with the builder's OK), network (reachable? delay?), accounts (API keys present and working, credits), Quest connected. Each check writes a **report file** humans and agents can read. *Why:* the roll call will find problems, and the builder, a future maintainer or an AI agent need an easy way to diagnose them.

---

## From the vision handoff (2026-12-23)

The builder and the vision and planning session (GPT) made these. Each entry gives the decisions and the first step. The reasoning, the sources and the experiments are in the full record, `docs/archive/vision-2026-12/handoff-2026-12-21.md` ("§" = its section). **Read that section before you plan an entry.** What is in work now is in `docs/plan/current-focus.md`.

### The live mode and one assistant (§7; in the focus: the first job)
- **What:** one assistant to talk to. It uses lab-os's own tools and, with permission, the whole computer: any application through the mouse and keyboard, and the command line. It works like OpenAI's Skydive: one open session that sees, hears and acts at the same time, and you steer it while it works.
- **For the computer (the builder, 2026-12-21):** lab-os's own functions first, then a program's API or command line, then the mouse and keyboard. A new application needs no plug-in first. Permission is explicit, the page shows when it is active, and a person takes control back at once. A refused action stays refused on every route. Computer access gives no right to a robot. It has its own Stop: Stop AI and Stop All are for robots (the builder, 2026-12-23).
- **For the robots (the builder, 2026-12-15):** fast, and 80–90 % success on a few demo tasks with no training. The model that sees also acts; the detector is only a hint. The present AI task loop stays as the slow mode. No limit on each move in this mode (today 30° for a joint and 10 cm). STOP, the soft limits, the floor, the speed caps and one controller at a time stay. That change waits for the builder's review.
- **The design:** `research/round4/40-design.md` on the `impromptu-research` branch: four layers (state, reflexes, a motion executor for each robot, the live model), the evidence and the order. Newer models came after it: Gemini Live 1 (2026-12-16) and GPT-Live-1.2 with video (2026-12-18).
- **Open:** a session's memory against a project's lasting record; the cost against using Claude Code and Codex directly.

### Atlas: spatial views and memory (§8, appendix A)
- **What (decided):** three parts, each useful alone. (1) Portable VR places: explore a scanned lab, classroom or campus area, with robots and objects that move. (2) 3D scans on their own, with no VR and no robot. (3) A robot's spatial memory: a top-down view that keeps apart what it sees now, what it saw before, and what it does not know. Photorealistic and holographic views when both exist. A scan is saved and used again; fixed cameras are optional.
- **Rules:** an old sighting says where to look next. It never proves that the way is free. The robot uses fresh sensor data at once, with no new scan or AI question for each move. The local stops do not depend on Atlas.
- **The builder's reminder:** the goal is the spatial memory. How the AI gets it is provisional. Compare pictures alone, pictures with memory and, if useful, a 3D form; then decide again, with the numbers.
- **First experiments:** one phone capture of one area → a textured mesh (COLMAP) and Gaussian splats (Splatfacto with Spark), both offline on the Quest 3. Separately: the Raspbot's memory on recorded pictures, with the car standing still.
- **Watch out:** the public LingBot-Map v2 has no drift correction and an unknown scale; its license is non-commercial. The Raspbot has no gyro and no wheel counters.
- **Later:** several people in one VR place; a live 3D model of the room (far future).

**The earlier entry, "Hybrid 3D lab digital twin" (2026-11-28), with its details:**
*Replaces "A 3D scan of the lab in the Command Center" (2026-11-25, archived in `docs/archive/ideas-archived-2026-11-28.md`).*
- **What:** combine a pre-scanned 3D Gaussian Splatting (3DGS) lab twin with lightweight front-only live 3D perception on the brain desktop (RTX 5070), serving both remote VR visitors and AI spatial awareness:
  1. **Static 3DGS lab scan + collision boxes:** scan the lab once with a 3–5 minute phone video (reconstructed via Nerfstudio/`gsplat` or Polycam) and store a simple YAML list of static collision boxes for walls, tables, and desks.
  2. **WebXR / Three.js lab twin ([Spark 2.0](https://worldlabs.ai/blog/spark-2.0)):** render the 3DGS scan inside the existing Three.js and Quest WebXR stack using Spark 2.0 (WebGL2 + Level-of-Detail streaming, replacing the unmaintained `GaussianSplats3D`), with live animated SO-101 URDF models inside the room so remote visitors can explore the lab in VR or a browser.
  3. **Front-only live 3D frustum (FSD-style chase cam):** run monocular depth (or [MASt3R-SLAM](https://arxiv.org/abs/2412.12392), ~15 FPS dense monocular SLAM) on the Raspbot's camera on the brain's RTX 5070, anchored to the ultrasonic sensor (`distance_mm`) for metric scale, and lift `YOLOE` detections into live 3D bounding boxes projected in front of the bot.
  4. **AprilTag room localization and `lab_scene_graph()` MCP tool:** place 3–4 printed AprilTags on lab walls/desks to snap the Raspbot's live `(x, y, yaw)` into the lab frame, and expose a compact JSON 3D scene graph (static collision boxes + live 3D object boxes + robot poses) so AI agents know the 3D environment without reading raw splats.
- **Why:** gives the AI global 3D room awareness and live obstacle geometry (a lightweight single-camera counterpart to [Tesla FSD v15 Reality View](https://www.basenor.com/blogs/news/tesla-update-15-0-1)), adds a live 3D view to the Command Center, and creates a standalone remote VR "Visit the Lab" experience.
- **Watch out:** shares the RTX 5070 with training (~2–4 GB VRAM; do not run during SmolVLA training). Prune splats or rely on Spark 2.0 LoD so Quest browsers stay smooth. Start with steps 1–2 (static VR lab twin) before adding live depth and localization.
- **Plugs into:** `lab_os.web` (Three.js / Quest `/xr`, Command Center), `lab_os.object_labels`, `lab_os.tools.mcp_server`, and `config/local/`.

### Prometheus: can an agent improve how it learns? (§11, appendix B)
- **What:** general AI research on recursive self-improvement. Robots are one possible first field. The question: does a revised learning method make a better successor than the original method, at the same total cost, also in a second field?
- **What exists:** saved notes and programs for each robot (`src/lab_os/ai/robot_memory.py`). That is memory, not better learning.
- **First experiment (a proposal):** simulation only, on one RTX 5070, with a fixed small model. Compare four conditions: fixed, memory, strategy, method. Tasks: MiniGrid DoorKey, then job scheduling. Equal budgets, unseen tests, five seeds. Appendix B has the protocol, the budget and the stopping rule.
- **Rules:** no physical trial without supervision. The scoring, the permissions and the safety rules stay outside the learning process. The process runs with no robot, no keys and no network.
- **Closest work:** HyperAgents (2026), the Darwin Gödel Machine, STOP (2023).

### The Core becomes any subject (§1; after the Helios Core)
- **Decided (2026-12-21):** the Core's particles fly directly from one subject to the next, with one system for every model and no animation made for a pair. If the subject changes during the flight, the particles turn from where they are. When the subject is formed, it is a solid model with no particles. The Core comes back at the end or at home. A model with joints uses its present pose.
- **The earlier entry, "The Starforge core in the hub" (2026-11-29), has the technique:**
- **What:** build Claude's core concept (`docs/design/core-redesign-concept-claude-starforge.html`) into the hub. When a page opens (for example the hub → SO-101 Monitor), the particles of the core's 3D rings fly out and become that page's 3D model; the core itself shows as a flat 2D core on the module. The concept builds its models from boxes and cylinders. Use any real model file instead: the SO-101 and the Raspbot (`models/so101/`, `models/raspbot/`), and later any STL, GLB or URDF.
- **How it works for any model:** load the model's triangles, and put each particle at a random point on a triangle, more on large triangles (sampling by area). The particle count stays the same, so any model works, and the rings' particles move to those points. For a model with joints (a URDF), each particle keeps its link, and the links move with the joints, as the Monitor's 3D model does: the particle arm then moves with the real arm's live joints. A model without joints only takes its shape. At the end, the particles can fade into the page's own solid 3D model, or stay as particles.
- **Why it can work:** the concept already gives each particle a "bone" and moves the bones one by one (`sampleShape`, `bones`). A URDF link is a bone. Only the point source changes, not the animation.
- **Watch out:** the concept is raw WebGL 2 with about 140,000 particles and a ray-marched star; the hub and VR use three.js. Port it to three.js, or run it as its own canvas over the page during the change. Give it the hub's quality levels (`theme.quality`), and measure it on the Newline and the Quest first. Decimated STLs (fewer triangles) are enough for points.
- **Related:** "A black hole behind the core (TARS)" below; the other three concepts in `docs/design/`.
- **Proof of concept (issue #606, 2026-12-05):** `docs/design/core-concept-starforge-real-models.html` builds the SO-101 and the Raspbot from their real URDF and STL files (sampling by area, one bone for each URDF link) and plays a joint motion; 60 fps on the lab desktop at every quality level.

### Portability and demos (§5, §6)
- **The hosts:** the lab desktop can travel on the cart and stay the brain. Other candidates: the builder's laptop, the Jetsons, the ThinkStations, the Pi 5s. Check one host with the real robots before you rely on it.
- **Venue presets:** now issue #806 (2026-12-27): a venue saves only what differs from the lab's normal values, with **Save as…**. Visitor mode is a separate switch on top (#805). Still ideas: rows in ⚙ for a venue's arms and its room layout; the assistant renames or deletes a venue when a person asks, and a delete needs that person's confirmation first (the builder, 2026-12-27; in #806 only a person does it, in ⚙).
- **Choose a demo:** one short list of the equipment for the chosen demos. When you select a demo, lab-os reads the status that it has already, and shows a short message beside an item with a problem. No dashboard, no compulsory checklist, no automatic motion test.
- **Two audiences:** visitors get reliable demos (about 5 minutes; some with real AI control; about 90 % success is a rough aim). Students and faculty can see experiments. No single flagship demo; the headset is optional.
- **To measure:** the time of each demo, with setup and reset. No demo has a measured time yet.

### Helpful errors (§16)
Shared templates for common problems, and more exact help from each plug-in. Show the problem and the next action beside the control. An unknown error gets a plain sentence, details that unfold, and an optional **Ask AI**. Safety text never comes from an AI and works offline. No central list of all errors.

### AI models: Automatic, manual and local (§10)
- **Decided:** a strong mainstream model for each job. **Automatic**, or a manual choice for each capability: the provider, the exact model, and the effort as its own setting (example: Claude Opus 5.6 with Medium effort). Premium models can be selected, but are not the default. A list of models that refreshes, works offline and warns before a model stops.
- **Found in the code:** the Claude setup uses the OpenAI-compatible address, which ignores the effort. A model server on another computer's private address counts as "not local" (`src/lab_os/ai/models.py`: only localhost and `.local` count).
- **Local:** Ollama first, on approved computers. One large model across several computers is research. Comparing models is low priority.

### Practical assistant tasks (§12)
- **Read the lab checklist aloud, step by step,** and note the results by tag. Today `read_doc` cuts a section at 12,000 characters, so the VR and SD parts of the checklist are cut.
- **Record with a camera by voice:** one camera first (the SO-101's wrist camera), recording and analysis. The arm preview gives only 4 pictures a second. A camera that follows someone needs the permission to move.
- **Other MCP servers in Settings (decided):** add, sign in, configure and remove them, local and remote, with no lab-os code change. lab-os's permissions apply to their tools.

### Graphics: Auto and Advanced (Eclipse, §17)
Decided: each device starts on **Auto**, which lowers the quality so that the controls stay quick. The presets stay. **Advanced** has single settings, as in a video game. The choice of Core is separate.

### Hand gestures (§18)
- **Decided:** camera-based gestures across lab-os. Start with moving and turning 3D models, on Webcam Control's hand tracking (`src/lab_os/teleop/web/webcam-hands.js`). Not tied to the projector.
- **From the earlier entries:** gestures that move a window to another screen, open a page or go back; and gestures in the Command Center. Every control still works without them. **Watch out:** a gesture must not fire while someone talks with their hands: one clear "start" sign first.
- **The projector in Burns Hall 336:** wait until the builder checks its model and if it senses fingers.

### Audio routing drawn as lines (§13; low priority)
The builder's full description is in §13: an "audio mode" in the Command Center, where you draw lines between devices. It changes the same routes as the "Plays on" switches. **Decided, and useful alone:** when a destination disconnects, play on the origin (as today) or mute, as a setting.

### Projects (§9; backlog)
- **Decided:** later. The builder works alone now. Until then, use Claude Code and Codex directly in repositories. No Workspaces.
- **What, later:** its own interface beside the hub; one page for each project (goal, people, status, last checked result, next step, links); the lab keeps the work after a student leaves; no private chats or keys in what it publishes. Opening a project never moves a robot, gives a permission or clears a STOP.
- **From the earlier entries:** the room has one conversation today, and "Bring back" returns it for 30 minutes; the rules are hard to follow, and stay until this redo. A project list also explains why a device is in use ("Used by: SO-101 training").

### Smaller ones
- **Add a robot (§14):** by hand, with no network discovery; later in a window ("Add a robot in a window" above). A second unit of a known kind is only configuration. Since issue #781, this is so for the Raspbot and ROS 2 (`docs/dev/add-a-robot.md`); the arms are #784. For a new kind, a coding agent writes the plug-in, the fake robot and the tests.
- **A guide for a new person (§15):** a short "Start here" beside the launcher. Test: someone new starts lab-os and prepares the Quest demo without help. Wait for the stable version (the guides are paused).
- **Failing tests on `main` (§15):** GitHub opens one issue, and an agent looks at it.
- **Virtual to Real (§20; low priority):** scan, change or design an object, then print it. Try the phone, the Kinect and the Quest first, and compare with real measurements. See "The assistant works in the engineers' programs".
- **Relay (backlog):** move an item between screens with a phone tap: Copy, Move or Continue. The Command Center does what is needed now. A move never gives the right to drive.
- **Ideas found automatically (backlog):** the user says what to look for: lab-os, research or new projects.
- **Many screens at once (§3; low priority):** measure again only if the arm lags in a normal demo. Several brains only with clear ownership of each robot.

---

## Recent ideas (2026-12-15)

Both ideas use the **live mode** (see "The live mode and one assistant" above). Their research is on the `impromptu-research` branch: `research/round5/51-tab-complete.md` and `52-scrub-nurse.md`. Research only; nothing is decided.

### Tab-complete for the real world
- **What (the builder, 2026-12-15):** a person starts a task with their hands, for example sorts two blocks by colour or lays the first pieces of a pattern. The model sees the pattern and shows a ghost of the next steps on a screen or in the Quest. The person says "yes" (or "just the next one", or "no"), and the arm finishes. No command: the action is the command.
- **Why:** a strong demo of shared intent ("it knows what I am doing"). It does not save time: sorting by hand is faster.
- **Evidence:** no system combines inference from the hands, a ghost on the real arm and accept or reject. The closest study (a low-cost arm, 2026) reasoned right in 20 of 20 cases and placed the right block in 19 of 20. Estimate for lab-os: the right goal in 50–70 % of cases after one step, 80–95 % after two.
- **How:** a local step watcher waits for the hand to leave and the scene to go still. A strong model gets the pictures from before and after the step and returns the goal, its confidence and the moves. `preview_move` checks the moves. The ghost shows on the stand camera's picture or as a faint second arm in the Quest. An offline rule set for a few fixed patterns works with no internet.
- **Cut version:** screen only, sort by colour, one move for each accept, and the buttons Do It, Next One and No.
- **First step:** pictures only, no arm: 6 task kinds × 5 layouts, before and after steps 1–3. Compare 3–4 models and the rule set. Pass: the right goal in 85 % or more after 2 steps, and 5 % or fewer wrong guesses with high confidence.
- **Watch out (safety rules; these pull requests stay open for the builder):** the arm does not start while a hand is in the work area, and it pauses when a hand comes in. A "yes", a button or a nod allows a move with no task spoken or typed.
- **Related:** Point and "move there" in the headset, "Say before moving", `tools/tic_tac_toe.py` (the nearest example).

### The scrub nurse: the next part, ready where you want it
- **What (the builder, 2026-12-15):** while a person builds at the bench (a Duplo model from a plan, a kit), the arm has the next part ready and brings it where the person wants it: to an area (a marked spot, or a place the person points at or names: "put it here"), or into an open palm (the arm lowers the part over the palm and drops it from about 2 cm). The person chooses, and can change it during the build.
- **Why:** inspired by surgical scrub nurses, who hand over the next tool before the surgeon asks. In a study with a Duplo-like tower, people were not faster with a robot helper, but 67 % preferred it. The message is "it knows what you need", not "it is faster".
- **Evidence:** unwanted early handovers are the main failure in the research. Models guess the next step from pictures badly (about 43 %), so the model gets the build plan and answers only "is step k done?" with a reference photo. Getting ready early helps even when the guess is often wrong. No project drops a part into an open palm on a low-cost arm.
- **How:** the arm takes parts from taught places on a tray (the vision pick of a small brick works about 10 % of the time on the first try). It holds the next part ready. To an area: it puts the part down when the step is done and no hand is in that area. Into the palm: it delivers only when both are true: the step is done (MediaPipe sees the hand leave the build, and a model confirms it), and MediaPipe sees an open palm, held still in the palm zone.
- **Cut version, "next part on deck":** only the area delivery, to a marked spot, when no hand is there. No motion toward a hand. It does not need the live mode.
- **First step:** no arm motion: record 5 builds of a 6-step Duplo model and 3 minutes of normal building. Pass: 95 % or more of the step checks right, a delay of 1.5 s or less, and no false palm triggers.
- **Watch out (safety rules; these pull requests stay open for the builder):** for the palm delivery: motion toward a hand (`SAFETY.md` → Visitors), a second floor over the palm zone, the stop by camera, and free AI motion near visitors.
- **Related:** palm delivery (research round 2, `research/round2/12-sci-fi.md` §1), `arm_desk.HandOver`, the `handover` pose.

## Recent ideas (2026-12-08)

### The Raspbot works alone (its intelligence on the car, with no brain and no cloud)
- **What:** raspbot1 hears a command, sees, and drives with small models and plain code on its own Pi: "go to the chair", "find a cup", "follow me", "go to the door", wander. A large model stays optional, for open goals that need reasoning.
- **Status (the builder, 2026-12-08):** only an idea for now. There is a slight chance that the lab buys a better robot later. Decide about that first.
- **Parts that can probably run on the 4 GB Pi 5** (estimates, nothing is measured on the car):
  - a nano-size object detector, with a fixed list of objects (about 5 to 15 pictures per second);
  - a wake word, then Vosk or the smallest Whisper for short commands;
  - plain code for fixed command forms, or a text model under 1B for freer sentences;
  - the driving code that lab-os has on the brain (`raspbot_drive_to`, the calibration), moved to the car;
  - AprilTags on the walls, so that the car knows where it is when it sees one;
  - later, a small network that learns from the builder's driving (as in Donkeycar): the desktop trains it, the car runs it.
- **First step:** measure a small detector and speech on the real Pi (the card cleanup, #660, is done).
- **Hardware:** a headless system leaves more memory and processor time. The 8 GB Pi 5 has the same processor, so it is not faster. A Raspberry Pi AI HAT+ can make the detector faster (check the space and the battery). A Jetson Orin Nano can run a small vision language model, but its board needs 9 to 20 V and the car's battery is 7.4 V: it needs its own battery.
- **If the lab buys a robot:** look for wheel encoders, a gyroscope, a lidar, a depth camera, ROS 2 support, and a computer such as a Jetson Orin. The Raspbot has no encoders, gyroscope or lidar, and this probably limits its navigation more than its computer does.
- **Between the two:** a local vision language model on the lab desktop's GPU (no cloud, but the car needs the router's Wi-Fi). The `local` setup in `config/models.yaml` is the place for it.
- **Watch out:** "Robots stay thin" (`AGENTS.md`) needs a decision before models run on the car. OmniVLA-edge is tested and not useful (`docs/dev/driving-model.md`).
- **Related:** "AI Raspbot navigation and closed-loop visual servoing", "Atlas" (AprilTags) and "Jetson Orin Nanos as on-device policy nodes".

## Recent ideas (2026-12-02)

### The Quest as its own device in the Command Center (not needed; maybe later)
- **What:** the VR hub shows in the Command Center as its own device, with its own speaker button. It plays and hears sound on its own, not as one of the room's screens.
- **Why:** the builder, 2026-12-02: the Quest feels like a different device, and now the Command Center cannot control its sound. Not needed now.
- **Watch out:** which pages the Command Center can send to a headset, and how the room's one conversation works with it. Since #529 the VR hub greets at every start.

## Recent ideas (2026-12-01)

### Drive the Raspbot across campus from the brain (phone hotspot and Tailscale; after the demo)
- **What:** the builder sits at the brain (in the lab, or wherever it runs) and drives raspbot1 from the Raspbot page on the desktop or the Quest. A phone rides on the car and gives it internet from its hotspot. **Tailscale** links the brain and raspbot1, so the car can be anywhere the phone has signal. The brain's own devices stay on the router as now. Only the link from the brain to raspbot1 goes through Tailscale. The pages do not change, because they get the picture and the commands through the brain.
- **How, likely:** Tailscale on the brain desktop and on raspbot1 (installing it needs `sudo`). In `config/devices.yaml`, `raspbot1.host` becomes raspbot1's Tailscale name. The Wi-Fi service on raspbot1 (`docs/guides/raspbot.md` → "The Raspbot's Wi-Fi at start") tries the router first, then the phone's hotspot, then its own "Raspbot" hotspot. Later, a cellular modem on the Pi replaces the phone ("Cellular robots" in the table at the end).
- **From anywhere:** a laptop or phone on the same Tailscale network can open the brain's pages from anywhere with internet, so the car can be driven from far away too. That device's Tailscale address must then be in `drive_from` (`config/place.yaml`). Delay grows with the distance.
- **Not campus Wi-Fi** (the builder, 2026-12-01): it needs a login for each user or a registered device (IWU-AI-LAB already refused raspbot1, GOTCHAS 2026-11-10), it has little signal between buildings, and the car loses the connection for 1–3 s at each change of access point.
- **Stop at drops with the line sensors:** the 4 infrared line sensors under the front of the car (`read_data_array(0x0a, 1)`, see "The Raspbot's board extras") get almost no light back over a drop, like a robot vacuum's stair sensors. The program on the car checks them on each loop and stops every move with a forward part, like the 20 cm front stop (quick job 127). The brain is too far away to react in time. The status strip shows "Drop ahead". Limits: dark ground (asphalt, dark carpet, black tape) reads as a drop; sunlight can give wrong readings; the sensors cover only the front; they are only a few centimeters ahead of the front wheels, so a lower top speed for remote driving helps; a ramp or a low curb may not trigger them. Test at a table edge with a box under it to catch the car first.
- **Watch out:**
  - **The freeze:** the brain stops the car when input stops for 0.3 s. Delay over the phone's internet often goes over 0.3 s, so remote driving needs a longer time that is still safe.
  - **Delay:** Tailscale on a phone hotspot often goes through a relay server, about 50–150 ms more.
  - **Phone data:** the video uses about 0.5–1 GB each hour (an estimate).
  - **The phone:** it stays on the car with the hotspot on. iPhones turn the hotspot off after some minutes with no device on it.
  - **Doors and elevators:** the car cannot open a door or press a button, and it is too low for most automatic door sensors. Drive outdoors on paths, or someone opens the doors.
  - **Safety:** out of sight, people, steps and curbs are a risk. The log already says "remote mode = no motion by default; dead-man stop". At first, someone walks with the car.
  - **Battery:** check how long raspbot1 runs on its own battery. Today it runs on wall power.
  - **Permission:** a Tailscale tunnel out of the campus network needs a yes from the professor or IT first (like the router).
- **Plugs into:** "Demo away from the lab with the brain still in the lab (Tailscale)", "Cellular robots", "The Raspbot's board extras", "AI Raspbot navigation and closed-loop visual servoing".

---

## Recent ideas (2026-11-30)

### The assistant works in the engineers' programs: scan, model, print (after the demo)
- **What:** lab-os connects to the programs engineers already use, as it connects to LeRobot for the VLA, and does not replace them. Three levels, the first one first:
  1. **Files:** lab-os exports and imports the programs' files (STL, STEP, URDF, a KiCad project, a print's G-code), so a 3D model goes from lab-os to CAD, to the slicer and back.
  2. **The programs' own APIs:** the assistant gets MCP tools that call the programs directly: Onshape (a web API), Fusion 360 and FreeCAD (Python scripts), KiCad (Python), Blender (Python), and a printer's status (OctoPrint, Bambu). This is the safe and exact way.
  3. **Computer use:** where a program has no API, a small lab-os client on that computer lets the AI see the screen and click (as Claude's computer use does). It is slower and makes more mistakes, so use it only where levels 1 and 2 cannot work.
- **The first use, "scan it into a model":** scan a real thing (for example the xArm) and get a 3D model in lab-os, then in CAD. Ways to scan, best first: photos or a phone video turned into a mesh (photogrammetry: COLMAP, Meshroom, or Polycam on a phone); the Quest 3's cameras (the passthrough camera API) used the same way; the Kinect (model 1414, 640×480 depth) with a depth fusion tool (for example Open3D), which gives a rough mesh of about 1 cm.
- **Watch out:** a scan gives a mesh, not a CAD part with exact sizes: it is a good reference, a shape to show, or a model to print, but a part that must fit needs measured sizes. For a robot with a maker's model (the xArm 1S model of quick job 175, the SO-101's), use that model, and keep the scan for things that have none.
- **Related:** "Atlas" above (the room scan); "The Core becomes any subject".

## Recent ideas (2026-11-28)

### SO-101 AI/VLA control robustness (wrist roll, sag trim, visual servoing, AMP1+, Harness VLA, and ArUco tic-tac-toe)
*Replaces the 2026-11-25 AMP1 entry, the 2026-11-19 lens correction entry, and the 2026-11-12 AI picking entry (archived in `docs/archive/ideas-archived-2026-11-28.md`).*
*2026-12-04: issues #565 to #569 build the modular base, stage 4, and the `find_object` part of stage 3. Stages 1, 2 and 5 and the ChArUco 3D lift stay ideas.*
*2026-12-08: the lens correction of stage 3 is done, and the wrist camera gives places on the table (issue #691, `lab-os arm-cameras`). `table_point` with a height (`z_cm`) stays an idea.*
*2026-12-08: the one correction step of stage 2 is built (issue #693, `trim` in `config/robots/so101.yaml`). The servo load in `arm_status` and `pick_at` stays an idea.*
- **What:** staged upgrades to raise SO-101 manipulation reliability (currently ~10 % single-shot on 3.2 cm LEGO/Duplo bricks due to stacked orientation, ~1.5 cm sag, and ~1–1.5 cm parallax errors) while keeping the existing safety layer (STOP, soft limits, floor, green-arm rules):
  1. **Jaw yaw alignment (`wrist_roll_deg`):** expose `wrist_roll_deg` in `move_to` and `pick_at` (`src/lab_os/tools/robot.py`, `robot_pick.py`) and rotate `_fixed_jaw_beside` with `wrist_roll` so the jaws close across flat faces instead of clipping corners (aligning grasps with object axes appeared in 61 % of [AMP1](https://arxiv.org/html/2611.09892v1) episodes). Expected lift: ~10 % → ~25–35 %.
  2. **1-step gravity sag trim and servo load feedback:** after `HOLD_S` + `SETTLE_S` in `RobotTools._run`, apply one bounded correction step (~60 % of measured error, capped at 4–5°) when `off_by_cm > 0.3` and motor load is normal; expose Feetech STS3215 servo load in `arm_status` and `pick_at` alongside `gripper_open_pct` for real grasp and collision detection. Expected cumulative lift: ~40–55 %.
  3. **Wrist-camera visual servoing, ChArUco 3D lift, YOLOE `find_object`, and ArUco tic-tac-toe:** upgrade `table_map.py` from a flat 2D homography to full ChArUco camera intrinsics (`calibrateCameraCharuco`) so `table_point(x_px, y_px, z_cm)` removes lens distortion and height parallax; wire the brain's existing `YOLOE` detector (`src/lab_os/object_labels.py`) into `find_object(label)` (replacing blue-only `find_cube`; done 2026-12-04, issue #568); add a hover-and-center step with `cam-wrist` before `pick_at` descends; add 4 corner ArUco markers to the tic-tac-toe sheet so `tic_tac_toe.py` computes cell positions live if the paper shifts. Expected cumulative lift: ~65–80 %.
  4. **AMP1+ stateful `run_program`, `preview_move`, error recovery, and persistent memory:** upgrade `src/lab_os/tools/program.py` to keep Python state across turns with camera snapshot/crop access, add a dry-run `preview_move` check, keep assistive `pick_at` for smaller models (`gpt-6-luna`) while letting frontier models command atomic waypoints directly ([AMP1 Sec. 2D.2](https://arxiv.org/html/2611.09892v1)), attach before/after snapshots to `logs/ai-tools/*.jsonl` ([ASPIRE](https://research.nvidia.com/labs/gear/aspire/assets/aspire.pdf?v=20261016)), and store a per-arm Markdown + Python memory folder (`config/local/arm-memory/<arm>/`). Expected cumulative lift with retries: ~85–95 %.
  5. **Two-speed Harness VLA:** when deploying trained policies (SmolVLA or $\pi_{0.5}$ on Jetson Orin Nanos via ExecuTorch-TensorRT), expose the frozen VLA as a retryable local contact-rich primitive (`vla_act`) orchestrated by the agentic planner ([Harness VLA, CoRL 2026](https://arxiv.org/html/2607.08448v1)), gaining 3–5× speed without sacrificing long-horizon recovery.
- **Why:** on real SO-101 hardware, [Qiu & Yu (2026)](https://arxiv.org/html/2606.08881v1) found grasp instability (>91 %) and repetition loops (>91 %) limit standalone VLAs (SmolVLA 32.5 %, ACT 33.75 %, Wall-X 51.25 %, $\pi_{0.5}$ 56.25 %; recovery 3.2–30.8 %). In [AMP1](https://arxiv.org/html/2611.09892v1), a frontier model in a stateful code-and-vision loop reached 96.3 % in 108 real-world trials (87.0 % without error recovery) versus 45.4 % for FLUX 3 Action and 27.8 % for $\pi_{0.5}$, and persistent memory raised RGB-only RoboDojo success from 26.4 % to 84.1 % while cutting model calls by ~35 %.
- **Watch out:** AMP1 loops are slow (~280 s average per task, ~211 s reasoning) and cost ~$1.39/episode on Opus 5.5, so keep them for developer MCP sessions or an opt-in mode, not the $20/month public hub chat. Keep `so101-green` calibration read-only.
- **Plugs into:** `lab_os.tools.robot`, `lab_os.tools.program`, `lab_os.tools.table_map`, `lab_os.tools.tic_tac_toe`, `lab_os.object_labels`, and `config/local/arm-memory/`.
- **Related:** "Jetson Orin Nanos as on-device policy nodes (ExecuTorch-TensorRT)", "Faster AI arm control", and "LLMs/VLMs driving the green SO-101s" below.

### AI Raspbot navigation and closed-loop visual servoing
*Issues #657 and #658 (2026-12-07) built the camera look, the exact moves, the scale on the picture and the drive to an object. These parts stay ideas:*
- **Floor-tape virtual boundary:** poll the Yahboom board's 4-channel line tracker (`read_data_array(0x0a, 1)`) in `lab_os_raspbot.py`'s watchdog loop, so that an AI drive cannot cross taped lab boundaries.
- **A microphone button in AI Control's Task panel** (since #659, the assistant starts a task from a spoken goal).
- **Plugs into:** `robots/raspbot/lab_os_raspbot.py`, `lab_os.plugins.raspbot.driver`, AI Control's page.
- **Related:** "The Raspbot's board extras" and "Atlas" below.

## Recent ideas (2026-11-26)

### The Raspbot's board extras (from a Gemini session; after the demo)
The Yahboom expansion board has more parts that `Raspbot_Lib` controls. The builder (2026-11-26): after the demo. Sideways driving is quick job 142.
- **Buzzer and RGB light strip:** the "Find me" beep (below), and the car's state on the car itself: red on STOP or the freeze when input stops, green while a driver has control.
- **Ultrasonic sensor:** a distance warning in the Quest's view (the front stop already exists, quick job 127).
- **The 4-channel line tracker** (`read_data_array(0x0a, 1)` in Yahboom's Tracking tutorial): a taped line on the floor that the car does not cross, for visitors.
- **OLED display and the KEY1 button:** the OLED shows the lab-os state and the address with no SSH; KEY1 is a physical stop or status button. The board also has an IR receiver.
- **AprilTags and vision:** Yahboom's OpenCV, MediaPipe, YOLOv5-lite and AprilTag tutorials are plain Python (no ROS 2). They fit a later docking station, visual tracking or the Quest's AR labels (quick job 128).
- **Battery:** the board sounds its own buzzer when the battery is low. Its ROS 2 driver gives no battery voltage, so `vcgencmd get_throttled` in `health.log` stays the main warning, unless `Raspbot_Lib` has an undocumented register.

## Recent ideas (2026-11-25)

### Jetson Orin Nanos as on-device policy nodes (ExecuTorch-TensorRT)
- **What:** use the lab's 5 Jetson Orin Nanos (`jetson1` … `jetson5`) as thin network robot and policy nodes running Hugging Face LeRobot policies locally with [ExecuTorch-TensorRT](https://pytorch.org/blog/executorch-tensorrt-pytorch-robot-policies-at-nvidia-tensorrt-speed/) (Torch-TensorRT 2.15 and ExecuTorch 1.6). Each Jetson hosts an SO-101 arm and its two cameras over the lab router and runs compiled `.pte`/`.ptd` policies without loading PyTorch at runtime. One 8 GB Orin Nano can also serve as a portable offline field brain (`lab-os serve`) plus a local SmolVLA demo.
- **Why:** this solves two lab bottlenecks at once. First, the brain desktop's USB ports are full and its RTX 5070 GPU is shared with training. Second, PyTorch eager mode is too slow or runs out of memory on an 8 GB Orin Nano. With ExecuTorch-TensorRT on an 8 GB Orin Nano Super, ACT (52M) runs in 26 ms (407 MiB), SmolVLA (450M) runs in 120 ms (1,146 MiB, 6.4× faster than PyTorch eager), GR00T 1.7 (3B) runs in 215 ms (5,301 MiB), and $\pi_{0.5}$ (3.6B) runs in 467 ms (5,538 MiB). Combined with AMP1 above, this fits our two-speed plan: generalist AI for open-ended reasoning, and fast local policies on the Jetsons for reactive or offline skills.
- **Watch out:** before building, check three things on the lab hardware: (1) confirm our Orin Nanos have 8 GB RAM (not 4 GB) and can run JetPack 7.2 or newer (CUDA 13.2; minimal runtime install is about 4.6 GB); (2) test the Jetson kernel's CH340 USB-serial driver with `so101-white`; (3) watch [ExecuTorch issue #24353](https://github.com/pytorch/executorch/issues/24353) for wheel-pinning fixes and single-program export for 3B+ models. Keep `lab-os` in charge of control handover, STOP, soft limits, and the green-arm rules.
- **Plugs into:** "Robots report in" (Core plumbing above), the robots slot, the AI models slot, and "Our own recording and training page" below.
- **Related:** "Faster AI arm control" (asynchronous action chunks with SmolVLA) and "GPU-busy indicator on the hub" below.

## Recent ideas (2026-11-23)

### The AI drives both arms at the same time
- **What:** an AI (an LLM or a VLM) controls the two SO-101s together, in one task: for example one arm holds a block while the other picks from it, or the arms pass an object from one to the other.
- **Today (quick job 80, 2026-11-22):** the AI tools reach the second arm by its name, but one call drives one arm. Two calls at the same time can move both arms; that was never tried. A `run_program` program moves one arm at a time. STOP stops both.
- **Existing work:** the builder saw existing projects that let an AI control two arms at once (2026-11-23). Check them first (AGENTS.md → "Look for existing work first"); the builder can name the ones seen.
- **Watch out:** nothing checks that the two arms stay apart: the soft limits and the floor are for each arm alone, so the arms can hit each other. It needs a check that keeps them apart (or a shared space that only one arm may enter at a time) before anything else. Both arms on one table also need one shared frame (where each base is), so a point means the same place for both.
- **Plugs into:** the robot tools (`lab_os.tools.robot`, one `RobotTools` for each arm), `run_program` (a function that moves both arms at once), the cameras.
- **Related:** "Two arms at once" (teleop, 2026-11-12) and "LLMs/VLMs driving the green SO-101s" below.

## Recent ideas (2026-11-21)

### Voice: an existing framework instead of our own pipeline?
- **What:** our voice is our own pipeline (the browser's microphone and wake word → `gpt-4o-mini-transcribe` → `gpt-6-luna` → `gpt-4o-mini-tts`), and each fix finds the next small problem ([laptop check L](https://github.com/IWU-AI-Lab/lab-os/blob/dfd870a8dced2421ce48cbe439ca5b7d52143a27/docs/guides/lab-checklist.md), 2026-11-21). Compare maintained voice-agent frameworks and live speech-to-speech models (for example Pipecat, LiveKit Agents, OpenAI's and Google's live models) with keeping ours. A separate research session, not Claude (the builder, 2026-11-21).
- **Why:** interruptions, one steady voice and a shorter wait (now about 4 s) come built in with a live model; developing it piece by piece is cumbersome (the builder).
- **Watch out:** many screens in one room, each a browser with its own microphone and speaker; the nearest one answers (quick job 70); wake word in the browser; push-to-talk, dictation and conversation mode; the persona's voice; the AI spend count; works with the free Gemini key as a fallback; an offline mode later. A switch 10 days before the demo is a risk: decide after the research, probably after the demo.
- **Research (2026-11-22):**
  - **Baseline (our current pipeline):** Browser microphone + `openWakeWord` on the brain → `gpt-4o-mini-transcribe` ($0.003/min) → `gpt-6-luna` ($0.10 / $0.50 per 1M tokens) → `gpt-4o-mini-tts` ($0.015/min, voice `fable`, normal speed); fallback `backup` uses the free `GEMINI_API_KEY` (`config/models.yaml`). One hour of active talk (30 min heard + 30 min spoken + `gpt-6-luna` tokens) costs **about $0.55 to $0.60/hr**, $0 when idle, and $0 on the free Gemini fallback.
  - **Frameworks (replace or sit under our pipeline):**
    - **[Pipecat](https://github.com/pipecat-ai/pipecat)**
      - **Replaces:** the STT → LLM → TTS orchestration, streaming audio queue, interruption logic, and provider adapters inside the brain. Supports OpenAI, Gemini, OpenAI Realtime, Gemini Live, and local Whisper, Ollama, Kokoro, and Piper for offline use later.
      - **What we would lose:** direct fit with `aiohttp` (built around FastAPI, Daily WebRTC, or [`SingleClientWebsocketServerTransport`](https://docs.pipecat.ai/api-reference/server/services/transport/websocket-server), which accepts only one client per transport). It has no built-in multi-screen nearest-mic room picker, no built-in wake word, no dictation-to-text-box mode, and no per-answer USD budget counter (you must map its metrics into our spend log).
      - **Cost per hour of talk:** $0 for the framework; you pay only the underlying models (~$0.55–$0.60/hr with our current OpenAI setup, $0 on free Gemini or local models).
      - **Maintenance:** Very active. Maintained by Daily and the community; 17.4k stars, 405 contributors, v1.16.0 released November 2026, BSD-2-Clause license ([GitHub](https://github.com/pipecat-ai/pipecat)).
      - **Work to switch:** 3 to 5 sessions. You must write an `aiohttp` transport bridge (or run a sidecar server), keep our browser client, `openWakeWord`, nearest-screen picker, dictation mode, and free Gemini 4-model TTS fallback, and wire metrics into our spend log.
    - **[LiveKit Agents](https://github.com/livekit/agents)**
      - **Replaces:** the WebSocket audio transport (`/ws/voice`), VAD, turn detection, interruption handling, STT/LLM/TTS or live-model orchestration, and MCP tool hooks.
      - **What we would lose:** a single-process `aiohttp` brain and simple browser audio. It requires a separate Go WebRTC media server (`livekit-server`, self-hostable) and vendoring the LiveKit browser JS SDK for offline pages. It has no built-in multi-screen nearest-mic arbitration; its [wake-word example](https://docs.livekit.io/agents/multimodality/audio/wakeword/) targets a Python client rather than multiple browsers; dictation-to-ask-line and our free Gemini TTS rotation remain custom. Usage is tracked via [`session.usage`](https://docs.livekit.io/testing/observability/data/), which you must convert to USD per answer.
      - **Cost per hour of talk:** $0 when self-hosting `livekit-server` on the brain desktop; you pay only the underlying models (~$0.55–$0.60/hr with our current OpenAI setup, or $0 on free Gemini or local models).
      - **Maintenance:** Very active. Maintained by LiveKit; 15.3k stars, 650 contributors, v1.8.13 released November 2026, Apache-2.0 license for the framework ([GitHub](https://github.com/livekit/agents)). Its turn-detection models use the separate LiveKit Model License.
      - **Work to switch:** 5 to 8 sessions. You must add and manage `livekit-server`, vendor the browser WebRTC SDK, rewrite `/ws/voice` and the hub's audio UI around LiveKit rooms, and rebuild nearest-screen wake-word routing, push-to-talk, and dictation on top.
    - **[TEN Framework](https://github.com/ten-framework/ten-framework)**
      - **Replaces:** the audio graph, VAD, turn detection, interruption handling, and STT/LLM/TTS or realtime connectors.
      - **What we would lose:** our lightweight Python `uv` setup. TEN uses a C/C++/Go/Rust/Python runtime and Docker Compose, and defaults to Agora RTC credentials. Its Apache-2.0 license adds extra restrictions, including terms that restrict deployment on end-user devices ([Micdrop](https://micdrop.dev/blog/open-source-voice-agent-frameworks)). Multi-screen arbitration, dictation, and our `aiohttp` brain integration do not fit.
      - **Cost per hour of talk:** $0 for the framework plus underlying model costs (and Agora fees if you use Agora RTC).
      - **Maintenance:** Active. Maintained by Agora/TEN; 11.2k stars, 96 contributors, v0.11.75 released November 2026 ([GitHub](https://github.com/ten-framework/ten-framework)).
      - **Work to switch:** 6+ sessions. Too heavy and mismatched for a solo Python `aiohttp` repo that a future student will inherit.
    - **[FastRTC](https://github.com/gradio-app/fastrtc)**
      - **Replaces:** browser-to-Python WebRTC or WebSocket audio streaming and basic pause detection (`ReplyOnPause`).
      - **What we would lose:** native `aiohttp` integration (it mounts on FastAPI), multi-screen room arbitration, wake word, dictation, per-answer cost tracking, and steady persona voice handling (you still write the STT/LLM/TTS or live-model loop yourself).
      - **Cost per hour of talk:** $0 for the library plus underlying model costs.
      - **Maintenance:** Slower in 2026. Maintained by Hugging Face / Gradio; 4.6k stars, 40 contributors, MIT license, but the latest release (`v0.0.34`) is from 2025 with only occasional commits in 2026 ([GitHub](https://github.com/gradio-app/fastrtc)).
      - **Work to switch:** 2 to 4 sessions. Replaces only the smallest part of our pipeline while requiring FastAPI or a second server.
  - **Live speech-to-speech models (replace STT + LLM + TTS, or sit under `/ws/voice`):**
    - **[OpenAI GPT-Live (`gpt-live-1.1`)](https://developers.openai.com/api/docs/models/gpt-live-1.1)**
      - **Replaces:** `gpt-4o-mini-transcribe` and `gpt-4o-mini-tts` with a full-duplex voice frontend that listens while speaking, keeps a steadier voice and accent, and delegates reasoning and tools to our existing `gpt-6-luna` backend over WebSocket or WebRTC ([Guide](https://developers.openai.com/api/docs/guides/live)). Reports exact duration via `session.usage.updated` ([Cost guide](https://developers.openai.com/api/docs/guides/voice-latency-cost)).
      - **What we would lose:** offline mode, free `GEMINI_API_KEY` fallback, dictation-to-text-box without speech, and our custom multi-screen wake-word router (we still keep `openWakeWord` and nearest-screen selection on the brain). Active time bills silence until the session closes or enters WebRTC standby; WebRTC startup bills 15 s upfront (credited against duration).
      - **Cost per hour of talk:** **$3.00/hr active** ($0.05/min billed per second) plus $1.20/hr standby ($0.02/min) plus backend `gpt-6-luna` tokens (~$0.02–$0.05/hr) ([Pricing](https://developers.openai.com/api/docs/pricing)). About **5× our current pipeline**.
      - **Maintenance:** Official OpenAI API; `gpt-live-1.1` released November 19, 2026 ([Pricing](https://developers.openai.com/api/docs/pricing)).
      - **Work to switch:** 2 to 3 sessions to add as a second voice backend behind `/ws/voice` for Conversation mode; 4+ sessions if replacing all modes (and you still keep our current pipeline for dictation, free fallback, and offline mode).
    - **[OpenAI Realtime API (`gpt-realtime-2.1` and `gpt-realtime-2.1-mini`)](https://developers.openai.com/api/docs/pricing)**
      - **Replaces:** `gpt-4o-mini-transcribe`, `gpt-6-luna`, and `gpt-4o-mini-tts` in one token-billed WebSocket/WebRTC model with built-in interruption, tool calling, and per-answer `response.done` token usage ([Cost guide](https://developers.openai.com/api/docs/guides/voice-latency-cost)).
      - **What we would lose:** `gpt-6-luna` as the shared chat brain (voice and typed history diverge unless synced), custom TTS `style` and `speed` controls, dictation-to-ask-line, free Gemini fallback, offline mode, and multi-screen wake-word selection (must stay in our code). Input transcription for the screen costs extra (`gpt-transcribe`), and every turn re-sends the conversation history.
      - **Cost per hour of talk:** `gpt-realtime-2.1` charges $32/$64 per 1M audio tokens ($0.40 cached); `gpt-realtime-2.1-mini` charges $10/$20 ($0.30 cached) ([Pricing](https://developers.openai.com/api/docs/pricing)). In multi-turn calls with caching, **`gpt-realtime-2.1` runs about $4.20 to $5.10/hr** ($0.07–$0.085/min) and **`gpt-realtime-2.1-mini` runs about $1.20 to $1.40/hr** ($0.02–$0.023/min), rising steeply if cache hits miss ([Cekura](https://www.cekura.ai/blogs/gemini-live-api-pricing)). About **2× to 8× our current pipeline**.
      - **Maintenance:** Official OpenAI API; `gpt-realtime-2.1` and `2.1-mini` released July 2026 ([Pricing](https://developers.openai.com/api/docs/pricing)).
      - **Work to switch:** 3 to 4 sessions to wire WebSocket streaming, tool bridges, transcripts, and spend logging, while still keeping our old pipeline for dictation, free fallback, and offline mode.
    - **[Google Gemini Live API (`gemini-3.8-live`)](https://aistudio.google.com/docs/models/gemini-3.8-live)**
      - **Replaces:** `gpt-4o-mini-transcribe`, `gpt-6-luna`, and `gpt-4o-mini-tts` (and our `backup` Gemini STT/TTS chain) with one native-audio WebSocket model with built-in interruption and function calling.
      - **What we would lose:** prompt caching (not supported on `gemini-3.8-live`), silence savings (proactive audio is permanently on and bills listening time), OpenAI `gpt-6-luna` + `fable` voice quality, dictation-to-ask-line, offline mode, and multi-screen wake-word routing. Sessions stop at 15 minutes without context compression, and free-tier audio is rate-limited and used to improve Google products ([Pricing](https://aistudio.google.com/docs/pricing), [Cekura](https://www.cekura.ai/blogs/gemini-live-api-pricing)).
      - **Cost per hour of talk:** **$0 on the Free tier** (rate-limited). On the paid tier ($3/$12 per 1M audio tokens, $0.75/$4.50 text, no caching), re-billing history brings 5-minute calls to **about $1.80/hr** ($0.03/min) and 15-minute calls to **about $4.20/hr** ($0.068–$0.07/min), before listening silence and thinking tokens ([Cekura](https://www.cekura.ai/blogs/gemini-live-api-pricing)).
      - **Maintenance:** Official Google API; `gemini-3.8-live` became the default stable Live model in September 2026 after `gemini-3.1-flash-live-preview` and `gemini-2.5-flash-native-audio-preview-12-2025` shut down on November 17, 2026 ([Model](https://aistudio.google.com/docs/models/gemini-3.8-live), [Cekura](https://www.cekura.ai/blogs/gemini-live-api-pricing)).
      - **Work to switch:** 2 to 3 sessions (lab-os already speaks the Gemini Live WebSocket protocol for `gemini-3.5-transcribe-live`), while keeping our current pipeline for dictation, OpenAI main mode, and offline mode.
  - **Recommendation: Keep ours.** No voice framework or live model solves our hardest requirements: multi-screen nearest-microphone arbitration, four distinct input modes (wake word, push-to-talk, dictation into the ask line, and conversation mode), a single-process `aiohttp` brain with vendored offline pages, a free Gemini fallback, and a clean offline path with local STT, LLM, and TTS later. Replacing our pipeline with Pipecat or LiveKit Agents adds a large dependency stack (or a separate Go WebRTC server) while leaving all room-arbitration, wake-word, and dictation logic in our own code. Replacing it with a live speech-to-speech model costs 2× to 8× more per hour ($1.20–$5.10/hr vs. ~$0.58/hr), drops offline and dictation support, and risks breaking a working system 11 days before the 2026-12-03 demo. Keep our pipeline as the foundation, finish the small fixes on our own code for the demo, and only consider adding `gpt-live-1.1` (with backend delegation to `gpt-6-luna`) after 2026-12-03 as an optional high-speed mode for Conversation mode if visitors notice the current 4 s wait.
  - **Checked by Claude (2026-11-22):** GPT-Live 1.1's price ($0.05 a minute active, $0.02 standby, backend billed separately) and Pipecat's one-client WebSocket server are right; Pipecat's newest version found was v1.14, not v1.16; the facts about our own code are right. A second report (ChatGPT, no sources) recommended Pipecat with GPT-Live first and Gemini Live as the fallback, after the demo, as a small prototype beside the current pipeline. **Recommendation:** keep ours until the demo (quick job 83). After the demo, try GPT-Live 1.1 in conversation mode **without** Pipecat: it replaces only the listening and the speaking, and fixes the three problems heard in the lab (no stop while speaking, a voice that changes, the 4 s wait). Our brain, tools, wake word, screens and dictation stay; the current pipeline stays as the fallback and for offline use. About $3 an hour of talk, a few hours a semester. Pipecat only if GPT-Live is hard to connect without it.

### A black hole behind the core (TARS)
- **What:** another background for the hub: a black hole (as in *Interstellar*) instead of the neurons, with its glowing disc and bent light. A choice per persona or in ⚙, for example with a TARS persona (quick job 90 adds the "TARS" wake word).
- **Why:** the builder, 2026-11-22: fitting for TARS.
- **Plugs into:** the designed hub's background (`docs/design/DESIGN.md`), personas (`picture:`).

### Faster AI arm control (fewer, bigger model calls)
- **What:** the AI's arm moves are slow because each small move is one round trip to a frontier model. **Chosen first step (2026-11-21): quick job 81, "Code as Policies"** ([project](https://code-as-policies.github.io/)): the model writes one short program over the brain's own tools, and the brain runs it with no model call between steps. Picked from the builder's search (Gemini and ChatGPT, 2026-11-21) because it needs no training, no GPU and no new hardware.
- **Later steps, still ideas:**
  - **Prompt caching** for the hub's assistant: a shorter wait before the first word ([CSR](https://arxiv.org/abs/2605.07325)).
  - **Asynchronous action chunks with a small trained policy** (LeRobot's async inference with SmolVLA; reported on SO-100/SO-101: about 30 % faster tasks): the frontier model plans, the policy moves. Needs recorded demonstrations and training, so it goes with "Our own recording and training page" below, after the demo.
  - Not for us now: VLASH, FlashVLA, Reflex, VOTE, LiteVLA-Edge, AsyncVLA, LAGO, Chef Robotics' delay compensation (each needs a trained VLA and a fast GPU or an edge GPU); ReKep (needs a depth camera); ROSGPT and the LLM–ROS2 papers (lab-os uses no ROS).
- **Why:** smoother, faster arm control from the AI (the builder, 2026-11-21).
- **Plugs into:** the robot tools (`lab_os.tools`), the hub's assistant.

## Recent ideas (2026-11-20)

### For the builder's design review
Moved to `docs/plan/ui-review.md` (2026-12-26).

## Recent ideas (2026-11-19)

### Room sound and the Newline's picture at once
The classroom's Extron panel sends its Laptop and Wall Plate HDMI inputs to the ceiling speakers (tried 2026-11-19), and to the projector. To have the picture on the Newline and the sound in the ceiling: a second video output from the computer that drives the Newline, by cable to the Wall Plate or Laptop input, and Ubuntu's Sound → Output set to it. The lab desktop has only one HDMI port: a DisplayPort-to-HDMI cable (if it has DisplayPort), or a Pi, which has two HDMI outputs. The projector can stay off (Display Off), if the panel still plays sound then: to check. Not needed for the demo: the Newline's own speakers are loud enough.

### A flat picture of what the Quest sees
Quest view (quick job 36) shows the headset's own picture, which looks like a fisheye lens. Meta's casting gives a flat picture, but needs Wi-Fi with internet and a Meta account (the travel router could give the Wi-Fi). Correcting scrcpy's picture ourselves is the other way.

### Point and "move there" in the headset
In the Quest, with the 3D arm lined up on the real one, point at a spot on the table and say or press "move there"; the gripper goes there. No AI. The first piece of "put that there". It was a demo preview from 2026-11-16 to 2026-11-19; the builder moved it here to make room for Tuesday's three previews (`docs/plan/current-focus.md`).

### One AI budget for every brain
Each brain counts its own AI spend today (the laptop's and the lab desktop's), although both use the professor's OpenAI key, so the budget on one brain doesn't see what the other spent. One budget for the key would count both. Ways: the real cost from OpenAI (it counts every brain on the key; it needs an Admin key that only an Organization Owner can make, quick job 41, 2026-11-19: `docs/archive/guides-2026-11-25/hub.md` → "AI Spend"), OpenAI's own monthly limit on the key's project (set by the professor in OpenAI's dashboard), or the brains share their spend logs.

## Recent ideas (2026-11-18)

### Start the hub with a card
**Decided 2026-12-21:** a card holds only a name, a greeting and whether it unlocks the Command Center. Projects and preferences on a card are a later idea.
**The first step is built** (quick job 79, 2026-11-20): a swipe on the designed hub's start screen starts the hub, with its own animation and sound. Later steps, still ideas:
- **Greet the person by name.** It needs a way to register people (for example: ⚙ → Add a card → swipe → type the name). To think through first.
- **Authorization:** some actions only after a listed card (for example, a real arm or the settings).
- **Activating things:** a card swipe starts a mode or a device.
- **The Newline's NFC tap reader** (used for its Android profiles) as a second reader, if it can be reused.

The lab's USB card reader types the card's data like a keyboard (a student ID gives a string of numbers; a bank card gives its usual data). **Privacy:** only cards listed in config may do more than start the hub; store a hash of the number, never the number; ignore and never log anything else (bank cards above all).

### Gemini 4 Hydrogen and Google's Antigravity robotics plugin (probably not)
Google's robotics model (Nov 2026, `gemini-4-hydrogen`, replaces Gemini Robotics ER 2) and an Antigravity plugin that brings up an SO-101, simulates in MuJoCo and runs tasks from chat (demos: sorting, packing, chess in simulation). Needs a paid Google AI plan the builder doesn't have; the plugin drives the arm with its own code, outside lab-os's STOP and limits, and calibrates arms (forbidden on the green ones). Probably not: the models will have changed by the time it matters. If ever: Hydrogen as one more model behind the brain's own tools.

### A photo as a 3D scene in the headset
Turn a photo into a 3D Gaussian-splat scene to step into in the Quest (someone did this with Apple's ml-sharp: one photo → a `.ply` in under a second on a GPU). Apple's weights are for research use only. Needs a splat viewer vendored for the Quest page (offline rule).

## Recent ideas (2026-11-13)

### The hub's own chat moving the arm
- **A first version is a preview for the 2026-12-03 demo** (2026-11-19): "Hand me the cube" (`docs/plan/current-focus.md` → "Until the demo", preview 4). **Built 2026-11-20:** a named pose, the cube's hand-over and "let go", off unless ⚙ → Robots → The Assistant May Move the Arm, never on a public venue, the brain's own computer only (`docs/archive/guides-2026-11-25/hub.md`). Still an idea: other moves ("pick up the cube" and put it somewhere).
- **What:** someone asks the hub's assistant (typed or by voice) to move the arm ("wave", "pick up the cube"), not only a developer's AI tool (the builder, 2026-11-13).
- **Watch out:** today the hub's chat stays in the read tier because anyone in the room can talk to it (current focus, "A public screen"). Needs: which venues allow it (never `public: true`), one controller at a time, STOP on every screen, and probably a person nearby.
- **Plugs into:** the move tools (same safety layer), voice, the persona.

## Recent ideas (2026-11-12)

### Say before moving
- **What:** the move tools take a short `plan` sentence. The hub shows it (and the voice says it) before the arm moves.
- **Why:** people can follow along, and the AI can't skip it. Asked to say each move first, the AI made most moves without a word (`docs/dev/GOTCHAS.md`, 2026-11-12). Today only the tools' instructions ask for the line.
- **Plugs into:** `lab_os.tools.robot`, `lab_os.tools.mcp_server`, the hub's AI view, voice.

### Our own recording and training page (instead of LeLab)
- **What:** a lab-os page for recording demonstrations and starting training runs on the SO-101s: all cameras shown at once, episodes listed, start/stop recording, a training run's progress, through LeRobot (the `so101` extra) without its separate web app.
- **Why:** LeLab was a quick look (the builder, 2026-11-12): it seems hastily built and shows only one camera. **2026-11-13:** it doesn't pick up the cameras reliably, and its teleoperation page can't show both camera views. The builder wants that fixed, **only when the builder says so** (fix LeLab or build this page). The Training page gained its Stop LeLab button in [quick job 7](../archive/quick-jobs-done-to-2026-11-23.md).
- **Watch out:** recording uses the same ports and cameras as lab-os's own control (one program per port); training uses the shared GPU; never touches the `lerobot` conda env.
- **Plugs into:** a hub module, the robot slot, the green launcher (could replace it).

### Two arms at once
- **A first version is a preview for the 2026-12-03 demo** (`docs/plan/current-focus.md` → "Until the demo"). Built 2026-11-19 (`docs/guides/quest-setup.md` → "Two arms at once"): Quest controllers only, relative and 1:1 on both arms, both 3D arms in the headset (each moved with Y and its grip), on the teleop page and the monitor; desktop control drives only the right arm, and the AI tools drive the left arm only when they name it (since quick job 80, 2026-11-22; both together: "The AI drives both arms at the same time" above). What's below beyond that is still an idea.
- **What:** drive two arms at the same time: in the Quest, the left controller (or hand) drives one arm and the right the other; on the desktop, perhaps one arm on the keyboard and one on the mouse, or a quick switch between them. Two-handed tasks become possible (pass a block from one arm to the other).
- **Which arms:** both SO-101 followers (`so101-white` + `so101-green`, the builder's choice 2026-11-12, once step 11 makes the greens drivable); xArms also possible.
- **Watch out:** today each hand has a job (left pinch = clutch for the right hand, right pinch = gripper), so two-arm control needs its own controls; the 3D scene shows both arms; the brain desktop's USB sockets are full (an arm on another computer: "Robots report in" above); STOP stops both.
- **Plugs into:** teleop (one session, two arms), the Quest scene, the robot slot.
- **Merged here (2026-11-13):** the earlier "one hand controls two robots" (a pitch moment: "one hand, two robots"), "two-hand control" and "two-robot handoff".

## Recent ideas (2026-11-11)

### Demo away from the lab with the brain still in the lab (Tailscale)
**2026-12-21:** the first use of Tailscale is to reach the lab and drive robots from home. This entry is the second use, because of the delay. First trial: IWU IT says yes, then only viewing and simulated control (handoff §19).
- **What:** the brain keeps running on a lab desktop (on the lab network), and the demo happens somewhere else with the travel router. The demo devices (screens, the Quest, a Raspbot) join the travel router, which gets its internet from a phone hotspot (or, less likely, the university Wi-Fi there). **Tailscale** (a free private network across the internet; "remote level 2" in the log) links the two places, so the demo devices open the brain as if it were in the same room. Nothing is opened on the campus network: both ends connect outward.
- **How, likely:** Tailscale on the desktop (an app; installing it needs `sudo`) and on the travel router (the Beryl 7 has it built in). The router lets its own devices through (a "subnet route"), so the Newline and the Quest don't need Tailscale themselves. To check: that the router's devices can reach the desktop this way (GL.iNet's settings mostly describe the other direction); if not, the Tailscale app on the screens that can run it (phones, laptops, Pis, Android screens).
- **The alternative:** move the brain instead: a laptop as the field brain (the portability plan), or carry the desktop along (the builder would rather not).
- **Bonus to check:** Tailscale can give the desktop a real certificate for its Tailscale name (`tailscale cert`, e.g. `https://<desktop>.<tailnet>.ts.net`), so pages would be secure (voice, Wake Lock) without the `hub.indwesailab.com` setup. Probably only on devices that run Tailscale themselves (the name is looked up through Tailscale).
- **Watch out:**
  - The arms plug into the brain by USB, so with the brain in the lab the arms stay there too: the demo shows a lab arm driven from far away (it needs a camera so people see it move), or a laptop brain comes along for the arm.
  - Delay: everything goes over the phone's internet (usually ~30–100 ms more, more when Tailscale has to relay). Fine for the hub and chat; teleop will feel it.
  - Phone data: cameras and video use a lot of it.
  - Rules: it's a tunnel out of the campus network, so **ask the professor / IT first** (like the router). Account: the builder's own for now; a separate lab-admin account can be made (the builder). The free plan's user and device limits may matter.
- **Tried (the builder, before 2026-11-11):** Tailscale already runs on the other Ubuntu desktop, some of the Windows desktops and the builder's laptop, so it works on the campus network.
- **Plugs into:** places and venues (a venue whose brain is far away), the travel router.

## Recent ideas (2026-11-10)

### Teleop with a webcam instead of the Quest
- **A first version is a preview for the 2026-12-03 demo** (`docs/plan/current-focus.md` → "Until the demo", 2026-11-19). **Built 2026-11-19 with the webcam** (`docs/archive/guides-2026-11-25/webcam-teleop.md`): MediaPipe's hand landmarker in the browser (vendored), the same `xr_input` as the Quest's bare hands, relative only.
- **Left after the preview:** the wrist's turn from the hand (MediaPipe's world landmarks give the palm's direction); 1:1 (the page would need to know where the camera is relative to the arm); a one-handed clutch; per-user pinch thresholds.
- **The Kinect** (model 1414, the first Kinect for the Xbox 360): not a webcam, so Chrome can't see it. It needs libfreenect (on Ubuntu `sudo apt install freenect` and its udev rules, so `sudo`), its own power and USB adapter, and a small bridge on the brain that sends its depth to the page (or finds the hand there). Its depth would make toward/away exact. The lab has the power and USB adapter.
- **What:** drive the arm with your bare hand in front of an ordinary webcam: no headset. The page (or the brain) finds the hand's joints in each camera image and sends them through the same path as the Quest's hands: wrist = where the gripper goes, a pinch = the clutch or the gripper.
- **Why:** anyone can try it at a desk; no Quest to charge, set up or put on; a fallback when the Quest is out.
- **How (as built):** Google's MediaPipe hand landmarker (Apache-2.0) runs in the browser, offline, on the webcam, producing the same `xr_input` hand messages (`source: "webcam"`).
- **Watch out:** one webcam sees left/right/up/down well but **depth (toward/away) only roughly** (from the hand's size in the picture), so forward/back will feel worse than the Quest; a second camera from the side, or the Kinect's depth camera, could fix that. Not the arms' cameras (they look at the table, and one program per camera): use the lab's spare webcam or a laptop's. Same dead-man rule: hand out of view = freeze. The browser gives the camera only to a secure page, so the webcam page runs on the brain's own computer (`localhost`) until the secure address exists.
- **Plugs into:** inputs slot (a new input page, same clutch mapping); cameras/vision.

### Past conversations (more than "bring back the last one")
- **What:** a list of recent conversations on the hub (or per person, once the hub knows who's there), to reopen one and continue: e.g. a drafted prompt from yesterday, or picking up after lunch.
- **Built so far (2026-11-10, quick version):** the last conversation is kept for `chat_keep_minutes` and can be brought back after an accidental reset or a restart (`docs/dev/chat.md` → "Kept for a while").
- **Watch out:** a public screen; anyone can tap. Past conversations probably need a private screen (venue not `public`) or a sign-in, and a clear way to delete them.
- **Plugs into:** the conversation manager (`lab_os.ai.history`), the hub's History page.

## Recent ideas (2026-11-09)

### lab-os at home, or in someone else's place
- **What:** the builder runs lab-os at home with their own devices and screens; other people could do the same with theirs.
- **In the focus already:** rule 9 (nothing place-specific in code; another place = another config folder outside the repo, `--config`) and one brain per network (step 8).
- **Later:** a short "set up your own place" guide (copy the example config, name your devices, your own `.env` keys, an optional domain or just `localhost`); example configs for a home (one screen, a fake arm or one robot) and a lab.
- **Watch out:** the lab's hard rules (the green arm) stay in the lab's config, and the lab's domain name is updated only by the lab's brain.
- **Plugs into:** config/venues; the brain program; docs.

### Sending more than a module to another screen
- **Opening a module on another screen is in the focus** (`docs/archive/focus-2026-12-04-hub-voice-ai-demo.md` step 8).
- **What stays here:** sending other things to a screen: a chat answer, a picture from a camera, the other project's poster; and later the Quest as a target.
- **Plugs into:** outputs/clients; the screens list from step 8; casting in `docs/plan/use-cases.md` (the visit, another project borrows a screen).

### Screens without browser bars ("kiosk clients")
- **What:** any lab screen (32" monitor, Pi touchscreens, the Newline) shows the hub, or any other web app, full screen, with no tabs or address bar, and starts by itself.
- **How, simplest first:**
  1. **Full screen from the page itself:** the hub's ignition press switches to full screen (in the current focus). Works in any browser, Newline's included, but Esc or a reload leaves it.
  2. **Kiosk mode:** Chrome/Chromium/Edge started with `--kiosk <address>` show only the page, start at boot, and can't be left by accident. The standard setup for Raspberry Pi screens; works on the lab desktops (Linux, Windows).
  3. **Install as an app:** the hub can declare itself an installable web app ("PWA"); Chrome/Edge/Android then offer "Install", and it opens in its own window without browser bars. Needs `localhost` or HTTPS (the certificate question again for other screens).
- **The Newline (TT-7523QCA+, a Q+ Pro: Android 15 with the Google Play Store).** Its Chrome has **no full-screen button** (builder, 2026-11-09). Options, quickest first:
  0. **The lab-os hub does this itself** (the hub's one tap). The same trick suits other projects.
  1. **The page asks for full screen itself:** a "tap to start" layer that calls `document.documentElement.requestFullscreen()` on the first tap (Android Chrome allows it after a tap; works over plain `http` too). Needs a small change to that project's page; a reload or the Back gesture leaves full screen, so the tap layer comes back.
  2. **Install the page as an app (PWA)** with a web app manifest saying `"display": "fullscreen"`: Chrome's menu → "Install app" / "Add to home screen", then it opens from its icon with no bars. Needs HTTPS (for the lab-os hub: `hub.indwesailab.com`, deferred 2026-11-10, focus step 7; a plain `http://` LAN address won't install; workaround: `chrome://flags` → "Insecure origins treated as secure", if the Newline allows flags) and Chrome's install rules (a manifest with name + icons; older Chrome versions also want a small service worker).
  3. **A kiosk browser app from the Play Store** (e.g. Fully Kiosk Browser: full screen, starts at boot, locks to one address; check its license terms): no change to the page. Only if the Newline lets us install apps.
  4. **A small computer on its HDMI + USB touch** (spare Pi 5 or ThinkCentre) with Chromium `--kiosk` (2 above): always works, same recipe as the Pi screens; the long-term choice for the hub.
  - Test 1 and 2 today on any **Android phone** with Chrome (it behaves like the Newline's); try 3 at the Newline.
- **Newline Signage Pro** (corrected 2026-11-09): installed on the Newline but needs registering; Newline names only the Q Pro and STV+ as "fully integrated", and resellers sell a license (~$99 per display per year; a free year comes with Newline's media-player box), so maybe not free. Its listed content is images, videos, text, weather, QR codes and live feeds: **no mention of web pages or touch**. The builder checks at the lab: does registering ask for a license, can it show a URL full screen, does touch work. Good for watch-only screens if so; the interactive hub uses 1–4.
- **For other projects too:** a written "kiosk screen" recipe (any address, full screen, starts at boot) helps every lab project. Later the hub could choose what each screen shows (focus step 8; "Sending more than a module to another screen" above).
- **Plugs into:** outputs/clients; the touchscreens idea; `docs/` recipe (like `docs/archive/guides-2026-11-25/network-setup-checklist.md`).

## Recent ideas (2026-11-08)
"Device card", "hive" and "locked" are the hub's devices panel as defined in `docs/design/DESIGN.md`.

### GPU-busy indicator on the hub
- **What:** the hub shows when the shared GPU is in use, and by what (e.g. "GPU: training (SmolVLA) · 10.8 of 12 GB"), so nobody starts a local model during a recording or training run.
- **Why:** the lab desktop's GPU is shared with the SO-101 training (`docs/dev/chat.md` already warns about it); a visible sign beats remembering.
- **How (read-only):** `nvidia-smi` lists GPU memory use and which programs use it (Linux and Windows). Later, the model router can refuse or warn before starting a local model while the GPU is busy.
- **Plugs into:** status strip or the desktop's device card; model router (local setups).

### Teleop delay graph
- **What:** a small live graph of the Quest-to-arm delay over the last minute, in the teleop module (and the monitor page).
- **Why:** shows whether lag comes from the network, the brain or the arm; makes speed tuning measurable ("feel" is on hold: "On hold" → "Speed and feel" above).
- **Watch out:** the Quest and the brain have different clocks, so measure with a round trip (the brain echoes a timestamp back) rather than comparing clocks. "Reached the arm" can mean *command sent* (easy) or *arm got there* (needs position read-back; slower, arm-specific). Start with command sent; label which one the graph shows.
- **Plugs into:** teleop module + monitor; the troubleshooting suite (network delay).

### Battery and diagnostics in the device cards
- **What:** each device card shows what that device can actually report: battery, temperatures, voltage, servo load, signal strength, under-voltage warnings. Nothing shown that the device can't measure (no fake "100%").
- **Why:** low batteries and hot servos are the usual silent failures.
- **Source list:** "Hidden sensor data the hardware already has" (below) says what each device offers.
- **Plugs into:** each device plug-in declares its readings; the device card shows them; the troubleshooting suite logs them.
- **Since quick job 135:** the Diagnostics page shows these readings for each device (the arms' motors, the cameras' picture rate, the Raspbot's power, temperature and Wi-Fi). The device cards do not show them yet.

### "Find me" button
- **What:** in a device's card (tap it in the hive), "Find me" makes the real device show itself, depending on what it can do: a Pi blinks its LED, a Raspbot beeps, a Pi with a touchscreen shows its sticker number big on screen, the Quest plays a sound.
- **Why:** with ~10 identical Pis, finding "Pi 7" on the shelf is a real chore.
- **Rules:** each device declares which "find me" actions it supports; robot **motion** (e.g. an arm wiggle) is not a find-me action (safety rules). Needs the device connected to the brain (router). Blinking a Pi's LED may need a one-time permission setup on the Pi.
- **Later, location:** GPS doesn't work indoors. Inside, a rough location could come from which Wi-Fi access point a device is near; GPS only for outdoor/cellular robots (the "cellular robots" idea).
- **Plugs into:** device plug-ins (an optional "identify" action); device card.

### AR labels in the Quest
- **What:** in the headset, look at any device and its name + status float above it.
- **Why:** visually cool (the builder: "somewhat useless but visually cool").
- **Methods, simplest first:**
  1. **Place labels by hand once:** point the controller at a device, pick its name; the Quest remembers the spot (WebXR anchors). No camera needed. Moving a device means re-placing its label.
  2. **QR codes / AprilTags** (square printed markers made for robots, readable from far): automatic, but the Quest's browser may not give web pages access to the camera images; to check (native apps can use Meta's camera access).
  3. **Recognizing devices by sight** (computer vision): hardest; identical Pis look the same anyway.
- **Not found earlier in the docs.** Related: "Quest vision Q&A" (below), and lining the 3D arm up with the real one by hand (built 2026-11-10, `docs/guides/quest-setup.md`), the same idea for one device.
- **Plugs into:** Quest client + devices (status) + cameras/vision (methods 2–3).

### LLMs/VLMs driving the green SO-101s
- **In the focus since 2026-11-12:** the green arms become drivable in lab-os (step 11). What stays here: comparing general AI models that see and reason (LLMs/VLMs, the "look, then reach" route) with the trained VLA (SmolVLA, first round done 2026-11) on the same tasks, through the call logs.
- **Also to try:** **Physical Intelligence's API** (their π robot models; waitlist opened 2026-11, the builder heard), Gemini Robotics-ER 2, and more VLA training rounds.
- **Plugs into:** robots slot (SO-101 driver exists for so101-white); cameras/vision; AI models; the projects module (the device moves from "locked" to shared).

## Recent ideas (2026-10-30)

### Assistant pictures beyond the plain circle
- **What:** more picture styles per persona, plugged in as decorative renderers of the assistant's state (`docs/plan/log.md` → "How it fits together"):
  - **Orbs inspired by other assistants** (e.g. the feel of ChatGPT's voice-mode orb for a GPT persona, a Claude-feel one for a Claude persona). Our own designs, **no logos or brand assets**. A persona's look should match the model really behind it.
  - **A 3D character in VRM format** (open format; the `three-vrm` library runs on the three.js we already vendor): blinking, breathing, mouth moving with the voice.
- **Not Live2D** (the Neuro-sama look): its runtime isn't open source (license to check before vendoring), it needs a paid/licensed character model, and nobody here knows it. VRM gives a similar result with open tools.
- **Plugs into:** persona `picture:` field; quality levels (characters drop to the plain circle at `minimal`).

## Recent ideas (2026-10-28)

### Hidden sensor data the hardware already has
- **What:** most of our devices measure more than we use, like a Mac's lid-angle sensor. Read it in health checks, the startup status and the HUD. Candidates (**? = to verify on our exact hardware**):
  - **SO-101 servos (Feetech STS3215):** besides position, each reports **load (rough force), temperature, voltage**, speed and a "moving" flag. Uses: **grasp detection** (gripper stalls with load = it's holding something), "someone pushed me" / collision detection, rough "how heavy is it?", overheating warnings before a servo cuts out.
  - **xArm 1S:** battery voltage from the controller (?); per-servo temperature/voltage (?).
  - **Raspberry Pi:** CPU temperature, and an **under-voltage flag** (`vcgencmd get_throttled`): an indirect **low-battery warning** for the Raspbot even if its battery can't be read directly. Raspbot sensors: ultrasonic distance, line-following sensors (?).
  - **Jetson:** live power draw in watts and temperatures (`tegrastats`).
  - **Quest:** battery, **headset on/off your head** (the browser reports when the session is hidden; dead-man input already), 25 tracked joints per hand, floor height.
  - **Cameras:** auto-exposure/brightness → **room light level**, which predicts whether hand tracking will work (it needs reasonable light).
  - **Microphones:** background noise level (fans) → whether voice will work.
  - **Every networked device:** Wi-Fi signal strength and delay → connection-quality warnings before things drop.
  - **Phones (Android Chrome):** compass, motion sensors, sometimes light sensor.
- **Why:** cheap "wow" facts plus real early warnings (low battery, hot servo, too dark for hand tracking), right where the troubleshooting suite needs them.
- **Plugs into:** each device plug-in declares what extra readings it offers; the troubleshooting suite, startup status and HUD read them. Safety: reading sensors is fine; anything that powers or moves stays under the safety rules.

### Startup sequence ("systems coming online")
- **In the focus now (2026-10-30):** the startup *animation* itself (designed; built in the hub at `/` (`docs/archive/focus-2026-12-04-hub-voice-ai-demo.md` step 10), with only real brain-side checks). **What stays here:** devices lighting up as they report in (needs the roll call → router) and the power-up walk.
- **What:** after a trigger (wake word, card, button, Quest, touchscreen…), the brain wakes the screens and plays a short sequence where **each device lights up as it actually reports in**. The animation *is* the roll call, with a sound per device, and it ends with a greeting + one-line summary. Starts on the device that triggered it (Quest, touchscreen, desktop); other screens join.
- **Why:** cool to watch *and* useful: you see at a glance what's up; results feed the troubleshooting suite's report files.
- **Reality (2026-10-28):** the first person arrives to a closed, empty lab; every robot is off and needs a physical switch (SO-101s: no switch, wall power). So nothing but the brain, router, screens (and cameras) is on at startup.
- **Default (decision 2026-10-28): robots are optional.** Startup assumes no robots are on; often the builder just wants to code or ask something. Startup covers the brain, screens and anything always-on. When someone switches a robot on, its status **flickers on** in the main system (with its chime), whenever that happens.
- **Optional "power-up walk" (demo mode).** For demos: startup shows the devices for that demo dim, with what to do ("xarm1: flip the switch on the base"). As you walk around switching things on, each one lights up with its chime the moment it really answers, like a cockpit pre-flight. The manual chore becomes the show, and when you're done you know everything works. Devices you don't need today can be skipped. Fast: the brain part takes seconds; the rest goes as fast as you flip switches.
- **Battery levels:** the xArm controller's protocol reportedly has a battery-voltage command (verify in our driver). Raspbot: probably none ("The Raspbot's board extras", 2026-11-26). A Pi can't measure a battery by itself, but Yahboom's expansion board might; check its docs before giving up.
- **Sound:** cosmetic, to add life (JARVIS feel). On while someone works in the lab, off otherwise (follows the on/off triggers); volume/mute in the sound pack.
- **Rules:** "only claim what's real": nothing lights up unless it really answered. An arm "nodding awake" would be great for visitors, but it's robot motion: only under the safety rules, opt-in, workspace clear, never unattended.
- **Plugs into:** triggers slot → roll call / health checks → theme + sound packs + decorative layer.

### Smart plugs to power devices on/off (downgraded 2026-10-28)
- **What:** network-controlled power plugs for things on wall power.
- **Reality:** almost everything here is battery-powered with a physical switch, so smart plugs can't turn it on. Only useful for the SO-101 power supplies (and later Pis/Jetsons on wall power). Low priority.
- **Watch out:** cut a Pi/Jetson's power only after a proper shutdown (SD card corruption); powering an arm counts as robot motion (safety rules); needs the lab network + professor's OK; plugs must work without a cloud app (offline rule).

---

## Recent ideas (2026-10-27)

### Voice beyond push-to-talk
- **Built (focus step 7, 2026-11-12):** push-to-talk, dictation and the wake word through the speech-to-text → chat → text-to-speech pipeline (`docs/archive/guides-2026-11-25/voice.md`). The routes and prices compared on 2026-11-10 (OpenAI, Gemini, local, realtime): `docs/archive/focus-2026-11-13-hub-voice-ai.md` → "Step 7, concretely".
- **What stays here:** a realtime service for demos (faster, handles interruptions); the local pipeline for no internet is now "Offline lite mode: local hearing" above; tool calls from the voice model through our tools + safety layer; venues need internet for cloud voices.
- **Other triggers later:** a big USB button, or an IR remote (like the builder's Raspbot voice project).
- **Plugs into:** triggers slot, conversation manager, model router.

### Google Glass (Explorer Edition) as a display + camera
- **What:** custom app on the lab's Google Glass Explorer Edition: a tiny heads-up status display, and maybe its camera as a first-person view.
- **Why:** a "JARVIS glasses" moment; a hands-free status display while working at a robot.
- **Plugs into:** outputs/clients (display) + cameras/vision (first-person camera, like "Quest vision Q&A").
- **Honest caveats:** 2013 hardware, long discontinued, runs a very old Android (4.4). Apps are built with old tools, and the battery is likely worn. Camera privacy is still deferred (log). Much later.
- **Status (2026-10-27):** it boots; built-in voice commands (e.g. take a picture) work. No use picked yet ("I just want to use it for something").
- **Candidate uses (pick one later):** (1) teleop status HUD (FOLLOWING / FROZEN / gripper %) while driving the arm with a phone or leader arm; (2) "what am I looking at?": a photo from the Glass → the assistant answers on its display; (3) alerts from the troubleshooting suite.
- **Next check (cheap, when curious):** which firmware is it on, and can a computer install apps on it over USB?

### Teleop from a phone
- **What:** a phone as a teleop input. Either (a) a touch page with sliders/joystick + STOP, or (b) the phone itself as a 3D "controller" (Android Chrome supports WebXR AR, which tracks the phone's position and tilt in space; iPhones' browser doesn't).
- **Why:** anyone can try it without a headset; a fallback if the Quest is unavailable; another entry for "Ways to teach a robot".
- **Plugs into:** inputs slot (a new input plug-in, same pipeline + clutch + dead-man). Includes the earlier "visitors' phones as remotes" (interact without the headset).
- **For whom (2026-10-27):** everyone: the builder, lab members and visitors.
- **Gyro control (builder's main idea, 2026-10-27):** the phone's motion sensors (gyro + accelerometer, read by the browser's device-orientation feature) give its **tilt/rotation**, not its position in space. So pure gyro control means: tilt → wrist rotation (the glove's "tilt-for-rotation", which worked well), and/or tilt as a joystick (tilt forward = arm moves forward, at a speed set by the angle; relative, so no snapping). Real 3D **position** needs camera-based tracking (WebXR AR on Android Chrome). Both behind a clutch button on screen. iPhones ask the user for motion-sensor permission, and either way the page needs `localhost`/HTTPS.
- **Watch out:** WebXR needs `localhost` or HTTPS. Over USB that's easy with an Android phone (`adb reverse`, as with the Quest). Over Wi-Fi it needs a certificate. Phone tracking is less steady than Quest controllers.

---

## Recent ideas (2026-10-24)

### Clap to activate / deactivate
- **What:** a double clap turns the system on or off.
- **Why:** fun to show off. Usually kept **off** (loud noises could set it off), switched on occasionally.
- **Plugs into:** Triggers slot (one trigger plug-in, off by default, switchable per venue profile).

### "Log out" (and similar phrases) to deactivate
- **What:** spoken phrases that put the system to sleep or log out.
- **Why:** a natural way to end a session, matching the wake word for starting one.
- **Plugs into:** Triggers slot (phrase triggers, fed by the voice pipeline).

### Interrupting and queueing in voice conversations
- **What:** I can cut the assistant off mid-sentence; I can give several requests in a row and have them handled in order.
- **Why:** real conversations aren't strict turn-taking; waiting for long answers is annoying.
- **Plugs into:** Conversation manager (one component owns interrupt / queue / turn-taking).

### Coding agent ("ask for a feature, it gets built")
- **2026-12-08:** robot tasks with Claude Code became #711. Still an idea here: the same way for coding requests ("send to harness"), and Codex beside Claude Code.
- **Direction decided 2026-10-30** (`docs/plan/log.md` → "AI-assisted development"): an agent that works like Claude Code, paid by the lab's API account (no personal subscription for the coding agent; robot tasks use the login of the brain's computer since #711); ask "add the touchscreen page from docs/plan/ideas.md" and it builds it **on its own branch** (`agent/<task>`) → tests → PR → the builder approves. Never modifies the running system. Same path for system updates. The read-only first half (project helper) is in the current focus.
- **Candidates (2026-10-30: keys are OpenAI's; Anthropic out of credits):** OpenAI's Codex (open-source coding agent, OpenAI API key; to verify), or the Claude Agent SDK (Claude Code's engine with an API key) if Anthropic credits are refilled. Reference: https://github.com/ehteshambuildagents/jarvis (runs it headless; tools default-deny); it reuses a personal subscription login, which we won't do for the coding agent.
- **Open questions:** cost per task vs. the budget (coding tasks cost far more than chat); which tools it gets (default-deny); how it reports progress in the hub.
- **Plugs into:** agent harness slot (slow path) + the normal git / CI / tag workflow; robot motion only through our safety layer.

---

## Earlier ideas (moved here 2026-10-24 from docs/plan/log.md and docs/plan/current-focus.md)

### Triggers & sign-in
| Idea | Why | Plugs into |
|---|---|---|
| Light-sensor ignition (room lights on → wake) | — | Triggers |
| Kinect gestures | — | Triggers, inputs |
| Student ID sign-in (stored hashed) | Know who's using the system. | Sign-in |
| Face recognition (opt-in only) | Hands-free sign-in / greeting. | Sign-in, cameras/vision |

### Voice, personas, agents
| Idea | Why | Plugs into |
|---|---|---|
| Program-by-voice / agent onboarding | — | Agent harness |
| Local models: beyond the `local` chat setup (`docs/dev/chat.md`) (e.g. which model fits 12 GB, local voice) | Offline lite mode; no per-use cost; privacy. | AI models (router) |

### Screens, phones, headset
| Idea | Why | Plugs into |
|---|---|---|
| Quest-only mode | — | Quest client |
| Quest launch → HUD (launch animation into the HUD) | — | Quest client, theme/decorative layer |
| Quest vision Q&A ("what am I looking at?") | Ask about whatever the headset sees. | Cameras/vision, AI models |

### Teleop & robots
| Idea | Why | Plugs into |
|---|---|---|
| Fix the Hiwonder glove: (A) re-flash if its firmware source exists, or (B) glove → computer → arm with the teleop logic | Only if fun or useful (low priority). | Inputs (glove plug-in) |
| "Ways to teach a robot" demo (teleop, leader arm, glove, look-then-reach side by side) | Strong pitch / teaching story. | Teleop + demo |
| Robot testing harness (not tied to the research paper for now) | Repeatable robot tests. | Tools |
| ROS 2 bridge (now issue #478, after #477) | — | Robots |
| Air:bit drones module (much later; drones stay out of AI/voice/visitor control) | — | Robots (bridged via micro:bit radio) |

### Uses, reach, events
| Idea | Why | Plugs into |
|---|---|---|
| Shared lab memory | — | Tools, AI models |
| Teaching use | Use the system in classes / demos. | — |
| Recruiting demo (portable) | Visitor routes may not pass the lab. | Portable kit, teleop |
| Remote check-ins | — | Remote access |
| Full lab in a bag | — | Portability |
| Live link to the lab (from a venue) | Show lab-only devices while traveling. | Remote access, network |
| Remote GUI from home (via a private overlay network; ask IT first) | Use the system's GUI off-site. | Remote access, GUI |
| Cellular robots (a phone hotspot first: "Drive the Raspbot across campus", 2026-12-01) | Robots across campus without the lab network. | Network/connection |
| Escape room (dropped 2026-10-15, still parked) | — | — |
