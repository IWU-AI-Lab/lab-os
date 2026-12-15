# Morning digest: the night of research on 2026-12-15

Research only. Nothing here is a plan or a decision. The builder decides what goes into `docs/plan/ideas.md`.

"New" means that `docs/plan/ideas.md` on `main` does not have the idea (checked with `grep` at 12:30 UTC). "In ideas" means that it has the idea or a close version. "Near" means that it has a related idea only.

## The 10 best ideas, ranked

1. **Quest controller vibration in teleop.** The controller buzzes on gripper contact, a soft limit and STOP. $0, 1 session. 06 B1, 07 §1. New.
2. **Fast front, slow back voice.** A live voice model talks with no pauses; a slower model calls the tools. It also replaces the TTS that OpenAI stops on 2027-01-06. 03 A1, 07 §6. In ideas.
3. **Tap the phone on an NFC sticker, and the page moves to that screen.** No app; about $0.20 a sticker. 04 §15, 05 M3, 07 §2. Near (line 292: the Newline's reader).
4. **"Say it, and the arm draws it."** Voice → LLM drawing → so101-white draws with a pen. The visitor keeps the paper. 05 F1, 07 §4. New.
5. **LeRobot 0.7.1 in lab-os's own `so101` extra.** One call breaks; remote inference and new SO-101 policies come in. ~1 session. 02 A, 07 §3. Near (line 29).
6. **The hand gate.** A camera sees a hand near the arm; the arm slows and stops. A safety rule: the pull request stays open. 05 P1, 07 §5. New.
7. **"Computer, make me a part."** Text → offline CAD (build123d-mcp, openscad-mcp) → preview → a person presses Print. 04 §10, 02 E, 07 §7. In ideas.
8. **A WLED light strip shows the robots' state to the room** (red = STOP, amber = moving). ~$50, 1–2 days. 06 A1. Near (line 168: the Raspbot's own strip).
9. **MuJoCo Playground: train SO-101 pick-cube in simulation, run it on so101-white.** Zero demonstrations. 03 E1, 07 §8. Near (line 297).
10. **A lab memory that the assistant writes and reads** (files first). 2–3 sessions. 03 B1. In ideas ("Shared lab memory").

Most urgent single finding: **LeLab's Calibrate button writes the green arms' calibration files and motors** (02 C.2). See "Quick wins".

## Quick wins (a week or less)

- **Add one checklist line for LeLab:** "Never press Calibrate or Delete on `SO-101_Green`." LeLab writes LeRobot's calibration folder and the motors' homing values. (02 C.2). The green rules are the builder's; the checklist line needs the builder's yes.
- **Quest controller vibration** (06 B1, 07 §1). WebXR `hapticActuators[0].pulse()`. lab-os does not use it now (checked with `grep` in `src/`).
- **NFC sticker tap** (07 §2). Write an https URL on a sticker at each screen. Web NFC cannot send phone to phone (05 §6).
- **LeRobot 0.7.1 upgrade** (07 §3). Fix `bus.broadcast_ping()` in `plugins/so101/setup.py`. Check the NVIDIA driver first (≥580.65).
- **WLED room light** (06 A1). Local JSON API, no cloud.
- **Persona humor and honesty settings** (04 §8, TARS). A prompt setting, 1 session.
- **AI-made robot sound set, stored offline** (06 B3), and spatial voice in the Quest (06 B2). 1–2 days each.
- **Pepper's ghost "hologram" of the live arm model** (04 §3). Under $30.
- **The card trick** (05 M1). A hidden camera and a vision model; 1–2 sessions.
- **One AI budget:** a hard spend limit on one OpenAI project for the lab's brains (01 §1, item 12). No code.

## Big bets (worth a semester)

- **Fast front, slow back voice** (03 A1, 07 §6). GPT-Live-1.1 is in the API since 2026-11-19 ($0.05/min active, $0.02/min standby; confirmed by search today). Then Reachy Mini as the persona's head (03 H4, $399–$499).
- **Sim-to-real with MuJoCo Playground, then VLA-JEPA in the policy comparison** (03 E1, C1). Needs the LeRobot upgrade. so101-white only: the Playground's real-arm program skips lab-os's safety layer.
- **"Say it, and the arm draws it" as the lab's signature demo** (05 F1). Start with a 45-point pen calibration (`robot-pintor-so101`), not inverse kinematics.
- **The lab's AI glasses (E.D.I.T.H.)** (04 §1). Start with a fake `/glasses` page. Then Even G2 ($599) + an ESP32S3 camera, or Meta Ray-Ban Display ($799).
- **A mobile arm: LeKiwi base for so101-white** (03 H3). About $250 more; an official LeRobot robot. It can go home after graduation.
- **The projected table around the arm** (04 §4). $150–500. It shows reach, limits and the AI's next target before a move.
- **Two arms with a clearance check that stops on stale feedback** (02 D.3). A safety-rule change: the pull request stays open.

## Things to rethink

