# 16. Rethink the existing backlog (round 2, 2026-12-15)

**Marks.** `verified` = I opened the page, the official docs or the GitHub API on 2026-12-15. `unverified` = a search summary only. Code facts come from `origin/main` (fetched 2026-12-15; `docs/plan/ideas.md` there is the same as on the local `main`).

I read every `###` entry of `docs/plan/ideas.md`, the "On hold" part, the "Earlier ideas" tables and "Far future". For each entry I checked `FEATURES.md` and the code. I did not repeat round 1 (`research/01-existing-work.md`) or the round-2 reports 11–14, unless I add something big.

---

## 1. Top changes

1. **"Gemini 4 Hydrogen …" has wrong facts.** Hydrogen is a general model. Gemini Robotics-ER 2 still exists, it is **free** on the Gemini API key that lab-os has, and it now has a **live streaming version with camera, sound and function calls**. Build the decided "look, then reach" plan with it.
2. **"Hybrid 3D lab digital twin": let the Quest 3 measure the room.** WebXR gives the room's tables and walls as labeled, metric boxes. The arm is already lined up in the same frame. This replaces the hand-written box list and the alignment step.
3. **"Coding agent": run it on GitHub, not on the brain.** The hub files an issue. Claude Code's or Codex's GitHub Action builds the pull request on GitHub's computer. The lab desktop stays free for the robots.
4. **About 20 entries are done, half done or out of date** (section 3). The largest: the roll call, the troubleshooting suite, the hub's chat moving the arm, kiosk screens, the ROS 2 bridge, prompt caching.
5. **Twelve groups of entries say the same thing twice or more** (section 4). Merge them to make the backlog about 25 % shorter.

---

## 2. Better approaches

### Gemini 4 Hydrogen and Google's Antigravity robotics plugin (probably not)

**What it says now.** Hydrogen is Google's robotics model, it "replaces Gemini Robotics ER 2", and it needs a paid Google plan. So: probably not.

**What is true now.**
- **Hydrogen is not a robotics model.** Google's pricing page describes `gemini-4-hydrogen` as a model for "everyday coding and agentic workflows". `verified`: https://aistudio.google.com/docs/pricing
- **Gemini Robotics-ER 2 was not replaced.** The same page lists `gemini-robotics-er-2-preview` and `gemini-robotics-er-2-streaming-preview`. **Input and output are "Free of charge" on the free tier** for both. Paid: $1 / $5 per 1M tokens until 2026-12-31, then $2 / $10. `verified` (same page). Only ER 1.6 was shut down (2026-08-31). `verified`: https://aistudio.google.com/docs/robotics-overview
- **ER 2 does what lab-os needs for "look, then reach".** It points at objects (JSON `point` + `label`, [y, x] from 0 to 1000), boxes, trajectories, progress and moments in video, and it calls your robot functions. `verified` (robotics overview). Google's post (2026-07-30): progress classification 57.4 %, moment finding 91.3 %. `verified`: https://blog.google/innovation-and-ai/models-and-research/google-deepmind/gemini-robotics-er-2/
- **The streaming version is new.** It runs on the Gemini Live API: a WebSocket session that takes audio (16-bit PCM, 16 kHz), camera frames (at most 1 per second) and text, and calls declared robot functions. Physical actions must be "BLOCKING", so the model waits until the robot finishes. A new prompt during a turn cancels the model's tool calls (barge-in). `verified`: https://aistudio.google.com/docs/robotics-streaming

**Why this matters for lab-os.** "Look, then reach" with Gemini Robotics-ER 2 was the decided second act (log, 2026-10-23; `docs/archive/focus-2026-10-teleop-demo.md`). It was never built: `find_object` uses YOLOE with a fixed word list (`config/labels.yaml`). lab-os has every other part already:
- the free `GEMINI_API_KEY` (the `backup` setup in `config/models.yaml`);
- a Gemini Live WebSocket client (`src/lab_os/ai/speech.py`, `GEMINI_LIVE_PATH`, used for hearing);
- the same 16 kHz audio from every page (`voice-worklet.js`);
- `table_point` (a picture point to a table point), `pick_at`, `place_at` and STOP behind the safety layer (`src/lab_os/tools/`).

