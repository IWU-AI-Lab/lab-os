# The demo: the feature list

This page lists the things to show at the demo (2026-12-03), grouped by feature. It has no order and no steps: choose from it. One possible run, with the setup and the fallbacks, is in `docs/plan/demo-plan.md`. The status of each feature is in `FEATURES.md`.

**Marks:** 🎬 for show · 🧪 an experiment (it can fail; skip it) · ⚠ a quirk to know before you show it

## 1. The start and the hub
- **One start for every screen:** a tap, a click, a key or a card swipe on one device starts every start screen.
  - The card swipe: the reader types into the hub's page on `win-1`. Click that page once, then do not touch `win-1`. The card number is not kept. 🎬
  - The Command Center's **Start All** does the same.
  - Only the device where you started speaks the greeting. The others show "Started from …".
- **The startup:** the hyperspace startup, the network and the 3D core. 🎬
  - **Startup as a video:** a recording of the startup (⚙ → This Device). Off by default.
- **The greeting:** the time of day and how to talk. The news shows on the screen (a step finished, the calendar, a busy day of commits).
- **The network pulses:** pulses run into the core while the assistant thinks, and out of the core while it speaks. 🎬
- **Depth:** an open module dims and blurs the hub behind it.
- **All Pages:** every page opens from the hub in two taps (the searchable tiles next to ⚙).
- **Settings:** search them (for example "speed"). Each setting has a preview and ↺ (reset).
- **A Full screen button** on every page.
- **"Shut down lab-os":** every screen says "lab-os is off". ⏻ on the brain does the same.

## 2. The assistant
- **Three ways to talk:**
  - Push-to-talk: hold Space. Space also stops an answer.
  - Dictation.
  - The wake word ("hey Jarvis"). It runs on the brain's own processor and sends nothing until it hears the word.
- **"Teach it your voice":** the Wake Word page learns how you say the word.
- **Conversation mode:** it keeps listening until "that's all".
- **It knows the project:** it reads the docs, the git history and the device list.
  - "What is the next step of the project?"
  - "Write a prompt for Claude Code for it", with a **Copy** button.
  - "Give me a status report".
- **It computes with Python:** it does not guess numbers ("what is 17 % of 3,400?").
- **A stronger model for hard questions:** it says "Let me think about that".
- **It opens pages on any screen:** "open AI Spend on the Newline".
- **History:** the past questions and answers. It keeps the conversation for 30 minutes.
- **Personas:** J.A.R.V.I.S. and the Lab Assistant, on the round table (⚙ → Assistant → Persona). 🎬
  - Each persona has its own voice and wake word.
