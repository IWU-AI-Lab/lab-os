# Cool demos: futuristic, practical, magical (research of 2026-12-15)

Research only. Nothing here is a plan or a decision. A cloud agent wrote it overnight with no questions to the builder.

**How to read the marks.** "Verified" means that I opened the live page on 2026-12-15 and saw the fact; the link follows. GitHub numbers come from the repository's web page (the GitHub API was closed to other repositories in this session). "Search only" means that only search-result summaries gave the fact. "Speculation" is my own opinion. These hosts did not open in this session: `huggingface.co`, `amd.com`, `seeedstudio.com`, `*.github.io` project pages, and some blogs. So the official LeRobot hackathon winners list (a Hugging Face Space) is not checked here.

**Form of each demo:** what the visitor sees → why it impresses → what lab-os has and what is missing → setup time and risk → projects to copy → wow (1–5) and practical (1–5).

## Top findings

1. **"Say it, and the arm draws it" is the best new demo.** A voice prompt goes to an LLM, the LLM makes a line drawing, and so101-white draws it with a pen. The visitor takes the paper home. Two 2026 SO-101 projects do this already (verified, both small): `robot-pintor-so101` (MIT, LLM to SVG to strokes) and `so101-playground` (Apache-2.0, numpy IK from the SO-101 URDF, a drawing app with a Simulate button).
2. **The best safety demo is "the arm stops for your hand".** The Pathfinder hackathon project (SO-101, 2026, verified) slows and stops the arm when a camera sees a hand come near, with a 150 ms watchdog. It is a new safety rule, so its pull request stays open for the builder.
3. **Hackathon winners in 2025–2026 are mostly small, real tasks with one clear story:** a bartender, a barista that takes spoken orders, package sorting with a barcode scan, a feeding robot, circuit building (search only, plus verified READMEs). They are not large general robots. lab-os can show the same kind of story with its existing tools.
4. **The "Ah Huat Barista" project (2026, verified) is very close to lab-os:** a spoken order goes to Gemini, which runs fixed skills on an SO-101 through Hebbian RUA. Its main lesson: Gemini's picture points were 25–50 mm off after the camera moved, so the good runs used taught poses. Use taught poses for every visitor demo.
5. **Magic demos need a hidden sensor, not a better robot.** The robot shell game repo (BSD-3, verified) wins because a secret mark is on the right cup. A card trick with a hidden camera and a vision model is the cheapest "magic" demo for lab-os. Tell the visitors the secret at the end: it teaches how robots see.
6. **Web NFC cannot send a page from phone to phone** (no peer-to-peer mode; Chrome on Android only, search only). The builder's "tap a phone near one screen, then near another" gesture works with cheap NFC stickers on each screen instead.
7. **"Mind control" with a hobby EEG headband is really blinks and jaw clenches** (muscle signals). One project author says that thought detection with a Muse is "extremely difficult" (search only). Show it only as a trigger for fixed, safe actions.
8. **Nothing good exists for "a mobile robot brings an object to an arm" at a student scale.** I found only patents and papers. The Raspbot-to-arm handover is lab-os's own demo to build.

---

## 0. What the lab showed already (do not repeat as "new")

The demo of 2026-12-04 (`docs/plan/demo-plan.md`, `docs/plan/demo-features.md`) showed: the hyperspace startup and the core; the voice assistant with personas; pages on any screen; the Command Center; the Quest driving an arm (VR and AR ghost); webcam control; the AI tools (`pick_at`, `run_program`, "Pick up the cube"); "Hand me the cube" (about 1 in 10); visitor mode with "Ask me to wave"; tic-tac-toe with Claude Code (slow); the trained SmolVLA policy on the green arm (about 3 in 10); the Raspbot with labels, VR driving and AI driving.

`research/04-sci-fi.md` already covers glasses, a Pepper's ghost hologram, a projected table, a 3D lab map and a 3D device network. This file refers to them and does not repeat them.

## 0.1 Safety rules for every demo here