**The better approach (1 to 2 sessions).** Add one tool, `point_at(description, camera)`. It sends one camera picture to `gemini-robotics-er-2-preview` and gets points back. `table_point` turns each point into a table place. Then `pick_at` works for "the brick under the blue one" or "the cup nearest the edge", which a word list cannot do. The AI task models (Sol, Claude Code) call it like `find_object`.

**The crazy version (3 to 5 sessions).** A live "eyes and ears" session for one arm. The page streams the room's voice and the stand camera (1 frame a second) into `gemini-robotics-er-2-streaming-preview`. The session's functions are lab-os's own move tools, marked BLOCKING, so every move still goes through STOP, the soft limits, the floor and one controller at a time. A person says "put the red ones in the bowl" and talks to it while it works. "Wait" is a barge-in that cancels the model's next tool call, and the brain's own STOP stays the hard stop. It costs $0 on the free tier. This is a cloud robot brain with live video, not a chat model that asks for one picture at a time.

**Why it is clearly better.** The entry rejects a model that is free and that the lab already chose. Pointing by meaning closes the gap between YOLOE's fixed words and what visitors ask. The streaming session fits lab-os's audio and Gemini Live code, so it is small work for a large change.

**Cost.** $0 (free tier). The entry's other part (Google's Antigravity plugin) stays "no", for round 1's reason: its own motion code and `calibrate.py`.

**Risks.** Free-tier data "is used to improve Google's products": camera pictures of people go to Google. Use the paid tier, or point the camera only at the table, when visitors are there. "Preview" models can change or stop. The free tier has rate limits (not checked). One frame a second is too slow to react to a hand: the arm's own limits and STOP stay in charge.

**First experiment (one day or less).** Take 20 stand-camera pictures of Duplo bricks from `logs/ai-tools/`. Ask ER 2 for the points of 5 descriptions on each. Compare the points with YOLOE's boxes and with a hand mark. Measure the error in cm after `table_point`.

**Label.** `Better approach to: "Gemini 4 Hydrogen and Google's Antigravity robotics plugin" and "LLMs/VLMs driving the green SO-101s" ("Also to try: Gemini Robotics-ER 2")`.

---

### Hybrid 3D lab digital twin and live front-only 3D perception

**What it says now.** Step 1: scan the lab with a phone video, train a 3D Gaussian splat, and write "a simple YAML list of static collision boxes" for walls, tables and desks by hand. Step 4: AprilTags for the room frame.

**The better approach.** Let the Quest 3 measure the room. The Quest already knows the room from Space Setup. A WebXR page that asks for `plane-detection` and `mesh-detection` gets the room's planes and meshes. Each object mesh has a `semanticLabel` (for example table, chair, wall) and a bounding box in meters.
- Meta's guide for the Quest: bounded meshes "carry a `semanticLabel`", with `min`, `max` and `dimensions`; room scanning must be done first on Horizon OS. `verified`: https://developers.meta.com/horizon/documentation/web/iwsdk-guide-scene-understanding/
- Meta's WebXR mixed-reality page: request `plane-detection` in an `immersive-ar` session; desks and couches come as planes; `initiateRoomCapture` starts Space Setup; 8 persistent anchors per site. `verified`: https://developers.meta.com/horizon/documentation/web/webxr-mixed-reality/
- Meta's Immersive Web SDK reads plain WebXR `frame.detectedMeshes` and `mesh.semanticLabel` (`packages/core/src/scene-understanding/scene-understanding-system.ts`). So lab-os's own three.js page can do the same with no new library. `verified`: https://github.com/meta/immersive-web-sdk (MIT, 364 stars, push 2026-12-09).

**How it uses what lab-os has.** Arm Control and the VR hub already open WebXR sessions (`src/lab_os/teleop/web/xr.js`, `src/lab_os/hub/web/xr-hub.js`; today with `local-floor` and `hand-tracking` only). A person already lines up the 3D arm on the real arm in the headset. **So the table boxes and the arm's base are in one frame, in meters, at no extra cost.** The page sends the boxes to the brain in the arm-base frame. The brain keeps them in `config/local/` and gives them to `lab_scene_graph()` (step 4) and to the twin (step 2).

