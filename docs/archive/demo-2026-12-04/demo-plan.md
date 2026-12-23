# The demo: Friday 2026-12-04

Thursday 2026-12-03 showed Part 0, the start, the wake word on the Newline, the Raspbot (VR and desktop) and two-arm VR (`docs/plan/log.md`). Friday shows the rest.

When a step fails, do its **If it fails**, or skip it. 💬 = what you say. Reasons: `docs/archive/demo-2026-12-04/demo-plan-reasons.md`.

- **Back:** behind the central wall: the brain (east Ubuntu desktop, monitors 1 to 3), the other Ubuntu desktop (west), the SO-101 table, the east-wall screens.
- **Front:** the projector (driven by a Windows desktop), the Newline, the Windows desktops, the ThinkStations.
- **Address:** `http://192.168.8.130:8080/?device=<name>`. For a microphone off the brain: `https://192.168.8.130:8443/?device=<name>`. `<number>` = the asset number on the computer's sticker.

## Names and pages
| Device (`?device=`) | Where | Page after "set up the room" |
|---|---|---|
| The lab desktop (the brain, east): monitor 1 | Back | Command Center |
| The lab desktop: monitor 2 (`desk`) | Back | The hub |
| The lab desktop: monitor 3 (on the SO-101 table) | Back | Claude Code, then the Quest's view |
| The other Ubuntu desktop (`ubuntu-2`, west) | Back | Cameras |
| The Windows desktop on the projector (`projector`) | Front | The hub (you control it) |
| The Newline, through its Pi (`newline`) | Front | The hub |
| The other three Windows desktops (`win-<number>`) | Front | The hub (no line in the layout) |
| The four ThinkStations (`ts-<number>`) | Front | Commits, Current Project, AI Spend, Devices |
| The east-wall 32" screens, with Pis (`rp-06`, `rp-09`, `rp-10`) | Back | SO-101 Monitor, AI Control, System Map |
| The 24" screen, with a Pi (`pi-24`) | Your choice | Raspbot Monitor |
| The Pi touchscreen (`pi-touch`) | Beside raspbot1 | Raspbot Control |
| The Quest (`quest`) | Back | The VR hub |
| Your phone | In your hand | SO-101 Monitor (for its STOP) |

## Thursday: set up (1:00 – 2:55 pm)
Do not open pages now: each screen shows only its start screen until the show.

**Turn on each device:**
1. Turn on the GL.iNet router.
2. Turn on the lab desktop and its monitors 1, 2 and 3.
3. Turn on the other Ubuntu desktop and its screen.
4. Connect the projector's Windows desktop to the projector's HDMI. Turn on the desktop and the projector.
5. Turn on the Newline and its Pi.
6. Turn on the other three Windows desktops and their screens.
7. Turn on the switch on the bottom-right table. Turn on the four ThinkStations at the front and their screens.
8. Connect `rp-06`, `rp-09` and `rp-10` to the east-wall 32" screens. Turn them on.
9. Set up the 24" screen with a Pi. Turn it on.
10. Turn on the Pi touchscreen. Put it beside the place where raspbot1 drives.
11. Turn on raspbot1.
12. Turn on the Quest. Connect it to the router's Wi-Fi.
13. Put the glove xArm station and raspbot1 at the front. Turn on the glove xArm station.
14. Plug in the arms and the cameras (`docs/guides/plug-in.md`). Turn on the arms' power supplies.
15. Take the USB microphone out of the lab desktop's front port. Plug the webcam (Logitech C615) into that port. Put it on top of monitor 2, pointed at you.
16. Run `uv run lab-os usb` on the lab desktop. Check that it shows no warning about too many cameras on one controller.
17. On each computer, set the screen and the sleep to **Never** (the lab desktop, the other Ubuntu desktop, the Windows desktops, the ThinkStations, the Pis).
18. Plug the card reader into one of the other three Windows desktops (the card-reader desktop). Put the reader in the centre of the room.

