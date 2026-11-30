# The demo: the feature list (Thursday 2026-12-03)

This page lists each feature that the demo shows, with its details and quirks. It has no steps. The steps, the setup and the fallbacks are in `docs/plan/demo-plan.md`. "Part" is the part of the run in that page.

## The start (part 1)
- **The card swipe:** a student ID on the card reader starts every screen.
  - The reader types into the hub's page on `win-1`. Click that page once, then do not touch `win-1`.
  - The card number is not kept.
  - Fallback: a key on the laptop, then a tap on each screen that did not start.
- **The startup:** the hyperspace startup, the network and the 3D core.
  - The greeting plays on the ceiling speakers.
  - The startup sound plays once, not once for each screen (check on Tuesday).

## The system view (part 2)
- **System Map:** a 3D map of the brain and its devices. Drag to turn it.
- **System Diagram:** the network icon in the Devices panel.
- **The story:** the lab had islands (the glove xArm, the Raspbot's voice control, the green arms' training). lab-os connects them through one brain.
- **The Raspbot's old voice control:** shown live in part 5.
- **The AI agents:** Claude Code or Codex use the brain's tools to read the robots, move them and see through the cameras.
- **The build:** 41 days, part-time, mostly by AI agents.

## The assistant (part 3)
- **Three ways to talk:**
  - Push-to-talk: hold Space on the laptop. Space also stops an answer.
  - Dictation.
  - The wake word ("hey Jarvis"). It runs on the brain's own processor. It sends nothing until it hears the word.
- **"Teach it your voice":** the Wake Word page learns how you say the word.
- **Conversation mode:** it keeps listening until "that's all".
- **The network pulses:** pulses run into the core while it thinks, and out of the core while it speaks.
- **It knows the project:** it reads the docs, the git history and the device list.
  - "What is the next step of the project?"
  - "Write a prompt for Claude Code for it", with a **Copy** button.
  - "Give me a status report".
- **It computes with Python:** it does not guess numbers ("what is 17 % of 3,400?").
- **A stronger model for hard questions:** it says "Let me think about that".
- **It opens pages on other screens:** "open AI Spend on the Newline".
- **History:** the past questions and answers. It keeps the conversation for 30 minutes.
- **Personas:** J.A.R.V.I.S. and the Lab Assistant, on the round table (⚙ → Assistant → Persona).
  - Each persona has its own voice and wake word.
  - Fallback: the plain persona buttons.
- **The AI providers:** OpenAI first. Gemini or a local Ollama if OpenAI fails.
- **AI Spend:** the estimated cost. A monthly budget pauses the chat.
- **The phone remote** (`?device=phone`, on port 8443): TALK, or the ask line.
  - Name a screen, and the page opens there ("open the System Diagram on the Newline").
  - Then open `/monitor/so101` on the phone again, for its STOP.

## The screens (part 4)
- **Any screen is a window into the brain:** a browser, no install.
- **Device names:** each screen has a name (`?device=`). The brain keeps its settings.
- **"Set up the room":** one sentence opens each screen's page from `config/local/room.yaml`.
  - Fallback: ⚙ → The Lab → Set Up the Room.
- **The ThinkStation pages:** Commits, Current Project, AI Spend, Devices.
- **Diagnostics:** "show the diagnostics for the Raspbot".
- **Open on…:** each page opens on any screen, from Open on…, the Command Center or the voice.
- **The sound routing:** a question on `win-2` plays its answer on the laptop (the ceiling speakers).
- **Level of Detail:** ⚙ → This Device → Level of Detail.
  - Minimal: no glow, no motion. For slow screens, such as a Pi.
  - Maximal: for show.
- **The blur:** an open module blurs the hub behind it.
- **Settings search:** type "speed" in ⚙ Settings. Each setting has a preview and ↺ (reset).
- **The Newline:** it runs from its Pi. It can run alone in its own Chrome, but that is slower and looks worse.
- **Small screens:** the hub fits a phone and the Pi touchscreen.
- **The idle reset:** after 30 minutes with nobody there, a screen goes back to its start screen.
- **Watch or drive:** other computers watch. Only the brain's computer drives an arm, unless allowed.
- **Offline:** everything except the AI works with no internet.

