# Feasibility deep dives: the 8 most promising ideas (research of 2026-12-15)

Written by the catch-up agent (the 05:45 agent did not write this file). Research only. Nothing here is a plan or a decision.

"Verified" means: opened today (the page, PyPI or the cloned source), with the link. "Search only" means: from search results; the page did not open in this session. "Speculation" means: my own estimate. One "session" is a coding session of about 2 hours. The code places come from a `grep` of this branch (it equals `main` for `src/`).

## Top findings

1. **Two quick wins cost almost nothing:** Quest controller vibration (1 session, $0) and "tap the phone on a sticker, the page moves there" (2 sessions, about $0.20–0.40 per NFC sticker). Neither one moves a robot.
2. **LeRobot 0.7.1 breaks exactly one call in lab-os:** `bus.broadcast_ping()` in `src/lab_os/plugins/so101/setup.py:198` (verified in the 0.7.1 source). It also needs NVIDIA driver ≥580.65 (CUDA 13 torch). Check the desktop's driver before the upgrade.
3. **"Say it, and the arm draws it" is the best demo, but the floor and the arm's accuracy are the risks.** The one open project (`robot-pintor-so101`, MIT, LeRobot 0.7) uses a 45-point pen calibration, not inverse kinematics.
4. **The hand gate is a safety-rule change.** The reference project (Pathfinder) has no licence: copy the idea (150 ms watchdog, latched stop), not the code. Its pull request stays open for the builder.
5. **"Fast front, slow back" voice has a real product to copy:** OpenAI's GPT-Live-1.1, in the API since 2026-11-19 (search only, several sources agree: $0.05/min active, $0.02/min in standby, the back model's tokens apart). Skydive (2026-12-14) has no API. Combine it with #675 (OpenAI ends `tts-1-hd` on 2027-01-06).
6. **"Make me a part" works offline with two small MCP servers** (build123d-mcp, Apache-2.0; openscad-mcp, MIT). CADAM is not offline (cloud keys, Supabase). A person always presses Print.
7. **The moonshot: MuJoCo Playground 1.x trains `SO101PickCube` in simulation and runs it on a real SO-101.** 1.x is MuJoCo Warp + PyTorch, not JAX. Its real-arm program has its own driver and calibration and skips lab-os's safety layer: so101-white only.

---

## The choice

I read the ranked lists of 02–06 and chose by value for the lab, effort, risk and how much of the idea lab-os has already. The required kinds:

| # | Idea | Kind | From | In `docs/plan/ideas.md`? |
|---|---|---|---|---|
| 1 | Quest controller vibration in teleop | Quick win | 06 B1 | New |
| 2 | Tap the phone on an NFC sticker, the page moves there | Quick win, demo | 04 §15, 05 M3 | Near: line 292 names the Newline's NFC reader only |
| 3 | LeRobot 0.7.1 in lab-os's own `so101` extra | Lab tool | 02 A | Near: line 29 says "needs a newer LeRobot" |
| 4 | "Say it, and the arm draws it" | Demo | 05 F1 | New |
| 5 | The hand gate: the arm slows and stops for a hand | Lab tool (safety) | 05 P1, 06 C1 | New |
| 6 | Fast front, slow back voice | Lab tool | 03 A1 | Yes: "Voice: an existing framework …" (line 197) |
| 7 | "Computer, make me a part": text → CAD → preview → a person presses Print | Demo, lab tool | 04 §10, 06 D2, 02 E | Yes: "The assistant works in the engineers' programs" (line 109) |
| 8 | MuJoCo Playground: train in simulation, run on so101-white | Moonshot | 03 E1 | Near: line 297 (a Google plug-in that simulates in MuJoCo) |

---

## 1. Quest controller vibration in teleop (quick win)

