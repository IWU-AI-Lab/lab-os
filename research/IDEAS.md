# All research ideas, deduplicated (2026-12-17)

This file is the one list of the ideas from the five research rounds of 2026-12-15 (round 1: `00`–`07`; `round2/` to `round5/`). Each distinct idea is here one time. Duplicates and near-duplicates are combined into one entry, and each entry gives its sources. The reports had **143 idea sections** (each numbered idea counted one time; `01` is not counted, because it reviews the existing entries of `docs/plan/ideas.md`). This list has **64 distinct ideas**. **34 ideas are removed** (see "Removed" at the end); the other sections were combined. The reports stay as they are: they are the evidence and keep the details. Research only: nothing here is a plan or a decision.

How to read an entry: the name in bold, what it is and what a person can do with it, the key number, and the sources (`04 §3` = `research/04-sci-fi.md` section 3; `round2/12 §1` = `research/round2/12-sci-fi.md` section 1). "Better approach to: X" marks an idea that improves the entry X in `docs/plan/ideas.md`. A "safety rule" note means that the pull request stays open for the builder.

## The builder's picks

1. **The live mode.** One streaming session sees, hears and acts at the same time, as Skydive does on a desktop. You steer the robot or change the task while it works ("put the pen in the cup … no, stack the blocks"). Layers: local reflexes (≤ 300 ms), a motion executor per robot that takes a new goal at the next tick (≤ 50 ms), and a swappable live model (Gemini 4 Live first, about 1.3 s) that is never in the motion or safety path. Parts: a soft cancel, a `point()` call on the full picture, an object list, a servo grasp check. Goal: 80–90 % zero-shot on pen and cup (estimate). Executor changes are safety rules. Sources: round4/40 (the design), round4/41, round4/31, round4/32, round4/33, round3/21, round3/22, 03 A2.
2. **Palm delivery.** Hold out an open hand, palm up. The arm brings the object over the palm, lowers it until it is just above, and opens the gripper: the object drops onto the palm. No "let go" sentence and no fixed pose. Better approach to: the fixed `handover` pose and "let go" (the palm option is now also in the scrub nurse entry of `ideas.md`). Safety rule: motion toward a hand. Sources: round2/12 §1, round2/00 #1, round5/52.
3. **The reflex layer for talk.** A local turn predictor plays the persona's recorded "mm-hm", "go on" and "okay" in under 300 ms; the words of substance follow. Spoken "wait", "stop", "never mind", "slower" and "a bit left" act on a moving arm in under 300 ms through a local word match, with no model in the path (today about 4 s). "Freeze all motor functions" is one more phrase. It is an extra, never a replacement for STOP. Safety rule. Sources: round2/11 §2–3, round3/21 §4, round3/22 §4.3, 04 §16.
4. **The lab's own world model.** Train LeWorldModel (15M parameters, MIT licence, a few hours on one GPU) on the lab's own arm and Raspbot video. First use: a live "surprise" signal (a slip, a hand, a bumped camera) and "the Raspbot is stuck". Use it to detect surprise, not to plan: pretrained world models predict failures barely better than a copy of the first frame. Sources: round2/13 §1, round2/00 #3.
5. **The lab teaches itself.** Each successful AI task becomes a demonstration, and a small local policy (ACT) learns the skill at night. Then the skill runs with no internet and no cost for each call. In coach mode, you take over with the Quest when the policy goes wrong, and each correction trains it (safety rule). The builder's approach: feed the recorded task videos back into a vision-language model (ChatGPT, Claude, Gemini), so that it learns from what happened. Data aimed at failures took an SO-101 ACT from 40 % to 96.7 %. Sources: round2/13 §4–5, round2/00 #4.
6. **Feel without sensors.** A learned model of what the servos read in free air. The difference is touch: touch-down on an object's top, its weight, a bump, a slip. A blind test on another SO-101 got 10/10. It costs $0; tactile pads ($44–$128) are the paid fallback. Better approach to: the servo-load part of "Hidden sensor data the hardware already has". Sources: round2/13 §2, 03 H1.
7. **The robot Turing test (demo).** One task, three runs: a hidden person drives, a trained policy drives, an AI with tools drives. The visitors vote, and the reveal teaches teleoperation, imitation learning and AI planning. A NeurIPS 2026 "Puppet Test" fooled judges 8 of 30 times. Sources: round2/14 §1.
8. **See it now, not 0.4 s ago.** From game netcode and space telerobotics: the page draws where the arm or the Raspbot is going to be, over the late video. Driving over a phone hotspot becomes usable. Use it only when the robot has a plan ahead (a program or a planned path); live driving has nothing to draw ahead. Better approach to: the remote driving entries. Sources: round2/15 §2.
9. **Show me once.** Do the task one time with your own hands in front of the stand camera. The AI writes a program from the existing pick and place tools, says it back, and repeats it on new positions. Sources: round2/12 §2.

