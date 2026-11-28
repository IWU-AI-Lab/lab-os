# Archived ideas (2026-11-28)

Ideas moved out of `docs/plan/ideas.md` on 2026-11-28 because they were superseded by expanded plans or already implemented in `FEATURES.md`. Dated entries are preserved as written, with a note stating what replaced or implemented each one.

---

## Superseded by 2026-11-28 entries in `docs/plan/ideas.md`

### Agentic AI arm control (AMP1-style upgrades to `run_program`) *(2026-11-25)*
*Replaced by `docs/plan/ideas.md` → "SO-101 AI/VLA control robustness (wrist roll, sag trim, visual servoing, AMP1+, Harness VLA, and ArUco tic-tac-toe)" (2026-11-28).*

- **What:** upgrade `run_program` (`src/lab_os/tools/program.py`) so a generalist AI model controls an SO-101 arm in a multi-turn code loop, inspired by Apple's [AMP1](https://arxiv.org/abs/2611.09892) ([paper HTML](https://arxiv.org/html/2611.09892v1), [GitHub](https://github.com/apple-aiml-research/ml-amp)). Keep our existing safety layer (STOP, soft limits, floor, green-arm rules) instead of importing `ml-amp` directly. Four small upgrades cover most of the gain:
  1. **Stateful `run_program` sessions with cameras:** keep variables and helper functions across turns in one task, and let the program take or crop camera snapshots.
  2. **Dry-run move preview (`preview_move`):** check reachability, floor, and speed limits before the arm moves, and return exact refusal reasons so the model can fix the path.
  3. **Optional `pick_at` by model strength:** keep `pick_at` for smaller models (such as `gpt-6-luna`), and let frontier models use raw `move_to`, `gripper`, and `camera_snapshot` when they need custom grasps or pushes.
  4. **Per-arm persistent memory folder (AMP1+):** keep a small local folder per arm (for example `config/local/arm-memory/so101-white/`) with Markdown notes and reusable Python helpers so the AI learns from past runs without GPU training.
- **Why:** generalist models beat specialist VLAs and WAMs on reliability and generalization without demonstrations. On RoboLab-120, AMP1 reached 85.6 % zero-shot (Gemini 4 Argon) and 82.8 % (Opus 5.5) versus 49.2 % for the best VLA; in 108 real-world trials it reached 96.3 % versus 45.4 % (FLUX 3 Action) and 27.8 % ($\pi_{0.5}$). Persistent memory raised RGB-only bimanual RoboDojo success from 26.4 % to 84.1 % and cut model calls by about 35 %.
- **Watch out:** AMP1 loops are slow and costly. Real-world tasks averaged 280 s (69 s moving and 211 s reasoning), and RoboLab-120 episodes averaged about $1.39 on Opus 5.5. Use this mode for developer MCP sessions or an opt-in "Agentic Control" mode, not for the $20/month public hub chat. Smaller models drop sharply without depth (Haiku 5.5 fell to 10.7 % on RGB-only).
- **Plugs into:** `lab_os.tools.program`, `lab_os.tools.robot`, `camera_snapshot`, and local arm config (`config/local/`).
- **Related:** "Faster AI arm control" and "LLMs/VLMs driving the green SO-101s" below.

### The cm grid with lens correction *(2026-11-19)*
*Replaced by `docs/plan/ideas.md` → "SO-101 AI/VLA control robustness (wrist roll, sag trim, visual servoing, AMP1+, Harness VLA, and ArUco tic-tac-toe)" (2026-11-28), which upgrades `table_map.py` to full ChArUco camera intrinsics and 3D ray-plane projection at arbitrary `z_cm`.*

The stand camera's cm grid is a flat fit (worst 1.3 mm on the sheet, 2026-11-19), with no correction for the lens. Far from the sheet, the error grows. The same printed sheet, photographed at a few angles, gives the lens correction (OpenCV's ChArUco calibration).

### AI picking: height, sag and camera placement *(2026-11-12)*
*Items 1 (height zero, `lab-os measure-arm` / `table_z_cm`) and 3 (stand camera cm grid, `table_map.py`) are implemented. Item 2 (elbow sag) is replaced by `docs/plan/ideas.md` → "SO-101 AI/VLA control robustness" (2026-11-28). Item 4 stays as `docs/plan/ideas.md` → "Say before moving".*