These come from `SAFETY.md` and `AGENTS.md`:
- One person at the controls. The others stay outside the arm's reach. An operator stands next to the arm with STOP in reach.
- **Only approved demo commands.** No free-form AI control of motion with visitors. So every visitor demo below uses fixed, taught poses or a fixed menu.
- **Never use the green arms without the builder.** Every demo below uses so101-white, an xArm or raspbot1.
- The Raspbot: stay near it, close the way to stairs, and keep STOP in reach. It has no side or back sensor.
- A demo that adds a new safety rule (for example the hand gate in P1) is a critical pull request. It stays open for the builder.

---

## 1. Futuristic demos (it looks like the future)

### F1. "Say it, and the arm draws it"

**The visitor sees:** The visitor says "draw a cat on a skateboard". The core shows four small sketches on the Newline. The visitor taps one. so101-white picks up a pen and draws it on a card in about 2–4 minutes (speculation). The visitor takes the card home. A variant: "draw me" takes a photo and draws a line portrait.

**Why it impresses:** Voice, AI and a robot make one physical object. The visitor keeps proof of the visit. It works in silence too (typed prompt).

**lab-os has:** the voice and the personas; the IK and `move_to`; the floor, the soft limits and the speed cap; the SO-101 Monitor (a 3D preview); `run_program`; pages on the Newline and phones.
**Missing:** a pen holder (3D print, with a spring so that small height errors do not push hard on the paper); a paper calibration (touch 4 corners, or a grid as `robot-pintor-so101` does); an SVG-to-path step (linedraw or vpype); a fixed "draw" program with a speed limit for the pen moves. The pen tip must reach the paper below the floor of 0.8 cm: mount the pen so that it extends more than 0.8 cm below the jaws, and the floor rule stays as it is (speculation; check it on the fake arm first).

**Setup and risk:** 15 minutes (tape the paper, check the pen). Low risk: slow, small moves above the table. The LLM only makes a picture; it never moves the arm.

**Projects to copy (verified):**
- `itsguzman48/robot-pintor-so101` (MIT, 0 stars, LeRobot Bilbao II hackathon): prompt → LLM (Groq, Gemini, OpenRouter or Claude) → 4 sketches → SVG → mm strokes. It uses 45 calibration points per marker because its IK error was 4–6 mm. https://github.com/itsguzman48/robot-pintor-so101
- `anil431/so101-playground` (Apache-2.0, 0 stars): IK from the official SO-101 URDF with numpy only; a drawing app with Locate centre, Draw, STOP and Simulate; it refuses to start with a hot motor and stops when a joint lags 20°. https://github.com/anil431/so101-playground
- `LingDong-/linedraw` (MIT, 884 stars): photo → polyline-only SVG with an optimized stroke order. https://github.com/LingDong-/linedraw
- `abey79/vpype` (MIT, 993 stars): merges, sorts and simplifies plotter lines. https://github.com/abey79/vpype
- Portrait robots for events: Pankraz Piktograph (Raspberry Pi news) and PantoDraw (Robopoly, webcam → Canny edges → one pen path; verified, 1 star). https://github.com/Robopoly/PantoDraw

**Wow 5 / Practical 2.**

### F2. Walk into a 3D scan of the lab (Gaussian splat in the Quest)

**The visitor sees:** In the Quest, the visitor stands inside a photo-real 3D copy of the lab. The live 3D model of so101-white moves inside the copy, at the same place as the real arm.

**Why it impresses:** Gaussian splats look like a photo you can walk into. With a live robot inside, it is a "digital twin".