## Talk and voice

- **The room's echo canceller.** The brain removes its own voice from every microphone, also when the answer plays on another device. Chrome's echo canceller does not remove Web Audio playback, so full duplex cannot work in the lab without this. Sources: round2/11 §1.
- **The robot's state as a live stream into the talk.** The assistant talks while the arm works and says only what really happened, at the moment it happens ("I have it", "it slipped"). Sources: round2/11 §5.
- **The conversation bench.** Recorded lab talk plays into the brain, and the bench gives numbers for "human-like" (people's mean gap between turns is 208 ms) and the arm's real stop time. Build it first, so that each voice change has a number. Sources: round2/11 §8.
- **Who talks to whom, with no wake word.** The assistant knows when a person talks to it and when people talk to each other. It hands the object to the person who asked. Sources: round2/11 §6.
- **The arm starts before the sentence ends.** When a request is clear, the arm does only moves that it can undo (it opens the gripper, it looks), and it commits at the end of the turn. It conflicts with "Say before moving"; safety rule. Sources: round2/11 §4.
- **A local full-duplex core for a room with no internet.** A 4B "duplex text" model on the lab desktop between streaming speech-to-text and a CPU voice (Kyutai Pocket TTS runs faster than real time on two CPU cores). Local speech-to-speech models are not ready (no tools, gated licences). Better approach to: the offline lite mode in "Voice beyond push-to-talk". Sources: round2/11 §7, 03 A3.
- **Spatial voice.** In the Quest, the voice comes from the robot that acts, and each robot's sounds come from its real place (Web Audio HRTF, offline, $0). Stereo panning does the same on the Newline. Sources: 06 B2.
- **Persona settings for humor and honesty.** Each persona gets Humor %, Honesty % and Sarcasm % in ⚙, written into its prompt, and a voice command sets them ("TARS, humor to 60 percent"). One session. Sources: 04 §8, 04 §16 (the hosts' tablet).
- **A robot sound set made with AI.** One consistent set of short sounds ("moving", "gripping", "done", "STOP", "a person must confirm"), made with Stable Audio Open Small and stored offline, with a variant for each persona. Sources: 06 B3.

## Touch, handover and teleop

- **Surgeon's hands for visitors.** Near the object, the Quest's hand motion scales down and a soft guide pulls the gripper onto the object. The help fades as the person gets better. From surgery, rehabilitation and the DJ crossfader. Sources: round2/15 §1.
- **Feel the grip through the white leader arm.** The leader arm's own servos push back when the follower's gripper closes on something, as in the da Vinci 5. No force sensor and no new device. It shares the servo touch signal with "Feel without sensors". Sources: round2/15 §3.
- **Quest controller vibration in teleop.** The controller buzzes on gripper contact, near a soft limit or the floor, and on STOP (WebXR `hapticActuators[0].pulse()`). $0, about one session; lab-os does not use it now. Sources: 06 B1, 07 §1, 00 #1.
- **Mirror and Drift.** Mirror: a webcam sees a visitor's upper body, and the left and right arms drive the two SO-101s through the same clutch and freeze as webcam teleop. Drift: two visitors share one arm (one owns shoulder and elbow, one owns wrist and gripper); safety rule. Sources: 04 §9, 05 M4.
- **Surrogate eyes.** Your head turns the Raspbot's camera. In the bigger version, one SO-101 holds a camera and follows your head while the other follows your hand (as in AV-ALOHA). Sources: round2/12 §6.

## A lab that learns

- **Night school.** At night, with no motion, the lab studies the day's failed AI tasks. In the morning it shows measured causes and proposed fixes for the builder to approve. It uses the robot's numbers first, because a VLM as the success judge scores 0.77 at best and is biased toward "success". Sources: round2/13 §6.
- **Skills on demand.** When a skill is missing, Claude Code writes it as a saved `run_program` function, the brain checks it (reach, floor, limits), and the lab keeps it. The first real run waits for a person's "Yes" at a lower speed (safety rule). Estimate: 3–8 min to a draft; a stored skill took a real pickup from 13/20 to 19/20. Sources: round5/53.
- **Check yourself.** so101-white finds out by itself that the stand camera moved or that the gripper changed, and it measures the camera again with the arm as the target, with no printed sheet. Sources: round2/13 §3.
- **The model bench.** One comparable number for each policy and each AI model on the lab's own tasks, for speed and for success. Candidates: SmolVLA (the local choice), VLA-JEPA (the cheapest world-model test), and the new VLAs with ready SO-101 checkpoints (NAT VLA, G0.5, MolmoAct2; these need LeRobot 0.7). Rent a GPU for training; 12 GB does not train π0.5 or GR00T. Sources: 03 D1, 03 D2, 03 C1, 02 F.3–F.4, round4/40, round4/32 §5.
- **Shadow mode.** A second AI quietly proposes each step of a real AI task, with no motion. The builder sees how often a local model would have done the same thing before it ever drives. From self-driving cars. Sources: round2/15 §8.
- **Levels and the robot gym.** A task becomes a game level with a start layout, a goal zone and an automatic check. Visitors, the AI and a trained policy play the same level, and each visitor run becomes training data. In the gym, the white arm resets the scene while the green arm runs its policy, so a policy gets a success rate in 15 minutes with no hand resets (safety rule). Sources: round2/15 §7, round2/14 §8.
- **Ctrl+Z for the table.** Say "undo that", and the arm puts each object back where the "before" picture of the last AI task showed it. "Reset level 3" restores a start layout. It uses the kept pictures, `find_object`, `pick_at` and `place_at`. Sources: round2/15 W1.

## Vision and showing

- **Aim and say.** Point a phone, the Quest or glasses at a robot or a screen, and "this one" means that device. Ray-Ban Display web apps now get the camera and the microphone; a fake `/glasses` page comes first. Even G2 has no camera, so it can only show a HUD. Better approach to: "Google Glass (Explorer Edition) as a display + camera". Sources: round2/12 §3, 04 §1.
- **Ghost plans before an AI move.** Before an AI move, two or three ghost plans play over the real arm (on the stand camera's picture, in the Quest, or projected on the table). You pick one or drag a waypoint, and the correction becomes a note for the robot's memory. A projector ($150–500) can also show the reach and the soft limits on the table. Better approach to: "Say before moving". Sources: round2/12 §5, 04 §4, 03 G1.
- **One hologram for everyone.** The three Quests see the same AR ghost arm, the driver's hand ray and the AI's target. The real arm is the shared anchor, so it works with no internet. Sources: round2/12 §4.
- **The broadcast view.** The Newline shows the stand camera's live picture with the gripper's shadow, the reach, the target and a replay, as TV draws the first-down line. The room sees what the Quest driver sees. Sources: round2/15 §6.
- **A hologram with no hologram display.** A webcam tracks one viewer's head, and the live 3D arms on the Newline shift with the head, as if behind glass (MediaPipe and Three.js, both vendored already). The cheaper variant: a Pepper's ghost sheet over a spare screen (under $30). Sources: round2/15 W2, 04 §3.
- **Body language and "look at me".** Named keyframe gestures ("nod", "tilt", "shrug", "point") over the shared joint names, played with the persona's answer, and robot eyes on a screen. A "look at me" mode turns the wrist camera to the nearest face at a slow speed. Keep the moves small and inside the functional moves (Apple's ELEGNT result). Sources: 04 §13, 04 §12, 05 M5, round2/14 cut list.
- **The bench camera operator.** A camera follows your hands while you solder or build, and your voice changes the view. The Newline or a remote student sees the close-up. Later, it writes the how-to guide for the next student. Sources: round2/14 §7.
- **The 3D printer watch.** A camera watches the printer. When a print fails, the core turns orange and the persona says so. Run Obico (AGPL-3.0) as a separate program. The lab has no 3D printer in `config/devices.yaml` now. Sources: 05 P4.
- **The lab's devices as a living 3D network.** The System Map in 3D: each device is a glowing node, a link pulses on each message, and a node turns red when it is offline. The same view opens in the VR hub (`3d-force-graph`, MIT, offline). Sources: 04 §6.

## Safety and trust

- **The interlocking.** From railway signalling: the table is split into zones, and a robot enters a zone only with that zone's token. Two arms and the Raspbot share a table, and a lost update means "no entry", not a crash. Add a clearance check that stops on stale feedback (Hebbian RUA skips it). Better approach to: "The AI drives both arms at the same time". Safety rule. Sources: round2/15 §4, 02 D.3, 00 big bets.
- **The MAGI vote.** Before an AI move, three different models get the plan, the picture and the limits, and each votes approve or deny with one reason. The hub shows three panels. The vote is advice only; STOP and the soft limits stay the safety layer. Sources: 04 §7.
- **The camera-in-use eye.** Each time an AI takes a camera picture, a small red eye shows on the core and on the screen near that camera, and Recent Actions says which camera and why. One session; it answers the deferred camera-privacy note. Sources: 04 §17.

## The Raspbot and two robots

- **The Raspbot as the arm's moving eye.** One AI task drives both robots. The car goes to a side view that the arm's cameras do not have, and an AprilTag on the arm's base gives positions in the arm's frame. Sources: round2/13 §7.
- **"Where did you see my screwdriver?"** The Raspbot drives a loop, captions frames with a small VLM on the brain, and stores the caption, the AprilTag position and the time (as NVIDIA ReMEmbR does). A question gives a place and a photo; a search pattern finds a hidden object. Sources: 03 B2, 05 P2.
- **The Raspbot brings the cube to the arm (demo).** "Bring the blue cube to the arm": the car drives to a marked dock, and the arm takes the cube from its tray and holds it out. Two robots, one brain, one sentence. No student project does this. It waits for the Raspbot accuracy work (#705, #706). Sources: 05 F3, 07 near misses.

## Demos

- **"Say it, and the arm draws it."** A visitor says a thing to draw; an LLM makes a line drawing; so101-white draws it with a pen, and the visitor keeps the card. Start from `robot-pintor-so101` (MIT, a 45-point pen calibration, not inverse kinematics). Keep 10 ready drawings for "no internet". Sources: 05 F1, 07 §4, 00 #4.
- **It knows what you touched.** You touch one of five identical cups while the arm looks away, and the arm picks your cup. A hidden thermal camera saw the heat of your fingers. Sources: round2/14 §2.
- **Bring your own object.** Show the camera your keychain one time and hide it among the lab's things. The arm finds it and gives it back: one look, no training, no name. Sources: round2/14 §3.
- **Words or a sketch become a brick build.** Say "a small bridge" or draw it on the Newline. An agent designs a valid build with BrickWright (MIT, a Claude skill), the Newline shows it in 3D, and the arm builds it. Sources: round2/14 §4.
- **It hears what is inside.** The arm shakes four identical closed tins, and a $15 contact microphone in the gripper hears coins, rice, dice or nothing. Sources: round2/14 §5.
- **Sort by the rules.** The arm sorts mixed items into bins. In the strong version, the AI reads each item, looks up the city's recycling rules on the web, shows the source and moves each item to its bin. The simple version sorts bricks by colour with one fixed program and a counter. Sources: round2/14 §6, 05 P3.
- **Magic with a hidden sensor.** The card trick: the persona names the visitor's card, and the arm slides it out of the spread. The shell game: the arm always lifts the right cup (a secret mark that only the wrist camera sees). Tell the secret at the end: it teaches how robots see. Sources: 05 M1, 05 M2.
- **The crowd drives.** Visitors vote from their phones on the next approved move, or each student owns one joint. In the bigger version, students at another university play a level on so101-white from a queue with codes ("Twitch plays"). A person in the lab keeps STOP; any tunnel needs the professor's and IT's yes. Sources: 05 P6, round2/15 W3.
- **The show console.** The visitor demo becomes a cue list, and the presenter presses GO on a phone. A missing device skips its cue, and a "puppet" panel lets the builder cover for the AI (from theatre's QLab). Two 10-minute show scripts exist: "From your words to a robot helper" and "What does the robot really know?". Sources: round2/15 §5, 05 §5, round2/14 "The show".
- **The robot snack counter.** A visitor says "one red, please" or taps a button, and the arm puts a red item from a taught tray slot into a cup. The winning hackathon story. Sources: 05 F6.

## Bodies and making

- **A mobile arm on a LeKiwi base.** so101-white on a LeKiwi base (about $180–$250 more), an official LeRobot robot, driven like the Raspbot plus the arm. It can go home after graduation. Sources: 03 H3, 00 big bets.
- **Reachy Mini as the persona's head.** J.A.R.V.I.S. or the Lab Assistant gets a small head on the desk that turns to the person who speaks ($399–$499, Apache-2.0). Sources: 03 H4, 00 big bets.
- **Soft fingers designed with the assistant.** TPU Fin Ray fingers (ParaFlex, under $20) for so101-white, designed and checked with `build123d-mcp`. A gentler grip for visitors and a real "made with the assistant" result. so101-white only: a new gripper needs a new calibration. Sources: 06 D2.
- **AmazingHand.** An 8-joint, 4-finger hand (under €200, Apache-2.0) as a new plug-in, and Quest hand tracking drives the fingers. Sources: 03 H2.

## Tools for building lab-os

- **The coding agent on GitHub, not on the brain.** The hub files an issue, and the Claude Code or Codex GitHub Action builds the pull request on GitHub's computer. The lab desktop stays free for the robots. Better approach to: "Coding agent". Sources: round2/16 §2.
- **LeRobot 0.7 in lab-os's own `so101` extra.** It gives remote inference, `/subtask` to change a policy's task during a run, and the new SO-101 VLAs. It breaks one call (`bus.broadcast_ping()`) and needs NVIDIA driver 580.65 or later. The builder (2026-12-15): stay on 0.6.1 until the lab trains several tasks. Better approach to: "Faster AI arm control" (the async inference it names is removed). Sources: 02 A, 07 §3, 01 §1, round3/22 §2.2, §4.4, round4/40.
- **MCP 2026-07-28 and a move preview app.** Move the brain's MCP server to the new specification (no session handshake; Tasks and MCP Apps are official extensions). An MCP App can show a robot's planned move as a small page inside the AI client, as a standard approval step. Sources: 03 G1.
- **Home Assistant as an optional gateway.** Home Assistant 2026.12 has a built-in MCP server, so lab-os gets lights, plugs and room sensors with no own drivers. Keep it off the safety path. Better approach to: "Smart plugs to power devices on/off". Sources: 06 A3.
- **The Primer.** lab-os teaches a new student how it works, with the real robots as the textbook and notes fixed in space next to each device. It still works for the next student after May 2027. Sources: round2/12 §7.

## Findings (not ideas)

- **Skydive is real.** OpenAI released it on 2026-12-14 in the ChatGPT macOS app (GPT-6.1 Terra with live desktop video and audio; "17× faster"). It has no API. Its two-stage safety (a fast probe flags, a slow reasoner checks only the flags) is a pattern for fast robot safety. Round 1's "not confirmed" was wrong. Open copies: Freefall (MIT) and Opensky (Gemini 4 Live, median 1.31 s from speech to action). Sources: 03, 00, round2/11, round3/21.
- **A cloud voice model alone cannot reach 300 ms.** GPT-Live answered in 2,445 ms median; about 1.4 s is the network. No system reacts to speech in under 300 ms end to end; a local reflex gives the fast feel. Sources: round2/11, round3/22.
- **LeRobot 0.7.0 removed `lerobot.async_inference`.** The replacement is `lerobot[remote]` + `lerobot-policy-server` + `lerobot-rollout --inference.type=remote`. `ideas.md` still names the old module. Sources: 01, 02 A, 00, round3/22.
- **`tts-1-hd` and `gpt-4o-mini-tts` end on 2027-01-06.** `gpt-realtime-2.1-mini` does not take `/v1/audio/speech`, so #675 needs a Realtime or Live path, or another TTS. Sources: 00, 07 §6.
- **LeLab's Calibrate button writes the green arms' calibration files and motors.** A checklist line ("never press Calibrate or Delete on `SO-101_Green`") waits for the builder's yes. LeLab is now LeRobot's official interface and shows every camera: check it again before a lab-os recording page. Sources: 02 C, 01, 00.
- **Do not run Hebbian RUA on a lab arm.** Its preflight wants P gain 32 (LeRobot writes 16), and its setup writes registers and IDs. Its fencing token exists already in `asker.py`. Sources: 01, 02 D, round2/15 cut list.
- **Isaac Teleop is now Isaac Capture.** Its web client loads from the internet (against the offline rule). Borrow `SO101ClutchRetargeter`'s logic only. Sources: 01, 02 B.
- **Google's robotics plugin installs as plain agent skills.** Its `so101-bringup` includes `calibrate.py`, which is forbidden on the green arms. Round 2 found wrong facts in the `ideas.md` entry on it (Hydrogen is a general model). Sources: 01, round2/16.
- **AMP1's code is public.** Stage 4 of the SO-101 robustness entry can borrow from it. AMP1 got 96.3 % with Opus 5.5 on a Franka, but 280 s a task; Haiku 5.5 got 51.6 %. Sources: 01, 02 D, round4/32.
- **On a low-cost arm, geometry decides.** On a real SO-101, a VLM with calibrated hand-eye geometry got 10/10, against 3–4/10 without. A faster loop does not make a static pick more accurate. No one publishes a success rate for a streaming model on a real arm. Sources: round4/32.
- **Large models now point well.** PixMo-Points2 F1: Gemini 4 Argon 89.0, Opus 5.5 82.6; the open Molmo3-4B gets 86.4. One-camera depth models are about 12 % wrong. Sources: round4/31.
- **The servo bus is not the limit; the Python event loop is.** A 6-servo sync read takes about 1 ms. Ruckig fits (MIT, about 3 µs a re-plan), but do not use its cloud waypoint feature. Sources: round4/33.
- **The 12 GB GPU limits training.** SmolVLA stays the local choice (no SmolVLA 2). π0.5 LoRA needs more than 22.5 GB. Big world models (Cosmos 3 Nano, Genie 4) do not fit. Sources: 03 C3, D1, round2/13 cut list.
- **"Make coffee" is not possible on an SO-101 today.** The realistic version is a redirect demo ("put the pen in the cup … no, stack the blocks"). Sources: round3/22 §4.
- **Use taught poses for visitor demos.** A barista project's picture points were 25–50 mm off after the camera moved; the vision pick of a small brick works about 10 % of the time. Sources: 05, round5/52.
- **CAD: connect the existing servers, do not build.** build123d-mcp and openscad-mcp work offline; CADAM needs cloud keys; Fusion's MCP server needs Windows or macOS. Sources: 01, 02 E, 07 §7.
- **Smaller facts.** OpenAI has hard spend limits per project (one AI budget with no code). LeRobot has an official phone teleoperator (`lerobot[phone]`). Voice Satellite picks the loudest kiosk against each kiosk's noise floor (borrow the method). Spark runs a 3D splat lab twin in WebXR. ExecuTorch-TensorRT needs JetPack 7.2 or later. Leap Motion is end of life (MediaPipe covers it). A hobby EEG reads blinks and jaw muscles, not thoughts. The SO-101 tip moves at about 0.5 m/s, too slow for catching. Sources: 01, 04 §2, 05, round2/14 cut list.
- **`ideas.md` has about 20 entries that are done, half done or out of date, and 12 groups that say the same thing twice.** Merging makes it about 25 % shorter. Sources: round2/16 §3–4.
- **Limits of the research.** No code and no model ran, so every speed on the lab's hardware is an estimate. Some sites did not open; the reports mark those facts "search only" or "unverified". Sources: 00, round2/00.

## Removed

**Rejected by the builder:**
1. The hand gate ("the arm stops for your hand"), and the mmWave radar zones, which do the same job: replaced by palm delivery (05 P1, 07 §5, 06 C1).
2. The WLED room light strip (06 A1).
3. MuJoCo Playground sim-to-real (03 E1, 03 E2, 07 §8).
4. The NFC sticker tap to move a page (04 §15, 05 M3, 07 §2).
5. The simple "fast front, slow back" voice: too simple; replaced by the talk ideas of round 2 (03 A1, 07 §6).
6. "Look, then reach" with Gemini Robotics-ER 2: seems out of date (round2/16 §2).
7. The Quest measures the room: already in `ideas.md` (round2/16 §2).

**Already in `docs/plan/ideas.md`:**
8. Tab-complete for the real world (round5/51).
9. The scrub nurse (round5/52).
10. Dum-E's tool tray: the scrub nurse's taught tray and "Hand me the cube" cover it (04 §11).
11. A lab memory that the assistant writes and reads: "Shared lab memory" (03 B1).
12. The assistant that remembers and follows you between screens: "Past conversations" and the nearest-screen wake word (04 §18).
13. "Computer, make me a part": "The assistant works in the engineers' programs" (04 §10, 02 E, 07 §7).
14. Photo to 3D model with Stable Fast 3D: the same entry, and "A photo as a 3D scene in the headset" (06 D1).
15. A live 3D map of the room from phones (Batman's sonar): "Hybrid 3D lab digital twin" (04 §5).
16. A phone scan of the lab as the device map: the same entry (06 C3).
17. Walk into a 3D scan of the lab: the same entry (05 F2).
18. Point in AR, and the arm goes there: "Point and 'move there' in the headset" (05 F5).
19. Grab the arm's 3D model in the air with gestures: "Hand gestures for the hub" (04 §2).
20. "Teach it in 5 minutes": the "Ways to teach a robot" demo (05 P5).
21. The Raspbot that follows you like a pet: "follow me" in "The Raspbot works alone" (05 M6).
22. The Raspberry Pi AI Camera on the Raspbot: the AI HAT+ in "The Raspbot works alone" (06 C2).

**Weak (a gadget, "buy product X", a toy with no use, or obvious):**
23. "Mind control" with an EEG headband: only blinks and jaw muscles (05 F4).
24. A small table swarm (toio cubes, ESP32 robots): a toy with no lab use (04 §14, 06 D3).
25. E-paper signs on each robot: a gadget (06 A2).
26. E-ink operator badges: a gadget (06 A4).
27. A watch that buzzes when a robot needs a person: a gadget (06 A5).
28. Desk knobs, a foot pedal, a Stream Deck and a SpaceMouse: "buy product X" (06 B4).
29. An EMG grip band: a gadget with no clear use (06 B5).
30. UWB positions for the Raspbot and people: hardware for little gain before 2027 (06 C4).
31. Humanoid kits: far above the budget, no use (03 H5).
32. A2A for several assistants: little gain before May 2027 (03 G2).
33. V-JEPA 2-AC planning ("imagine, then move"): research size, seconds a step (03 C2).
34. Skydive itself for the lab's computers: no API, macOS only (03 A4).

Not counted as ideas (their facts are in "Findings"): eye tracking, thermal and event cameras (06 B6, C5: the reports skip them), edge hardware prices (03 F1), the big world models (03 C3), Isaac Capture, LeLab and RUA (02 B–D).