- **What:** fixes suggested by the missed cube pick (`docs/dev/GOTCHAS.md`, 2026-11-12):
  1. **Check the height zero:** put the jaw tips on the table by hand (torque off), read `arm_status`, and correct the gripper-point offset or the model if z isn't ~0.
  2. **Allow for the elbow sag:** add the steady ~3° to the elbow command, or have `move_to` send a small second correction after a short stop. (Quick job 77, 2026-11-20, raised the margin for each joint to 4° instead, so poses say "arrived"; `move_to` still warns about the ~1.5 cm the sag costs, so the correction is still open.) Then `stopped_short` only fires for real misses (e.g. above 1° or 0.5 cm), so the warning means something again.
  3. **Decided 2026-11-16 as the stand camera's cm grid** (`docs/plan/current-focus.md` item 6; a printed calibration sheet instead of an AprilTag). Was: **Place the stand camera:** a printed square marker (AprilTag) at a known spot in front of the arm lets `cam-stand` turn a pixel into table cm, so the AI's first guess is close and the wrist camera only fine-tunes.
  4. **Say before moving:** move tools take a short `plan` sentence that the hub shows (and the voice says) before the arm moves, so people can follow along and the AI can't skip saying it.
- **Why:** the 2026-12-03 demo has the AI picking things up while people watch. This time it took 10 small moves to get beside the cube, then closed above it.
- **Watch out:** 1 needs the white arm's torque off and hands on the arm (ask first). Never on the green arms (their calibration is read-only).
- **Plugs into:** `tools/robot.py`, the SO-101 model, the cameras, the hub's AI view.

### A 3D scan of the lab in the Command Center *(Far future, 2026-11-25)*
*Replaced by `docs/plan/ideas.md` → "Hybrid 3D lab digital twin and live front-only 3D perception" (2026-11-28).*

Scan the lab with phone cameras or the Quest, and make a 3D scene with Gaussian splatting. Put the virtual screens and devices where they are in the real lab, with 3D models of the SO-101 arms and the mobile robots (the Raspbot). It adds to the Command Center's 2D workspace (`docs/design/command-center.md`) and does not replace it.

---

## Already implemented (verified in `FEATURES.md`)

### The phone as a microphone for the hub *(2026-11-11)*
*Implemented as "The phone as a remote" (quick job 124, `FEATURES.md`): hold TALK, wake word, ask line, HTTPS on port 8443 with lab certificate for Android and iPhone.*