**lab-os has:** the VR hub, the arm's 3D model with live joint angles, three.js pages.
**Missing:** a scan (phone video → a splat on the desktop's GPU); the Spark library vendored in `src/lab_os/web/vendor/` (offline rule); a way to align the scan with the arm (3 points). No frame-rate data for the Quest 3 exists (search only): measure it.

**Setup and risk:** 0 minutes at the event (the scan is made before). No motion risk: it only watches.

**Projects to copy:** `sparkjsdev/spark` (MIT, 4.1k stars, version 2.4.0 on the page; verified). https://github.com/sparkjsdev/spark. Spark runs on WebGL2 and says it supports VR (search only). This is the visual part of the idea "Hybrid 3D lab digital twin" in `docs/plan/ideas.md`; `research/04-sci-fi.md` §5 covers the live point cloud.

**Wow 4 / Practical 2.**

### F3. Two robots work together: the Raspbot brings the cube to the arm

**The visitor sees:** The visitor says "bring the blue cube to the arm". raspbot1 drives across the floor or the table with the cube in a small tray. It stops at a marked place next to so101-white. The arm takes the cube from the tray and holds it out to the visitor.

**Why it impresses:** It is a small copy of the 2026 company demos (robots that hand objects to each other; search only for Gemini Robotics 2). Two different robots, one brain, one sentence.

**lab-os has:** the Raspbot's AI driving and labels; `pick_at` and "Hand me the cube" on so101-white; one controller for each robot; STOP on every page.
**Missing:** a tray on the Raspbot; a dock (tape marks, or an AprilTag that the stand camera sees); a taught pose for "cube in the tray at the dock"; one fixed program that runs the steps in order. The arm moves only when the car stands still at the dock (a rule for this program).

**Setup and risk:** 20 minutes (dock marks, a test run). Medium risk: the car moves near the arm. Keep the arm parked while the car drives.

**Projects to copy:** I found no student project (searched "mobile robot delivers to robot arm", LeKiwi, AprilTag dock). The nearest are a patent for a fixed arm that moves objects between mobile robots (US 9927815, search only) and LeKiwi in LeRobot (a mobile base with its own arm). This is lab-os's own demo.

**Wow 4 / Practical 3.**

### F4. "Mind control" with an EEG headband (as a trigger only)

**The visitor sees:** The visitor wears a headband. A strong blink makes the arm wave. A jaw clench opens or closes the gripper.

**Why it impresses:** It looks like brain control. The honest message: "the headband reads muscle signals at your eyes and jaw".

**lab-os has:** the wave (`config/gestures.yaml`) and the gripper tools; STOP.
**Missing:** a headband (Muse 2 or similar; price not checked); an OSC reader that sends one fixed command per event. Never use it for continuous motion.

**Setup and risk:** 10 minutes. Low risk with fixed actions. False triggers happen (speculation): use a confirm (two blinks).

**Projects to copy:** `NazimBL/EEG-Controlled-Robot` (Muse 2, blink and jaw-clench heuristic plus an ML classifier, 11 stars, no license; verified). https://github.com/NazimBL/EEG-Controlled-Robot. Its author says that blinks and jaw clenches are easy and thought detection is very difficult (search only). The WALL-E Devpost project uses a jaw clench to grasp (search only).

**Wow 4 / Practical 1.**

### F5. Point in AR, and the arm goes there (shared view)

**The visitor sees:** A visitor in the Quest sees the AR ghost over the real arm. The visitor points the controller at a spot on the table and presses a button. A target ring shows; the arm moves to it. Other visitors see the same view on the Newline ("the Quest's view on another screen").

**Why it impresses:** "Point and it goes" is how people think robots should work.

**lab-os has:** Enter AR with the ghost arm; the Quest view on another screen; `move_to` with the floor and limits.
**Missing:** the ray-to-table point and the confirm step. This is the idea "Point and 'move there' in the headset" in `docs/plan/ideas.md`. Show the target first, then move ("Say before moving").

**Setup and risk:** 10 minutes (align the AR ghost). Low-medium risk: one fixed height above the table, slow speed.

**Projects to copy:** none needed; the parts exist in lab-os.

**Wow 4 / Practical 3.**

### F6. The robot snack counter (order by voice or phone)

**The visitor sees:** The visitor scans a QR code, says "one red, please" or taps a button. The persona answers. so101-white picks a red wrapped candy or a red cube from a tray and puts it in a cup at the handover place.

**Why it impresses:** Hackathon winners in 2025 and 2026 chose this story (an AI bartender, a barista). It feels like a real service.

**lab-os has:** the colour finder (`config/colours.yaml`), `pick_at`, the handover pose (`config/handover.yaml`), the phone remote, the personas, visitor mode.
**Missing:** a fixed menu tool ("serve red / blue / green") with taught tray positions; a tray with one slot per colour. Use taught poses, not picture points (the barista project's lesson).

**Setup and risk:** 15 minutes. Low-medium risk: fixed moves only, the visitor takes from the handover place. Food: use wrapped candy only.

**Projects to copy:**
- `ziyouledi/Hebbian-Robotics-Hackathon` ("Ah Huat Barista", 0 stars, no license; verified): QR code → voice order → a `place_order` tool → Gemini plans fixed skills (preflight, locate, grasp, lift, pour, drop, retreat) on an SO-101 through Hebbian RUA; the voice order was right on 11 of 12 test clips. https://github.com/ziyouledi/Hebbian-Robotics-Hackathon
- The AI bartender with two SO-101s (LeRobot hackathon 2025, a winner in Munich; search only).

**Wow 4 / Practical 2.**

---

## 2. Practical demos (it solves a real lab task)

### P1. "The arm stops for your hand" (the hand gate)

**The visitor sees:** The arm does a slow task. The visitor puts a hand toward it. The arm slows, then stops, before the hand is near. A red ring shows on the Monitor. When the hand goes away, the arm waits for a person to press Resume.

**Why it impresses:** It answers the first visitor question: "is it safe?". It also makes later visitor demos safer.

**lab-os has:** the stand camera and the wrist camera; MediaPipe hands in the browser (webcam control); STOP that freezes and holds; Resume on AI Control.
**Missing:** a hand detector on the stand camera on the brain; a distance from the hand to the arm; a stop with a watchdog (a stop when the camera stalls). It is a new safety rule: the pull request stays open for the builder.

**Setup and risk:** 5 minutes. It lowers risk. It is not a certified safety device: STOP and the power plug stay the real stops.

**Projects to copy:** `Liamostudio/Pathfinder` (SO-101, Meta Global AI Developer Hackathon, 0 stars, **no license**, so copy ideas only; verified): a CPU MediaPipe hand gate with two calibrated cameras slows and stops the arm; a 150 ms watchdog and latched stops; after a stop it needs an explicit "carry on"; tested on the real arm only with a slow single-joint sweep; "not certified". https://github.com/Liamostudio/Pathfinder

**Wow 3 / Practical 5.**

### P2. "Where did I leave the screwdriver?" (the Raspbot searches)

**The visitor sees:** A visitor hides a known object (a toy, a screwdriver) somewhere on the floor. The visitor asks "find the screwdriver". raspbot1 drives a search pattern, stops when it sees the object, and the hub shows the picture with a label.

**Why it impresses:** It is a real use (lost tools), and the car shows that it "thinks" (it turns, looks, decides).

**lab-os has:** the labels detector, AI driving with goals (issue #658), the slower approach (issue #706), the front stop.
**Missing:** a fixed search pattern; a memory of where the car saw things ("Spatial memory for the Raspbot" in `research/03-next-level.md` B2); a detector class for the object (or the Raspbot labels model from `config/labels.yaml`).

**Setup and risk:** 10 minutes (clear the floor). Medium risk: the car moves by itself for minutes. Stay near it; close the way to stairs; pick up cables.

**Projects to copy:** see `research/03-next-level.md` B2 and `research/01-existing-work.md` → "The Raspbot works alone" (YOLO26n, RF-DETR). No ready "find my object" project for this car was found.

**Wow 4 / Practical 4.**

### P3. Sort the parts

**The visitor sees:** The visitor pours mixed LEGO bricks (or screws, or resistors in bags) on the table. The arm sorts them by colour into bins, one by one. A counter on the Newline counts each colour.

**Why it impresses:** It is a real lab chore. Two AMD hackathon winners (Paris, 2025) built package sorting with SO-101s (search only); the Intel ERH 2026 RobotX project sorts defective Duplo bricks (verified, but its code is "coming soon").

**lab-os has:** the colour finder, `pick_at`, `run_program`, AI Tasks with time and cost limits.
**Missing:** bin poses; a loop "find the next brick, pick it, drop it in its bin" as one fixed program (no LLM in the loop for speed); a count display.

**Setup and risk:** 10 minutes. Low-medium risk: the same moves again and again; the visitor stays out of reach while it runs.

**Projects to copy:** `Camedpc/RobotX-intel-physical-ai-hackathon` (MIT; verified; plan only). https://github.com/Camedpc/RobotX-intel-physical-ai-hackathon

**Wow 3 / Practical 4.**

### P4. The 3D printer watch

**The visitor sees:** A camera watches the lab's 3D printer. When a print fails ("spaghetti"), the hub's core turns orange, the persona says "The print on the printer looks wrong", and the phone shows the picture.

**Why it impresses:** It saves real time and plastic. It shows that the brain is useful when nobody watches.

**lab-os has:** cameras on any computer, the hub's news, the phone page, the persona's voice.
**Missing:** Obico's detection server (self-hosted) and a small reader of its result. Obico is AGPL-3.0: run it as a separate program, do not copy its code into lab-os.

**Setup and risk:** 20 minutes. No motion risk.

**Projects to copy:** `TheSpaghettiDetective/obico-server` (AGPL-3.0, 2.0k stars; verified). https://github.com/TheSpaghettiDetective/obico-server. It runs on a PC or a Jetson; no picture leaves the network when it is self-hosted (search only, from Obico's own blog).

**Wow 2 / Practical 5.**

### P5. "Teach it in 5 minutes" (and "here is one I trained before")

**The visitor sees:** A visitor drives so101-white with the white leader arm and puts a cube in a cup, 5 times. The screen shows the recorded episodes. Then the operator starts a policy that the lab trained before on the same task, and the arm does it alone.

**Why it impresses:** It shows how robots learn today (imitation learning) in a way a visitor can feel. A TV cooking show uses the same trick ("here is one I made before").

**lab-os has:** so101-white with its own leader (`so101-white-leader` in `config/devices.yaml`); LeLab and the Training page; "Run the trained policy" (for the green arm today).
**Missing:** a policy trained on so101-white (never the green arm without the builder); a "record 5" view for visitors. Training takes about 2 hours on the RTX 5070 for 50 demos (`demo-features.md`), so it cannot be live.

**Setup and risk:** 15 minutes. Medium risk: a learned policy can move in ways nobody planned (the green policy succeeds about 3 in 10). Slow speed cap; operator at STOP.

**Projects to copy:** `ronantakizawa/circuitrobot` (38 stars, no license; verified): 35 episodes per task, ACT beat Diffusion, about 10–40 % success in informal tests. https://github.com/ronantakizawa/circuitrobot. This is the idea "Ways to teach a robot" in `docs/plan/ideas.md`.

**Wow 3 / Practical 4.**

### P6. The class votes (crowd control from phones)

**The visitor sees:** Each visitor opens a page on a phone. The screen shows four choices ("left bin", "right bin", "wave", "home"). Everyone votes for 5 seconds. The arm does the winner. A variant for a class: each student owns one joint.

**Why it impresses:** Everyone takes part, not only one person in the headset. It teaches joints and teamwork.

**lab-os has:** phones as screens, named poses, "who may drive" (phones normally only watch).
**Missing:** a vote page; the brain counts the votes and starts one approved move. The phones never drive directly, so the rule "only approved demo commands" stays. The "each student owns a joint" variant needs small fixed steps per tap.

**Setup and risk:** 10 minutes (a QR code to the vote page). Low risk with named poses.

**Projects to copy:** a CMU student project where several stations each move one joint to pick blocks (search only); MIT's "Muscles" arm where a web vote picks the next move (Instructables, search only).

**Wow 3 / Practical 3.**

---

## 3. Magical demos (people do not see how it works)

### M1. The card trick: "the Lab Assistant knows your card"

**The visitor sees:** The visitor picks a card, looks at it, and puts it face down on the table. The persona says "Your card is the seven of hearts." Then so101-white slides that card out of a spread of five.

**Why it impresses:** It feels like mind reading. At the end, the operator shows the secret: the wrist camera (or a small camera under a glass part of the table) saw the card, and a vision model read it. The visitor learns how robots see.

**lab-os has:** the wrist and stand cameras, `camera_snapshot`, the vision models, the personas, `pick_at`.
**Missing:** a fixed "read the card" step (a vision model is good at this; speculation) and a fixed "slide the card" move with taught positions for the spread.

**Setup and risk:** 10 minutes. Low risk (small moves, fixed positions).

**Projects to copy:** Trixsy, a card-finding magic robot at the University of Zurich's sensors group (search only); a robotic poker dealer that reads cards with vision (Roboflow blog, search only). Nothing to copy as code; the parts are in lab-os.

**Wow 5 / Practical 1.**

### M2. The shell game that the robot always wins

**The visitor sees:** Three cups, one ball. The visitor shuffles the cups as fast as possible. The arm lifts the right cup every time.

**Why it impresses:** People think that a robot cannot follow a fast shuffle.

**lab-os has:** the stand camera, the colour finder, `pick_at`.
**Missing:** the secret. Two options: (a) the stand camera tracks the cups during the shuffle (honest, but it can lose a cup when hands cover it); (b) a secret mark on the inside rim of the cup with the ball, which only the wrist camera sees when it looks down (the magician's way). Option (b) is more reliable (speculation).

**Setup and risk:** 10 minutes. Low risk: the arm lifts light cups at a fixed height.

**Projects to copy:** `steven-swanbeck/robot_shell_game` (UR3 + RealSense, ROS 1, BSD-3, 1 star; verified): the handler secretly marks the target shell, and the robot finds the mark. https://github.com/steven-swanbeck/robot_shell_game

**Wow 4 / Practical 1.**

### M3. Tap a phone on one screen, then on another (the builder's gesture)

**The visitor sees:** The operator taps a phone on the Newline. The phone now shows the Newline's page. The operator taps the phone on a Pi touch screen. The page jumps to the Pi screen.

**Why it impresses:** It is the "throw a window to another screen" moment from films, with a real phone. It is the gesture in `docs/plan/builder-vision.md`.

**lab-os has:** named devices, Open on…, the phone remote.
**Missing:** an NFC sticker (NTAG, a few dollars; speculation) on each screen with a URL such as `https://<brain>/tap?screen=newline`; a small page that remembers the last screen and moves the page. **Web NFC has no phone-to-phone mode** and works only in Chrome on Android (search only, Chrome docs). A sticker with a plain URL also opens on iPhones without an app (my own knowledge; check it). Only a page moves: control of a robot never moves with it (`builder-vision.md`).

**Setup and risk:** 5 minutes. No motion risk.

**Projects to copy:** none needed. Chrome's Web NFC guide (search only): https://developer.chrome.com/docs/capabilities/nfc

**Wow 4 / Practical 3.**

### M4. The arm that copies you from across the room

**The visitor sees:** A visitor stands 2 m from the arm with no headset and no device. The visitor raises a hand and opens and closes it. The arm follows the hand and opens and closes the gripper. The webcam is hidden in a box.

**Why it impresses:** No visible link between the person and the robot. Reveal the camera at the end.

**lab-os has:** Webcam Control (a bare hand, 🧪), the clutch logic, the freeze when the hand is lost.
**Missing:** a longer reach for the hand tracker (MediaPipe works at 2 m only with a good camera and light; speculation); a fixed "show" mode with a low speed cap.

**Setup and risk:** 10 minutes. Medium risk: a visitor drives the arm. Keep the speed cap low and the operator at STOP.

**Projects to copy:** student projects where an SO-101 copies dance moves with pose estimation (slides only, search only); `chichonnade/Vision-Based-Hand-Shadowing` (SO-101 + RealSense, search only).

**Wow 4 / Practical 2.**

### M5. The arm that talks with its body

**The visitor sees:** While the persona speaks, the arm moves a little like a person: it nods on "yes", tilts the wrist on a question, and points at the visitor's screen on "look there".

**Why it impresses:** People feel that the robot is alive. Small body moves change how people feel about a robot (speculation).

**lab-os has:** the wave and the gesture list (`config/gestures.yaml`, with the floor and the speed cap); the persona's speech events; visitor mode.
**Missing:** a few more short gestures (nod, tilt, point); a mapping from the answer's words or mood to a gesture. Same rules as the wave: only from the brain's own computer.

**Setup and risk:** 0 minutes once built. Low risk: small fixed moves near `ready`.

**Projects to copy:** `rokbenko/roboglot` (Apache-2.0, 305 stars; verified) shows an LLM-planned wave on a real SO-101; lab-os already has its own wave. https://github.com/rokbenko/roboglot

**Wow 4 / Practical 1.**

### M6. The Raspbot that follows you like a pet

**The visitor sees:** The visitor says "follow me". raspbot1 turns its camera to the visitor and follows at about 1 m. When the visitor stops, it stops. When the visitor says "stay", it stays.

**Why it impresses:** Pet-like behaviour feels magical to children and adults.

**lab-os has:** the labels detector (a "person" class, check it), AI driving, the front stop at 20 cm, the slower approach from 1 m, Max Speed.
**Missing:** a follow behaviour (keep the person's box at one size and in the centre); a stop when the person leaves the picture (the drive already ends when the detector loses the object for 0.5 s).

**Setup and risk:** 5 minutes. Medium risk: the car moves near feet. Use 25 % speed and an open floor.

**Projects to copy:** Donkeycar for learning to drive (MIT; see `research/01-existing-work.md`). No ready "follow me" project for this car was found.

**Wow 4 / Practical 2.**

---

## 4. Ranked top 10

The rank weighs wow, practical value, what lab-os has already, setup time and risk.

| Rank | Demo | Kind | Wow | Practical | Build effort (speculation) | Why this rank |
|---|---|---|---|---|---|---|
| 1 | F1 "Say it, and the arm draws it" | Futuristic | 5 | 2 | 3–4 sessions + a printed pen holder | A take-home result; low risk; two projects to copy. |
| 2 | P1 "The arm stops for your hand" | Practical | 3 | 5 | 2–3 sessions, then the builder's review | It makes every other visitor demo safer. |
| 3 | M1 The card trick | Magical | 5 | 1 | 1–2 sessions | Cheap, strong, and teaches vision at the reveal. |
| 4 | F3 The Raspbot brings the cube to the arm | Futuristic | 4 | 3 | 3–4 sessions | Two robots, one brain: lab-os's main idea in one scene. |
| 5 | M3 Tap the phone to move a page | Magical | 4 | 3 | 1 session + stickers | The builder's own gesture; no motion risk. |
| 6 | F6 The robot snack counter | Futuristic | 4 | 2 | 2 sessions | The winning hackathon story; uses existing pick and handover. |
| 7 | P2 "Where did I leave the screwdriver?" | Practical | 4 | 4 | 3–4 sessions | Useful and fun; the car needs care. |
| 8 | M2 The shell game | Magical | 4 | 1 | 1–2 sessions | Strong for crowds; simple with a secret mark. |
| 9 | P3 Sort the parts | Practical | 3 | 4 | 2 sessions | A real chore; good for a long open house loop. |
| 10 | M5 The arm that talks with its body | Magical | 4 | 1 | 1–2 sessions | Adds life to every other demo. |

Not in the top 10: F2 (the splat scan; nice, but no robot task), F4 (EEG; a headband to buy, low value), F5 (point in AR; good, but needs the Quest and alignment), P4 (printer watch; useful, not a show), P5 (teach it; needs a white-arm policy first), P6 (votes; good for classes), M4 (copy me; similar to webcam control already shown), M6 (pet follow; floor risk with crowds).

---

## 5. A suggested 10-minute show: "From your words to a robot helper"

**The story:** You talk, the lab sees, the robots work together, and the robot respects you. The visitor leaves with a drawing.

| Time | Part | Demo | What the operator says or does | If it fails |
|---|---|---|---|---|
| 0:00–1:00 | The start | The hyperspace startup (already shown) + **M3** | Tap the phone on the Newline; the visitor page opens there. | Open the page with Open on…. |
| 1:00–3:00 | "It sees" | **M1** the card trick | The persona names the card; the arm slides it out. Then show the camera picture: "This is how robots see." | The persona names the card only (no arm move). |
| 3:00–6:30 | "It creates" | **F1** "Say it, and the arm draws it" | A visitor says a thing to draw. While the arm draws (2–4 min), explain voice → AI → picture → path → arm. | Draw a ready-made SVG from the list. |
| 6:30–9:00 | "They work together" | **F3** the Raspbot brings the cube | "Bring the cube to the arm." The car drives to the dock; the arm takes the cube and holds it out. | The operator drives the car with Raspbot Control; the arm does "Hand me the cube". |
| 9:00–10:00 | "It respects you" | **P1** the hand gate | The visitor reaches for the cube; the arm stops before the hand is near. Then give the drawing. | Press STOP on the phone: "Every screen can stop every robot." |

**Setup for the show:** about 40 minutes (paper and pen, card spread, dock marks, a full test run with STOP and the power plug). Test both stops first (`SAFETY.md`). Two people: one presents, one stands at the arm with STOP.

**Check with the builder's design check** (`builder-vision.md`: "another room, no internet, no speakers, one device missing"):
- No internet: F1 needs an LLM for the sketch. Keep 10 ready SVGs as a fallback. M1 needs a vision model; a local one or a fixed card set with colour marks can replace it (speculation).
- No speakers: every part shows text on the Newline.
- Raspbot missing: skip F3; use "Hand me the cube" alone.

---

## 6. Where I found nothing good

- An official list of the 30 winners of the LeRobot Worldwide Hackathon (June 2025): it is in a Hugging Face Space, which did not open here. Only team posts were found (bartender, shirt folding, leChef sandwich robot, laundry and medicine sorting; search only).
- A 2026 edition of the LeRobot worldwide hackathon: no results found.
- SO-101 projects for Rubik's cube, Jenga, Connect 4 or rock-paper-scissors: none found.
- A student "mobile robot to arm" handover: none found (F3).
- A "follow me" or "find my object" project for the Yahboom Raspbot V2: none found.
- NVIDIA GTC 2026 booth demos with an SO-101: none found; GTC coverage is about humanoids and GR00T.

## 7. Sources (opened or searched on 2026-12-15)

Verified on the page:
- https://github.com/itsguzman48/robot-pintor-so101
- https://github.com/anil431/so101-playground
- https://github.com/LingDong-/linedraw
- https://github.com/abey79/vpype
- https://github.com/Robopoly/PantoDraw
- https://github.com/sparkjsdev/spark
- https://github.com/NazimBL/EEG-Controlled-Robot
- https://github.com/ziyouledi/Hebbian-Robotics-Hackathon
- https://github.com/Liamostudio/Pathfinder
- https://github.com/Camedpc/RobotX-intel-physical-ai-hackathon
- https://github.com/ronantakizawa/circuitrobot
- https://github.com/TheSpaghettiDetective/obico-server
- https://github.com/steven-swanbeck/robot_shell_game
- https://github.com/rokbenko/roboglot
- https://github.com/Dome86/SO-ARM101-by-Claude (Claude drives an SO-101 in MuJoCo and on a real arm; 2 stars; "chess on the real arm is still untried")
- https://github.com/topics/so-101

Search only:
- LeRobot hackathon wrap-up (3,000+ participants, 44 countries, 250+ submissions): https://x.com/LeRobotHF/status/1935302024540696637
- AMD Open Robotics Hackathon recap (Tokyo, Paris, December 2025): https://www.amd.com/en/developer/resources/technical-articles/2025/amd-open-robotics-hackathon-recap.html
- AI bartender with two SO-101s: https://www.elchinaslanli.com/projects/how-we-won-the-lerobot-hackathon-2025-meet-the-ai-bartender
- Gemini Robotics 2 (2026-07-30): https://theaiinsider.tech/2026/07/30/google-introduces-gemini-robotics-2-with-whole-body-intelligence/
- Physical Intelligence π*0.6 (espresso from 5:30 am to 11:30 pm): https://www.pi.website/blog/pistar06
- Web NFC limits: https://developer.chrome.com/docs/capabilities/nfc
- Muse BCI project page: https://nazimbl.github.io/nazim-hub/projects/muse-bci
- University open houses (CMU 2026, USC, JHU, Stanford photo bot): https://www.ri.cmu.edu/event/2026-national-robotics-week-robotics-institute-open-house/
- Crowd-controlled arm: https://instructables.com/Quirky-Crowd-Controlled-Robotic-Arm-With-Arduino
- Trixsy card robot: https://old-sensors.ini.uzh.ch/news_page/trixsy-the-card-finding-magic-robot.html
- Obico self-hosted detection: https://www.obico.io/blog/how-obico-ai-failure-detection-works/