## The Raspbot (part 5)
- **The old voice project (from before lab-os):** a notebook on raspbot1, opened on the projector.
  - Stop the lab-os program on the car first (`systemctl --user stop lab-os-raspbot`). Start it again after (Kernel → Shut Down, then `start`).
  - An IR remote, 3 seconds of recording, four words (forward, back, left, right).
  - You must be very close to the car's microphone.
  - Fallback: the 20-second clip on the laptop.
- **The same car through lab-os:** any screen hears you, and the car moves through one safety layer.
- **Raspbot Control on the Pi touchscreen:** the page was made for this touchscreen.
  - Mecanum wheels: forward, sideways, on the diagonal, a turn.
  - Pan and Tilt turn the camera.
  - **Picture** takes a camera picture.
- **Raspbot Monitor:** the 3D model follows the real car.
- **The labels:** a detector on the brain, offline, about 6 pictures a second. **Labels off** turns them on and off.
  - Each label shows a distance.
- **AI driving:** "look through the Raspbot's camera and drive to the box" (a box about 1 m in front of the car). An experiment: skip it if it fails.
- **Safety:** STOP on every page. The car stops when input stops.

## The brain and the Command Center (part 6)
- **The east-wall screens:** SO-101 Monitor, AI Control, System Map.
- **The Command Center:** each device, each screen, a preview of each page.
  - It opens only on the brain's computer.
  - Drag a page onto a screen (Cameras onto monitor 2, then The Hub back).
  - Select two screens to open one page on both.
  - **M**, **S** and **C** on each card: mute, solo and cover (a cover also plays the soloed devices' sounds).
  - **Back to the start screen** keeps the sound choices.
- **Devices:** the brain sees each device plugged in, within seconds.
  - An unplugged arm shows "No" and freezes. It connects again by itself.
- **`lab-os usb`:** each USB device under its controller. The white cameras keep their names in any socket.
- **The point:** mostly for show today. The idea under it: the AI shows what it does, on any screen.

## The arms by hand (part 7)
- **Demo mode:** "it's demo time" shows a welcome and "try this" cards. "The visitors have left" ends it.
  - **Ask me to wave** waves the arm.
- **The glove xArm (Hiwonder):** the glove and the xArm connect by Bluetooth, out of the box.
  - Quirks: big gestures, the arm jumps, you choose a motor by counting bent fingers. These lessons went into the Quest control.
  - The xArm uses the same brain and safety layer. It waits for a free USB socket.
- **The Quest's view:** the button in the hub's strip opens it on monitor 3.
- **The VR hub:** **Enter VR** shows the hub around you.
- **Arm Control in VR:** the first feature (Quest → arm, day 7).
  - 1:1: the gripper goes where your hand is.
  - **Relative:** 10 cm of hand = 10 cm of gripper.
  - The clutch: let go of the grip, and the arm freezes.
  - Smooth starts.
  - **Hands:** drive with bare hands.
  - Two arms: the left hand drives the green arm, the right hand drives the white arm.
- **Monitor in VR:** both arms.
- **Raspbot in VR:** the left stick drives. The head turns the camera. **LABELS** shows the labels.
- **Enter AR:** the 3D arm is a ghost over the real arm.
- **Desktop control:** Arm Control on monitor 2 drives with the keyboard. **X** is STOP.
  - The camera pictures show under the joint angles.
- **The SO-101 Monitor:** the SO-101 card and the xArm card ("No xArm is connected").
- **Webcam Control:** a bare hand, no headset. A preview.
- **The safety layer (one for every way to drive):**
  - STOP on every page.
  - Soft joint limits.
  - A floor above the table: the arm stops above it.
  - A speed cap (`--speed 0.3` for the demo).
  - One controller at a time.
  - A freeze when input stops.

## The green arms' rules (part 8)
- **The green arms belong to the training project.** lab-os keeps four rules for them:
  - No motor changes (IDs, baud rates, firmware).
  - Their calibration is read-only.
  - No change to the training software (the `lerobot` env).
  - One program per port.
- **The port check:** **Start** in LeRobot Control with Rerun refuses while the brain uses the port.
- **"lab-os is off":** every screen says it when the brain stops (Ctrl+C), and comes back when it starts.
- **`--arm so101-white`:** the brain starts with the white arm only, so the green arm is free.
- **The green cameras:** close every page that shows them before training uses them.

## Two ways an AI drives an arm (part 9)
- **LeRobot Control with Rerun:** **Start** on Training. The leader arm drives the follower. **Stop** ends it.
- **The trained policy (SmolVLA):** **Run the trained policy** on Training. Wait for "Running".
  - 50 demonstrations, about 2 h of training on the RTX 5070.
  - About 3 successes in 10. It works near the places it saw.
  - Fallbacks: the SmolVLA command on monitor 3, then the success video.
- **A general AI with tools (Claude Code):** no training. It reads the camera, the table's cm grid and the tools.
  - "Pick up the cube." Fallback: "move to the cube" in steps.
  - The tools: `camera_snapshot`, `pose_view`, `pick_at`, `move_to`, named poses, `stop`.
  - Each call goes through the same safety layer as the Quest.
  - A 50 cm move in one call: the tool refuses.
  - `run_program`: one program does the move.
- **AI Control:** each tool call shows on the page.
- **"Hand me the cube":** the assistant gives the cube. "Let go" opens the gripper. About 1 time in 10: a preview.
  - Fallback: "move the arm to handover".
- **The research:**
  - AMP1 paper (2026-11): a frontier model in a code-and-vision loop reached 96.3 % in 108 real-world trials. The best VLAs reached 45.4 % (FLUX 3 Action) and 27.8 % (π0.5).
  - On the SO-101, another study measured SmolVLA at 32.5 %. Our 3 in 10 is the same.
  - The AMP1 loop is slow (about 280 s for each task) and costs about $1.39 for each try.
  - The plan: the general AI plans, a fast policy moves.

## How it was built (part 10)
- **Tic-tac-toe:** Claude Code plays with the white arm and the LEGO pieces. Stop after 2 robot moves if it is slow.
- **The numbers:** 41 days (the repository on 2026-10-23, the first demo on day 7). 388 pull requests, about 166 quick jobs, about 1,000 tests. The tests need no hardware.
- **The workflow:**
  - I wrote rules and checked results more than I wrote code.
  - Planning sessions: Claude Code by Remote Control on the lab desktop. They edit the plan only.
  - Coding sessions: one quick job each, from a queue. One lane, then two, then three at once.
  - Each session tests, opens a pull request and merges it when the tests pass.
  - `AGENTS.md`: one rules file for every agent.
  - Short reports in Simplified Technical English.
  - Codex for quick jobs, to keep the Claude usage low. Gemini for research and review.
  - Three UI/UX reviews by separate agents, merged into one list.
  - The fake arm first, then a lab day, then the fixes as quick jobs.
  - `GOTCHAS.md`: every surprise, so no agent finds it twice.
  - A hook stops Claude Code from changing the green arms' training files.
  - Frozen fallback versions for the demo (tags).
  - One command sets up a new brain computer (`install.sh`).
  - Places: one config folder for each place. It goes home with me in May 2027.
- **Full Access:** ⚙ → Assistant → Full Access. On for the show, off after it.

## The end (part 11)
- **Practical now:** the robot tools for AI agents, the safety layer, the fake arm, the device list, Diagnostics and `lab-os usb`, the Cameras page, the AI budget, the green arms' rules in the code, the room's layout for a class.
- **For show:** the startup, the 3D core, Maximal, the round table, the card swipe, the Command Center's drag, the number of screens.
- **Experiments:** "Hand me the cube", tic-tac-toe, Webcam Control, the Raspbot's labels and its AI driving, two arms, SmolVLA compared with a general AI.
- **Next:** better features and pages, projects and workspaces, the development workflow in lab-os.
- **The lab's equipment not used yet:** the Kinect, the Google Glass, the TonyBot, the Jetsons and the Mac minis.
- **A successor:** I graduate in May 2027. The docs, the rules and the tests are ready for the next student.
- **The live agent:** a Claude Code job started at 3:25. Its pull request shows on the projector: "an AI built this while I talked".
- **"Shut down lab-os":** every screen says "lab-os is off". Fallback: type it, or press ⏻ on the brain.
- **The thank-you:** the professor (the lab, the equipment, the OpenAI key, the router's approval, the freedom to try this) and the classmates.

## Recording
- **The iPad** films the front from a stand. Start it at 3:29. The phone stays free.

## After the show
- **Hands-on:** the Quest (one arm, you at STOP), the Raspbot touchscreen, J.A.R.V.I.S. at the Windows desktops, the glove xArm.