**Why it is clearly better.**
- **No hand work:** the boxes come from the headset, with labels, in meters.
- **No alignment problem:** a phone splat has no metric scale and no link to the arm's frame. The entry does not say how to align the scan with the arm. The Quest gives both at once.
- **It checks itself:** the scanned table height can check the arm's floor (`min_z_cm` in `config/venues/lab.yaml`) and the stand camera's table map.
- The photoreal splat (steps 1–2) stays, but only for remote visitors. A Quest can also record the splat's input: OpenQuestCapture records Quest 3 camera and pose data for 3DGS training (MIT, 224 stars, last push 2025-12-19, `verified` GitHub API). Then the splat is in the same frame too. Meta's own Hyperscape Capture cannot export files (`unverified`: https://radiancefields.com/platforms/meta), so it is not a fit.

**Crazy version.** One walk with a Quest gives the whole lab twin: the labeled boxes, the splat and the arm, all in one frame. Then the Raspbot's AprilTag position, the arm's live joints and YOLOE's objects go into the same frame. An AI task asks `lab_scene_graph()` "is the path from the door to the arm's table clear?", and a remote visitor in VR walks into the real lab and sees the arm move live.

**Cost.** $0. 2 sessions: ask for the two features in the AR session, read the meshes, convert them to the arm-base frame, save and show them. Step 2 (the splat viewer) stays as written.

**Risks.** Mesh detection in the Quest Browser is experimental (search summaries; the Meta guide says "not all WebXR implementations support all features"). Plane detection is the fallback: rectangles, horizontal or vertical. Space Setup must include the lab's tables. The Quests share one Meta account (`docs/dev/GOTCHAS.md`), so one room scan serves all three if they use one space.

**First experiment (one day or less).** In the Quest, open a test copy of Arm Control's AR session with `optionalFeatures: ["plane-detection", "mesh-detection"]`. Log each mesh's label and box. Draw the table box. Check its top against the real table (the arm is lined up) with a ruler.

**Label.** `Better approach to: "Hybrid 3D lab digital twin and live front-only 3D perception"` (steps 1 and 4).

---

### Coding agent ("ask for a feature, it gets built")

**What it says now.** A coding agent runs **on the brain** with the lab's API key ("send to harness", log 2026-10-30). It works on a branch, runs the tests and opens a pull request. Still an idea: coding requests, and Codex beside Claude Code.

**The better approach.** The hub's assistant only **files a GitHub issue**. The coding agent runs on **GitHub's computer**, not on the brain:
- **Claude Code GitHub Action** (`anthropics/claude-code-action@v1`): "turn issues into pull requests". `@claude` in an issue starts it, or a `prompt` input runs it on any GitHub event (for example a label). It runs on GitHub-hosted runners. It takes an API key or a Claude subscription token (`CLAUDE_CODE_OAUTH_TOKEN`). Only users with write access can start it. It reads `CLAUDE.md`, so it follows `AGENTS.md`. `verified`: https://code.claude.com/docs/en/github-actions
- **Codex GitHub Action** (`openai/codex-action@v1`, Apache-2.0, 1,329 stars, push 2026-12-07): runs Codex in a workflow with an `OPENAI_API_KEY`, which is the lab's key. `verified`: GitHub API and README.

**How it uses what lab-os has.** The assistant already reads the docs and the git history and "writes prompts for Claude Code or Codex (Copy button)" (`FEATURES.md`). Replace Copy with **File as issue**: the brain calls GitHub's API with a fine-grained token that can only create issues. The issue gets the label `backlog` (lane sessions skip it, `AGENTS.md`). The builder reads it and adds `agent` (or a lane label). Only then the Action runs, because only users with write access can start it. CI already runs the tests on GitHub (`.github/workflows/ci.yml`). Lane sessions and the merge rules stay as they are.

**Why it is clearly better.**
- **The lab desktop stays free.** On 2026-12-08 the builder stopped all test runs, because "the tests overloaded the lab desktop while the brain drove robots" (`AGENTS.md`). A coding agent on the brain does the same work, and more.
- **No harness code in lab-os.** No process manager, sandbox, branch cleanup or progress page. GitHub shows the progress on the issue.
- **It uses the jobs system that exists.** Since 2026-12-01 the jobs are GitHub issues with lane labels. A request from the hub becomes one more issue, and the builder keeps the one check before work starts.
- **Both models, one design.** Claude with a token or Codex with the lab's OpenAI key, as the log wants ("no personal subscription for the coding agent").

**Crazy version.** Someone at the Newline says "make the Raspbot page show the battery". The assistant asks one question, files the issue with the right dictionary names ("the Raspbot Control page's …"), and says "I filed issue 812". After the builder adds the label, the Action opens a pull request. The assistant then says on the hub that a pull request for that request waits, with a link. The whole loop happens with no laptop and no load on the brain.

**Cost.** GitHub Actions minutes (free for public repositories; a private repository uses its plan's minutes) plus model tokens. 1 session: the "file an issue" tool and its token setting, the button, and one workflow file. Adding the workflow is a `.github/` change, not `.claude/`, so the normal merge rule applies.

**Risks.** A public screen: anyone in the room can ask, so filing stays behind Full Access or a screen that may drive, and every issue starts as `backlog`. The workflow needs a secret (an API key or a token) in the repository settings: the builder adds it. Who pays: decide between the lab's OpenAI key (Codex) and a Claude token.

**First experiment (one day or less).** Add the Claude or Codex workflow on a test branch of a fork. Open one small issue ("fix a typo in FEATURES.md") with the trigger. Check that a pull request appears and that CI runs on it.

**Label.** `Better approach to: "Coding agent ("ask for a feature, it gets built")"` and the log's "Lab-paid harness in the hub". Round 1 named the same tools (01, "Coding agent") but kept the agent on the brain. The change here is where it runs and how it starts.

---

## 3. Out of date or pointless

One line each. "Done" means `FEATURES.md` or the code shows it.

- **Gemini 4 Hydrogen and Google's Antigravity robotics plugin (probably not):** wrong facts: Hydrogen is a general model, and Robotics-ER 2 is free (section 2; aistudio.google.com/docs/pricing).
- **Voice: an existing framework instead of our own pipeline?:** the 2026-11-22 research is out of date: its baseline `gpt-4o-mini-tts` ends 2027-01-06 (round 1 digest), and #675 Part 1 (the voice comparison, PR #745, 2026-12-15) replaces its recommendation. Round 2 report 11 has the next design.
- **Faster AI arm control (fewer, bigger model calls) → "Prompt caching":** already happens: OpenAI reads repeated prompt parts from its cache, and lab-os counts them (`tokens_cached` in `src/lab_os/ai/chat.py`, `cached_input` prices in `config/models.yaml`). The "async inference" part points at a module that LeRobot 0.7.0 removed (round 1, 01 Top 1).
- **Isaac Teleop as an input to the brain:** the name and the import changed (Isaac Capture; `import isaacteleop` stops in 1.9), and it needs LeRobot 0.7.1 and an online web client (round 1, 01 Top 2).
- **Core plumbing → "Plug-in description":** done (#477); the entry says so. Delete the line.
- **Core plumbing → "Roll call":** mostly done another way: Live devices (quick job 109), `lab-os setup` (quick job 150) and each plug-in's read-only `check()` (#477). Only the report file is left.
- **Core plumbing → "Robots report in":** half done: raspbot1 and the ROS 2 robot (#478) are network robots now. Only a thin "robot node" for USB arms on another computer is left.
- **Troubleshooting suite:** mostly done: Diagnostics (quick job 135), `lab-os setup`, `lab-os logs`, `lab-os usb`. Left: the microphone test and the report files.
- **Startup sequence ("systems coming online"):** the blocker in the entry ("needs the roll call → router") is gone: Live devices gives the live list now, so the power-up walk can be built.
- **Teleop demo: what's left → "Speed and feel (step 7)":** the lab venue is at 0.5 and 1:1 allows 180 °/s (`config/venues/lab.yaml`). Only smoothing and the delay measurement are left.
- **The hub's own chat moving the arm:** done another way: Full Access (⚙ → Assistant: every tool, the move tools too), the spoken AI task (#659) and "with Claude Code, …" (#711).
- **LLMs/VLMs driving the green SO-101s:** the model comparison exists (#707: the Task panel lists and compares Sol, Astra, Claude Code and more). Left: new models (Robotics-ER 2 above; FLUX 3 Action, round 1).
- **Screens without browser bars ("kiosk clients"):** mostly done: a web app manifest (`hub/server.py`, `design.html`, `remote.html`, `xr.html`), the full screen button, the "Start lab-os" icon and the Newline's home-screen icon. Left: the Pi kiosk recipe (FullPageOS, round 1).
- **lab-os at home, or in someone else's place:** done except the guide (`--config`, `docs/dev/places.md`), and the paused-guides rule blocks the guide.
- **Quest-only mode** and **Quest launch → HUD** (table): done: the hub in VR (`/xr`) plays the startup around you, then shows the hub.
- **ROS 2 bridge (now issue #478, after #477)** (table): done (`/ros2`, `FEATURES.md`).
- **Robot testing harness** (table): half done another way: the test mode (`--simulate`, #563), the Simulation page (#564) and the IWER headset emulator in the tests.
- **Local models** (table): the `local` setup exists (`qwen3:4b`, `config/models.yaml`). The rest is in "Voice beyond push-to-talk" and report 11's local duplex core.
- **One AI budget for every brain:** needs no code now: a hard spend limit on one OpenAI project for all brains (round 1, 01 Top 12).
- **Our own recording and training page (instead of LeLab):** check the new LeLab first; it now shows every camera (round 1, 01 Top 3).
- **Coding agent:** "Anthropic out of credits" (2026-10-30) is old: #711 runs Claude Code with the brain computer's login. The "agent on the brain" direction: see section 2.
- **Smart plugs to power devices on/off:** pointless: the entry says almost nothing here can be switched by a plug, and powering an arm counts as motion.
- **Google Glass (Explorer Edition) as a display + camera:** pointless: Android 4.4 and no maintained tools (round 1). Glasses that run a web page now exist (Meta Ray-Ban Display web apps, report 12 §3).
- **Escape room** (table): dropped on 2026-10-15. Delete.
- **Air:bit drones module** (table): pointless before May 2027: no maintained code (round 1), and drones stay out of AI, voice and visitor control, so lab-os adds almost nothing.

---

## 4. Covered twice

Merge each group into one entry.

1. **Hand gestures for the hub** + **Hand gestures for the Command Center** + **Kinect gestures** (table). The hub entry already says that the Kinect line is the same idea.
2. **Start the hub with a card** + **Student ID sign-in (stored hashed)** (table).
3. **Coding agent** + **Program-by-voice / agent onboarding** (table).
4. **Interrupting and queueing in voice conversations** + **Voice beyond push-to-talk** ("a realtime service … handles interruptions") + **Voice: an existing framework instead of our own pipeline?**
5. **Voice beyond push-to-talk** (offline lite mode) + **Local models** (table) + **The Raspbot works alone** (Vosk or Whisper on the car).
6. **AI Raspbot navigation … → "Floor-tape virtual boundary"** + **The Raspbot's board extras → "The 4-channel line tracker"**. The drop stop in **Drive the Raspbot across campus** reads the same sensors in the same loop: build the three together.
7. **Demo away from the lab with the brain still in the lab (Tailscale)** + **Drive the Raspbot across campus** + **Cellular robots** + **Live link to the lab** + **Remote GUI from home** + **Remote check-ins** (tables). All are one remote-access plan with Tailscale.
8. **Hidden sensor data the hardware already has** + **Battery and diagnostics in the device cards** + stage 2 of **SO-101 AI/VLA control robustness** (servo load in `arm_status` and `pick_at`).
9. **Past conversations** + **Redo the hub's chat with projects and workspaces** + **Projects module**. The redo entry already names the other two.
10. **Shared lab memory** (table) + stage 4 of **SO-101 AI/VLA control robustness** (a memory folder for each arm). The robot memory (#569) already exists.
11. **AprilTags** in four places: **Hybrid 3D lab digital twin** (step 4), **The Raspbot works alone**, **The Raspbot's board extras** and **AR labels in the Quest** (method 2). One tag layout serves all four.
12. **Jetson Orin Nanos as on-device policy nodes**, stage 5 of **SO-101 AI/VLA control robustness** (Harness VLA on the Jetsons) and the "asynchronous action chunks" in **Faster AI arm control**: one plan for a fast local trained policy.

Related, not duplicates (keep both): **Two arms at once** (teleop) and **The AI drives both arms at the same time** (AI). They need the same shared frame and clearance check: do that work once.

---

## 5. No change

Teleop demo: what's left (except "Speed and feel", section 3) · One safety design: STOP, the speed limits and the permissions (the winter break) · The Raspbot works alone · The Quest as its own device in the Command Center · Redo the hub's chat with projects and workspaces · Drive the Raspbot across campus from the brain · The assistant works in the engineers' programs: scan, model, print · The Starforge core in the hub, with the real 3D models · SO-101 AI/VLA control robustness · AI Raspbot navigation and closed-loop visual servoing · The Raspbot's board extras · Jetson Orin Nanos as on-device policy nodes · The AI drives both arms at the same time · A black hole behind the core (TARS) · For the builder's design review · Room sound and the Newline's picture at once · A flat picture of what the Quest sees · Point and "move there" in the headset (report 12's "Aim and say" has the bigger version) · Hand gestures for the hub · Start the hub with a card · A photo as a 3D scene in the headset · Say before moving (report 12 §5 has the better version) · Two arms at once · Demo away from the lab with the brain still in the lab (Tailscale) · Teleop with a webcam instead of the Quest · Past conversations · Sending more than a module to another screen · GPU-busy indicator on the hub · Teleop delay graph · Battery and diagnostics in the device cards · Projects module · "Find me" button · AR labels in the Quest · Assistant pictures beyond the plain circle · Hidden sensor data the hardware already has · Voice beyond push-to-talk · Teleop from a phone · Clap to activate / deactivate · "Log out" (and similar phrases) to deactivate · Interrupting and queueing in voice conversations (report 11 covers it) · Light-sensor ignition · Face recognition (opt-in only) · Quest vision Q&A · Fix the Hiwonder glove · "Ways to teach a robot" demo · Shared lab memory · Teaching use · Recruiting demo (portable) · Full lab in a bag · Hand gestures for the Command Center

---

## 6. Method

- **Repo read:** all of `docs/plan/ideas.md` (on `main` and `origin/main`); `FEATURES.md` (searched by the words of each entry); `config/models.yaml`, `config/venues/lab.yaml`, `config/devices.yaml`; `src/lab_os/hub/voice.py` (end phrases, room noise arbitration), `src/lab_os/ai/speech.py` (Gemini Live path), `src/lab_os/ai/chat.py` (cached tokens), `src/lab_os/tools/mcp_server.py` (tool list), `src/lab_os/teleop/web/xr.js` and `src/lab_os/hub/web/xr-hub.js` (WebXR features), `src/lab_os/brain_setup.py`, `.github/workflows/`; `docs/plan/log.md` (search: Robotics-ER, AI-assisted development); `docs/plan/current-focus.md` (#675). `git log HEAD..origin/main` for work merged today (#745, #746).
- **Round 1 and 2 read:** `00-morning-digest.md` and `01-existing-work.md` in full; `02`–`07` searched for my candidates; round 2 reports 11–14 (top ideas, headings, report 12 §3–5 in full, searches for overlaps).
- **Web searches (8):** Quest Browser WebXR mesh and plane detection; Hyperscape Capture export; Claude Code GitHub Actions from an issue label; Codex cloud tasks from GitHub; `gemini-4-hydrogen` free tier; `gemini-robotics-er-2-streaming-preview`; Gemini Robotics ER 2 Live API example.
- **Pages opened (verified):** aistudio.google.com/docs/pricing (two parts), /docs/robotics-overview, /docs/models/gemini-robotics-er-2-streaming-preview, /docs/robotics-streaming; blog.google ER 2 post; developers.meta.com WebXR mixed reality and IWSDK scene understanding; code.claude.com/docs/en/github-actions.
- **GitHub API:** `meta/immersive-web-sdk` (code search for `detectedMeshes` and `semanticLabel`, file read), `openai/codex-action` (repo and README), `samuelm2/OpenQuestCapture`.
- **Failed or redirected:** `ai.google.dev` pages redirect to `aistudio.google.com` (opened there). Not checked: the free-tier rate limits for Robotics-ER 2; mesh detection on the lab's own Quests; Hyperscape export (search summaries only).
- Nothing in the repo or on GitHub was changed.