- **`lerobot.async_inference` is gone in LeRobot 0.7.0** (released 2026-11-05; 0.7.1 on 2026-12-10). Ideas.md lines 182 and 258 name "LeRobot's async inference". The replacement is `lerobot[remote]` + `lerobot-policy-server` + `lerobot-rollout --inference.type=remote` (Zenoh). Confirmed in the release notes by search today.
- **`gpt-4o-mini-tts` also ends on 2027-01-06**, the same day as `tts-1-hd` (OpenAI's deprecations page, search today). Do not plan to go back to it. OpenAI names `gpt-realtime-2.1-mini` as the replacement, but that model does not take the speech endpoint (`/v1/audio/speech`). #675 Part 2 needs a Realtime or Live path, or another TTS. This is new since 07 §6.
- **"Skydive" is not confirmed.** 03 says OpenAI released Skydive on 2026-12-14 (17× faster computer use). Two searches today found no source for the name or the 17× number. Do not quote it. GPT-Live-1.1 is confirmed, and the "fast front, slow back" idea does not need Skydive.
- **Isaac Teleop is now Isaac Capture** (01, 02 B). `import isaacteleop` still works through 1.8. Its web client loads from the internet (the offline rule). Borrow `SO101ClutchRetargeter`'s logic only.
- **Do not run Hebbian RUA on a lab arm** (02 D). Its preflight wants P gain 32; LeRobot writes 16. Its setup writes registers and IDs. Borrow its fencing token only.
- **Our own recording page: check LeLab again first** (01 §1, 02 C). LeLab is now "the official graphical interface for LeRobot" and shows every camera of an episode. Build a lab-os page only for Quest and phone demonstrations.
- **Google's robotics plugin installs as plain agent skills** (01 §1). Its `so101-bringup` includes `calibrate.py`, which is forbidden on the green arms.
- **Do not buy a Leap Motion** (04 §2): end of life (search only). MediaPipe 1.4.0 covers the gestures.
- **CADAM is not offline** (07 §7): it needs cloud keys. Use build123d-mcp or openscad-mcp.
- **"Mind control" with a hobby EEG is blinks and jaw muscles** (05 F4). Use it only as a trigger for fixed, safe actions.
- **Use taught poses for visitor demos** (05, Ah Huat Barista). Model picture points were 25–50 mm off after the camera moved.

## Cool demos to try first

1. **"Say it, and the arm draws it"** (05 F1). Keep 10 ready drawings for "no internet".
2. **The card trick** (05 M1). Tell the secret at the end: it teaches how robots see.
3. **Tap the phone to move a page** (05 M3). No motion risk.
4. **The Raspbot brings the cube to the arm** (05 F3). It waits for the Raspbot accuracy work (#705, #706).
5. **The arm stops for your hand** (05 P1). Only after the builder reviews the safety rule.

05 §5 has a 10-minute show with these five. Two people: one presents, one stands at the arm with STOP. Setup: about 40 minutes.

## Questions for the builder

1. **The voice after 2027-01-06** (#675): (a) GPT-Live-1.1 as the fast front (recommended: it also gives "fast front, slow back"), (b) `gpt-realtime-2.1-mini` through the Realtime API, or (c) a local TTS (Kyutai Pocket TTS, 03 A3).
2. **The LeLab checklist line** ("never press Calibrate or Delete on `SO-101_Green`"): add it now, yes or no? (02 C.2)
3. **The NVIDIA driver on the lab desktop** (`nvidia-smi`): LeRobot 0.7 and MuJoCo Playground need 580.65 or later. Upgrade the driver, or stay on LeRobot 0.6.1?
4. **A 3D printer:** does the lab have one? Which kind: OctoPrint, Klipper or Bambu? (07 §7)
5. **A sticker tap from a phone without "May drive"** at a visitor event: (a) allow page moves only, or (b) no. (07 §2)
6. **Small hardware budget:** which ones? WLED strip (~$50), NFC stickers (~$10), a printed pen holder, touch pads (under $130), Reachy Mini ($399–$499).
7. **Glasses:** (a) the lab's Google Glass first, (b) a fake `/glasses` page, or (c) buy Even G2. (04 §1)

## The night's coverage

| File | Status | Notes |
|---|---|---|
| 01-existing-work.md | Done | One entry for each idea in `ideas.md`; 12 top findings. |
| 02-deeper-findings.md | Done | Deep items A–E and "big things 01 missed". |
| 03-next-level.md | Done | Ranked top 10. The "Skydive" claim is not confirmed (see above). |
| 04-sci-fi.md | Done | 18 items, ranked top 10. |
| 05-demos.md | Done | 18 demos, top 10, a 10-minute show. |
| 06-adjacent-tech.md | Done | Ranked top 10; many facts "search only". |
| 07-feasibility.md | Done | 8 ideas, near misses; a second pass at 10:45. |
| 00-morning-digest.md | Done | This file (the 12:30 UTC run; it replaces the catch-up agent's 11:15 version). |

**Extra branches:** none. `git branch -r` shows no `impromptu-research-NN` branch.

**Limits of the night.** The cloud sessions could not open many hosts (openai.com, arxiv.org, huggingface.co, shop pages). The files mark those facts "search only". Open those pages before a purchase or a decision. No code from the reports ran: every "works" or "breaks" comes from reading the source.

**Checked by search in this run:** LeRobot 0.7.0 removed `async_inference` (confirmed); `tts-1-hd` and `gpt-4o-mini-tts` end on 2027-01-06 (confirmed); GPT-Live-1.1 prices (confirmed); Skydive (not found).