- **The language for each device:** Expects and Answers, each Any or English. Expects is also a lab setting (⚙ → Assistant, English by default) that each device uses unless it chooses its own (issue #453). ⚠ Expects works only with OpenAI's voice.
- **The AI providers:** OpenAI first. Gemini or a local Ollama if OpenAI fails.
- **AI Spend:** the estimated cost of this brain. A monthly budget pauses the chat.
- **Full Access** (⚙ → Assistant): the assistant can do more on the brain. Turn it off after the show.

## 3. The screens and the room
- **Any screen is a window into the brain:** a browser, no install.
- **Named devices:** each screen has a name (`?device=`) and an easy name ("Windows desktop 3"). The brain keeps its settings.
- **"Set up the room":** one sentence opens each screen's page from `config/local/room.yaml`. One sentence prepares a class.
- **Open on…:** each page opens on any screen, from Open on…, the Command Center or the voice.
- **The phone as a remote** (`?device=phone`, on port 8443): TALK, or the ask line. Name a screen, and the page opens there.
- **Level of Detail** (⚙ → This Device): Minimal for slow screens, such as a Pi (no glow, no motion). Maximal for show.
- **Small screens:** the hub and the robot pages fit a phone and the Pi touchscreen. STOP is always in view.
- **The Newline:** it runs from its Pi. ⚠ It can run alone in its own Chrome, but that is slower and looks worse.
- **The idle reset:** after 30 minutes with nobody there, a screen goes back to its start screen.
- **Watch or drive:** other computers watch. Only the brain's computer drives an arm, unless allowed.
- **Offline:** everything except the AI works with no internet.
- **Pages to put on screens:** Commits, Current Project, AI Spend, Devices, Diagnostics, System Map, Cameras, the Monitors, AI Control.

## 4. The Command Center and the devices
- **The Command Center:** each device, each screen and a preview of each page. 🎬
  - ⚠ It opens only on the brain's computer.
  - Drag a page onto a screen.
  - Select a few screens to open one page on all of them.
  - **Back to the start screen** sends the screens back, and keeps the sound choices.
- **The sound buttons on each card:**
  - **M** (mute): nothing plays there.
  - **S** (solo): only the soloed devices play their sounds.
  - **C** (cover): it also plays the soloed devices' answers. For example, the laptop on the ceiling speakers plays the answers to every question in the room.
- **The microphone button on each card:** off, the device does not listen. The hub shows "Mic off".
- **Devices:** the brain sees each device plugged in, within seconds.
  - Unplug an arm: Devices shows "No", and the arm freezes. Plug it in again: it connects by itself.
  - Start with no arm plugged in: the fake arm. An SO-101 plugged in later takes its place (never a green arm by itself).
- **System Map:** a 3D map of the brain and its devices. Drag to turn it. 🎬
- **System Diagram:** the network icon in the Devices panel.
- **Diagnostics:** the checks for each device ("show the diagnostics for the Raspbot").
- **`lab-os usb`:** each USB device under its controller. The white cameras keep their names in any socket.
- **The Cameras page:** every camera on one page.

## 5. The safety layer
One layer for every way to drive: the Quest, the keyboard, the webcam, the AI tools and the voice.
- **STOP** on every page (also on the phone's SO-101 Monitor).
- **Soft joint limits.**
- **A floor above the table:** the arm stops above it. Every height is from the table.
- **A speed cap** (`--speed 0.3` for the demo).
- **One controller at a time:** the other pages' control buttons go grey, and a line says who has control.
- **A freeze when input stops:** let go of the grip, or unplug the arm.
- **A move that is too big is refused** (for example 50 cm in one AI tool call).

## 6. Driving an arm by hand
- **The Quest in VR** (**Enter VR**): the hub around you. 🎬
- **Arm Control in VR:** the first feature (Quest → arm, day 7).
  - 1:1: the gripper goes where your hand is.
  - **Relative:** 10 cm of hand = 10 cm of gripper.
  - The clutch: hold the grip to drive. Let go, and the arm freezes.
  - Smooth starts.
  - **Hands:** drive with bare hands.
- **Two arms at once:** the left hand drives the green arm, the right hand drives the white arm. 🧪
- **Monitor in VR:** both arms in 3D.
- **Enter AR:** the 3D arm is a ghost over the real arm. 🎬
- **The Quest's view on another screen:** the button in the hub's strip. The audience sees what you see.
- **Desktop control:** Arm Control drives with the keyboard. **X** is STOP.
  - The camera pictures show under the joint angles.
- **Webcam Control:** a bare hand in front of a webcam, no headset. 🧪
- **The SO-101 Monitor:** each arm live in 3D. The xArm card says "No xArm is connected".
- **The glove xArm (Hiwonder):** the glove and the xArm connect by Bluetooth, out of the box.
  - ⚠ Big gestures, the arm jumps, and you choose a motor by counting bent fingers.
  - These lessons went into the Quest control: the clutch, relative movement, smooth starts.
  - The xArm can use the same brain and safety layer. ⚠ It waits for a free USB socket.

## 7. The AI drives an arm
- **The robot tools for AI agents** (Claude Code, Codex): no training. The AI reads the camera, the table's cm grid and the tools.
  - The tools: `camera_snapshot`, `pose_view`, `pick_at`, `move_to`, named poses, `stop`.
  - `run_program`: one program instead of many moves.
  - Each call goes through the safety layer.
  - "Pick up the cube."
- **AI Control:** each tool call shows on the page, live.
- **The assistant moves the arm** (⚙ → Robots → The Assistant May Move the Arm):
  - "Move the arm to home" (or ready, or handover).
  - "Hand me the cube": it finds the blue cube by its colour, picks it up and holds it out. "Let go" opens the gripper. 🧪 About 1 time in 10.
- **Visitor mode:** "it's demo time" on the brain's screen. A welcome from real facts and "try this" cards. **Ask me to wave** waves the arm. "The visitors have left" ends it.
- **Tic-tac-toe:** Claude Code plays with the white arm and the LEGO pieces. 🧪 ⚠ It is slow.

## 8. The trained policy and the green arms
- **The green arms belong to the training project.** lab-os keeps four rules for them, in the code:
  - No motor changes (IDs, baud rates, firmware).
  - Their calibration is read-only.
  - No change to the training software (the `lerobot` env).
  - One program per port: the brain refuses a port that another program uses.
- **LeRobot Control with Rerun** (on Training): the leader arm drives the follower.
  - ⚠ It refuses while the brain uses the green port. Start the brain with `--arm so101-white` to free it, and close the pages that show a green camera.
- **Run the trained policy** (SmolVLA, on Training): wait for "Running". 🧪
  - 50 demonstrations, about 2 h of training on the RTX 5070.
  - About 3 successes in 10. It works near the places it saw.
- **Trained policy compared with a general AI:**
  - AMP1 paper (2026-11): a frontier model in a code-and-vision loop reached 96.3 % in 108 real-world trials. The best VLAs reached 45.4 % (FLUX 3 Action) and 27.8 % (π0.5).
  - On the SO-101, another study measured SmolVLA at 32.5 %. Our 3 in 10 is the same.
  - The AMP1 loop is slow (about 280 s for each task) and costs about $1.39 for each try. A trained policy is fast and cheap.
  - The plan: the general AI plans, a fast policy moves.

## 9. The Raspbot
- **The old voice project (from before lab-os):** a notebook on raspbot1.
  - An IR remote, 3 seconds of recording, four words (forward, back, left, right).
  - ⚠ You must be very close to the car's microphone.
  - ⚠ Stop the lab-os program on the car first (`systemctl --user stop lab-os-raspbot`), and start it again after.
- **The same car through lab-os:** any screen hears you, and the car moves through one safety layer.
- **Raspbot Control:** made for the Pi touchscreen. It fits any phone too.
  - Mecanum wheels: forward, sideways, on the diagonal, a turn.
  - Pan and Tilt turn the camera.
  - **Picture** takes a camera picture.
- **Raspbot Monitor:** the 3D model follows the real car.
- **The labels:** a detector on the brain, offline, about 6 pictures a second. Each label shows a distance. 🧪
- **The Raspbot in VR:** the left stick drives, your head turns the camera, **LABELS** shows the labels. 🧪
- **AI driving:** "look through the Raspbot's camera and drive to the box". 🧪
- **Safety:** STOP on every page. The car stops when input stops.

## 10. How it was built
- **The numbers:** 41 days, part-time (the repository on 2026-10-23, the first demo on day 7). 388 pull requests, about 166 quick jobs, about 1,000 tests. The tests need no hardware.
- **Mostly by AI agents:** I wrote rules and checked results more than I wrote code.
  - Planning sessions: Claude Code by Remote Control on the lab desktop. They edit the plan only.
  - Coding sessions: one quick job each, from a queue. One lane, then two, then three at once.
  - Each session tests, opens a pull request and merges it when the tests pass.
  - `AGENTS.md`: one rules file for every agent.
  - Short reports in Simplified Technical English.
  - Codex for quick jobs, to keep the Claude usage low. Gemini for research and review.
  - Three UI/UX reviews by separate agents, merged into one list.
  - `GOTCHAS.md`: every surprise, so no agent finds it twice.
  - A hook stops Claude Code from changing the green arms' training files.
- **The fake arm:** development with no hardware. The fake arm first, then a lab day, then the fixes.
- **A live agent:** give Claude Code a job before the show. Show its pull request at the end: "an AI built this while I talked". 🎬
- **Frozen fallback versions** for the demo (tags).
- **One command sets up a new brain computer** (`install.sh`).
- **Places:** one config folder for each place. It goes home with me in May 2027.

## 11. The lab, before and after
- **The islands before:** the glove xArm, the Raspbot's voice control and the green arms' training each worked alone.
- **Practical now:** the robot tools for AI agents, the safety layer, the fake arm, the device list, Diagnostics and `lab-os usb`, the Cameras page, the AI budget, the green arms' rules in the code, the room's layout for a class.
- **For show:** the startup, the 3D core, Maximal, the round table, the card swipe, the Command Center's drag, the number of screens.
- **Experiments:** "Hand me the cube", tic-tac-toe, Webcam Control, the Raspbot's labels and its AI driving, two arms, SmolVLA compared with a general AI.
- **Next:** better features and pages, projects and workspaces, the development workflow in lab-os (the AI opens a browser, and more).
- **Not used yet:** the Kinect, the Google Glass, the TonyBot, the Jetsons and the Mac minis.
- **A successor:** I graduate in May 2027. The docs, the rules and the tests are ready for the next student.
- **Hands-on after the show:** the Quest (one arm, you at STOP), the Raspbot touchscreen, J.A.R.V.I.S. at the Windows desktops, the glove xArm.