- **What:** open a small page on your phone, hold to talk (or dictate), and your words go to the brain; the answer plays on the phone, or on a screen you pick (e.g. ask on the phone, the Newline answers).
- **Why:** talk to the hub from anywhere without a room microphone; works in noisy places because the microphone is in your hand.
- **Watch out:** the phone's page must be secure for the microphone: Android Chrome's flag works; an iPhone needs a real `https://` address (the deferred domain, or Tailscale's certificate on a phone running Tailscale).
- **Plugs into:** voice (step 7, the same per-screen recording), "Teleop from a phone" below, screens.

### A very light "wow" look for slow screens *(2026-11-10)*
*Implemented as the `minimal` Level of Detail across the hub, VR hub, and module pages (quick jobs 153, 154, 157, 159 in `FEATURES.md`).*

- **What:** a version of the designed hub made for weak screens (the Newline, Pi screens, phones, the portable kit): the same colors, fonts, frame and core, but effects that cost little to draw (few moving dots, no blur, short glows, the startup as a simple line animation instead of 3000 stars), so it stays smooth where `reduced` still lags.
- **Why:** the Newline lagged even at `reduced` (2026-11-10). Measured 2026-11-13 (focus step 12): its own Chrome manages `/perf` at 44–59 fps but the startup still lags; this is the next step if a lighter startup isn't enough.
- **Watch out:** it's a design change: settle it in a design session (`DESIGN.md`, the concept, the theme together), probably as a quality level below `minimal`'s look but with its own small animations.
- **Plugs into:** quality levels (theme), "This device" settings.

### Brain as an MCP server *(2026-11-08)*
*Implemented (`http://127.0.0.1:8081/mcp`, robot + project + hub-button tools in quick job 80, `FEATURES.md`). Remote access tokens remain tracked in `docs/guides/ai-control.md` → "Later" and `docs/plan/log.md` → "AI-assisted development".*

- **Decided 2026-11-09** (`docs/plan/log.md` → "AI-assisted development"; focus steps 2, 6): the brain offers MCP tools (one definition, used by the hub chat and by any developer's Claude Code / Codex / LM Studio); a small fast chat of our own for quick questions; a **"send to harness" toggle** on the chat line + a "send everything" setting; permission tiers read / act / move / admin.
- **What's left here:** the act and move tiers; per-developer access tokens; reaching the MCP server from laptops (needs the router + remote access); LM Studio as a local harness.

### Many devices at once ("who's driving?") *(2026-10-28)*
*Implemented across Arm Control, Raspbot Control, AI tools, and the Command Center (quick jobs 76, 134 in `FEATURES.md`): everyone watches, one controller at a time, STOP works from every device always.*

- **What:** several people/devices use the system at the same time (Quest, phones, touchscreens, desktop).
- **Recommendation:** **everyone can watch** (all screens show the same live state); **only one device controls a given robot at a time** (it "has control"; others ask for it or it's handed over); **STOP works from every device, always**. Voice/agent commands go through the same rule.
- **Why now:** the teleop server already accepts several input pages and mixes them (fixed for teleop 2026-10-29, closed teleop focus step 6b). This generalizes it later.
- **Plugs into:** brain core (control lock per robot) + outputs/clients + safety layer.
- **Decided (2026-10-28):** control is **handed over** (the current driver releases it), not grabbed.

### Touchscreens as clients (small Pi screens + the big Newline) *(2026-10-27)*
*Implemented for Pi touchscreens (800 × 480, 1024 × 600) and the Newline (HDMI 1600 × 900 + USB touch) in quick jobs 96, 153, 154, and 155 (`FEATURES.md`). Touch-slider teleop remains in `docs/plan/ideas.md` → "Teleop from a phone".*

- **What:** the lab's 3 small Raspberry Pi touchscreens (~7–9") and the ~75" Newline touchscreen on wheels become lab-os clients. Each shows a page from the brain that is tailored to its size: control, status, or new kinds of interaction (e.g. 3D arm models you can spin with your fingers).
- **Why:** more ways to use the system without a headset; the big screen suits visitors and groups.
- **Plugs into:** outputs/clients slot (same message protocol as the Quest page). The Pis just run a browser in kiosk mode (full-screen, no address bar), so they stay thin. Related: "Multi-screen presence", "Lab health dashboard" (below).
- **Possible roles (to discuss):** a small screen next to each robot as its "face" + status + STOP; the Newline as a group/visitor screen (3D arm view, cast of the Quest view, dashboard).
- **Rules that still apply:** any robot motion from a touch goes through the same safety layer (limits, dead-man); every screen that can move a robot shows a STOP.
- **Answers (2026-10-27):** "hologram" = a 3D arm model you spin with touch (the existing three.js arm view already does this with a mouse; touch is a small step). The Newline is a standalone Android computer, so its own browser opens the brain's page (check that browser supports WebGL + WebSockets). Uses: data display, or robot control with sliders.
- **Note:** slider control is the same page as phone teleop's touch mode (below). Build **one touch-control page** that adapts to phone, small screen and the 75" screen.
- **Open questions:** which Pi models are behind the small screens? (Reaching the brain: `pi01` does over the lab Wi-Fi, and the Newline through `pi01`, 2026-11-10; the router makes it simple.)

### Earlier ideas table rows *(moved 2026-10-24, now implemented)*
- **Card-swipe ignition:** implemented in quick jobs 79, 113, and 136 (`FEATURES.md`). Remaining follow-ups stay in `docs/plan/ideas.md` → "Start the hub with a card".
- **Multi-screen presence (lab PCs/displays):** implemented via named devices, `room.yaml` (quick job 71), Command Center (quick job 134), and synchronized start screens (quick job 139).
- **Lab health dashboard:** implemented as the Diagnostics page (`/diagnostics`, quick job 135).
