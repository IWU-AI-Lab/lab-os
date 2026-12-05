# Lab checklist: the demo run

**Archived 2026-12-04 (issue #592).** `docs/guides/lab-checklist.md` replaces this list: it has the steps that were not done yet, with new names.

Before the demo on 2026-12-03, check only what the demo shows, once, in the order of the demo. Everything else (edge cases, errors, the details of each feature) is in `docs/guides/lab-checklist-after-demo.md`, for after the demo.

Every step has a tag (for example **H.2**). The line after **→** says what to report. Report as `H.2: yes`. Run the commands in a terminal on the lab desktop, in `~/lab-os`. The hub is at `http://192.168.8.130:8080` on the router's Wi-Fi. Each part works alone.

**Report problems in one line each, after "Also,".** A problem that does not stop the demo becomes a job for after the demo. When a step passes, it is removed.

**Only the main checks** (the builder, 2026-11-27): each feature of the demo once. The other steps moved to `docs/guides/lab-checklist-after-demo.md` → "DR. Moved from the demo run".

**Order on Tuesday 2026-12-01** (the builder, 2026-11-28). You do not need to keep track of the steps during the run.
1. Do part 0, part P and step T.3 (the green arm's height) first.
2. Do the practice run: "Thursday: set up" and "The run" in `docs/plan/demo-plan.md`. When a moment fails, write its part and step (for example "Part 5, step 4") and one line. The run covers every step of this checklist that is not in item 3.
3. After the run, if time allows, do only these steps: H.3, T.4, T.5, T.6, R.14, S.4, S.6, L.2, M.9, C.7, C.8.

The steps that passed on 2026-11-24 are removed (`docs/plan/log.md`, 2026-11-25). The quick jobs since then add their steps here.

Rules:
- A real arm moves without asking. Keep one hand at **STOP** (on any lab-os page) while an arm has power.
- Ctrl+C in the brain's terminal makes an SO-101 go limp. If the arm is lifted, hold it first.
- The green arms have their own rules (`AGENTS.md` → "Hard rules"). Never start lab-os on them while LeLab runs.
- The voice is OpenAI's (the professor's key, in `.env`). After you change `.env`, restart the brain. Without that key, the free Gemini key speaks (about 15 to 20 answers a day).

**(wake word)** in a step means the active persona's wake word: "hey Jarvis" for J.A.R.V.I.S., "OK computer" for the Lab Assistant (⚙ → Assistant).

You need no ruler. Measure with these:
- a sheet of letter paper (short edge 21.6 cm, long edge 27.9 cm);
- a bank card (8.6 cm long, 5.4 cm wide);
- the cube (3 cm);
- your phone, flat on the table (about 1 cm thick).

## How to write a step (for the sessions that add steps)
- Before the demo, add a step here only when a job changes a moment of the demo run. Put every other step (edge cases, errors, details) in `docs/guides/lab-checklist-after-demo.md`.
- Ask at most 3 questions in one step. Split a longer step into two steps.
- Put a step after the steps that it needs. (For example, the "Start lab-os" icon exists only after step 11.1.)
- Fit the step to the real room:
  - The lab desktop faces the wall. Its back ports face the room, for the robots. The USB microphone is in its front port, about 60 cm from the chair.
  - A dividing wall stands between the desk and the door. Do not ask for tests from the doorway.
  - A loud fan on the roof makes noise above the desk at times.
  - The Newline is used by HDMI at 1600×900, with its USB touch cable.
  - The lab has many Ethernet cables. Do not ask to bring one.
  - Ask for what a person can tell: heard or not, a normal or a raised voice, near or far. Do not ask for counts that are not exact, such as steps walked.

---

## 0. Update (10 min)
```bash
cd ~/lab-os
git switch main && git pull
uv sync --extra so101
uv run pytest -q
```
- **0.1** Read the last line that `pytest` shows. → copy the line.

## P. Plug in every USB device (15 min)
Quick job 115. Do this part before every other part. Setup: no brain running. Follow `docs/guides/plug-in.md` → "The plan" and steps 1 and 2 of "The order". Put the card reader and the webcam on the Windows desktop.
- **P.1** Run `uv run lab-os usb`. → copy the output.
- **P.3** Run `uv run --extra so101 lab-os serve --host 0.0.0.0`. → copy the line that starts with "Plugged in". Open the Cameras page. Is each picture under the correct name (the wrist camera looks along the jaws)? (yes / no, for each camera)
- **P.4** Sit in the chair. Say "(wake word), what time is it?" 3 times, in a normal voice. → how many times did it answer? (0 to 3)

## S. The start and the voice (10 min)
Setup: no brain running, every hub window closed, the USB microphone in the desktop's front port. Quick jobs 110 and 111 add their steps here.

- **S.1** Quick job 110. Start the brain: `uv run lab-os serve`. Open `http://localhost:8080` and tap the start screen. Set ⚙ → This device → **Talking to It** to **wake word**. Say "(wake word), what time is it?" in a normal voice. → did the hub start to think less than 1 s after your last word? (yes / no: about how long)
- **S.4** Quick job 124. Stop the brain (Ctrl+C). Start it with `uv run lab-os serve --host 0.0.0.0`. On your phone, open `http://<the desktop's address>:8080`. Do the steps under **Get the microphone** (the page shows only your phone's steps). Then tap **Open the secure address**. → which phone (Android / iPhone)? Did the **TALK** button come? (yes / no: what the page says)
- **S.6** Open the hub on the Newline (`http://<the desktop's address>:8080/?device=newline`). On the phone, type "open the system diagram on the Newline" and send it. → did the System Diagram open on the Newline? (yes / no: what the phone showed)
- **S.7** Quick job 171. Start the hub at the Maximal level. Listen to the greeting and watch the rings. → did the rings turn steadily, with no jerks? (yes / no) Did only the waveform move with the voice? (yes / no: what moved)
- **S.8** Quick job 173. On the phone, look at **Phone Remote**. Tap the text box. → did the text box and the mic button stay above the keyboard? (yes / no) Type "what time is it?" and send it. → did the core move and the answer show under the core? (yes / no: what was wrong)
- **S.9** Issue #486. On the phone, open ⋮ and turn on **Conversation mode**. Ask "what time is it?", then say "that's all". → could you see when the core listened (flat rings, a moving waveform), thought (fast 3D rings) and answered (the waveform and the outer bars move)? (yes / no: which state was not clear) Did the core move smoothly? (yes / no)

## H. The AI moves the arm: "Hand me the cube" (15 min)
How it works: `docs/archive/guides-2026-11-25/hub.md` → "The assistant moves the arm". Plug in `so101-white` (its USB cable and its power supply) and its two cameras, on its USB hub (`docs/guides/plug-in.md`). Open Monitor on your phone (`http://192.168.8.130:8080/monitor/so101`) for its STOP. Keep a hand on it while the arm has power.
- **H.1** Quick job 118. Select ⚙ → Robots → **The Assistant May Move the Arm**. Say "(wake word), move the arm to ready". → did the arm go to `ready`? (yes / no) Did it start slowly and slow down at the end? (yes / no: what was wrong)
- **H.2** Quick job 117. Put the blue cube about 20 cm straight in front of the arm. Say "(wake word), hand me the cube". → did the arm pick it up and hold it out to you? (yes / no / it missed) Say "let go". → did the gripper open? (yes / no) Do it again with the cube to the side of the arm. → did it pick it up? (yes / no: what it said)
- **H.3** Ask for the cube again. While the arm moves, press STOP on the phone. → did the arm stop at once? (yes / no) Say "(wake word), move the arm to home". → did it go home? (yes / no)

## W. Arm Control with a webcam (10 min)
Put the Logitech C615 on top of the desktop's monitor, in a free USB socket. Plug in `so101-white`. Run `uv run --extra so101 lab-os serve --speed 0.3`. **X** is STOP on the webcam page.
- **W.1** Quick job 120. Open `http://localhost:8080/webcam`. Click **Start webcam control**. Hold Space and move your right hand slowly. → did the arm follow your hand? (yes / no) Can you close the gripper and keep it closed while you move? (yes / no) Is it good enough to show? (yes / no: what is wrong)

## T. The Quest: one arm, then two (10 min)
Stop LeLab and any training run first. Plug in `so101-white` and `so101-green` (each its USB cable and power supply). Run `uv run --extra so101 lab-os serve --host 0.0.0.0 --speed 0.3`. The Quest is on the router's Wi-Fi.
- **T.1** Quick job 114. On the Quest, open the hub, **Enter VR**, then **Arm Control**. Hold the right grip and move the arm a little. Put both controllers down on the table and hold your hands up in view. → did the arm stay still? (yes / no) Pick up the controllers. Select **Options**, then **Hand → Arm** → **Hands**. Hold a left pinch and move the right hand. → did the arm follow? (yes / no) Select **Relative**. Set **Switch to Hands by Itself** to **On**, and put the controllers down. → did the hands drive without a choice? (yes / no) Set it back to **Off**.
- **T.2** Quick job 119. On the desktop, open **Arm Control**. → are both 3D arms on the grid? (yes / no) Open **Monitor**. → do the two joint cards look the same? (yes / no) On the Quest, open the hub, **Enter VR**, then **Monitor**. → do you see two arms, the left arm on your left? (yes / no)
- **T.3** Quick job 121: the green arm's height. Hold the green follower, then press Ctrl+C in the brain's terminal. Run `uv run --extra so101 lab-os measure-arm so101-green`. Close the jaws by hand. Put the jaw tips on the table at 6 places: 2 near the base, 2 far out (about the long edge of a sheet from the base), 1 left and 1 right. Press Enter at each, then type `d` and Enter. → did it say "Fit:" with no "Not written"? (yes / no: copy the lines from "Fit:") Type `y` and Enter. → what does the line that starts with "Written." say? (copy it)
- **T.4** Run the brain again, as at the start of part T. On the Quest, drive `so101-green` with the left controller slowly down to the table, near the base and then far out. → do the jaw tips stop just above the table, and not touch it? (yes / no: about how far above, in cm) Does `so101-white` stop at the same height? (yes / no)
- **T.5** Quick job 157 (part 5 of `docs/plan/ux-review.md`). On the Quest, open the hub and **Enter VR**. Open **Arm Control**, then **Cameras**. → are **⏻**, **EXIT** and **×** in the same order under the core, on the Cameras tab and under Arm Control's status box? (yes / no) Press **×** in Arm Control. → are you back on the hub, with the arm held still? (yes / no) Open **Devices**. → does it show the same count as the hub on the desktop? (yes / no: both counts)
- **T.6** Quick job 166 (the pages' changes in VR). On the Quest, open the hub and **Enter VR**. → does the start screen say only "Safe to start.", with the place's name at the bottom? (yes / no) Start the hub. Select **⏻**. → does the menu show "POWER" at the top and point at ⏻? (yes / no) Open **⚙**, and set **Sound** to **Off**. → do you see "✓ Saved" beside the name and ↺ at its left? (yes / no) Select **↺**. Open **Arm Control**, then **Raspbot**. → do the words start with a capital letter (for example "Control: Free")? (yes / no: copy a word that does not)
- **T.7** Issue #450. On the Quest, open the hub and **Enter VR**. → is the core blue while the greeting speaks, not white? (yes / no) → is there one **⏻**, under the core, and no lines across the module buttons? (yes / no) → do the module buttons have room, with no overlap? (yes / no)
- **T.8** Issue #454. Open the hub on every screen in the room, with **Arm Control** or **Monitor** on most of them. On the Quest, open the hub, **Enter VR**, then **Arm Control**. Drive `so101-white` with the right grip for 1 minute. → does the arm follow your hand without lag? (yes / no: when did it lag) → do the 3D arms on the other screens follow it? (yes / no) If it lagged, write the time.
- **T.9** Issue #500. On the Quest, open the hub and **Enter VR**. Open **Cameras**. Close it, then open it again. → do the pictures show? (yes / no)
- **T.10** Issue #529. Open the hub on the projector first. On the Quest, open the hub, **Enter VR**, and start it. → did the Quest play the greeting? (yes / no) Select **⏻**, then **Back to the start screen**, and start again. → did it greet once, not twice? (yes / no)

## R. The Raspbot (10 min)
raspbot1 on the router's Wi-Fi, charged, with space around it. Steps: `docs/guides/raspbot.md`. Run `uv run lab-os raspbot deploy`, then `uv run lab-os serve`.
- **R.11** Quick job 126. Open **Raspbot** on the desktop and the Pi touchscreen. → is Drive on the left, the picture in the centre, and Pan and Tilt on the right on both screens? (yes / no) Hold a Drive arrow. Let go. Hold a Pan and Tilt arrow. Press **STOP** while you hold a Drive arrow again. → do the wheels stop on release and on STOP, and does Pan and Tilt move only the camera? (yes / no) Put an object in front of the ultrasonic sensor. Move it closer. → does the distance decrease, and does **Connection** show **Connected**? (yes / no)
- **R.13** Connect the AI tool on the brain's computer. Open **Raspbot** and keep **STOP** in reach. Put a box straight ahead, about 1 m from the sensor. Ask the AI to look through the Raspbot camera and approach the box. → does it describe the box and stop about 20 cm away? (yes / no) Move the box farther away. Start again and press **STOP** during the drive. → does it stop and stay stopped? (yes / no)
- **R.14** Quick job 142. Put raspbot1 on a stand with all wheels off the table. Deploy the current program. Hold **Sideways right** on the Raspbot Control page. → do the front left and rear right wheels turn forward and the other wheels turn back? (yes / no) Hold **Forward right**. → do only the front left and rear right wheels turn forward? (yes / no) Put a box within 20 cm of the front sensor. → do the wheels stop for **Forward right** and still turn for **Sideways right**? (yes / no)
- **R.15** Quick job 142. Keep raspbot1 on the stand. Remove the box. Open **Raspbot** on the Quest. Move the left stick sideways. Move the right stick sideways. Turn your head. → do the wheels follow the sideways and turn commands, and does your head turn the camera? (yes / no) Set **Legacy** to **On**. → does the left stick turn the car's wheels and the right stick turn the camera? (yes / no) Remove the stand. Check the space around the car. Drive sideways and diagonally at low speed. → does the car move in the directions you select? (yes / no)
- **R.18** Quick job 146. Put raspbot1 on the stand again. Open **Raspbot Monitor** from **All Pages** on a second screen. → do you see the live camera and the 3D Raspbot? (yes / no) Drive from the first screen. → do the readouts and the 3D Raspbot follow the car? (yes / no) Press **STOP** on the second screen. → does the car stop? (yes / no)
- **R.19** Quick job 128. The first time, run `uv run lab-os labels build` on the brain's computer (some minutes; it needs the internet). Put a cup or a bottle about 50 cm in front of raspbot1, and stand beside it. On the Quest, open **Raspbot** in VR. Centre the camera, then press **LABELS**. → are there corner brackets around the cup, with "CUP" and a percentage? (yes / no) → does the cup's label also show a distance in cm, close to the real one? (yes / no: what it showed) → did the picture and your view stay smooth with the labels on? (yes / no) Put the blue cube in front of the car. → does it get brackets with "BLUE CUBE"? (yes / no: what it showed)
- **R.22** Issues #451 and #504. Run `uv run lab-os labels build` once (the words changed), then start the brain again. Put a few things in front of raspbot1. Open **Raspbot** and press **Labels off**. → do you see a label on most objects, with no label over another? (yes / no) → are the names correct? (yes / no: which name is wrong)
- **R.21** Issue #448. Put raspbot1 on the stand. Open **Raspbot** in the hub on `pi-touch`. → is **STOP** in the top strip, beside **Open on…**, and is the status row in view? (yes / no) Hold a Drive arrow and lift your finger. Do this 10 times, also with a long press. → do the wheels stop each time? (yes / no) Let the car stand. → does **Distance** stay a number, not **Unavailable**? (yes / no)
- **R.23** Issue #534. Turn raspbot1 on, with the wheels off the floor. Run `uv run lab-os raspbot deploy`. Drive left, back and forward for 5 s each, then let go. → did all four wheels stop at the same time? (yes / no: which wheel kept turning)

## L. The Newline (10 min)
The Newline is a screen of the Pi that drives it (HDMI and the USB touch cable). On 2026-11-24, `arecord -l` on the Pi listed the Newline's microphone ("Newline Q Pro Elite", card 2), through the touch cable.
- **L.2** On the Pi, open `chrome://flags`, search for "Insecure origins treated as secure", type `http://192.168.8.130:8080`, select Enabled, then Relaunch. Open `http://192.168.8.130:8080/?device=newline`. In Chrome's site settings for the hub, select the Newline microphone. Stand 2 m in front of the Newline and say "(wake word), what time is it?". → did it answer? (yes / no) Did you need a raised voice? (yes / no)
- **L.3** The builder, 2026-12-03. On the Pi, open the sound settings. Set **Output** to the Newline (HDMI) and **Input** to "Newline Q Pro Elite". Open the hub on the Newline and ask "(wake word), what time is it?". → did the answer come from the Newline's speakers? (yes / no) If no, use the phone or the brain's microphone for the demo.

## A. More to show (20 min)
Each step checks one more moment of the demo, once. Plug in `so101-white` (its USB cable and its power supply) and its two cameras, on its USB hub (`docs/guides/plug-in.md`). Run `uv run --extra so101 lab-os serve --host 0.0.0.0 --speed 0.3`. Keep a hand at STOP on your phone (Monitor).
- **A.1** Quick job 113. The first time: do the steps in `docs/guides/plug-in.md` → "The card reader on the brain". Plug the USB card reader into the lab desktop. Press ⏻ → **Back to the start screen**. Click on another window, so that the hub does not have the focus. Swipe your student ID. → did the hub start, with "Card read" and its own sound? (yes / no)
- **A.2** Quick job 115. Do this once with `so101-white`, then once with only `so101-green` plugged in. Say "(wake word), it's demo time". Tap **Ask me to wave**. → did the arm wave? (yes / no, for each arm) Say "(wake word), the visitors have left".
- **A.8** Issue #455. Keep a hand at STOP. Open the hub on the Pi touchscreen and on the other screens of the demo. Say "(wake word), it's demo time" on the lab desktop. Tap **Ask me to wave**. → does each swing start and end gently, with no hard stop or jerk? (yes / no) → is the wave as big as before? (yes / no) Say "(wake word), the visitors have left".
- **A.5** Quick job 172. Stop LeRobot Control. Plug in `so101-green` and its two cameras. Put the cube on the table. Open **Training**. Press **Run the trained policy**. → did the card say "Loading the model…", then "Running"? (yes / no; if no, copy the lines with a warning) Did the arm try to pick up the cube? (yes / no) Hold the arm, then press **Stop**. → did it go limp? (yes / no)
- **A.9** Issue #503. The trained policy now starts LeRobot from the training environment. Keep a hand at STOP. Open **Training**. Press **Run the trained policy**. → does the arm move? (yes / no)
- **A.6** Issue #449. Plug in `so101-green-leader`. Open **System Map**. → does the leader have a handle, not the follower's jaws? (yes / no)
- **A.4** Quick job 109. Open **All Pages** → **Cameras**. Plug in the webcam. → did it show within a few seconds? (yes / no) → does each camera show under the right arm's name? (yes / no: which is wrong)

## M. Every screen in the room (15 min)
The plan for the demo: `docs/archive/focus-2026-12-04-hub-voice-ai-demo.md` → item 10. Each computer must be on the router: its Wi-Fi, or a cable to the big switch. A computer on the campus network cannot reach the hub at `192.168.8.130`. Open the hub on each computer as `/?device=<its name>` (on 2026-11-24 it was `/design?device=<its name>`: that address still works).
- **M.2** Quick job 112 (fixed on 2026-11-25). On each Windows desktop and on the Newline's own Chrome, say "(wake word), what time is it?". → did it answer the question? (yes / no: what it said) → how long did the answer take after you stopped talking? (about 1 s / about 5 s / longer)
- **M.3** Quick job 109. On the desktop's hub, open the Devices panel's details. Unplug the white arm's USB cable. → did "Connected" change to "No" within 5 s? (yes / no) Plug it in again. → did it change to "Yes", with the motor power "On"? (yes / no) Close the hub on one computer. → did that screen change to "No"? (yes / no)
- **M.9** Quick job 138. On the lab desktop, connect the second monitor. Open the hub with the "Start lab-os" icon. Open **Monitor**. Press **Open on…** → **Another monitor of this computer**. If the browser asks to manage windows, select Allow, then press it again. → did Monitor open on the other monitor by itself? (yes / no) Is it full screen there? (yes / no)
- **M.12** Quick job 147. Plug in `so101-white`. On the Pi's touchscreen, open **Monitor**. → does the SO-101 card say "1 connected", and the xArm card "None connected"? (yes / no) Tap the SO-101 card. → did **SO-101 Monitor** open with the 3D arm and STOP? (yes / no) Does the gripper face you at a three-quarter angle? (yes / no) Say "(wake word), set up the room". → did pi-2 show **SO-101 Monitor**? (yes / no)
- **M.13** Issue #453. Stand at the projector's Windows desktop. Say "(wake word), what time is it?" 3 times, in a normal voice. → how many times did it answer correctly? (0 to 3)
- **M.15** Issue #444. On a Windows desktop, open the hub with the "Lab hub" icon. Set ⚙ → This device → **Talking to It** to **wake word**. Open `http://192.168.8.130:8080/?device=<its name>` in a normal Chrome window. → does the hub say "The wake word needs the secure address", with an https address? (yes / no) Click **Open the https address** at the top. If Chrome shows a warning, select Advanced, then Proceed. → does the wake word work there? (yes / no)
- **M.14** Issue #443. Start all screens. Wait until each screen shows the hub. Reload the hub on one screen, then tap its start screen. → did the greeting play again? (yes / no) Does the conversation on that screen show the same greeting as before? (yes / no)
- **M.16** Issue #499. Open the **Cameras** page in its own tab. Press its full screen icon. Press ⏻ → **Shut down lab-os** in the Command Center. → does the page stay full screen and say "lab-os is off"? (yes / no) Press the icon below the message. → did the page leave full screen? (yes / no)
- **M.17** Issue #515. Open the hub's **Devices** window (press the hexagons). Drag the line between "Device" and "Connected" to the right. Reload the page and open the window again. → did it keep the width? (yes / no) Double-click the line. → did the column go back? (yes / no)
- **M.18** Issue #464. Use the slowest screen (the Pi or the Newline's own Chrome). Start the hub and watch the stars of the startup. Press ⏻ → **Back to the start screen**. Reload the page, then start the hub again. → did the stars stutter at the first start? (yes / no) Did they stutter after the reload? (yes / no) Which other animation stuttered the first time only? (a sentence, or "none")

## C. The Command Center (10 min)
Quick jobs 134, 148, 149, 140 and 135. Open the hub on two or more other computers first (part M). The Command Center opens only on the lab desktop.
- **C.1** On the lab desktop's hub, open **All Pages**. Press the **Command Center** tile. → did each computer show in **Devices**, with each of its monitors under it? (yes / no: which is missing) → does each screen's picture in the centre show what that screen shows, with its resolution under it? (yes / no)
- **C.3** In **Pages**, drag **Cameras** onto the Newline's screen. → did the Newline show the Cameras page? (yes / no) Drag **The Hub** onto the Newline's screen. → did it go back to the hub? (yes / no) Press one screen, then hold Ctrl and press a second screen. In **Pages**, select **System Map**. In **Inspector**, press **Open on 2 screens**. → did both screens show System Map? (yes / no)
- **C.5** Quick job 139. Put every computer's hub on its start screen (⏻, or reload). Tap the start screen on the Newline. → did every other screen start, the lab desktop too, with "Started from newline" under the core? (yes / no: which did not) → did only the Newline speak the greeting? (yes / no) → did the other screens play the startup's sound? (yes / no: which were silent)
- **C.7** Quick job 140. Close the Command Center. On the lab desktop's hub, press **Command Center** under the status bar. → did the Command Center open with no opening animation (quick job 164)? (yes / no) On a Windows desktop's hub, look at the top. → is the **Command Center** button not there? (yes / no)
- **C.8** Quick job 135. Run `uv run lab-os raspbot deploy` first. Plug in `so101-white`. In the Command Center, press **so101-white**, then **Diagnostics** in **Inspector**. → did it show each motor's position, temperature, load and voltage? (yes / no) Say "(wake word), show the diagnostics for the Raspbot". → did Diagnostics open for raspbot1, with its power, temperature and Wi-Fi? (yes / no: which is missing) In **All Pages**, open **Diagnostics**. → did each camera that a page shows have a picture rate? (yes / no)
- **C.10** Quick job 174. Open the hub on the lab desktop and on a second computer. Set both to the wake word. In the Command Center, press the microphone icon on the lab desktop's card. → is the icon struck through, and does the desktop's hub show "Mic off" at the top? (yes / no) Say the wake word near the desktop. → did only the second computer answer? (yes / no) On the desktop's hub, hold TALK. → did it say "Microphone off in the Command Center."? (yes / no) Press the microphone icon again.
- **C.11** Issue 441. Do this on each computer and screen except the lab desktop: the Windows desktops, the second Ubuntu desktop and the Pis of the touchscreen and the Newline. Open the hub. Open ⚙ → This Device. Type a device name if it has none. Under **"Lab Hub" Icon**, press **Linux** or **Windows**. Close the browser. Open the saved icon. → did the hub open full screen, with no title bar? (yes / no: which screen kept a title bar)
- **C.12** Tap **Start lab-os** on the lab desktop. Put every screen on its start screen. In the Command Center, press **Start All**. → did each screen go full screen, the lab desktop too? (yes / no: which stayed a window) Press ⏻ → **Shut down lab-os**. → did the Command Center show "lab-os is off"? (yes / no)
- **C.13** Issue #445. Open the hub on every screen of the demo. In the Command Center, select `pi-touch`. → is the game controller switch at the top of **Inspector** off? (yes / no) Press it. → does it turn green, with the same size, and does the `pi-touch` card show the game controller? (yes / no) → did **Settings** show at the same moment as the rest of **Inspector**, in about 1 second or less? (yes / no: how many seconds) Open **Arm Control** on `pi-touch`. → can it drive (not "View only")? (yes / no)
- **C.14** Issue #446. Plug in `so101-white`. In **All Pages**, open **Diagnostics**. → does each card show all its content, with no scroll bar in the card? (yes / no: which card scrolls) Say "(wake word), show the diagnostics for the Raspbot". Press **Back**, beside ×. → did Diagnostics show all the devices? (yes / no) Press **Back** again. → did the hub show again? (yes / no)
- **C.15** Issue #498. Open the hub on one screen only. Press the start screen. Reload the page. Press the start screen again. → did the greeting play only once? (yes / no)
- **C.16** Issue #514. Make one device "May drive" (C.13). Open the Command Center. → do the names in the Devices list show as before? (yes / no) → do you see the game controller on every device that may drive? (yes / no)
- **C.17** Issue #516. In the Command Center, click raspbot1. Open **Raspbot**. Press the pop-out icon. → did the page open in a new window? (yes / no)
- **C.18** Issue #531. In the Command Center, select the Newline and turn its key switch off. Press **All to the Start Screen**. Tap the Newline's start screen. → did it stay on the start screen and show "Start lab-os on the main screen."? (yes / no) Start lab-os on the main screen. → did the Newline start too? (yes / no)
- **C.19** Issue #456. Open the hub on three or more screens. Open the Command Center. → are the screen pictures larger than before, with no "From …" on them? (yes / no) Open the hub on one more screen of a computer that shows already. → did no card cover another card? (yes / no) Drag the empty workspace and let go while you move. → did the view glide on and slow down? (yes / no) Drag the short dim line between Devices and the workspace. → did the width change? (yes / no)