**Start the brain** (the lab desktop):
1. In `~/lab-os`, run `git fetch --tags`, then `git switch --detach demo-2026-12-03`. If the tag is not there yet, run `git switch main` and `git pull --ff-only`. (The planning session makes the tag after the short test, step 6 below.)
2. Run `uv sync --extra so101`, then `uv run lab-os labels build` (the internet must be on; the labels changed in #504).
3. Run `uv run --extra so101 lab-os serve --host 0.0.0.0 --speed 0.3`.
4. Charge raspbot1's battery, and turn on its chassis switch. Open a second terminal. Run `ssh raspbot1 sh /home/pi/project_demo/raspbot/killprocess.sh` (it stops Yahboom's app program). Close every Yahboom notebook.
5. Run `uv run lab-os raspbot deploy`. With the wheels off the floor, drive raspbot1 for a few seconds and let go. If one wheel keeps turning, leave out Part 5 (#532).
6. Short test: start lab-os from the card reader, ask one question, drive one arm with Arm Control, and **Enter VR** on the Quest. If all work, tell the planning session to tag `main` as `demo-2026-12-03`. If something important breaks, run `git switch --detach demo-fallback-2026-12-01` and start the brain again (it has none of the fixes from 2026-12-01 to 2026-12-03).
7. Open Claude Code on monitor 3. Check that it has the brain's tools (`arm_status`).
8. In the second terminal, run `ssh raspbot1 systemctl --user stop lab-os-raspbot`.
9. Type `ssh raspbot1 systemctl --user start lab-os-raspbot`. Do not press Enter (Part 0, step 6).

**Open the start screen on each screen** (enter the address, then full screen):
1. Open `?device=desk` on monitor 2. Open `/command-center` on monitor 1. In Chrome's site settings for the hub, select the webcam's microphone (C615) and the webcam.
2. Open `?device=ubuntu-2` on the other Ubuntu desktop.
3. Open `https://192.168.8.130:8443/?device=projector` on the projector's Windows desktop (port 8443, for the microphone).
4. Open `?device=newline` on the Newline's Pi.
5. Open `?device=win-<number>` on each of the other three Windows desktops.
6. Open `?device=ts-<number>` on each ThinkStation.
7. Open `?device=rp-06`, `rp-09` and `rp-10` on the east-wall Pis. Open `?device=pi-24` on the Pi of the 24" screen.
8. Open `?device=pi-touch` on the Pi touchscreen.
9. Open `?device=quest` in the Quest's browser.
10. Open `/monitor/so101` on your phone.
11. Click once on the hub's page on the card-reader desktop, so that the card reader types into it. Do not touch that desktop after that.

**Set the sound and the control** (Command Center, monitor 1; issue #457):
1. On every card, press the speaker button. Turn on `projector` and turn off every other switch. Only the projector's desktop plays sound (the ceiling speakers).
2. Check: start a screen that is not the projector's. It makes no sound.
3. If the projector's hub shows **Click for sound**, click its page once. Without a click, the browser keeps its sound off.
4. Select `pi-touch`. In the inspector, press the game controller switch. It turns green.
5. Select every device except the brain and the card-reader desktop. In the inspector, press the key switch (May start) once, so it turns off. Now only those two start lab-os.
6. Press **Back to the start screen** in the Command Center.

**Set the settings:**
1. On the brain, select ⚙ → Assistant → Persona → J.A.R.V.I.S.
2. On the brain, select ⚙ → Robots → The Assistant May Move the Arm.
3. On the brain, select ⚙ → Assistant → Full Access.
4. On the brain, check that AI Spend is well under the budget.

**Prepare the props:**
1. Put the blue cube on the taped training spot on the SO-101 table, blue side up. Keep everything else out of the green cameras' view.
2. Put a box about 1 m in front of raspbot1.
3. Open the SmolVLA success video and the practice clips on the projector's Windows desktop.
4. At 3:25, give Claude Code a small job from the backlog (the live agent).
5. Check that every screen shows its start screen.

## The run (3:30 pm)
🎤 = "hey Jarvis" + the question. ⌨ = type it. 🔘 = hold Space (push-to-talk).

### Part 0: before lab-os (front, 6 min)
1. Put on the glove. Connect it to the xArm by Bluetooth. Move the xArm with the glove for about 1 minute.
   - If it fails: say one sentence and go on.

> 💬 **Say**
> - The xArm and the glove are from the same company (Hiwonder). They work together out of the box: connect them by Bluetooth, and it works.
> - In use, it is clunky and unreliable: big gestures, the arm jumps, you choose a motor by counting bent fingers.

2. Open `http://192.168.8.175:8888` in Chrome on the projector's desktop (the Jupyter password). Run all cells.
3. Press the start button on the IR remote. Say "forward" very close to the car's microphone. If it does not record, press again (the remote was unreliable on 2026-12-01).
4. Do it again with "left". If it fails: play the clip.
5. In the notebook, select Kernel → Shut Down.
6. Walk to the brain. Press Enter in its second terminal. Walk back.

> 💬 **Say**
> - This is the Raspbot's voice project, from before lab-os.
> - An IR remote, 3 seconds of recording, four words. You must be very close to the car.

### Part 1: the start (front, 2 min)
1. Swipe your student ID on the card reader. Every screen starts. The greeting plays on the ceiling speakers.
   - If it fails: press a key on the projector's desktop. Then tap each screen that did not start.

> 💬 **Say**
> - My name, the AI club, the lab.
> - lab-os: one brain that connects the lab's robots and computers.
> - J.A.R.V.I.S. is its assistant.
> - Every screen in this room started from one card swipe. The card number is not kept.
> - Only if the professor is here: "Thank you, Professor ___, for the lab and its equipment. More at the end."

### Part 2: why (front, 3 min)
1. Open **System Map** on the projector. Drag to turn it.
2. Open the **System Diagram** (the network icon in the Devices panel).

> 💬 **Say**
> - The lab had islands: the glove xArm, the Raspbot's voice control, the green arms' training.
> - Each worked alone. None could talk to another.
> - You saw the glove xArm and the Raspbot's voice commands at the start.
> - lab-os: one brain. The robots, the screens, the cameras and the AI connect to it.
> - An AI agent (Claude Code, Codex) can use the brain's tools: read the robots, move them, see through the cameras.
> - Built in 41 days, part-time, mostly by AI agents. More at the end.

### Part 3: talking to it (front, 7 min)
1. 🎤 Ask "what can you do?".
   - If it fails: ask it with 🔘.
2. While it thinks, point at the network: pulses run into the core. While it speaks, they run out.
3. ⌨ Ask "what is the next step of the project?".
4. ⌨ Ask "write a prompt for Claude Code for it". Show the **Copy** button.
5. ⌨ Ask "what is 17 % of 3,400?".
6. 🔘 Ask "give me a status report".
7. 🔘 Ask a long question. Stop the answer with Space.
8. ⌨ Ask "open AI Spend on the Newline".
9. Open **History**.
10. Open ⚙ → Assistant → Persona. Select the Lab Assistant on the round table. Then select J.A.R.V.I.S.
    - If it fails: use the plain persona buttons.

> 💬 **Say**
> - It knows the project: it reads the docs, the git history and the device list.
> - It computes with Python. It does not guess numbers.
> - Hard questions go to a stronger model ("Let me think about that").
> - Three ways to talk: push-to-talk, dictation, the wake word.
> - The wake word runs on the brain's own processor. It sends nothing until it hears the word.
> - "Teach it your voice": the Wake Word page learns how you say the word.
> - Conversation mode: it keeps listening until "that's all".
> - Each persona has its own voice and wake word.
> - OpenAI first. Gemini or a local Ollama if OpenAI fails.
> - A monthly budget pauses the chat. The AI Spend page shows the estimated cost.
> - It keeps the conversation for 30 minutes.

### Part 4: the screens (front, 6 min)
1. 🎤 Say "set up the room". Each screen opens its page.
   - If it fails: on the brain, select ⚙ → The Lab → Set Up the Room.
2. Point at the ThinkStations: Commits, Current Project, AI Spend, Devices.
3. ⌨ Ask "show the diagnostics for the Raspbot" on the projector.
4. ⌨ Ask a question on a Windows desktop. The answer shows on that screen (it is muted).
5. On the projector, select ⚙ → This Device → Level of Detail → **Minimal**. Then select **Maximal**.
6. Open a module on the projector. The hub behind it blurs.
7. Open ⚙ Settings on the projector. Type "speed" in the search. Point at the preview and ↺.

> 💬 **Say**
> - Any screen is a window into the brain: a browser, no install.
> - Each screen has a name. The brain keeps its settings.
> - Each page can open on any screen: Open on…, the Command Center, or by voice.
> - "Set up the room": one sentence prepares a class.
> - The Newline runs from its Pi. It can run alone in its own Chrome, but that is slower and looks worse.
> - Minimal is for slow screens, such as a Pi. Maximal is for show.
> - The hub fits a phone and the Pi touchscreen.
> - After 30 minutes with nobody there, a screen goes back to its start screen.
> - Other computers watch. Only the brain's computer drives an arm, unless allowed.
> - Everything except the AI works with no internet.

### Part 5: the Raspbot (front, 6 min)
1. Drive raspbot1 from the Pi touchscreen: forward, sideways, on the diagonal, a turn.
2. Turn its camera with Pan and Tilt.
3. Open **Raspbot Monitor** on the projector.
4. Press **Labels off** on Raspbot Monitor. Point at a label and its distance.
   - If it fails: skip it.
5. Press **Picture** on the Raspbot page.
6. ⌨ Ask "look through the Raspbot's camera and drive to the box".
   - If it fails: skip it.

> 💬 **Say**
> - The voice project from Part 0: an IR remote and four words, very close to the car.
> - Now the same car through lab-os: any screen hears you, and the car moves through one safety layer.
> - The page was made for this touchscreen.
> - Mecanum wheels: it drives sideways.
> - The 3D model follows the real car.
> - The labels: a detector on the brain, offline, about 6 pictures a second.
> - STOP on every page. The car stops when input stops.

### Part 6: the brain (back, 5 min)
1. Walk to the back with the audience.
2. Point at the east-wall screens: SO-101 Monitor, AI Control, System Map.
3. Point at the Command Center on monitor 1: each device, each screen, a preview of each page.
4. Drag **Cameras** onto monitor 2. Drag **The Hub** back.
5. Select two screens. Open **System Map** on both.
6. Press the speaker button on a card: its **Plays on** list.
7. Unplug the white arm's USB cable. Point at Devices: "No". Plug it in again.
   - If it fails: skip it.

> 💬 **Say**
> - The Command Center opens only on the brain's computer.
> - The brain sees each device plugged in, within seconds.
> - An unplugged arm freezes. It connects again by itself.
> - `lab-os usb` shows each USB device. The white cameras keep their names in any socket.
> - Today it is mostly for show. The idea under it is practical: the AI can show you what it does, on any screen.

### Part 7: the arms by hand (back, 11 min)
1. In the Command Center, select the ThinkStations, `rp-06`, `rp-09`, `rp-10`, `pi-24`, `ubuntu-2`, the Newline and the Windows desktops. Press **Back to the start screen**.

> 💬 **Say**
> - "Each open page costs the brain work. For the arms, I close the screens that only show."

2. 🎤 Ask "it's demo time" at monitor 2. Point at the welcome and the "try this" cards.
3. Press **Ask me to wave**.
   - If it fails: skip the wave.
4. 🎤 Say "the visitors have left".
5. Press the Quest's view button in the hub's strip on monitor 2. Move its window to monitor 3.
6. Put on the Quest.
7. Select **Enter VR** on the Quest. Show the hub around you.
8. Open **Arm Control** in VR. Drive the white arm 1:1. Then select **Relative**.
9. Move the arm down to the table. It stops above the table.
10. Let go of the grip. The arm freezes.
11. Select **Hands**. Drive with bare hands for 10 seconds.
12. Drive both arms: the left hand drives the green arm, the right hand drives the white arm.
    - If it fails: drive one arm.
13. Open **Monitor** in VR. Show both arms.
14. Open **Raspbot** in VR. Drive raspbot1 with the left stick. Turn the camera with your head. Press **LABELS**.
    - If it fails: skip it.
15. Select **Enter AR**. Show the 3D arm as a ghost over the real arm.
16. Take off the Quest.
17. Open **Arm Control** on monitor 2. Press **Desktop control**. Drive with the keyboard. Press **X** (STOP).
18. Point at the camera pictures under the joint angles.
19. Open **Monitor** on monitor 2. Point at the SO-101 card and the xArm card ("No xArm is connected").
20. Open **Webcam Control** on monitor 2. Drive with your hand.
    - If it fails: skip it.

> 💬 **Say**
> - The glove from Part 0 was clunky. So I looked for other ways to drive an arm by hand. The lessons went into the Quest control: a clutch, relative movement, smooth starts.
> - The first feature: Quest → arm on day 7.
> - 1:1: the gripper goes where your hand is. Relative: 10 cm of hand = 10 cm of gripper.
> - Safety: STOP on every page, soft joint limits, a floor above the table, a speed cap, one controller at a time, a freeze when input stops.
> - The xArm uses the same brain and safety layer. It waits for a free USB socket.
> - The webcam: no headset, a bare hand. A preview.

### Part 8: the green arm goes back (back, 2 min)
1. Open **Training** on monitor 2. Press **Start** in LeRobot Control with Rerun. It refuses.
2. Hold the arms. Press Ctrl+C in the brain's terminal. Every screen says "lab-os is off".
3. Run `uv run --extra so101 lab-os serve --host 0.0.0.0 --speed 0.3 --arm so101-white`. Every screen comes back.
4. Close every page that shows a green camera.
5. Put monitor 2 and monitor 3 in full screen again.

> 💬 **Say**
> - The green arms belong to the training project.
> - lab-os keeps four rules for them: no motor changes, its calibration is read-only, no change to its software, one program per port.
> - The brain refuses a port that another program uses.

### Part 9: two ways an AI drives an arm (back, 15 min)
1. Press **Start** in LeRobot Control with Rerun. Move the leader arm. Press **Stop**.
   - If it fails: skip it.

> 💬 **Say**
> - The leader arm is the most precise and the fastest way to drive the arm. This is how we recorded the 50 demonstrations.

2. Press **Run the trained policy** on **Training** (monitor 2). Give it about 1 minute (it retries until **Stop**).
   - If it fails: run the SmolVLA command on monitor 3.
   - If that fails too: play the success video.
3. Open **AI Control** on monitor 2.
4. Tell Claude Code: "Pick up the cube."
   - If it fails: tell it "move to the cube" in steps.
5. Point at each tool call on AI Control.
6. 🔘 Ask "hand me the cube" at monitor 2.
   - If it fails: ask "move the arm to handover".
7. Say "let go".

> 💬 **Say**
> - Trained policy (SmolVLA): 50 demonstrations, about 2 h on the RTX 5070, about 3 successes in 10. It works near the places it saw.
> - General AI with tools: no training. It reads the camera, the table's cm grid and the tools.
> - The tools: `camera_snapshot`, `pose_view`, `pick_at`, `move_to`, named poses, `stop`.
> - Safety in the tools: at most 30° or 10 cm for each call; "can't reach" instead of a guess.
> - Each call goes through the same safety layer as the Quest.
> - "Hand me the cube" works about 1 time in 10: a preview.
> - Research agrees: VLAs are behind in zero-shot success. In the AMP1 paper (2026-11), a frontier model in a code-and-vision loop reached 96.3 % in 108 real-world trials. The best VLAs reached 45.4 % (FLUX 3 Action) and 27.8 % (π0.5).
> - On the SO-101 itself, another study measured SmolVLA at 32.5 %. Our 3 in 10 is the same.
> - But the AMP1 loop is slow (about 280 s for each task) and costs about $1.39 for each try. A trained policy is fast and cheap. The plan: the general AI plans, a fast policy moves.

### Part 10: how it was built (back, 8 min)
1. Open GitHub's pull requests, `AGENTS.md` and `docs/plan/quick-jobs.md` on monitor 3.

> 💬 **Say**
> - 41 days: the repository on 2026-10-23, the first demo on day 7.
> - 388 pull requests, about 166 quick jobs, about 1,000 tests. The tests need no hardware.
> - I wrote rules and checked results more than I wrote code.
> - Planning sessions: Claude Code by Remote Control on the lab desktop. They edit the plan only.
> - Coding sessions: one quick job each, from a queue. One lane, then two, then three at once.
> - Each session tests, opens a pull request and merges it when the tests pass.
> - `AGENTS.md`: one rules file for every agent.
> - Short reports in Simplified Technical English, so that I read them fast.
> - Codex for quick jobs, to keep the Claude usage low. Gemini for research and review.
> - Three UI/UX reviews by separate agents, merged into one list.
> - The fake arm first, then a lab day, then the fixes as quick jobs.
> - `GOTCHAS.md`: every surprise, so no agent finds it twice.
> - A hook stops Claude Code from changing the green arms' training files.
> - Frozen fallback versions for the demo.
> - One command sets up a new brain computer (`install.sh`).
> - It goes home with me in May 2027: a "place" is one config folder.

2. Before you walk: on the brain, check that ⚙ → Assistant → Full Access is on.

### Part 11: the end (front, 5 min)
1. Walk to the front with the audience.

> 💬 **Say**
> - **Practical now:**
>   - The robot tools for AI agents. The agents test their code on the real arm.
>   - The safety layer.
>   - The fake arm: development with no hardware.
>   - The device list, Diagnostics and `lab-os usb`.
>   - The Cameras page.
>   - The AI budget.
>   - The green arms' rules in the code.
>   - The room's layout for a class.
> - **For show:**
>   - The startup, the 3D core, Maximal.
>   - The round table.
>   - The card swipe.
>   - The Command Center's drag.
>   - The number of screens.
> - **Experiments:**
>   - "Hand me the cube".
>   - Webcam control.
>   - The Raspbot's labels and its AI driving.
>   - Two arms.
>   - SmolVLA compared with a general AI.
> - **Built, but not shown today** (not ready for a live demo):
>   - Tic-tac-toe against the arm.
>   - One program for many moves (`run_program`).
>   - "Set up the room" for a class, the phone as a remote, conversation mode, Raspbot labels in VR.
> - **Next:**
>   - Make the features and the pages better.
>   - Projects and workspaces.
>   - The development workflow in lab-os: the AI opens a browser, and more.
> - **The lab's equipment:**
>   - I used as much of the lab's equipment as I could.
>   - Not used yet: the Kinect, the Google Glass, the TonyBot, the Jetsons (no specific purpose yet) and the Mac minis.
>   - I have plans for each of them.
> - **A successor:**
>   - I graduate in May 2027.
>   - The lab needs a student to keep lab-os.
>   - The docs, the rules and the tests are ready for that student.

2. Open the live agent's pull request on the projector. Say "an AI built this while I talked".
   - If it fails: open a pull request from this week.
3. 🔘 Say "shut down lab-os". Every screen says "lab-os is off".
   - If it fails: type it. Or press ⏻ on the brain.

> 💬 **Say**
> - Thank you, short and specific. The professor: the lab, the equipment, the OpenAI key, the router's approval, and the freedom to try this. The classmates: the ideas, the help with tests, the patience with robots that moved in the lab.
> - "Questions?"

## After the show
1. Run `uv run --extra so101 lab-os serve --host 0.0.0.0 --speed 0.3` on the brain.
2. On the brain, turn off ⚙ → Assistant → Full Access.
3. **Set each computer back to sleep** (screen off after 10 minutes, sleep after 30 minutes, or the times it had before): the lab desktop, the other Ubuntu desktop, the four Windows desktops, the four ThinkStations, the Newline's Pi, `rp-06`, `rp-09`, `rp-10`, `pi-24` and the Pi touchscreen.
4. Offer the Quest (one arm, you at STOP), the Raspbot touchscreen, J.A.R.V.I.S. at the Windows desktops and the glove xArm to people who ask.