**Re-verified.**
- Search only: a Meta Quest Browser engineer wrote on a W3C list that Quest Browser implements `GamepadHapticActuator.pulse()` and that WebXR content uses it widely (https://lists.w3.org/Archives/Public/public-webapps-github/2022Oct/0540.html). Meta's Touch Pro page names `hapticActuators[0]` as the main motor (developers.meta.com did not open).
- Search only: in 2025-12 the same engineer wrote that Quest Browser "would love to get better haptics support". No official source says that the newer `vibrationActuator.playEffect()` works on Quest.
- Risks found: a Meta bug report says some WebXR apps do not vibrate; desktop Chrome over a Link cable gives no vibration. No source compares `immersive-ar` with `immersive-vr`.
- Second pass (search only, 2026-12-15 10:50): Meta's feedback portal has a report on Quest OS v2.1 where WebXR vibration goes to **the wrong controller** (the left one buzzes for the right hand). The report shows "Fix complete", but no 2026 Quest Browser release note confirms the fix. No source confirms `playEffect()` on Quest. The immersive-web issue #1423 tracks better WebXR haptics.

**The fit in lab-os.**
- `src/lab_os/teleop/web/xr.js` already reads `src.gamepad` in `readController()` (line 54). Add a small `haptics.js` next to it: `buzz(hand, strength, ms)` tries `gamepad.hapticActuators?.[0]?.pulse()`, then `vibrationActuator?.playEffect()`, and does nothing when neither exists.
- The events come from the brain's status message, which the XR page has already (`frozen`, `limits`, the joints). Buzz on: the freeze (STOP, A/X, lost tracking), a joint within 5° of its soft limit, and the floor. Later: gripper contact from the servo load (`Present_Load`, read today only for Diagnostics in `plugins/so101/driver.py:278`; a read at the teleop rate is a separate cost).
- No new message type is needed for the first step. Contact needs one new status field (`docs/dev/protocol.md`).

**Effort and price.** 1 session for freeze, limit and floor; 1–2 more for contact. $0.

**Risks.** Safety: none; it only tells the operator. It must never replace the red STOP text in VR. Offline: no change.

**First experiment (one day or less).**
1. Add a test button to the XR page's debug view that calls `pulse(0.6, 80)` on each hand.
2. Open the page on a Quest 3 in `immersive-vr`, then in `immersive-ar`. Write down which works, and check that the correct hand buzzes (the routing bug above).
3. Connect the freeze event to a long buzz (`1.0`, 200 ms). Press A/X and feel it.
4. Connect the soft limit to a short buzz with a 300 ms gap. Drive the fake arm to a limit (`lab-os serve --fake so101`).

**Drop it when:** `pulse()` does nothing on the lab's Quest 3/3S with the current browser, and `playEffect()` does nothing too.

---

## 2. Tap the phone on an NFC sticker, and the page moves there (quick win, demo)

**Re-verified.**
- Verified (opened): Apple's background tag reading (https://developer.apple.com/documentation/corenfc/adding-support-for-background-tag-reading): iPhone XS or later; the phone reads the first NDEF URI record; "Website URL (HTTP/HTTPS)" is supported; the phone shows a notification and the person taps it; with no app for the address, Safari opens it. Reading is off when the camera, Wallet or a Core NFC session is in use, and before the first unlock.
- Not documented: a local IP address with a port and a query string (`http://192.168.x.x:8080/tap?at=newline`). A query string is a normal part of a URI. Test it on an iPhone.
- Search only: Android opens NDEF URLs natively. Web NFC works only in Chrome on Android, only over HTTPS, and has no peer-to-peer mode. It is not needed for this idea.
- Search only: NTAG215 stickers cost about $0.18–0.42 each in packs of 50. NTAG213 (144 bytes, about 130 URL characters) is enough.

**The fit in lab-os.**
- The move already exists: `HubDevices.open_on(module, device, …)` in `src/lab_os/hub/hub_devices.py:662` and the AI tool `open_on_device`.
- New: one route `GET /tap?at=<device>` in the hub, and a small page. The builder's gesture has two taps:
  - Tap 1 on screen A: the brain remembers "this phone picked up the module that A shows" (a cookie identifies the phone; one entry per phone, 60 s life).
  - Tap 2 on screen B: the brain calls `open_on(module, B)` and the phone's page says "Moved Robot Arm to the Newline." (capital letters rule).
  - One tap with nothing picked up: the page shows the device's name and the list of modules to open there.
- The sticker holds the plain http address on port 8080. The tap page needs no microphone, so the iPhone certificate step (`lab_os/hub/tls.py`) is not needed.
- Permission: the tap route asks the same question as the Phone Remote (a phone without **May drive** may move pages, because pages are not motion; check `ANY_SCREEN` in `src/lab_os/ai/tools.py:63`).

**Effort and price.** 2 sessions. About $10 for a pack of stickers. A free phone app (for example NXP TagWriter) writes them.

**Risks.** No motion. A visitor can move pages on any screen with a sticker: show the tap page only on the lab's own network, and let the operator switch it off in the visitor venue. The address changes when the desktop's IP changes: use the brain's host name if the network has one, or rewrite the stickers.

**First experiment (one day or less).**
1. Write one sticker with `http://<desktop IP>:8080/` and tap it with an iPhone and an Android phone. Write down the steps each phone shows.
2. Write a second sticker with `http://<desktop IP>:8080/tap?at=newline&test=1`. Check that the query string arrives (the brain's log).
3. Add the `/tap` route with the one-tap case only (the module list). Then add the two-tap case.

**Drop it when:** the iPhone does not open a local http address from a tag, and the https address with the lab's certificate does not open either.

---

## 3. LeRobot 0.7.1 in lab-os's own `so101` extra (lab tool)

**Re-verified.**
- Verified (opened, PyPI JSON and the v0.7.1 `pyproject.toml`): 0.7.1 on 2026-12-10, 0.7.0 on 2026-11-05. Python ≥3.12, `torch>=2.7,<2.16`, Apache-2.0.
- Verified (opened, release notes): 0.7.0 removes `lerobot.async_inference` for `lerobot[remote]`, `lerobot-policy-server` and `lerobot-rollout --inference.type=remote`. Feetech and Dynamixel now share one `SerialMotorsBus` on `rustypot`. "The SDK-level helpers (`broadcast_ping`, `scan_port`, …) are removed." "Calibration files are unchanged."
- Verified (opened): torch on Linux now comes from PyPI as CUDA 13 builds, which need **NVIDIA driver ≥580.65**. Other pins: transformers 5.22, huggingface-hub ≥1.31.
- Verified (`grep` of lab-os): the only removed helper that lab-os calls is `bus.broadcast_ping()` at `src/lab_os/plugins/so101/setup.py:198` (the motor setup). `setup_motor`, `set_baudrate`, `FeetechMotorsBus` and `so_follower`/`so_leader` still exist.
- Licence catch (verified): the NAT VLA 450M checkpoint uses the LFM Open License v1.0 (commercial use only below $10M revenue; fine for a university lab, speculation). Its fine-tuning needs about 18 GB at batch 16: more than the lab's 12 GB. MolmoAct2 has an SO-100/101 dataset, but no SO-101 checkpoint is named.

**The fit in lab-os.**
- `pyproject.toml` line 30: `lerobot[feetech,viz]>=0.6.1` → `>=0.7.1,<0.8`. Add `remote` only when "Run the trained policy" uses it.
- `plugins/so101/setup.py`: replace `find_motors()`'s `broadcast_ping()` with a loop of single pings over IDs 1–6 at the known baud rates (setup refuses borrowed arms already, so the greens stay safe). This is the motor setup: test it on so101-white only.
- "Run the trained policy" (`src/lab_os/trained_policy.py`) keeps the conda env's `lerobot-rollout` (AGENTS.md exception). The conda env stays on 0.6.2: never change it. A 0.7 policy server runs from lab-os's own `.venv`.
- The greens' calibration files do not change format (release note), so `check` against `sheep.json`/`shepherd.json` keeps working (speculation until run).

**Effort and price.** 1 session for the upgrade and the ping fix; 1 more for a lab check on so101-white. $0. A driver update on the desktop needs `sudo` (ask the builder).

**Risks.** The driver ≥580.65 rule can break the desktop's other CUDA programs (the conda env's torch). Check `nvidia-smi` first. `rustypot` is a new native wheel: check that it installs on the Raspberry Pi too, if a Pi ever runs the `so101` extra. A policy trained with 0.6.2 must still load in the conda env: lab-os's upgrade does not touch it.

**First experiment (one day or less).**
1. Run `nvidia-smi` on the lab desktop. Write down the driver version.
2. In a new worktree, change the pin and run `uv sync --extra so101`. Do not touch `~/miniforge3/envs/lerobot`.
3. Replace `broadcast_ping()`. Run `uv run lab-os serve --fake so101`, then with so101-white connected. Check Diagnostics (temperatures, load).
4. Compare one LeRobot Control session on so101-white with 0.6.1 and 0.7.1 (the same pose list).

**Drop it when:** the desktop cannot take driver ≥580.65 without breaking the conda env's training, or lab-os needs no 0.7 feature this semester (then wait for 0.8).

---

## 4. "Say it, and the arm draws it" (demo)

**Re-verified.**
- Verified (opened): `itsguzman48/robot-pintor-so101` (https://github.com/itsguzman48/robot-pintor-so101): MIT, 0 stars, 5 commits on 2026-11-25 (a LeRobot hackathon). It asks an LLM (Groq, Gemini, OpenRouter or Claude) for 4 SVG sketches, cleans the SVG, turns it into strokes in mm (`svg_a_trazos.py`: scale, centre, simplify, order, group by colour). **It uses no inverse kinematics:** each pen has a 45-point calibration with Catmull-Rom interpolation, and the loop runs at 100 Hz. It uses LeRobot 0.7 and has a `/stop` and a simulation mode.
- Verified (opened): `anil431/so101-playground` (https://github.com/anil431/so101-playground): Apache-2.0, 0 stars, last commit 2026-10-27. JSON strokes (shapes, rangoli). `so101_kinematics.py` gives forward and inverse kinematics from the official URDF with numpy only.
- Verified (PyPI): `svgpathtools` 1.8.0 (2026-09-05, MIT, numpy + svgwrite): small and offline. `vpype` 1.15.0 (MIT) is heavier but sorts and simplifies lines well.
- Search only: more SO-101 drawing projects exist (Robotticelli, SO-Paints, so-paint). None is maintained or large.

**The fit in lab-os.**
- lab-os has inverse kinematics (`src/lab_os/kinematics.py`) and the `move_to` tool (`src/lab_os/tools/robot.py:865`) with the soft limits, the floor, the speed cap, STOP and one controller at a time.
- New: a `draw` part in `src/lab_os/tools/` (`draw_strokes(strokes_mm, paper)`) that turns strokes into small `move_to` steps inside a fixed paper box on the table. The LLM makes only the picture (SVG). It never makes motion. This keeps the visitor rule "only approved demo commands": the moves are a fixed program, and the box is fixed.
- New: a page (or a card on the visitor page) that shows the 4 sketches; the operator picks one and presses **Draw**. A 3D preview of the pen path uses the existing three.js arm model.
- **The floor:** SAFETY.md keeps the gripper 0.8 cm above the table. Do not switch the floor off for this. Print a pen holder in which the pen tip sticks out about 1.5 cm below the jaw tips, with a spring, so the pen touches the paper while the jaws stay above the floor.
- **Accuracy:** robot-pintor's 45-point calibration suggests that plain IK on an SO-101 is not exact enough for a clean drawing (speculation). Start with IK plus the correction after an AI move (#693); add a per-pen correction grid only when the test drawing is bad.

**Effort and price.** 3–4 sessions plus a printed pen holder. Pens and paper: under $10. LLM cost: cents per sketch. Offline fallback: 10 ready SVGs.

**Risks.** Safety: the pen is a new point near the table; the visitor stays outside the reach (SAFETY.md). Only so101-white. A drawing takes 2–4 minutes: the operator keeps STOP in reach. Offline: the LLM needs the internet, so keep the ready SVGs.

**First experiment (one day or less).**
1. Write a 10 cm square and a 5 cm circle as strokes. Run them with `move_to` steps on the fake arm.
2. Print or tape a pen holder to so101-white's gripper. Set the arm's `table_z_cm` again if the holder changes it.
3. Draw the square on paper with the real arm at a low speed. Measure the sides and the corner errors with a ruler.
4. If the error is under 3 mm, draw one SVG from the fallback list. If it is more, try robot-pintor's idea: a 3×3 correction grid.

**Drop it when:** the square's error stays above about 5 mm after a correction grid, or the pen cannot touch the paper without a change to the floor rule.

---

## 5. The hand gate: the arm slows and stops for a hand (lab tool, safety)

**Re-verified.**
- Verified (opened): `Liamostudio/Pathfinder` (https://github.com/Liamostudio/Pathfinder), a hackathon entry of 2026-10/11. MediaPipe Hand Landmarker on the CPU with two cameras; an "independent 150 ms watchdog" with latched stops (a stalled camera stops the arm); a 10 cm stop distance, "a chosen margin rather than a measured one". Its README says that the latency and the stop distance are not measured, that most tests drive a simulated arm, and that it is not a certified safety system. **It has no licence:** use the idea only.
- Verified (PyPI): MediaPipe 1.4.0 (2026-12-11), Apache-2.0, Python 3.9–3.14. Use the Tasks API (`HandLandmarker`). A mirrored picture swaps left and right (1.2.2 note).
- Search only: Google gives about 17 ms on a phone CPU for the full hand model. About 30 fps on the desktop CPU is likely, but not measured.
- Search only: no maintained, licensed SO-101 or LeRobot project of this kind exists.

**The fit in lab-os.**
- lab-os already vendors MediaPipe for the browser (`src/lab_os/web/vendor/mediapipe/`) and uses it for webcam teleop (`teleop/web/webcam-hands.js`). For a safety layer, run it in the brain, not in a page: a page can close. Use the Python `mediapipe` package on the stand camera's frames (`src/lab_os/camera_feed.py`).
- In the teleop loop (`src/lab_os/teleop/loop.py`): a speed factor (1.0 → 0.3 when a hand is in the outer zone), and the existing freeze (`_freeze("hand")`) in the inner zone. The freeze latches: the operator lets go of the grip and takes it again, as after every freeze. The AI tools see `stopped` and refuse.
- The watchdog: no new hand result for 150 ms (stalled camera, slow model) → freeze, as the dead-man rule does.
- The zones in the picture come from the table map (`src/lab_os/tools/table_map.py`) and the arm's place on the table.
- Optional second sensor: the LD2450 mmWave radar ($5–8, 06 C1) as an extra slow-down only.

**Effort and price.** 2–3 sessions, then the builder's review. $0 with the stand camera; $5–8 for a radar.

**Risks.** **It changes a safety rule:** its pull request stays open for the builder (AGENTS.md). It is an extra layer only: STOP, the operator and the visitor distance stay. A camera does not see a hand behind the arm; one camera covers one side. False stops at the open house (a sleeve, a glove) are a nuisance, not a danger. Offline: works.

**First experiment (one day or less).**
1. Run MediaPipe's `HandLandmarker` on the stand camera's feed on the desktop. Write down the frames per second and the delay.
2. Draw the two zones on the camera picture around so101-white's base. Log "in zone" events for 10 minutes while people work near the arm. Count the false events.
3. Measure the time from a hand in the inner zone to the freeze on the fake arm, then on so101-white at a low speed.
4. Write the result in `docs/dev/GOTCHAS.md` if the delay surprises.

**Drop it when:** the delay from the camera to the freeze is above about 300 ms, or the false stops are more than one in 5 minutes of normal work.

---

## 6. Fast front, slow back voice (lab tool)

**Re-verified.**
- Search only (many outlets agree): OpenAI's **Skydive** launched on 2026-12-14 in the ChatGPT macOS app. It streams the live screen and voice; OpenAI says 17× faster computer use (26× at the fastest setting). It has **no developer API**: lab-os cannot use it.
- Search only: **GPT-Live-1** and **GPT-Live-1 mini** (2026-07-08) are full-duplex voice models that hand hard work to a back model. In the API, `gpt-live-1` costs about $0.05 per minute, the back model and tools apart. Its page says it is deprecated (shutdown 2027-06-01) for **GPT-Live-1.1**. This is the clearest product of the pattern.
- Second pass (search only; many third-party pages agree, the OpenAI pricing page did not open): **GPT-Live-1.1 is in the API since 2026-11-19** at $0.05 per minute active and $0.02 per minute in **standby**. Standby works only on WebRTC sessions while inference is paused; a muted microphone still bills at the active rate. Billing is per second. Reasoning and tool calls of the back model bill apart. For lab-os: a screen that waits for the wake word must pause the session (standby) or close it, else an open house day with 3 screens costs about $0.05 × 60 × 8 × 3 = $72 (speculation).
- Search only: OpenAI Realtime (`gpt-realtime`, $32/$64 per 1M audio tokens; `-mini` $10/$20) and Gemini's newest Live model (about $0.005/min in, $0.018/min out) both exist. The docs did not open.
- Verified (opened): local parts for an offline mode: Kyutai Pocket TTS (MIT, 10.6k stars, `pocket-tts` 4.0.1, CPU); Kyutai Unmute needs ≥16 GB of GPU memory (more than the lab's 12 GB); NemotronLabs VoiceChat needs an 80 GB GPU (search only). faster-whisper 1.2.1 (MIT) + Pocket TTS is the best local pair.

**The fit in lab-os.**
- Today: the browser's microphone and wake word → transcription → `gpt-6-luna` → TTS (`src/lab_os/ai/speech.py`, `src/lab_os/hub/voice.py`, `src/lab_os/ai/turn.py`). `speech.py` already keeps a Gemini Live WebSocket open for hearing.
- The front: one live session per talking screen in the brain (not in the page, so the API key stays on the brain). It hears, speaks short answers at once, and can be interrupted.
- The back: the front has **one** tool, `ask_lab(question)`, which runs the existing assistant turn (`ai/turn.py`) with all of today's tools and permissions. The front says "Checking the arm…" while the back works, then reads the back's answer.
- Robot moves stay in the back, behind the same permission settings (The Assistant May Move the Arm, Full Access) and the safety layer. The front never gets a move tool.
- The nearest screen answers (quick job 70), the persona's voice and the spend count stay. The current pipeline stays as the fallback and the offline mode.
- Do this together with #675 (OpenAI ends `tts-1-hd` on 2027-01-06 and `gpt-4o-mini-transcribe` on 2027-02-26).

**Effort and price.** 4–6 sessions. $0.05/min for the front while it talks, $0.02/min in standby (search only), plus the back's tokens: one hour of open house is about $3 per screen plus the back. Open the session at the wake word and close it after about 30 s of silence. The free Gemini key can be a second front.

**Risks.** Two models can say different things: the front must only say what the back answered about robots. Interruption during a back tool call must not cancel a move halfway without the freeze (the move finishes or freezes; it never stops in an unknown state). Many microphones in one room. Offline: the front needs the internet.

**First experiment (one day or less).**
1. Open the current GPT-Live and Gemini Live docs on a computer with full internet. Confirm tools, the WebSocket transport and the price.
2. Write a small script outside the hub: a live session with one `ask_lab` tool that returns a fixed answer after 3 s.
3. Measure the time from the end of a question to the first sound, and check that an interruption works during the 3 s.
4. Compare with today's pipeline (about 4 s, ideas.md line 197).

**Drop it when:** the first sound comes later than about 1.5 s, or the live model calls `ask_lab` unreliably (more than 1 miss in 10).

---

## 7. "Computer, make me a part": text → CAD → preview → a person presses Print (demo, lab tool)

**Re-verified.**
- Verified (opened): `build123d-mcp` (pzfreo): 199 stars, Apache-2.0, 0.3.92 on 2026-12-11; local over stdio; STEP and STL export; very active.
- Verified (opened): `openscad-mcp` (robertcoop): 190 stars, MIT, 0.6.1 on 2026-09-10; a local OpenSCAD; renders and STL/3MF; no sandbox.
- Verified (opened): CADAM moved to `Adam-CAD/CADAM` (5.5k stars, GPL-3.0). **It is not offline:** it needs Supabase and cloud keys. Use it as a reference only.
- Verified (opened): `mcp-3D-printer-server` (DMontgomery40): 286 stars, **GPL-2.0**, pushed 2026-12-12. OctoPrint, Klipper/Moonraker, Duet, Repetier, Bambu, PrusaLink, Creality; only Bambu is tested on hardware. **No confirmation prompt** (it checks the G-code and heaters instead).
- Verified (opened): PrintMCP (SourceBox-LLC): 5 stars, Apache-2.0, 0.3.0 (2026-09-08); dry runs until `confirm=true`.
- Search only: Bambu printers still need LAN-only mode plus Developer Mode for third-party control; Developer Mode stops cloud binding and Bambu Handy.

**The fit in lab-os.**
- Step 1, no lab-os code: Claude Code (or the planning session) uses `build123d-mcp` or `openscad-mcp` directly. The STL goes to a folder.
- Step 2, a lab-os page: a 3D preview of the STL (three.js is vendored; `src/lab_os/web/robot-urdf.js` already loads models) with the size in mm, on any screen (`open_on`).
- Step 3, the assistant: one tool `make_part(description)` that calls the CAD server as a separate process (an MCP client in the brain, or a subprocess) and returns the preview. The GPL servers run as separate programs and are not linked into lab-os (speculation: this keeps lab-os's licence free; ask the builder if lab-os has a licence choice).
- Printing: the brain only shows the printer's state. **A person presses Print on the printer or in its own program.** No AI tool starts a print (heat and fire risk).

**Effort and price.** 1 session for step 1 (configuration and a test), 2–3 for steps 2–3. $0 for software. Filament: cents per part. A printer: the lab's own, if it has one (unknown: a question for the builder).

**Risks.** `openscad-mcp` has no sandbox: OpenSCAD scripts from an LLM run on the desktop (low risk, but keep it to a user account without `sudo`). A printer left alone is a fire risk: never automate the start. Offline: works with a local LLM or with the cloud LLM only for the text step.

**First experiment (one day or less).**
1. Install `build123d-mcp` for a Claude Code session in a scratch folder (not in lab-os's `.venv`).
2. Ask for "a cable clip for a 6 mm cable, 3 mm thick, with a screw hole". Save the STL.
3. Open the STL in the slicer. Check the size and the wall thickness.
4. Print it if the lab has a printer. Write down the number of tries until the part fits.

**Drop it when:** more than half of 10 simple requests give a part that does not print or does not fit after two corrections.

---

## 8. MuJoCo Playground: train in simulation, run on so101-white (moonshot)

**Re-verified.**
- Verified (opened): `google-deepmind/mujoco_playground` (https://github.com/google-deepmind/mujoco_playground): 2.4k stars, Apache-2.0, last commit 2026-12-14. PyPI `playground` 1.1.0 (2026-11-23).
- **Correction to 03:** 1.x uses MuJoCo Warp and PyTorch (RSL-RL), not JAX. The JAX envs are only in `rss2025/`. Python 3.12–3.15, `torch>=2.7,<2.16`, CUDA 13 by default (driver ≥580.65, as in item 3).
- Verified (opened): the envs `SO101PickCube` (joint state) and `SO101PickCubeVision` (wrist camera). `playground train rsl_rl --env=SO101PickCubeVision`; `playground deploy so101_pick_cube --mode=real --checkpoint=…`. The README says the zero-shot deploy was tested on 3 robot setups, and warns that a 1–2 cm calibration error can make the arm "slam the table".
- Verified (opened): no VRAM figure and no training time in the docs (8,192 parallel envs in the examples).
- Verified (opened): **the real-arm program does not use LeRobot.** It has its own `rustypot` Feetech driver and its own `so101_ports.json`, `so101_cameras.json` and `so101_calibration.json`, made by its own calibration (a middle pose plus a range sweep), which can scan baud rates.
- Search only: NVIDIA Isaac Lab has an official SO-101 sim-to-real learning path. ManiSkill's tutorial covers the SO-100 only.

**The fit in lab-os.**
- Phase A (no lab-os code): train and deploy with Playground's own tools on so101-white, with the brain stopped. lab-os's `check_not_in_use` does not guard Playground's program: the operator stops the brain first (one program per port).
- Phase B (the moonshot): run the trained policy **inside** lab-os's safety layer. Export the policy (a small PyTorch network for the state env), read the joints from lab-os's driver, map them to Playground's joint order and units, and send the policy's targets through `move_joints` small steps. Then STOP on every screen, the soft limits, the floor and the speed cap apply. This needs the calibration map between Playground's files and lab-os's `calibration/so101-white*/`.
- Phase C: a "Simulate first" button on a policy card: the same policy in the MuJoCo viewer, then on the arm.

**Effort and price.** Phase A: 1–2 days of the builder's time (training nights not counted). Phase B: 4–6 sessions. Phase C: 2–3 sessions. $0, unless the training does not fit on 12 GB (then about $1–3 per hour for a rented GPU, search only from 03).

**Risks.**
- **Never on the green arms:** Playground's setup writes its own calibration and can scan baud rates. Remove the greens' USB cables before Phase A.
- Phase A skips STOP on the pages, the soft limits and the floor. Use a low speed, keep a hand on the power plug, and clear the table except the cube.
- The "slam the table" warning: measure the calibration twice, and start with the arm 5 cm above its trained heights if the deploy has an offset setting (unknown).
- CUDA 13 and the driver, as in item 3.

**First experiment (one day or less; simulation only).**
1. On the lab desktop, in a scratch folder (not lab-os's `.venv`, never the conda env), install `playground` 1.1.0.
2. Train `SO101PickCube` (the state env, not the vision env) with 1,024 parallel envs. Write down the GPU memory (`nvidia-smi`) and the time to a good success rate.
3. Play the result in the MuJoCo viewer.
4. Do not connect a real arm on day 1. Write the numbers in `research/` or the log.

**Drop it when:** the state env does not train in one night on the RTX 5070, or Phase A fails on so101-white after two calibration tries.

---

## Near misses (good, but not in the 8)

| Idea | From | Why not now |
|---|---|---|
| WLED room light shows the robots' state | 06 A1 | Very good and cheap (~$50); second to vibration as a quick win. It needs hardware to buy. |
| Lab memory that the assistant writes and reads | 03 B1 | Strong, but `src/lab_os/ai/robot_memory.py` and `task_history.py` exist already; it needs a design talk with the builder first. |
| The card trick | 05 M1 | Cheap magic, 1–2 sessions; less value for the lab than the drawing demo. |
| The Raspbot brings the cube to the arm | 05 F3 | lab-os's main idea in one scene, but it depends on the Raspbot's accuracy work (#705, #706). |
| Reachy Mini as the persona's head | 03 H4 | $399–$499; best after item 6. |
| VLA-JEPA in the policy comparison | 03 C1 | Needs training nights and the LeRobot upgrade (item 3) first. |
| Touch pads on the white gripper | 03 H1 | Under $130; the hardware fit is not checked. |
| The projected table around the arm | 04 §4 | Magic and a safety view, but $150–500 for a projector and alignment work. |
| Mirror: the arms copy a visitor's body | 04 §9 | 2–3 sessions; close to webcam teleop, which the lab showed already. |
| Isaac Capture for Quest teleop | 02 B | 1.9 is not released; borrow `SO101ClutchRetargeter`'s logic only. |

## Questions for the builder (from this file)

1. Does the lab have a 3D printer, and which one (OctoPrint, Klipper or Bambu)? (Item 7.)
2. Which NVIDIA driver does the lab desktop run (`nvidia-smi`)? Items 3 and 8 need ≥580.65.
3. May a phone that has no **May drive** move pages with a sticker tap in the visitor venue? (Item 2.)

## Method note

- The catch-up agent wrote this file at about 10:15–11:00 (America/Indianapolis). Two helper agents re-verified items 1–4 and 5–8 with web searches, PyPI, GitHub pages and shallow clones (read only, no code run). I checked the lab-os code places with `grep` myself.
- Blocked hosts in this session: developer.mozilla.org, developers.meta.com, developers.openai.com, ai.google.dev, caniuse.com and several news sites. Their facts are marked "search only". `gh api` for other repositories returned 403.
- Second pass (the 10:45 scheduled agent): it found this file complete. It checked every lab-os code place again with `grep` (all correct on `impromptu-research`), and re-searched items 1 and 6. developer.mozilla.org and www.i-scoop.eu did not resolve in this session either, so the new facts are "search only".
- Not run: no LeRobot, Playground, MediaPipe, CAD server or voice model. Every "works" or "breaks" comes from reading the source or the docs.
