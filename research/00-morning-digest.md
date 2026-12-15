# Morning digest: the night of research on 2026-12-15

Research reports only. Nothing here is a plan or a decision. The builder decides what goes into `docs/plan/ideas.md`.

The catch-up agent wrote this digest at about 11:15 (America/Indianapolis) from files 01–07. Each item names its file. "New" means that `docs/plan/ideas.md` does not have it today (checked with `grep`). "In ideas" means that `docs/plan/ideas.md` has it or a close version.

## The 10 best ideas, ranked

| # | Idea | Cost, effort | File | ideas.md |
|---|---|---|---|---|
| 1 | **Quest controller vibration in teleop.** The controller buzzes on gripper contact, a soft limit and STOP. | $0, 1 session | 06 B1, 07 §1 | New |
| 2 | **Tap the phone on an NFC sticker, and the page moves to that screen.** No app; a sticker costs about $0.20. | ~$10, 2 sessions | 04 §15, 05 M3, 07 §2 | New (line 292 names only the Newline's reader) |
| 3 | **"Say it, and the arm draws it."** Voice → LLM drawing → so101-white draws with a pen; the visitor keeps the paper. | Pen holder, 3–4 sessions | 05 F1, 07 §4 | New |
| 4 | **Fast front, slow back voice.** A live voice model talks without pauses; a slower model calls the tools on a separate path. | API cost, 4–6 sessions | 03 A1, 07 §6 | In ideas ("Voice: an existing framework …") |
| 5 | **LeRobot 0.7.1 in lab-os's own `so101` extra.** One call breaks; remote inference and new SO-101 policies come in. | $0, ~1 session | 02 A, 07 §3 | In ideas (line 29: "needs a newer LeRobot") |
| 6 | **The hand gate.** A camera sees a hand near the arm; the arm slows and stops (150 ms watchdog). Safety rule: the pull request stays open. | $0, 2–3 sessions | 05 P1, 07 §5 | New |
| 7 | **"Computer, make me a part."** Text → offline CAD (build123d or OpenSCAD MCP) → preview → a person presses Print. | $0, 3–5 sessions | 04 §10, 02 E, 07 §7 | In ideas ("The assistant works in the engineers' programs") |
| 8 | **WLED light strip shows the robots' state to the room** (red = STOP, amber = moving). | ~$50, 1–2 days | 06 A1 | New |
| 9 | **MuJoCo Playground: train SO-101 pick-cube in simulation, run it on so101-white.** Zero demonstrations. | $0, 3–5 sessions | 03 E1, 07 §8 | New (line 297 is near) |
| 10 | **Lab memory that the assistant writes and reads** (files first). | $0, 2–3 sessions | 03 B1 | In ideas ("Shared lab memory") |

Close behind: the card trick (05 M1), the Raspbot brings the cube to the arm (05 F3), Reachy Mini as the persona's head (03 H4), touch pads on the white gripper (03 H1), the projected table around the arm (04 §4), the MAGI vote before an AI move (04 §7).

## Quick wins (one or two sessions, no robot motion)

- **Quest controller vibration** (06 B1, 07 §1). WebXR `hapticActuators[0].pulse()`; lab-os does not use it yet.
- **NFC sticker tap** (07 §2). Put an https URL on a sticker at each screen. Web NFC cannot send phone to phone (05 §6), so the sticker is the way.
- **A checklist line for LeLab** (02 C.2): "Never press Calibrate or Delete on `SO-101_Green`." LeLab's Calibrate button writes LeRobot's calibration folder and the motors. This is the most urgent finding of the night.
- **Persona humor and honesty settings** (04 §8, TARS). A prompt setting, 1 session.
- **AI-made robot sound set, stored offline** (06 B3). 1 day, $0.
- **Pepper's ghost "hologram" of the live arm model** (04 §3). Under $30, 1–2 sessions.

## Big bets (many sessions or new hardware)

- **Fast front, slow back voice** (03 A1). OpenAI GPT-Live-1.1 is in the API since 2026-11-19 (search only, about $0.05/min active). Skydive (2026-12-14, macOS app) is the "skydive" that the builder named; it has no API.
- **MuJoCo Playground sim-to-real** (03 E1, 07 §8). Its real-arm program has its own driver and calibration and skips lab-os's safety layer: so101-white only, never the green arms.
- **The lab's own AI glasses (E.D.I.T.H.)** (04 §1). Start with a fake `/glasses` page; then Even G2 ($599) + an ESP32S3 camera, or Meta Ray-Ban Display ($799).
- **LeKiwi base for so101-white** (03 H3). About $250 more for a mobile arm; an official LeRobot robot.
- **VLA-JEPA in the policy comparison** (03 C1). The realistic world-model test on the 12 GB GPU; it needs item 5 first.
- **The projected table around the arm** (04 §4). $150–500; shows reach, limits and the AI's next target.

## Things to rethink

- **`lerobot.async_inference` is gone in LeRobot 0.7.0** (01 §1, verified on PyPI today: 0.7.1 since 2026-12-10). Ideas that name it point at a removed module. Its replacement is `lerobot[remote]` (Zenoh).
- **Isaac Teleop is now Isaac Capture** (01, 02 B). `import isaacteleop` still works through 1.8; 1.9 is not released. The CloudXR web client loads from the internet (offline rule). Borrow `SO101ClutchRetargeter`'s logic; do not adopt the stack.
- **Do not run Hebbian RUA on a lab arm** (02 D). Its preflight wants P gain 32, LeRobot writes 16, and its setup writes registers and IDs. Borrow its fencing token only.
- **Two arms need a clearance check that stops on stale feedback** (02 D.3). RUA skips the check on stale feedback. A safety-rule change: the pull request stays open.
- **OpenAI ends `tts-1-hd` on 2027-01-06** (07 §6, issue #675). Plan the voice change before that date.
- **Do not buy a Leap Motion** (04 §2): end of life (search only). MediaPipe 1.4.0 (verified on PyPI today) covers the gestures.
- **CADAM is not offline** (07 §7): it needs cloud keys. Use build123d-mcp or openscad-mcp.
- **"Mind control" with a hobby EEG is blinks and jaw muscles** (05 F4). Show it only as a trigger for fixed, safe actions.
- **Use taught poses for visitor demos** (05, Ah Huat Barista): model picture points were 25–50 mm off after the camera moved.

## Demos to try first (at most 5)

1. **"Say it, and the arm draws it"** (05 F1). Keep 10 ready SVGs for "no internet".
2. **The card trick** (05 M1). A hidden camera and a vision model; tell the secret at the end.
3. **Tap the phone to move a page** (05 M3). No motion risk.
4. **The Raspbot brings the cube to the arm** (05 F3). Depends on the Raspbot accuracy work (#705, #706).
5. **The arm stops for your hand** (05 P1). Only after the builder reviews the safety rule.

05 §5 has a 10-minute show with these five: "From your words to a robot helper". Two people: one presents, one stands at the arm with STOP. Setup: about 40 minutes.

## Questions for the builder

1. Does the lab have a 3D printer? Which kind: OctoPrint, Klipper or Bambu? (07 §7)
2. Which NVIDIA driver does the lab desktop run (`nvidia-smi`)? LeRobot 0.7 and MuJoCo Playground need 580.65 or later. (07 §3, §8)
3. May a phone without **May drive** move pages with a sticker tap at a visitor event? (07 §2)
4. Do you want the LeLab line ("never press Calibrate or Delete on `SO-101_Green`") in the lab checklist now? (02 C.2)
5. Is there budget for small hardware: a WLED strip (~$50), NFC stickers (~$10), a pen holder print, touch pads (under $130), Reachy Mini ($399–$499)?
6. For glasses: use the lab's Google Glass first (ideas.md), or a fake `/glasses` page, or buy Even G2? (04 §1)

## Coverage

| File | State | Notes |
|---|---|---|
| 01-existing-work.md | Done | Local agent, 02:37. |
| 02-deeper-findings.md | Done | All five deep items (A–E) and "big things 01 missed". |
| 03-next-level.md | Done | Ranked top 10; Skydive confirmed (search only). |
| 04-sci-fi.md | Done | 18 items, ranked top 10. |
| 05-demos.md | Done | 6 futuristic, 6 practical, 6 magical; top 10; 10-minute show. |
| 06-adjacent-tech.md | Done | Ranked top 10; many facts "search only" (shop pages blocked). |
| 07-feasibility.md | Done | 8 ideas, near misses, questions; a second pass at 10:45. |
| 00-morning-digest.md | Done | This file (catch-up agent, 11:15). |

**Limits of the night.** The cloud sessions could not open many hosts (openai.com, arxiv.org, huggingface.co, shop pages, docs.nvidia.com). The files mark those facts "search only". Open those pages before a purchase or a decision. No code from the reports ran; every "works" or "breaks" comes from reading the source.
