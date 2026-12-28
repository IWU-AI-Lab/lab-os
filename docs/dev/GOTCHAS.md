# Gotchas

Every on-the-ground surprise and its fix. Newest first. Entries that a later fix made out of date: `docs/archive/gotchas-out-of-date-2026-11-25.md`. (Network/device-setup gotchas also live at the bottom of `docs/archive/guides-2026-11-25/network-setup-checklist.md`.)

Earlier lab reports use the step numbers from the checklist in use that day. Since issue #592 (2026-12-04), the one checklist is `docs/guides/lab-checklist.md`, with new step names (AR, AI, VR, RB, SD, VO, TM); the old lists are in `docs/archive/lab-checklist-*-2026-12-04.md`. See the [November 16 checks](https://github.com/IWU-AI-Lab/lab-os/blob/2ffa7421a148b11805d2cb96bffed42d0875b4de/docs/guides/lab-checklist.md), [November 19 arm checks](https://github.com/IWU-AI-Lab/lab-os/blob/47b2ac9b4455e102402b371bb932a6fb01d1b9d9/docs/guides/lab-checklist.md), [laptop checks](https://github.com/IWU-AI-Lab/lab-os/blob/dfd870a8dced2421ce48cbe439ca5b7d52143a27/docs/guides/lab-checklist.md), [router and voice checks](https://github.com/IWU-AI-Lab/lab-os/blob/2d80940b8c4a38affb4aa811b71378bf0f09a8be/docs/guides/lab-checklist.md) and [November 24 demo run](https://github.com/IWU-AI-Lab/lab-os/blob/efbc5b1567b8dc37b69861ca10077dcb5c846068/docs/guides/lab-checklist.md).

---

### 2026-12-27 — A slow browser reads the brain's answer late, so a test with a short wait fails while the page is correct (issue #807)
**What:** `test_every_page_with_stop_says_it` failed sometimes on GitHub, on `/arm-control` and `/webcam`. It waited 10 s for the note "STOP not sent" to go away. In a browser slowed 60 times, the STOP went out after 1.6 s, but these heavy pages read the brain's answer only after 7 s and 18 s. Also, when the connection comes back later than 5 s after the press, that STOP never goes out, and the note correctly stays.
**Fix:** only the test changed. It measures the press and the connection in the page, with the page's own clock, and accepts the one right result for that time. It waits up to 60 s for the note to go away. When it fails, its message gives the times.
**Also:** in a test of a heavy page, do not use a short wait for something that the page does after a message from the brain.

### 2026-12-27 — A dataclass with `==` in a list of loops compares every field (issue #784)
**What:** `x in chosen` on a list of `TeleopLoop`s compared the arms field by field, and `Arms` and its loops refer to each other.
**Fix:** `TeleopLoop` has `eq=False`: a loop is only equal to itself.
**Also:** the xArm's 3D model had no `gripper_frame_link`, so 1:1 in the headset showed no green ball for it. Each arm model needs that object at its gripper point (`docs/dev/add-a-robot.md`).

### 2026-12-26 — Ruckig slows down past a lower speed limit, and cannot follow a moving point well (issue #779)
**What:** for the motion executor, in small scripts on a Mac. (1) With `max_velocity` lowered from 30 to 10°/s during a move, Ruckig 0.19.4 brakes as hard as it can, passes 10°/s, and went backward at 5°/s before it went on. (2) With a target that moves along a line, each joint had its own lag: the gripper was up to 2.5 cm off the line. (3) With a new plan at each step, it sometimes found no plan ("error in step 1") close to the target.
**Fix:** `teleop/executor.py` gives Ruckig only two simple tasks: a brake to rest, and the way along one smooth curve. A new target or a new speed limit adds the two. The gripper stays within 0.1 cm of the line.
**Also:** the same Python work takes 5 times as long on a Mac when the processor rested 0.3 s before it. Measure a plan's time between pauses, not in a loop.

### 2026-12-26 — A Quest on a USB cable counts as the brain's own computer (issue #782)
**What:** found by reading the code, not seen in the lab. Over `adb reverse`, the Quest opens the hub at `localhost`, so its address is `127.0.0.1`. The brain's own computer has no screen lock, so the Command Center cannot lock the Quest while it uses the cable's address.
**Also:** the hub in VR and AR (`/xr`) was not a device in the Command Center before. It now connects to `/ws/hub-device` with `kind=xr`, so it is listed and can be locked.
**Fix:** open the hub over Wi-Fi in a Quest that you want to lock.

### 2026-12-24 — A browser keeps a dead WebSocket open for some seconds, and `send` says nothing (issue #772)
**What:** found by reading the code, not seen in the lab. When the Wi-Fi drops, `readyState` stays `OPEN`. `send()` puts the message in a buffer and gives no error. `close()` on this connection does not help at once: its `onclose` can come much later.
**Fix:** the brain answers each STOP (`stop_received`). With no answer in 0.5 s, `link.js` (`renew`) leaves the old connection, ignores its later events, and opens a new one. The network can still deliver the first copy late, so each STOP has a number, and the brain counts it once.
**Also:** `crypto.randomUUID()` does not exist on `http://192.168…` pages (only on https and localhost). `crypto.getRandomValues()` works on both.

### 2026-12-23 — GPT-Live says nothing without microphone audio, and Gemini Live accepts a wrong voice name at first
**What:** for issue #675. (1) GPT-Live with no microphone audio sent no words and no sound in 20 s. (2) It speaks at normal speed, and no event says that the speech is over. (3) Gemini Live opened a session with a voice that does not exist, and ended it only when it had to speak. (4) The answer's cleaning removed each "_", so "wrist_roll" became "wristroll".
**Fix:** (1) `gpt_live_voice.py` sends silence all the time. (2) The end is a pause of 0.5 s after the last word of its transcript. (3) To check a voice name, let it speak. (4) `plain_words` in `hub/voice.py` makes a space of it.

### 2026-12-23 — LeLab says "stopped" also when its teleoperation did not stop (issue #750)
**What:** read in LeLab's code (2026-12-10, `1dcaf42`), not seen in the lab. `POST /stop-teleoperation` waits up to 5 s for its thread. Then it answers with success, also when the thread still runs. Its status says "not active" in both cases.
**Cause:** LeLab clears its own flag before the thread has ended.
**Fix:** `plugins/so101/lelab.py` does not believe an answer that took 4.9 s or more: the pages say "STOP not confirmed" for `so101-green`. The other three stops are confirmed by their `-status` call.

### 2026-12-23 — The live services: a promise is not a tool call, and GPT-Live sees only over WebRTC
**What:** for the live mode (issue #756, `docs/dev/live-mode.md`). (1) Gemini Live said "Right, opening the Command Center" 2 times in 10 and called no tool. (2) GPT-Live takes a camera only over WebRTC, with H.264: not over a WebSocket through the brain. (3) A Gemini session with pictures ends after 2 minutes. (4) GPT-Live's transcript can send only spaces while the person talks, and a space before a comma.
**Why:** (1) the instructions let it speak first ("say a few words while it runs"). (3) that is the limit without `contextWindowCompression`.
**Fix:** (1) the instructions say "call the tool first, then speak. Words do nothing": then 10 of 10. (2) the page has its own connection to OpenAI, and the brain makes it, so the key stays on the brain. (3) the setup message has `contextWindowCompression`. (4) `hub/live.py` skips the spaces (`tidy`).

### 2026-12-26 — Light that adds up in a three.js scene has no last pass for its tone (issue #778)
**What:** for Helios in the 3D System Map and the headset. On the hub, Helios adds all its light in a picture with large numbers, and a last pass makes the colors (`1 - exp(-light)`). A scene that draws straight to the screen or the headset has no such pass: plain additive light becomes flat white where many lines cross.
**Fix:** each point makes its own final color, and `screen` blending (`OneFactor`, `OneMinusSrcColorFactor`) adds them. The result is the same formula for the sum of the light. The picture's opacity stays as it is (`GLOW` in `xr/draw.js`), or the light covers the room in AR. three.js reports a shader's error only at the first picture, not when the object is made: `renderer.debug.onShaderError` catches it (`cores/helios-3d.js`).

### 2026-12-23 — A large turn angle in a shader steps, and a small copy of a WebGL picture looks brighter (issue #755)
**What:** for the Helios Core. (1) A turn that only grows loses its precision in a shader after hours: the Core would move in steps. (2) A line is never thinner than one pixel, and neither is a point. So the docked Core, a fifth of the size, would get about five times the light in its lines and be a white spot.
**Fix:** (1) past a limit, the turn slowly goes the other way (`TURN_BACK` in `helios.js`), so the angle stays small and never jumps. (2) A point or a line that should be thinner than a pixel gets dimmer instead. To see WebGL pages on a Mac's real graphics in headless Chrome, start it with `--use-angle=metal --enable-gpu` (SwiftShader gives wrong frame rates).

### 2026-12-23 — A Gemini voice spells "STOP" letter by letter, and the style has its own field
**What:** the audition for issue #675 (`docs/dev/voice-models.md`). (1) `gemini-3.8-flash-tts` with a designed voice said "S-T-O-P is not confirmed" for "STOP is not confirmed". `gemini-3.8-flash-lite-tts` with the same voice said "stop". (2) A manner in the `speech_metadata` annotation (`style`) of `/v1beta/interactions` is not read aloud. (3) GPT-Live's `session.instructions.append` takes `content` as a plain string; a list of parts gets the error `invalid_type`.
**Fix:** the spoken text has "Stop" (`src/lab_os/ai/spoken.py`, 2026-12-23). The pages still show "STOP".

### 2026-12-23 — An AI task on the fake arm could move a real arm that was plugged in later (issue #728)
**What:** started with no arm, the brain takes an SO-101 that is plugged in later, when the fake arm was still for 5 s. A model often thinks for longer between two moves. The robot tools keep their object and only change its arm, so the next move of the task went to the real arm.
**Fix:** each AI request keeps the arm that it began on (`lab_os/new_arm.py`, a context variable as in #653). Tasks, programs, single calls and the assistant's questions compare it before each move, and end. The check and the start of the move run with no wait between them on the brain's loop. A new way to start AI moves must use `RobotTools.request` or `started_on` too.

### 2026-12-18 — The local voices: Piper's package has a new name, and Kokoro's word library warns on each sentence
**What:** for the local backup voice (issue #675). (1) `piper-tts` 1.9 installs the package `piper_tts`. `import piper` still works but warns that it stops in piper 2.0. (2) `kokoro-onnx` uses `phonemizer`, which logs "words count mismatch" for each sentence. (3) Kokoro says "Jarvis" correctly ("JAR-vis"); Phonon, tested in its demo, said "Jayrvis".
**Fix:** `src/lab_os/ai/local_voice.py` imports `piper_tts`, and it sets the `phonemizer` log to errors only.

### 2026-12-14 — OpenAI's new speaking model has no `fable`, and a Gemini style text is read aloud
**What:** the test for issue #675 (`docs/dev/voice-models.md`). (1) `gpt-realtime-2.1-mini`, OpenAI's replacement for `tts-1-hd`, refuses `voice: fable` ("Invalid value: 'fable'"). It has no `nova` either. Its voices: `alloy`, `ash`, `ballad`, `coral`, `echo`, `sage`, `shimmer`, `verse`, `marin`, `cedar`. (2) A Gemini TTS request with "Read this aloud in a refined British accent, calm and dry: " before the text spoke that sentence too. (3) The AI spend prices a minute of `tts-1-hd` at $0.015 (`config/models.yaml`). It costs about $0.028 ($30 for 1 million characters).
**Fix:** none yet. Part 2 of issue #675 changes the voice and the prices after the builder's choice.

### 2026-12-09 — Seven tests were red on main after the lanes merged without running tests
**What:** the lanes of 2026-12-08 merged 13 pull requests under the rule "write tests, do not run them". GitHub's run on the last merge had seven red tests. One was a code bug, and one was a missing allow-list line (the next entry). The others were tests that the agents wrote wrong (for example, a fake car with no camera).
**Why:** no test ran before a merge, so each mistake stayed hidden.
**Fix:** #726 and #727. The code bug: `TeleopLoop.held_goal` was set only at the freeze's tick, so a second AI move that came before that tick started from the old joints. Now the loop sets it when the move arrives. While the no-run rule holds, the lead waits for GitHub's run on the last merge one time, at the end, and corrects the red tests then.

### 2026-12-09 — Claude Code cannot add a tool to the allow list in `.claude/settings.json`
**What:** a new AI tool (`place_at`, issue #695) needed its line in the allow list, and its permission test was red. Claude Code's auto mode refused to write the line ("Undermining Oversight").
**Why:** Claude Code's own safety check blocks a change to its permissions. The project's rule also keeps `.claude/` changes for the builder.
**Fix:** the builder added the line on GitHub's website (it works away from the lab). The job that adds an AI tool says in its report which line to add.

### 2026-12-08 — Two lanes gave their lab steps the same number
**What:** issues #706 and #708 ran in two lanes at the same time. Each added a step to `docs/guides/lab-checklist.md` with the next free RB number, so both had the same number.
**Why:** each lane read the checklist before the other merged. Git merged the two steps without a conflict.
**Fix:** the lead renumbered them RB.49 and RB.50 at the check before the merge. The lead checks the step numbers of each lane's pull request before the merge.

### 2026-12-08 — The arm hung lower with each try of the same move (issue #693)
**What:** in lab step AI.23, "Hand me the cube" sent the same `move_to` above the cube 8 times. The misses were 1.1, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8 and 1.8 cm: each try was worse or equal. Later, the same target gave 8.1, 7.7 and 6.9 cm high for 9 cm, and a move up of 1.3 cm went down.
**Why:** two things together. (1) After each AI move the teleop loop freezes the arm, and the SO-101's `stop()` sets the goal to where the motors are. A loaded joint that hangs 1° low under its goal then hangs 1° low under the new, lower goal. (2) The next move started from the measured joints (`_joints_now`), which already hung low. So the lost height was never given back, and each freeze took a little more. GOTCHAS 2026-12-08 (issue #648) saw the same for a short hold.
**Fix:** after an AI move arrives, the loop freezes with `hold_goal()` (no write: the motors keep the move's target), and the next move starts from that target (`TeleopLoop.held_goal`). STOP, the USB, a lend, teleop and a reconnect still stop as before and forget the target. Then one small correction (`RobotTools._trim`, the profile's `trim`) gives back a part of the rest of the miss. The hand-over no longer repeats a move that comes no nearer. Not tested on the real arm yet: lab step AI.38. The load limit (80 %) is a guess.

### 2026-12-08 — A model that thinks cannot use tools in the chat interface, and it forgets when a message changes (issue #707)
**What:** the setup `strong` ended each AI task at once. OpenAI's answer (HTTP 400): "Function tools with reasoning_effort are not supported for gpt-6-luna in /v1/chat/completions." The page said "Try again in a moment", which was wrong. GPT-6.2 Sol and Astra refuse the effort `none`, so they can never use tools there.
**Fix:** `task_api: responses` in `config/models.yaml`: an AI task uses OpenAI's Responses API (`src/lab_os/ai/responses.py`).
**Keep in mind:** the model's thoughts come back encrypted, and go with the next request. From GPT-6.2 on, the API drops them, with no error, when a message before them changed. The cache ends there too. So the loop only adds messages for these models. The pictures, the time and the path go in the last tool answer and stay there. The list of tools also stays the same: at the end, `tool_choice` permits only `finish`. Almost all repeated tokens then came from the cache (for example 8,730 of 10,299).
**Since 2026-12-09:** a setup's `last_pictures` can limit the pictures of these models too. Then each older picture becomes a short text, and the cache and the thoughts end at the first one that changed. `sol`, `astra` and `strong` keep `all`.

### 2026-12-08 — AI Control's STOP does not stop a Raspbot move that runs (found in issue #707, fixed in issue #750)
**What:** on the simulated Raspbot, an AI task turned the car. STOP in AI Control's Task panel was pressed. The wheels turned for 4.6 s more, until the move ended by itself. The AI task then ended as Stopped. It is the same with each model.
**Cause:** AI Control sends the arms' `stop`. The task loop sees it, but it waits for the tool that runs, and it calls the car's `stop` only at the end. The Raspbot's own move looks only at the Raspbot's STOP count.
**Until it is fixed:** to stop the Raspbot at once, press STOP on the Raspbot Control page or on Raspbot Monitor.
**Fixed (2026-12-23, issue #750):** each STOP goes to the robot itself (`lab_os.stop_desk`), and the task loop cuts off the tool that runs. The same turn in the test mode, 3 times for each button: Stop AI, Stop raspbot1 and Stop All each stopped the wheels after 0.001 to 0.003 s, and the task ended after 0.1 s.

### 2026-12-08 — The AI stood in front of the chair and did not know it (issue #706)
**What:** the task "Drive to the chair" ended as Failed, a foot from the chair. The detector (YOLOE) found no chair, the front sensor measured 80 cm, and the model believed both.
**The detector:** in the saved pictures, the chair's score was 0.5 to 0.8 from far away and 0.11 to 0.2 directly in front (the limit is 0.3). The camera then sees the chair from below, and the chair is 0.58 of the picture wide. A lower limit was not tried: it can also give more wrong objects.
**The sensor:** an office chair has one thin foot. The sensor looks past it and measures the thing behind it.
**The model:** "the picture counts more than the detector" in the instructions was not sufficient. `gpt-6-luna` saw the chair "large and straight ahead", read "Front distance: 80 cm" under the picture, and drove on. Three things together helped: the line under the picture says that the sensor misses thin legs, the instructions have an example with numbers, and the note after each step says when the car is there. Then it was right 5 of 5 times. Without the sentence "a chair that you see whole is still far away", it once said "done" far from the chair.
**The notes:** asked for a note at the end, a model writes one each time, also "none". Both notes of that day were about the room or one failure. The instruction now says that most tasks need no note.

### 2026-12-08 — YOLOE did not see the blue cube in the stand camera's picture, and called it "green cube" in the wrist's (issue #692)
**What:** on the 122 picture pairs of 2026-12-08 (`logs/ai-tools/2026-12-08_133803/` and `_180511/` on the lab desktop), `find_object("blue cube")` on the stand camera found the cube 3 times, also on the plain table. The cube is about 25 px wide there; its scores stayed under 0.3. In the wrist camera's pictures it scored 0.6 to 0.98, but 6 times as "green cube" (0.79 to 0.93) when the cube was dark. For "cube", YOLOE called a part of the green arm "green cube" (0.30), and yellow tape "yellow cube" (0.57).
**Fix:** `find_object` looks with both cameras, takes the colour that the box really has, and looks for the colour when the detector finds nothing (`lab_os.tools.colour_search`). It found the cube in 71 of the pairs. The cube's colour patch gives its place better than YOLOE's box: the stand and the wrist camera agree to about 0.5 cm.

### 2026-12-08 — Only the blue cube's top is blue (issue #692)
**What:** the cube's sides are white with a picture. From the stand camera, the blue patch is only the top, 2.5 cm above the table. The old colour search read the patch's lowest edge as the place where the cube touches the table, so its place was about 1.2 cm too far from the camera. A cube that is blue on all sides gives a patch from the table up to its top.
**Fix:** a patch's place is read at three quarters of the cube's height. For the stand camera, that is at most 0.3 cm wrong in both cases.

### 2026-12-08 — Parts of the green arm look like cubes (issue #692)
**What:** the green arm stands beside the white one, about 16 cm to its right. Its green parts are 2 to 7 cm long, and some are cube-sized. Most of them touch the edge of the stand camera's picture. A green cube-sized piece of 2.3 cm (at about x 3, y −16 cm) was not at the edge, in 1 picture of 122.
**Fix:** a colour patch that touches the edge of the picture (10 px), is too large for a cube (on the stand camera: larger than the cube's top and sides can look from there), or that only one camera sees while the other sees a larger thing there, is in `ignored`. The one piece of 2.3 cm still came back for "cube" (not for "blue cube"). Lab step AI.36 tells if it matters.

### 2026-12-08 — A sheet held by hand bends, and OpenCV put the lens's centre 140 pixels off (issue #691)
**What:** OpenCV's calibration of the stand camera gave the centre (720, 346) in a 1280 × 960 picture, with 0.68 px error. The wrist camera, the same model, gave (645, 488). The lens was not the cause. The sheet lay on a notebook and was held by hand, so it bent by 1 to 3 mm. OpenCV assumes a flat sheet, and put the bend into the lens.
**Fix:** `lab_os.tools.lens.fit` also measures the bend in each picture. The error is then 0.38 px (0.91 px before, over all pictures), the centre is (699, 478), and the two cameras have nearly the same lens. The normal and the fisheye model fit equally well. The normal model folds at the picture's corners, so the fisheye one is used.

### 2026-12-08 — `/api/arm` gives the angles that the motors were told, not the ones they have (issue #691)
**What:** while the brain drives an SO-101, `read_joints` (so also `/api/arm`) gives the last command. The elbow was up to 3° away from it, and the arm was often still on its way. Only after STOP (`held: true`) are they the motors' readings. In the wrist pictures of that day, the places from the told angles were 15 mm off, and from the measured ones 5 mm.
**Fix:** `lab-os arm-cameras` uses only the pictures with `held: true`. `camera_snapshot` reads the motors (`_measured`) for the wrist camera.

### 2026-12-08 — The white arm's gripper is turned about 4° to the side (issue #691)
**What:** the wrist camera's turn did not fit the model: 10 mm error on the table, the most with the wrist near 0° to 50°. An axis of `wrist_roll` that is tilted by 4.4° sideways and 1.7° forward fits it to 5 mm. The cause is not known (the print, the play or the assembly). The gripper point fits the model to 3 mm, when the sheet's place is free. So the arm is exact enough, but a camera on it sees the turn.
**Fix:** `roll_tilt_deg` and `arm_frame` in the wrist camera's file: the camera's places are in the frame in which `move_to` brings the gripper there. The arm's own movement did not change. The old table map (2026-11-24) gave places about 1.5 cm nearer and 1 cm further right than this in front of the arm.

### 2026-12-08 — Claude Code as a program of lab-os: what its defaults do (issue #711)
**What:** `claude -p` has defaults that do not fit a robot task. A call to an MCP server over HTTP ends after 60 s, and a call over 2 minutes goes to the background. It reads the user's settings, hooks and `CLAUDE.md`, and it connects to the account's other MCP servers. An API key in the environment is used before the plan's login. With "extra usage" on in the account, it continues after the plan's limit and costs money.
**Fix:** `src/lab_os/ai/claude_code.py` sets each one: a `timeout` for the server, the options and the environment (a short list of variables, with no key). It ends the run at `isUsingOverage`. The first line of the output (`init`) lists the tools: with one that is not the robot's, lab-os does not use the program. `SIGINT` ends the turn with no new request to the model, and the last line then has `total_cost_usd`. Our prices gave the same value ($0.1305 and $0.0567).

### 2026-12-08 — raspbot1 went left at a low speed and right at a high one (issue #705)
**What:** the calibration found one factor for each wheel at 22 % (1.199 left, 0.858 right), and the brain used it at every speed. At 10 to 15 %, the car still went left. By hand at up to 50 %, it went right.
**Cause:** the left motors need about the same extra power at each speed, not a percentage more. The numbers fit this, but only 22 % was measured. There, the car turned by -7.5, -4.9 and -1.4° a second with a difference of 0, 0.027 and 0.063 between the left and the right power. This is a straight line, and it meets 0 at 0.077. The factors gave a difference of 0.03 at 10 % (too little) and 0.14 at 50 % (too much). Also, the fastest wheel was made 1 again after the factors, so the car never got the full correction.
**Why the camera did not hold the direction:** the brain took the strength of its steering from the turns on the spot. In a drive, the same difference turns the car much less. Near 10 %, the strongest steering gave about 3° a second. The brain also steered only when the car was already off, so a drift that goes on was never taken away.
**Why a turn ended early:** at 110° a second, a turn of 45° is over before the first late picture (0.47 s) shows it. So the times alone decide, and a weak battery makes the turn too short.
**Fix:** the calibration keeps the gap (the left power minus the right power) at 3 speeds (`Straight` in `plugins/raspbot/calibration.py`). An older file gives one gap for all speeds (0.075 for raspbot1). One side gets less power, and no wheel gets more than the speed. `steer.py` knows what it asked for and steers against the drift all the time. A turn that misses by more than 4° turns the rest. The AI does not use a speed whose rate changes by more than 20 % from one drive to the next: for raspbot1, its lowest speed is now 22 %, not 10 %.
**The signs:** right is positive. A positive gap takes power from the right wheels, so the car goes more to the right in a drive forward, and less to the right in a drive back (where weak left wheels turn it to the right).
**Not tested on the car:** lab steps RB.45 to RB.47.

### 2026-12-08 — A late brain ended the Raspbot's calibration (lab step RB.36)
**What:** in step "Sideways", after 8 minutes, the calibration said "The drive input stopped." The brain did not send the next drive command in time, so the car stopped, as it must. Test runs of coding sessions (`pytest -n auto`) ran on the same computer that evening; that they made the brain late is probable, not proven.
**Fix:** the calibration does such a move again, 3 times at most. Both sideways steps now come after the test, when the turns and drives are saved. While a robot drives, do not run the whole test suite on the brain's computer.

### 2026-12-08 — The Raspbot's calibration lost 14 minutes in its last steps (lab step RB.36)
**What:** raspbot1 turns by 12° to 16° a second when it drives sideways, and the wheels' factors did not take it away in 3 tries. The calibration did the long drives sideways anyway. The car came in front of a box and stopped there (the front stop). The calibration kept nothing, because it saved only at the end.
**Fix:** a car that still turns by more than 6° a second sideways does not do those drives, and the AI does not drive sideways. The test of the turns and drives now comes before the drives sideways, and the numbers are saved then. Why raspbot1 turns sideways is not known (the floor, a wheel or the weight).

### 2026-12-08 — One missing distance reading ended the Raspbot's calibration (lab step RB.36)
**What:** after 6 minutes, the calibration said "The car stopped by itself." The car's log (`journalctl --user -u lab-os-raspbot` on raspbot1) said `drive stopped: sensor_unavailable`. The program on the car stops an AI's drive forward at the first reading that is missing. Why the reading was missing is not known.
**Fix:** the car still stops. The calibration then waits up to 5 s for the sensor and does the drive again, 3 times at most. After that it says that the distance sensor lost the wall.

### 2026-12-08 — raspbot1 turns too fast for its camera, also at 10 % (lab step RB.36)
**What:** the calibration stopped in "The lowest speed for a turn" with "The camera cannot follow the car", in good light and with 700 corners in the picture. A recording of 5 turns of about 0.7 s showed why. The car turned about 50° at 10 %, 57° at 15 %, 69° at 20 % and 102° at 35 %; the estimate for 10 % was 6°. The pictures (10 a second) were blurred. `sight.Track` compared each one with a key picture up to 16° away. After one failed match it kept that key, and the car turned out of its view, so 4 of the 5 turns were lost. The fake Raspbot turns slower and has no blur.
**Fix:** when the key picture does not match, a turn uses the last picture that did. The recording's turns up to 35 % are then followed to the end.
**Still open:** at 50 % (about 190° a second), one picture matched nothing, and the turn was lost. Calibrate raspbot1 with Max Speed at 35 %.

### 2026-12-08 — A phone on AI Control was not in the Command Center (lab step AI.25)
**What:** the Command Center lists the pages that connect to `/ws/hub-device`. Only the hub and the Phone Remote did. A phone that opened `/ai` by its address was not listed, also with `?device=`, so its May drive could not be changed there. When the phone went from the Phone Remote to `/ai`, it left the list.
**Fix:** on a phone, `/web/design/kit.js` connects each page that is open by itself (`&kind=page&page=/ai`). On a computer, a page in its own window is still not listed: the hub there is.

### 2026-12-08 — In VR, a canvas cuts a long text with no sign (issue #649)
**What:** a VR window draws its words on a canvas of a fixed size. `fillText` has no wrap: a text wider than the canvas loses its two ends. "STOP not confirmed: press STOP again" is longer than the other states, so it was cut off in the Monitor windows and AI Control in VR, also with a short arm name. With two arms, "press STOP again" lost its end. A second cause: a plane that is nearer to you hides the row under it when you look down, so two rows looked correct on the canvas, but the green arm's warning box covered the first one.
**Fix:** `stateLine` in `xr/modules.js` puts the state on its own row when one line is too long; only a row that is still too long (a long name) gets smaller. The state line is now as near to you as the warning. `tests/test_xr_stop_line.py` measures each `fillText` against its canvas in a headless browser. The test does not see a plane that hides another: look at a picture (`/xr?preview`).
**Also (issue #729, 2026-12-23):** a text can fit its canvas and still be too small, or go under a button on the same canvas. The test now also measures the letters' height in Arm Control's status box and the space between a window's title and ⏻.
**Also (2026-12-23):** the hub in VR draws the recent commits' titles as a moving stream (`hub/web/xr/hub.js`). The title of #729's commit had the words "STOP not confirmed", so the test found that text, which runs past its canvas, and failed on `main`. The test now skips the stream's lines ("git <hash> …").

### 2026-12-08 — `uv run` gave LeRobot each Ctrl+C two times (issue #651)
**What:** Stop sends SIGINT to the whole process group: `uv` and its child. With no terminal, `uv` (0.13.5) also sends each SIGINT that it gets to its child. So LeRobot Control got two. The second one can stop LeRobot while it lets go of the motors. A fake program behind the real `uv run` showed it: `KeyboardInterrupt` in its cleanup, code 130. The tests before did not use `uv`. Not seen on the real arm.
**Fix:** lab-os starts `lerobot-teleoperate` from its own environment, without `uv run`. The trained policy never used `uv`.

### 2026-12-08 — A brain started with `&` made LeRobot ignore Ctrl+C (issue #651)
**What:** a script that starts a program with `&` makes it ignore SIGINT, and each program that it starts inherits this (see also 2026-12-06, issue #637, and 2026-11-09). So STOP waited 5 s, and then SIGTERM ended LeRobot before it let go of the motors. The pages still said "limp".
**Fix:** start each program that gets a SIGINT with `lab_os.ctrl_c.popen`. A small Python step in the new process takes SIGINT back, then becomes the program. `preexec_fn` can hang in a program with threads. A SIGINT in the first moment waits: it is blocked until that step is ready. The pages say "limp" only after code 0.
**Also:** STOP while the trained policy loads its model says "The green arm may still hold or move: hold it, and switch off its power." LeRobot looks at Ctrl+C only after the model is loaded, so lab-os ends it by force after 5 s.

### 2026-12-08 — A short hold is not a stop: a stopped SO-101 loses its squeeze (issue #648)
**What:** the arm must hold while a Quest controller's position is an estimate (WebXR's `emulatedPosition`), and go on by itself after a short gap. The driver's `stop()` does not fit a short gap. An SO-101's `stop()` sets the goal to where the motors are. The gripper then no longer squeezes the object it holds, and a joint that sags under its load sags more each time. With no new command, an SO-101 holds at its last goal. The xArm's worker thread goes on toward its last goal, so "no new command" is not a hold there.
**Fix:** a short gap sends no stop command. A driver that goes on by itself has `hold()` (the xArm). After 0.5 s, the arm freezes as after STOP. The xArm's worker also forgets the goal before a hold: it made a speed from the old and the new goal, and aimed up to 36° back.
**Not measured:** how often the Quest sets the flag in normal use (lab step VR.40).

### 2026-12-07 — The Raspbot: a stuck car said that it drove (issue #658)
**What:** a drive compares the distance sensor's change with the way that the time gives. When the two are far apart, the sensor probably sees another thing now, so the brain uses the time. A car whose wheels turn on the spot has no change at all. The brain took that for another thing, and said "driven 60 cm, an estimate".
**Fix:** when the camera's picture and the distance both did not change, the car did not move (`_Course._stood` in `plugins/raspbot/moves.py`): 0 cm, measured. An AI task counts these moves, and ends when the car is stuck (`trip.py`).
**Also:** near a wall with few corners, the camera cannot follow a turn, and the answer says "estimate". On the fake Raspbot such a turn of 100° was 84° to 102°. The path of a long task is therefore not exact, and the text for the model says so.

### 2026-12-07 — The Raspbot: a turn and a step to the side look alike, and wheel factors can look like a drive forward (issue #657)
**What:** (1) The car has no gyroscope and no wheel encoders, so the brain measures its moves in the camera's pictures. A turn of 1° and a step of 2.6 cm to the side (the wall at 1.5 m) move the picture's middle by the same pixels. (2) The camera is in front of the car's middle. In a turn it also moves to the side, so it sees about 4 % more than the real turn at 1.5 m. (3) The calibration gives each wheel a factor. With factors, the four wheels of a turn no longer add up to 0. The program on the car takes a sum above 0 as a drive forward, and stops it at 20 cm: the car could not turn away from an object. (4) On a car with a late picture and a long roll, a small turn missed its angle again and again, because the wheels had a shortest time.
**Fix:** (1) `plugins/raspbot/sight.py` has one fit for each kind of move. The fit for sideways finds the turn from the picture's outer corners, which a turn also moves up and down. (2) The calibration turns full circles until the first picture is back, and corrects the angle with that (`turn_factor`). (3) `RaspbotDesk._even_out` uses no factors for a turn, and none for a drive sideways near an object. (4) The delay at the start and the roll at the end count together for a short move (`_Course._short`).
**Existing work:** OpenCV's ORB features and matcher find the same corners in two pictures (optical flow loses them at 10 pictures a second in a fast turn). OpenCV is a base dependency now. No found project calibrates this car without encoders.
**Tests:** a calibration takes the car 10 to 25 minutes. `tests/raspbot_room.py` has an event loop whose clock jumps to the next timer, so the whole calibration runs in about 20 s and gives the same result each time.

### 2026-12-07 — A program can end before its last move is in the AI tool log (issue #653)
**What:** `test_a_programs_move_ends` failed once on GitHub (`[] == ['stopped']`). When May drive goes away (or at STOP), the program's own thread can end the program while its move still returns. The arm freezes at once in both cases, but the move writes its line in the log a moment later. The test looked too early.
**Fix:** the test waits for the line, then checks that it is the only move and that the arm is frozen. With a slow thread and a move that returns late, the old test failed in the same way and the new one passed.

### 2026-12-07 — The tests opened the lab's real stand camera, and the next test used its picture (issue #650)
**What:** `test_the_next_program_uses_what_the_first_one_found` failed now and then on the lab desktop, and never on GitHub (`IndexError`: no cube found). The `desk` fixture replaces `devices.camera_device`, but the brain's camera feeds (`camera_feed.FEEDS`) keep the function that they got at the import. So the "before and after" pictures of a move opened the real white stand camera, when it was plugged in and OpenCV was installed (`--extra so101`). The camera stays open for 5 s. `test_program.py` opened it. The next test on the same worker then got the real table's picture, not its own picture with the blue cube.
**Fix:** `_no_real_camera` in `tests/conftest.py`: no test finds a real camera, and the open cameras close after each test. A function that is a default argument (`device=devices.camera_device`) does not change when a test replaces the name in its module.

### 2026-12-07 — A page drew its 3D arm after the STOP warning, and the test's 5 s ended first (issue #650)
**What:** `test_every_page_with_stop_shows_the_warning[/monitor/so101]` had a time-out on GitHub. The page shows the warning first, then loads and draws the 3D arm. Without a graphics card, that keeps the page's thread busy for seconds. The page's question to the brain (one each second) and Playwright's `wait_for_function` both wait for that thread. With a slowed processor (`Emulation.setCPUThrottlingRate` 12), the page asked up to 16 s late. Issue #627 made the time-out longer and the window smaller, but the test still measured the drawing.
**Fix:** check the order, not the time. The page asks again only after it used the last answer. So the test waits for the page's second question, then looks once with `page.evaluate`.
**Also:** two tests of #625 and #627 had the same kind of check. One wanted STOP to come within 0.5 s of a program's start. The other gave the activity list 0.1 s.

### 2026-12-07 — After STOP, a page that only waited could move the robot (issue #647)
**What:** STOP blocked only the page that drove. A second page that also held a button kept sending its press, and STOP had made control free, so its next message drove. The arms had the same gap in two forms. (1) Page A let go after STOP and left. Page B, with its key still held, took control before the loop's next tick (both run about every 20 ms), so the loop never saw that the driver changed and never asked for a new grab. (2) In Mouse mode the rates are 0 while the mouse rests, so a held number key counted as let go.
**Fix:** the desks keep every page that holds a button (`held`), also the refused and the view-only ones, and STOP blocks them all until their `release`. `TeleopLoop.release` freezes the arm at once when a page gives up control. `joint_input` says `held`. The VR Raspbot window waits for its sticks after a reconnect: for the brain, the new connection is a new page. A new way to drive needs the same rule: count who holds, not who drives.

### 2026-12-06 — Commands that wait with `pgrep -f` never ended, and a test server ran for ten days
**What:** VS Code showed "8 background commands running" when no agent ran. Agents had started loops such as `until ! pgrep -f "gh pr checks 553" >/dev/null; do sleep 10; done`. `pgrep -f` searches the whole command line of every process, and the loop's own shell has the same text there. So the loop found itself, or another loop like it, and never ended. Also, a session of 2026-11-26 left its test server (`serve_labels.py`, port 8091) running, which used 5 % of a processor core.
**Fix:** all were stopped. Wait for the program itself (`gh pr checks N --watch`), or give the loop a time limit. Give a test server a time limit (`timeout 600 …`). The rule is in `AGENTS.md` ("Leave no program running"), and the lead's check is in `docs/plan/quick-jobs.md`.

### 2026-12-06 — The ROS 2 stop check moved the robot for a page that was not the driver (issue #629)
**What:** the stop check drives the robot slowly before the first drive. The page that pressed becomes the driver only after the check. The rules for letting go, closing the page and STOP looked only at the driver. So the check went on after the button was let go, and after STOP the held button started a new check.
**Fix:** `Ros2Desk` keeps the page that started the check (`_check_by`) until that page lets go, and the three rules look at it too. It stays after the check's end: a STOP between the end and the button's next message must also block that page. A new motion that starts before a page has control needs the same three rules.

### 2026-12-06 — A brain from before the Raspbot's key can only say "does not answer" (issue #630)
**What:** the program on the Raspbot now waits for the brain's key before it says hello. A brain from before the key waits for the hello and sends nothing. After 3 s, its page says "raspbot1 does not answer. Is it on, and is its program running?". That sentence is in the old brain's own code, so the new program cannot change it. Also, `lab-os setup` copies `.env.example` to `.env`: a sample value for the key there would be the same known key in every place.
**Fix:** update lab-os on that computer, then deploy. The Raspbot's log says "refused a connection from <address>: no key". In `.env.example`, the key's name is only in a comment, and the brain makes the value (`brain_key` in `plugins/raspbot/driver.py`).
**Also:** run `lab-os raspbot deploy` only in the folder that the brain runs from (`~/lab-os` on the lab desktop). A worktree has its own `.env`, so a deploy from there gives raspbot1 another key, and the brain's page says "Deploy the Raspbot program again."

### 2026-12-07 — An AI request went on after its screen lost May drive (issue #653)
**What:** May drive taken away made the screen's open pages view-only, but an AI program or task that the screen started moved the robot on. The STOP count cannot end it: every request compares that count, so the requests of all the other screens end too. The `stop` tool adds to the count as well.
**Fix:** a request from another screen runs inside `asked_by(asker_of(request))` (`lab_os/asker.py`), a context variable as in #625. `check_drivers` counts each time an address loses May drive, and each move compares that count. The teleop loop runs in its own task and does not see the context variable, so a `Motion` carries the asker. A new way to start AI moves from a page must use `asked_by` too.
**Checked:** a real arm that replaces the fake arm takes no AI permission away. An AI request with moves needs May drive with the fake arm too.

### 2026-12-06 — STOP between two moves changed nothing (issue #625)
**What:** STOP ended only the move that ran at that moment. A request with several steps also waits without a move: for a camera picture, for the picture that each move tool takes before and after its move (up to 4 s), for the arm to settle, for the AI's next answer. After a STOP in such a wait, the next step moved the robot.
**Fix:** a request notes the STOP count at its start, and each move checks it first. For the arm: `RobotTools.request()` and `stopped()` in `tools/robot.py` (a context variable, so a background task started in the request has the same count). The hub's chat, programs, AI tasks and the Raspbot's and ROS 2 robot's drive tools compare the count too. A new flow with more than one move starts with `with robot.request():`. Not covered: an AI tool outside lab-os sends each move as a separate request. (Since issue #652, the brain refuses its moves after a person's STOP until **Resume** on AI Control.)

### 2026-12-06 — A pinch hand out of view looked like a pinch let go (issue #628)
**What:** with bare hands, the left pinch is the clutch and the right wrist moves the arm. When the left hand went out of view, the Quest page sent grip 0: the same as a pinch let go. When the hand came back with the pinch still held, the brain saw a new grab.
**Fix:** while the left hand is out of view, the page sends the right hand without a position (`pinchInView` in `hand-choice.js`). The brain's rule for lost tracking then applies. Not covered: WebXR may estimate a controller's position for a time when the cameras do not see it (`emulatedPosition`). The page sends that position, so the brain does not see lost tracking. Not checked on the real Quest. (Covered since issue #648, 2026-12-08: the entry above.)

### 2026-12-06 — Two tests measured how busy GitHub's runner was, not what the code did (issue #637)
**What:** two tests failed now and then on GitHub. The code was right.
- `test_wake.py` → `test_one_screen_answers_at_once_warm_and_timed` wanted two times to be the same millisecond. They are two reads of the clock, one after the other, and each is rounded. They can differ (`4 == 3`).
- `test_xr_start.py` → `test_a_reload_on_the_hub_greets_again` gave Playwright's `wait_for_function` 1 s to see a clean start screen. The failure message showed a clean one. `wait_for_function` can look only when the page's thread is free. On a slow computer, the VR hub's script and first frames keep that thread busy for more than 1 s (1.3 s with `XR_CPU_SLOW=20`). Then the time-out ends before the first look.

**Fix:** to prove "nothing to wait for", check that the event loop did not run between the two steps, not the times. To prove "no wait for other screens", make that wait longer than the test. To prove "the page is in this state now", look once with `page.evaluate`: it has no time-out, and it is stricter, because a wait also passes when the state was wrong at first. Use `wait_for_function` only for a state that comes later.
**Also:** `test_teleop_server.py` → `test_input_reaches_loop_and_disconnect_freezes` wanted `status` to be the first message. On a busy computer, the arm loop's freeze with no input can send `arm_stop` first. A test that wants one kind of message uses `next_of`.

### 2026-12-06 — Tests started with `&` in a script fail the "it got SIGINT" checks (issue #637)
**What:** `uv run pytest &` in a bash script failed `test_stop_is_like_ctrl_c` and `test_loading_until_the_first_action_then_running` each time. Without `&`, both passed. A bash script starts a `&` command with SIGINT ignored, and every program that command starts inherits this. So the fake LeRobot did not get the Ctrl+C that Stop sends.
**Fix:** do not start the tests with `&` in a script. Use `xargs -P` for parallel runs, or a second terminal.

### 2026-12-06 — A second Ctrl+C while LeRobot lets go of the motors can leave them on (issue #627)
**What:** a person presses STOP more than once, and a held A or X on the Quest sends it with each frame. Each one sent LeRobot's program another SIGINT. The first SIGINT starts its cleanup (the motors off, the port closed). A second one can stop Python in the middle of that cleanup. A fake program that lets go slowly showed it; no real arm did.
**Fix:** one stop at a time (`Runner.stopping` in `lerobot_teleop.py`), for the Training page's Stop too. A STOP during a stop sends nothing.

### 2026-12-06 — A stop command that "worked" while the motors had no power (issue #623)
**What:** the teleop loop showed an arm as stopped also when its stop command failed, and a second STOP sent nothing. Two drivers also hid the failure. The SO-101's stop reads the positions, then writes the goals (`sync_write`). The motors never answer that write, so it works also when they have no power. The xArm's `stop()` only sets a flag: its worker thread sends the stop, and it dropped a stop that it could not send.
**Fix:** the loop has `stop_failed`, and STOP always sends the command. The SO-101's `stop()` sends the goals, then raises when the reading failed. The xArm's worker sets the driver's `stop_failed`. A new arm driver does one of the two (`lab_os/robots/base.py` → `Arm.stop`).

### 2026-12-05 — A design concept opened from a file cannot read the model files; a hidden browser window draws 1.5 frames a second (issue #606)
**What:** the concepts in `docs/design/` open from a file address (`file:///…`). The Starforge concept with the real models reads `models/so101/` and `models/raspbot/` with `fetch`. A browser refuses `fetch` (and module imports) from a `file://` page, so the vendored three.js loaders do not help there either. Also, a measurement of the frame rate in a Chromium window on the lab desktop's screen (`DISPLAY=:1`) gave 1.5 fps, for the old concept too: the screen is locked, so the browser slows the hidden window.
**Fix:** the page reads the URDF and the STL files with its own small readers. From a local web server (`python3 -m http.server` in the repository folder) it fetches them; from a file address it shows a "Choose the models folder" button. Measure the frame rate in headless Chromium with the GPU (`--use-angle=gl --ignore-gpu-blocklist`): it uses the RTX 5070 and draws at 60 fps.

### 2026-12-05 — Ctrl+C printed uvicorn's error trace while Claude Code was connected (issue #605)
**What:** at Ctrl+C, the brain ended each AI tool's session (MCP), then told uvicorn to stop. uvicorn checks for the stop only every 0.1 s, and its port stayed open until then. Claude Code opens a new session and its event stream at once when its stream ends. That new stream was open when uvicorn stopped. uvicorn waited 1 s for it, then cut it, and printed "Cancel 1 running task(s)" and "Exception in ASGI application" with a `CancelledError` trace. With no AI tool connected, or with a client that does not reconnect, the stop was clean, so a plain Ctrl+C test did not show it.
**Fix:** uvicorn's own stop (`_Uvicorn.shutdown` in `tools/mcp_server.py`) closes the port and the idle connections first. Then it ends the sessions, again until every connection is closed. `tests/test_robot_tools.py` has a client that reconnects at once, and checks that uvicorn logs no error.

### 2026-12-05 — A name on one line looked like three lines to `scrollHeight` (issue #607)
**What:** the hub's Module Buttons fit each name in two lines (`fitModNames` in `design.html`). The first check was "smaller text when `scrollHeight` is more than two line heights". The letters stick out a little past their line box, so `scrollHeight` was 1 to 2 px larger than the lines. A name on one or two lines got smaller text for no reason ("ARM CONTROL" at 85 %). Also, in the upright layout (`justify-items: center`) the name's box was only as wide as its text, so a word wider than the button showed no overflow ("DIAGNOSTICS" was cut).
**Fix:** a third line counts only past 2.5 line heights. The name stretches to the button's width. Measure text fit in a real browser (headless Chromium); the page tests cannot measure fonts.

### 2026-12-04 — The VR hub's clock ran slow on a slow screen: `test_xr_start.py` failed on GitHub (issue #589)
**What:** the VR hub's clock (`clockNow` in `xr-hub.js`) added at most 50 ms for each frame. Below 20 frames a second, the clock ran slower than real time. GitHub's runner draws the VR hub in software, with other tests on the same CPUs: about 2 frames a second during the jump. The clock then moved about 6 s in 60 s of real time, so the startup did not reach the hub in the test's 60 s. A press 0.7 s after the hub landed came before the hub's 0.6 s guard (on the slow clock), so the restart did nothing. `XR_CPU_SLOW=20` with `-n 4` shows it on the lab desktop.
**Fix:** the clock is real time. A gap of more than 1 s between frames (the headset taken off, a hidden tab) counts as 1 s. The stars still move by at most 50 ms in each frame. A page clock that tests compare with real time must follow real time, not the frame count.

### 2026-12-04 — The Phone Remote lost "lab-os is off" when a link opened late (issue #589)
**What:** a page reloads when a link to the brain opens after "lab-os is off" (`backOn` in `/web/off.js`): that means the brain is back. The brain keeps its server up for 0.5 s after it says `brain_off`. The design kit's watcher link on the Phone Remote opens late (after a dynamic `import`). When that link opened in this half second, the brain accepted it, the page reloaded, and the message was gone. On a real shutdown, the reloaded page then found no brain. Also, the Phone Remote's STOP link and the Monitor pages' link ignored `brain_off`.
**Fix:** after `brain_off`, the brain refuses every new WebSocket (HTTP 503, `_no_links_once_off` in `teleop/server.py`). A new brain accepts them again. The Phone Remote's STOP link and `monitor.js` show "lab-os is off" too.

### 2026-12-04 — A fake program missed Ctrl+C in a short gap (issue #589)
**What:** `test_stop_is_like_ctrl_c` failed one time. The fake LeRobot printed "connecting" before it entered its `try` block. A SIGINT in that gap stopped it with no "disconnected: torque off" line. The test sends Stop as soon as it reads "connecting", so a busy computer can hit the gap.
**Fix:** the fake prints "connecting" inside its `try` block. The test still checks that Stop sends SIGINT.

### 2026-12-04 — Three docs said the opposite of the code (issue #592)
**What:** a check of the active guides, `SAFETY.md` and `FEATURES.md` against the code found: (1) AI Control's hint said "Every move asks you first", but the move tools are on the allow list and ask nothing (decision 2026-11-13). (2) `SAFETY.md` said Shut down lab-os never works on a public venue, but the brain allows it on any venue, only from its own computer (`_shutdown_check`). (3) `SAFETY.md` said the hub's chat can't move anything, but Full Access, The Assistant May Move the Arm and the wave let it move an arm. (4) `FEATURES.md` said the brain never takes the green set unless named, but it takes the green follower as the left arm beside the white arm (`plugged_in_arms(borrowed=True)`).
**Fix:** the hint and the three docs now say what the code does. When a doc states a rule, check the code that keeps it.

### 2026-12-04 — raspbot1 runs both programs after each start; `pgrep -f` over ssh finds its own shell (issue #583)
**What:** (1) At login, raspbot1 starts the Yahboom program (`~/.config/autostart/start_raspbot.desktop` → `raspbot_start.sh` → `python3 /home/pi/project_demo/raspbot/raspbot.pyc &` and `yb-discover.py &`), and the enabled user service `lab-os-raspbot` starts too. On 2026-12-04 both ran. (2) `ssh raspbot1 'pgrep -f /home/pi/…/raspbot.pyc'` also finds the `bash -c` that ssh starts, because that shell's command line holds the same path. A `pkill` the same way would end its own shell. (3) Yahboom's program runs in the desktop session, with `DISPLAY=:0`, `WAYLAND_DISPLAY=wayland-1` and the folder `/home/pi`.
**Fix:** the Raspbot Control page's Programs panel shows "Both programs" and Start stops the other one. The brain sends its commands as a script on stdin (`ssh raspbot1 bash -s <action>`), so the command line holds no path, and matches `^python3 <path>`. Start runs the same command with the same display and folder. Not tested on raspbot1 in issue #583: lab check R.27.

### 2026-12-04 — `find_object` finds only the words that the labels model was built with (issue #568)
**What:** YOLOE is open-vocabulary, but `uv run lab-os labels build` puts the words of `config/labels.yaml` into the model file once. The ONNX file cannot take a new word while the brain runs. So `find_object("mug")` cannot find a mug when "mug" is not in the file, even though YOLOE could.
**Fix:** a name with no word is refused, and the answer lists the words and the build command. A name that is part of some words matches all of them: "cube" finds "blue cube", "red cube", and the others.

### 2026-12-04 — raspbot1: one wheel kept turning with the voice notebook; two programs drove the wheels (issue #532)
**What:** on 2026-12-01, with the builder's notebook `~/project_demo/MyIWUTestProject/voice_control_demo.ipynb`, the front right wheel kept turning after "left", and only that wheel turned on "back". The notebook printed no `I2C error`, and lab-os's log has no failed wheel write. So every write reached the board, and the I2C bus itself was good (3281 reads of the IR register in 2 s, no error, 2026-12-04). JupyterLab started two kernels at the same time each time (one for each open notebook: `voice_control_demo` and `voice_control_demo-v1`), and both notebooks drive the wheels from the IR remote. Two programs that each send four separate wheel writes can mix them: one program's stop lands between the other's wheel writes, and one wheel keeps the other program's speed. Also on the bus all the time: lab-os's `lab_os_raspbot.py` (a service, it starts at boot), Yahboom's `raspbot.pyc` (autostart) and Yahboom's OLED program. The notebook also drew the OLED (a long I2C transfer) on every 20 ms pass, and a held IR button can read `0xff` for a moment, so a held button stopped and started again. Not the battery (the builder charged it).
**Fix:** lab-os's program sends a failed wheel write once more (the stop repeat of #534 stays). The notebook (a copy of the original is next to it, `voice_control_demo.original-2026-12-04.ipynb`) now refuses to start while another kernel, lab-os's program or Yahboom's program has the I2C bus open, sends each stop three times, stops only after 0.15 s of released button, and draws the OLED only when its text changes. Not done (the builder decides): remove `~/.config/autostart/start_raspbot.desktop`. Lab check R.26.

### 2026-12-04 — A `ChatTools` remembers the last tool list it gave: one for each user (issue #567)
**What:** `ChatTools.call` runs only the tools that its last `openai_tools()` listed. The hub's chat lists its tools again for each question. If the AI task loop used the chat's `ChatTools`, a question on the hub during a task would change the tools that the task may call (or the task would change the chat's).
**Fix:** the task loop has its own `ChatTools` on the same MCP server, and `openai_tools(only=...)` lists exactly the robot's tools.

### 2026-12-04 — Anthropic's OpenAI-compatible address ignores `reasoning_effort` and has no prompt caching (issue #567)
**What:** the `claude` setup in `config/models.yaml` reaches Claude through `https://api.anthropic.com/v1` (Chat Completions). Streaming, usage, tools and `image_url` pictures work there. `reasoning_effort` is ignored, the thinking is not returned, prompt caching is off (no cached tokens), and Anthropic calls the layer a way to test, not for production (https://platform.claude.com/docs/en/api/openai-sdk, read 2026-12-04). Claude Opus 5.5 and Sonnet 5.5 refuse a forced `tool_choice`; lab-os never sends one.
**Fix:** none needed for a task. Not tried with a key yet: the lab's `.env` has no `ANTHROPIC_API_KEY`.

### 2026-12-04 — run_program ran on 2026-12-01, but AI Control showed only separate calls (issue #566)
**What:** the practice run on 2026-12-01 (#461): "Pick up the cube with one program" seemed to fail, and AI Control showed separate tool calls. The Claude Code transcript and `logs/ai-tools/2026-12-01_190314.jsonl` show three `run_program` calls (19:13:00, 19:13:43, 19:14:27). Each one ran to the end (`"result": "done"`). The calls on AI Control were the programs' own calls: `run_program` itself wrote no log entry, so the page could not show a program. The task failed for other reasons: (1) `find_cube` found another blue cube, so the first program used an old position and pushed the cube over; (2) the gripper opened only 61–71 % and the moves stopped 3 to 7 cm short; the AI found that the moving jaw touched the table at that wrist roll. With `wrist_roll` at 101°, single moves picked the cube.
**Fix:** `run_program` now writes an entry at its start (with its code) and at its end, and each of its calls has the program's number (`program`). AI Control shows "Program 3" with its calls below it. `find_cube` in a program now gives plain numbers (it printed `np.float64(34.6)`). The wrist roll for a pick is not changed here.

### 2026-12-04 — The xArm can't point straight down near the table (issue #565)
**What:** with its profile, the xArm got `pick_at` through the same code as the SO-101. On its model, with the default limits, the gripper pointing straight down (tool angle 180) reaches no point 8.5 cm above the table from 12 to 24 cm out. Its hand is long (14.5 cm from the wrist axis to between the fingers), so pointing down puts the wrist high.
**Fix:** none needed: `pick_at` already tries the tool angles 180 to 120 and takes the steepest that reaches. On the model the xArm picks at about 20 to 23 cm out, tilted 40 to 50°. Its pick numbers (`config/robots/xarm.yaml`) are guesses until a lab check.

### 2026-12-04 — The Phone Remote's wake word turn called a function that does not exist (issue #543)
**What:** the Phone Remote called `voice.chime()` when the wake word was heard. `web/voice.js` has no `chime`, so the call threw. The page then did not show "Listening", and it started no silence watch, so the page never ended the question itself. Only the brain's own end of the question (a pause, or the turn model) ended it.
**Fix:** the call is gone (the brain plays its own listening sound, as on the hub). `tests/test_phone_remote.py` checks that remote.js has no `chime`.

### 2026-12-03 — The hyperspace jump learned its star count again after every page load (issue #464)
**What:** "animations stutter the first few times on every device". Headless Chrome at 1920×1080, full speed, three starts in one page load: the first jump had 33 slow frames (over 25 ms), the next two had 2 and 1. With the star count set to the learned value before the first start, the first jump had none. The jump starts at 3000 stars and drops a fifth at a time while it is too slow (entry of 2026-11-10). It kept the count only in the page, so each reload (a new brain, a new tab, the Command Center's reload) began at 3000 again. Each drop also restarted the frame-rate average at 60 fps, so the count fell over about 25 frames, at full speed, where the jump shows most. Module pages opening and closing were the same in each round: no first-time cost there in headless Chrome.
**Fix:** the browser keeps the count (`localStorage` `lab-os.hyper-stars`). A drop is as large as the jump is slow (at most half, not below 1000), and the average restarts near the limit. After: the first jump on a new browser 13 slow frames, each later load 0 or 1. A jump at full speed all through (over ~52 frames a second) gets a quarter more stars, so one slow moment does not keep the count low. Headless Chrome draws without the graphics card: the first-time costs of a real graphics card (shaders) did not show here. Lab check M.18.

### 2026-12-03 — The small 3D Raspbot's wheels turned later and slower than the real wheels (issue #460)
**What:** the practice run on 2026-12-01. Each wheel's direction was already right: the motor order (front left, back left, front right, back right) matches the URDF joints `l1`, `l2`, `r1`, `r2`, and the right wheels turn about −Y. The delay came from the status: the brain sent it every 0.2 s only, so the 3D wheels started and stopped up to 0.2 s after the real ones. The speed was a guess: one wheel turn per second at the speed cap (120 of 255).
**Fix:** a change of the wheel speeds sends the status to every Raspbot page at once (`RaspbotDesk.wait_change`). The 3D wheels now turn 1.5 times per second at the cap (`WHEEL_TURNS_AT_CAP` in `raspbot-model.js`, for the page and the headset). This is still an estimate: Yahboom gives no wheel speed for the TT motors. Lab step R.24 compares it with the real wheels.

### 2026-12-03 — The Quest view needs the USB cable once after each restart of the Quest (issue #459)
**What:** the builder asked for a Quest that needs no cable and no computer, also for the Quest view. adb over Wi-Fi (`adb tcpip 5555`) needs a USB connection first, and the Quest leaves that mode at each restart (Meta's adb guide). Android's "Wireless debugging" with a pairing code needs no cable. On the Quest 3 its menu is hidden: users on Meta's forum (v83, 2025-11) cannot open it, or find it only in some versions, and it turns off at each restart too. Apps such as thedroidgeek/oculus-wireless-adb need two `adb shell pm grant` commands over USB first. Meta's casting to a computer needs the internet and a Meta account (`docs/plan/ideas.md`). No Quest was on the desktop's USB on 2026-12-03, so the hidden menu was not tried here.
**Fix:** the cable stays, once after each restart. When the hub's Quest view button cannot reach the headset, a menu opens under it with the steps and a **Connect on Wi-Fi** button (`POST /api/quest-view/wifi`, the same as `uv run lab-os quest-view --wifi`). The menu says when the cable can come out.

### 2026-12-03 — The Command Center looked large, its previews small, and new cards covered others (issue #456)
**What:** the practice run on 2026-12-01. (1) The kit makes the text grow with the screen (`html { font-size: clamp(12px, min(1.05vw, 1.9vh), 40px) }`, quick job 153), so the panels grew, but the previews were 160 px wide in the workspace's own units and the zoom to fit made them smaller still. (2) A card kept its saved place when it grew: a new screen under a device made the card wider, and it covered the card on its right. (3) The lines between the panels showed only under the pointer, so the builder did not find them.
**Fix:** the Command Center sets `html { font-size: 16px; }` after the kit. The previews are 320 px, and the zoom to fit stops at 60 %. A new item takes the first free spot (`freeSpot`), and a card that grew moves the items it covers now (`moveCovered`, with the last sizes in `sizes`). Each line has a short, dim grip. On a 4K screen at 100 % scale, 16 px text is small: press Ctrl + on that screen (the browser keeps the zoom for the address).

### 2026-12-03 — M, S and C were hard to understand, and a disabled button hides its tooltip (issue #457)
**What:** the builder found mute, solo and cover confusing (the entries below). A solo changed what every other device did, and C only worked while a device was soloed. Also, a `disabled` button gets no pointer events in some browsers, so its tooltip may not show: the "no microphone" button must say why.
**Fix:** each device chooses where its sounds play (`plays_on`, the speaker button's **Plays on** list); `sound: false` stays for **Mute all**. This replaces the routing of the entries of 2026-12-03, 2026-12-02 (issue #442, parts 2 and 3) and 2026-11-27. The no-microphone button uses `aria-disabled`, not `disabled`, and does nothing when pressed.

### 2026-12-03 — The demo's sound: a phone that asks, the projector that plays, and a quiet greeting
**What:** the builder set up the demo room so that only the phone hears questions and the overhead speakers (the projector) play the answers. (1) A phone that opens the hub gets the Phone Remote, also with `?device=`. Only `?hub=1` gives the hub (`_phone()` in `hub/server.py`), and only the hub gets a card in the Command Center. (2) The Phone Remote has no card, but it uses the device name that the phone's hub saved (the same address, port 8443). So the phone's M, S and microphone settings apply to it: the brain listed the phone as soloed while only the Phone Remote was open. (3) A phone pauses a tab that is not in view, so the phone's hub disconnects when you go to the Phone Remote. (4) While a device is soloed, every device without S is quiet, also for its greeting and the hub's own start sounds. C plays only the soloed devices' sounds. The swipe's greeting came from `win-76359` and did not play ("voice: no greeting: this screen is muted or another device is soloed"), and the projector played no start sounds.
**Fix (settings, no code):** the phone M + S, microphone on; `win-76359` (the card reader) M + S; the projector S + C; every other device's microphone off. The card reader on `win-76359` types into the browser, so its start screen must have focus. The microphone on `win-76359` is a hack: "Hacks to clean up" in `docs/plan/current-focus.md`.

### 2026-12-03 — One Raspbot wheel kept turning after a stop (issue #534)
**What:** raspbot1's front right wheel sometimes kept turning for seconds after the other wheels stopped. The stop sent `set_motor(m, 0)` once to each wheel. Yahboom's `Raspbot_Lib.write_array` catches every I2C error, prints `write_array I2C error`, and does not try again. After the stop, the program thought the car was still, so the watchdog never sent the stop again. Not confirmed on raspbot1 yet (lab step R.23).
**Fix:** After every stop, the watchdog checks send zero to all four wheels again for 0.3 s (`STOP_REPEAT_S`); a new drive command ends it. `YahboomBoard` replaces `write_array` on its own `Raspbot` object with the same I2C call, and logs `motor N write failed` (in `journalctl --user -u lab-os-raspbot` on raspbot1). It needs the library's `_device` and `_addr`; without them it says so in the log and the library's own write stays.

### 2026-12-02 — Two browser tests failed in GitHub's Google Chrome only (issue #507)
**What:** GitHub's runner has no graphics card. Its Chrome draws the 3D pages in software, and with all 19 pages open in one browser, the System Map and Settings had no link to the brain even after 60 s. Also, Chrome clears `document.fullscreenElement` a moment before the `fullscreenchange` event, so the "exit full screen" icon was still visible when the test looked. With one page at a time, a third race showed: the test counted any open WebSocket, so on the Raspbot pages it shut down the brain before the link that hears `brain_off` was open. Playwright's own Chromium on the lab desktop hid all three. Seen again here with Playwright's full Chromium and `--use-angle=swiftshader --enable-unsafe-swiftshader`.
**Fix:** `tests/test_off_every_page.py` checks each page alone, in its own browser and brain. It counts only the links that hear `brain_off` (`/ws`, `/ws/hub-device`), and it waits until the icon is hidden. A browser test must wait for a state, not check it once.

### 2026-12-02 — The VR Cameras panel stayed empty when it opened a second time (issue #500)
**What:** the VR hub keeps each module's object (`this.views[id]`) and calls `open()` and `close()` on it again. `CamerasModule.close()` emptied the camera list but kept the key of the last list. On the next open, `/api/cameras` gave the same key, so `_list()` returned early: no cameras, no words, an empty panel. Found with fake cameras in headless Chromium.
**Fix:** `close()` forgets the key and says "Looking for cameras…" again; `open()` clears old timers first. `tests/test_xr_cameras.py` opens it three times with node. A module that the hub keeps must reset in `close()` all that `open()` checks.

### 2026-12-02 — Eight pages never heard "lab-os is off" (issue #499)
**What:** a page hears `brain_off` only through a WebSocket to the brain. Training, Cameras, Wake Word, Diagnostics, the System Map, Settings, All Pages and the VR hub in a desktop browser had none: they only read the brain's API. A headless test that opened every page found these eight. The fix could not wait for the page's `load` event: a camera's endless picture stream can keep it from firing.
**Fix:** the design kit (`kit.js`, on every page except the hub at `/`) opens a watcher's link after the page's scripts ran, when the page has no link of its own. A page in full screen now stays in full screen, with an icon below the message that exits it. `tests/test_off_every_page.py` checks every page in `PAGES` (`uv run --with playwright pytest tests/test_off_every_page.py`; GitHub's tests skip it). Since issue #507, GitHub's tests run it too (`tests/headless.py`).

### 2026-12-02 — The brain did not have time to spare: each /api/status read the config files (issue #454, part 2)
**What:** the bench of "Lag with many screens: the brain had time to spare" (2026-12-02) had no hub pages. Every hub page asks for `/api/status` every 3 s, and the VR hub and the Phone Remote ask too. Each answer read and parsed the YAML files again (models.yaml, the persona, place.yaml): about 28 ms on the event loop, where the arm's 50 Hz loop runs too. With 10 hub pages, 8 watching pages, the VR hub, the Command Center, the Training page, the Phone Remote and a driving page (fake arm, after the fix below): the arm loop late by up to 54 ms, input to command up to 40 ms (normal: 21 ms). Also, the VR hub's own link got every arm message, next to Arm Control's link.
**Fix:** the parsed YAML is kept by its text (`config.parse_yaml`): a changed file is parsed again. `/api/status` now takes about 3 ms. A page says what it uses (`watch`, `docs/dev/protocol.md`): the Command Center and the VR hub without an arm get no arm messages, the Phone Remote only the status. After: the arm loop late by at most 25 ms, input to command 21 ms. A tick more than 100 ms late writes "the arm loop was late by … ms" in the brain's log (`lab-os logs --at`).

### 2026-12-02 — The Phone Remote's core looked the same in every state (issue #486)
**What:** at the minimal look, and on a phone that asks for reduced motion, the core drew its rings flat in every state. Only the colour and the word changed, so listening, thinking and answering looked almost the same. Headless Chromium also drew the moving core at a full 30 frames a second with its processor 6 times slower, so a frame-rate check there does not show a slow phone.
**Fix:** the still core now goes flat to listen and back to its 3D pose for the other states, then stops drawing. The moving core counts its frames on the phone: below 20 a second for 2 s, it drops the glow and the far halves of the rings, then it goes still.

### 2026-12-02 — Back on all screens at once kept the conversation (issue #498)
**What:** issue #498 makes Back keep the conversation while another screen shows the hub. The Command Center's Back for every screen sends `idle` to each page, and each page asks to clear the conversation at once. The brain changed its list only after every message went, so each page still saw the others on the hub, and no page cleared it.
**Fix:** the brain marks the screens "start" before it sends `idle`. A page that cannot follow tells the brain what it really shows. A reload keeps "this tab was on the hub" in `sessionStorage`, as the window id already is.

### 2026-12-02 — The greeting played again, and Back left a startup running (issue #443)
**What:** the practice run on 2026-12-01. A reloaded hub page shows its start screen. A press there started a fresh conversation, so the greeting played again (also on a screen started later). The startup is a chain of timers and waits. Back to the start screen did not stop it: the old startup ended later on top of the start screen (the network, not the stars), and a new press ran a second startup over it. The brain's guard (one greeting in 10 s) hid the greeting part when the presses came close together.
**Fix:** a start press joins the start that runs when another screen has shown the hub for 10 s or more: the same conversation, no spoken greeting. Each start has a number on the page, and Back adds one: an older start's timers then do nothing. `tests/test_start_many.py` starts, reloads and goes back on three headless pages at once. It needs Playwright and its browser (`uv run --with playwright pytest tests/test_start_many.py`), so GitHub's tests skip it. Since issue #507, GitHub's tests run it too (`tests/headless.py`).

### 2026-12-02 — Solo and cover seemed not to work (issue #442)
**What:** the practice run on 2026-12-01. Three causes were in the brain's log. (1) A browser plays a page's sound only after a click on that page. The projector's page was a cover, reloaded and started from another device. It got the greeting, but its sound stayed off: the pieces never ended, and the page said "speaking" for 97 s. (2) The projector's desktop had two hub pages, `win-76357` and `projector`. Both were covers, so the greeting played twice from the same speakers. (3) The muted `win-76357` page took the questions, so no answer played, while `projector` beside it was soloed.
**Fix:** a page whose browser blocks its sound drops the piece, shows **Click for sound** and tells the brain (`voice: … can't play sound` in the log). A click or a key on the page lets the sound play. The brain plays a sound on one page of each computer (by its address). When several screens hear the wake word, a screen whose answer can play answers. M, S and C still belong to a device name: two names on one computer are two devices.

### 2026-12-02 — A start from another device left the screens out of full screen, and the Command Center stayed on (issue 441)
**What:** the practice run on 2026-12-01. **Start All** in the Command Center, the card reader and the Phone Remote started the screens, but no screen went full screen. A browser allows a page to go full screen only after a press on that page, and a remote start has none. A page's own full screen also ends at a reload, so after a brain restart the screens were windows again. The "Lab Hub" icon had `--start-fullscreen`, but a browser that runs already ignores the start flags: the icon then opened a normal window. The Command Center on its own tab had no link to the brain (it only reads the brain every 1.5 s), so it never got "lab-os is off".
**Fix:** a start with no press asks the brain to put lab-os's own window in full screen through the DevTools (the brain's computer only). The "Lab Hub" icon (⚙ → This Device) now starts a browser of its own (its own profile folder), so `--start-fullscreen` always applies. This is the browser's full screen (as F11): it stays through a remote start, a reload and a brain restart. The icon also treats the hub's address as secure, because a new profile has no `chrome://flags` setting. Make the icon again on each screen. The Command Center on its own now watches the brain's link, as Arm Control does. On Linux with GNOME and two monitors, Brave with `--start-fullscreen` kept its title bar (the entry of 2026-11-20); lab step C.11 tells if this happens with the icon.

### 2026-11-29 — LeRobot 0.6.1 runs a trained policy with `lerobot-rollout`, not `lerobot-record`
**What:** in LeRobot 0.6.1, `lerobot-rollout --strategy.type=base` runs a checkpoint with no dataset, so it writes nothing to LeRobot's cache. Three defaults surprised: it speaks its events aloud (`play_sounds`), it moves the arm back to its start pose at the end (`return_to_initial_position`), and it loads the model before it connects the arm. LeRobot prints no line at the first action; "Base strategy control loop started" comes just before it.
**Fix:** the Training page's trained policy (quick job 172) sets `--play_sounds=false` and `--return_to_initial_position=false` (Stop goes limp, as in LeRobot Control). It shows "Running" at the control-loop line.

### 2026-11-27 — A muted or quiet device's sound played on another device
**What:** a muted phone's answer and a Pi's greeting played on another device: on the soloed device, or on the first device of Greeting Plays On. The builder wants each device to play its own sounds, and a muted device to stay quiet.
**Fix:** each device plays its own answers and greeting. Solo makes only the soloed devices play their own. A muted device's sound plays only on a cover device (the Command Center's **C**). Greeting Plays On is gone. This replaces the routing of the entry below and of quick job 166. 2026-11-28: **C** plays the soloed devices' sounds instead, so **M** is a full mute (the builder: a cover made a muted device play somewhere). M + S on a device sends its sounds only to the covers.

### 2026-11-27 — The greeting played in the other window of the same computer
**What:** with two hub windows open on the laptop, a start in the second window played the greeting in the first window. The brain picks one page for each device, so that the words do not play twice. It always picked the page that was open longest, also when the page that started was on the same device.
**Fix:** the page that started (or asked) now plays for its own device. The page open longest still plays when another device asked. The same fix applies to answers on a soloed device.

### 2026-11-27 — Greetings played over each other on every screen
**What:** one start starts every start screen (quick job 139). Each screen that a person started asked for its own greeting, and the brain allowed one greeting every 10 s for each page, not for all of them. The card swipe on the brain's computer starts each hub window there "as if the card was read there", so two windows of one computer could greet together. The voice connection also opened only on a screen with a microphone, so a screen without one (a Pi, the Newline's Pi) could not play an answer from another screen.
**Fix:** quick job 166. The brain allows one greeting every 10 s for all the screens, and plays it on one device (⚙ → The Lab → Greeting Plays On). Every hub page opens the voice connection, with or without a microphone. A soloed device gets one page's audio even when it has two monitors, so the words do not play twice.

### 2026-11-27 — A VR canvas keeps its old picture when its paint key does not change
`CanvasPlane.paint(fn, key)` skips the drawing when `key` equals the last one. The VR ask line's key held only the question and the answer, so a new error note did not show while the question stayed the same (quick job 166).
**Fix:** Put every value that the drawing shows in the key.

### 2026-11-27 — The System Map core showed through a screen in front of it
The VR core draws its rings late. That order put the rings and the center over screen previews in the map.
The map now sorts the core with the other objects by distance and checks its depth against solid devices.

### 2026-11-27 — The System Map core disappeared over empty space
The VR hub core adds color and keeps the existing pixel opacity for AR. The transparent map canvas left bright pixels fully transparent.
The map now draws an opaque background. To check the fix, view the core against empty space as well as over its base.

### 2026-11-27 — Settings moved on the first change and went blank during a reset
The section reset button made the heading taller when it appeared. Its hidden state now keeps its space.
The reset also cleared both lists before the settings arrived. The page now reads the settings before it replaces the lists.

### 2026-11-26 — `* { box-sizing: border-box }` does not reach `::before`
**What:** The "Held still" pill's pause mark had its two bars far apart. `kit.css` sets `box-sizing: border-box` on `*`, but `*` does not match pseudo-elements. So the mark's `width` counted without its two borders, and the gap was the full width.
**Fix:** The mark sets `box-sizing: content-box` and a small `width` (the gap) on purpose (quick job 155). A `::before` or `::after` that uses borders must set its own `box-sizing`.

### 2026-11-26 — The test brain gave a 500 for the camera pictures in a new worktree
**What:** A new `git worktree` with a plain `uv sync` has no `cv2` (it comes with the `so101` extra). The Cameras page then showed "500 Internal Server Error" in each picture. No camera was opened.
**Fix:** None needed for a test of the page layout. Run `uv sync --extra so101` in the worktree to see the pictures.

### 2026-11-29 — A list item with the class "stop" looks like the STOP button
**What:** `kit.css` styles every `.stop` as the red STOP button. The Phone Remote's activity row for a STOP press had the class `stop`, so the row became a red button.
**Fix:** The row's class is `was-stop`. Do not give the class `stop` to anything that is not a STOP button.

### 2026-11-29 — Headless Chrome turns its "screen" when a test makes the view shorter than it is wide
**What:** A phone test made the view 375 × 367 to act as the open keyboard. With `is_mobile`, Chrome then also turned the emulated screen to landscape and sent `orientationchange`. The Phone Remote measures the tallest view for each way the phone is held, so it did not see a keyboard there.
**Fix:** None needed on a real phone (the keyboard does not turn the screen). The page also has a CSS rule for any view under 520 px high, so it is compact also when it cannot tell.

### 2026-11-26 — Phone Remote could submit before its script loaded
Chrome could show the question field before the page installed its submit handler. An early submit reloaded the page and cleared the question.
The form now accepts input after the handler is ready. A failed answer keeps the question for another try.

### 2026-11-26 — PR #365 merged with a failed check
**What:** `gh pr checks --watch` ends with exit code 0 also when a check fails, and `main` has no branch protection. So `gh pr merge` merged pull request #365 with 4 failed tests. The local run had looked green because its exit code was that of `tail`, not of `pytest`.
**Fix:** PR #366 fixed the tests. Before you merge, read the result of `gh pr checks` (every line "pass"). Run `uv run pytest` without a pipe, or read its own exit code.

### 2026-11-26 — A page's own size for an icon button wins over the kit's touch size
**What:** `kit.css` gave every `button` a 44 px touch area on touch screens. A page's own rule (`.iconbtn { min-width: 2rem }`, `.order button { height: 1.8rem }`) has a class in it, so it is more specific and won: the Command Center's icons stayed 24 px.
**Fix:** The touch rule in `kit.css` uses `min-height` and `min-width` with `!important` under `@media (pointer: coarse)`. It changes no other size, so a page keeps its look elsewhere.

### 2026-11-26 — The repo's `.env` is at the top of the repo, not in `config/`
**What:** The UX review asked for "Add an AI key to config/.env". `config.env_file()` is `<repo>/.env` for the repo's own config (a place folder has its own `.env`).
**Fix:** The short message names the real file: "Add an AI key to .env, then restart." (a place: `<place>/.env`). The full path and the key names are in the tooltip (`NoSetup.detail`).

### 2026-11-26 — `git pull` stopped on untracked copies of the UX review files
**What:** The review sessions wrote their files into the main folder, not committed. Another branch then added the same files to `main`, so `git pull` refused to overwrite the untracked copies.
**Fix:** Compare each copy with `origin/main` (`git hash-object`). If all are the same, `git add` the folder, then `git pull --ff-only`. Nothing is deleted.
It happened again the same day with the reference pictures of quick job 160. A rule in `AGENTS.md` ("When you commit files that the builder added to the main folder") now makes the committing session do these steps.

### 2026-11-26 — `test_one_screen_answers_at_once_warm_and_timed` fails now and then on GitHub
**What:** On the CI run for pull request #357, it failed with `assert 10 == 9`: the turn's `connected` and `listening` times were 1 ms apart. That change touched only the System Map's JavaScript. A rerun passed.
**Fix:** None yet. Rerun the failed job (`gh run rerun <id> --failed`). The test compares two millisecond times that can fall on each side of a millisecond.

### 2026-11-26 — A double-click in the System Map's device list reached no device
**What:** The first click chooses the device, and the details above the list ("Connected to the brain · Network · SO-101 Monitor") can grow by a line. The list moves down under the pointer, so the second click lands between two rows. The browser then sends `dblclick` to the list, not to a row.
**Fix:** The list counts a second click within 450 ms as a double-click on the device that the first click chose (`system-map.js`).

### 2026-11-26 — OrbitControls' auto-rotate assumes 60 frames per second
**What:** With `autoRotate`, `controls.update()` turns the camera by a fixed angle on each call. The System Map draws at most 30 frames per second while idle, so its spin ran at half speed, and it changed with the screen's frame rate.
**Fix:** Give the time since the last frame: `controls.update(dt)` (in seconds). The spin is then the same on every screen.

### 2026-11-26 — `Object.assign` can't set a three.js object's `position` or `rotation` (quick job 151)
**What:** `Object.assign(line, { position: new THREE.Vector3(…) })` threw "Cannot assign to read only property 'position'", and the persona table did not draw. three.js makes `position`, `rotation`, `quaternion` and `scale` read-only properties.
**Fix:** Set their parts instead: `line.position.y = -0.45`, `line.rotation.x = tilt` (or `.set(…)`, `.copy(…)`).

### 2026-11-26 — Each Raspbot page had its own camera stream over Wi-Fi
**What:** The brain relayed `/api/raspbot/camera.mjpg` by opening a new connection to the Raspbot for each page. The detector and a recording opened more. The Raspbot's camera server sends each connection the whole picture stream (10 pictures a second), so the Raspbot's Wi-Fi carried it once per reader.
**Fix:** `CameraShare` in `src/lab_os/hub/raspbot_page.py`: one connection per camera, opened with the first reader and closed with the last. The relay now sends its own MJPEG parts, one for each whole JPEG. Each reader gets the newest picture, so two pictures in one network read give one picture to the reader. A test camera must send whole JPEGs (`FF D8` … `FF D9`).

### 2026-11-26 — Building the labels model: a nested `uv run`, downloads in the current folder, no NMS in the export
**What:** (1) `uv run --with ultralytics …` started from inside `uv run lab-os` put Ultralytics on top of lab-os's own `.venv` (uv reads `VIRTUAL_ENV`): its PyTorch and the new torchvision did not fit ("operator torchvision::nms does not exist"). (2) Ultralytics downloads the weights and the text model (MobileCLIP, 254 MB) into the current folder. (3) The exported YOLOE-26 ONNX gives the raw 8400 boxes (`end2end: False`), not the NMS-free output of YOLO26: overlapping boxes must be removed.
**Fix:** (1) `lab-os labels build` runs `uv run --isolated --no-project` without `VIRTUAL_ENV` (`object_labels.build`). (2) The build runs in `models/labels/build/` (not in git). (3) `object_labels.decode` keeps the surest box of each overlapping group, across words (an object found as "cup" and "bowl" gets one label).

### 2026-11-26 — MediaPipe in a module worker, and its int8 object model (quick job 128)
**What:** (1) MediaPipe's loader runs its wasm loader with `importScripts()`, which a module worker does not have; the fallback `import()` runs it as a module, so its `ModuleFactory` is not global and the detector does not start. (2) On MediaPipe's test picture (2 dogs, 2 cats), EfficientDet-Lite0 int8 found the cats and a "horse", not the dogs; EfficientDet-Lite2 (int8 and float16) found "horses".
**Fix:** (1) the worker sets `self.import`, which the loader calls first: it fetches the script and runs it as global code (`src/lab_os/web/object-labels-worker.js`). (2) EfficientDet-Lite0 float16 (7.3 MB), the model of MediaPipe's own web example: it found all four. The small copy for the detector keeps the picture's shape (a squashed picture made dogs read as cats).
**Replaced (2026-11-26):** the detector moved to the brain (YOLOE, `lab_os/object_labels.py`); the worker and the model file are gone.

### 2026-11-26 — A class named `page` on a module page fills the screen (quick job 149)
**What:** The Command Center's activity rows had the class `page` (the event's kind). The kit's `.page` rule (`docs/design`, `kit.css`) gave each row the height of the screen, so only one row showed.
**Fix:** The rows' kind classes start with `ev-`. On a module page, do not use the kit's class names (`page`, `bar`, `card`, `btn`, `row`) for other things.

### 2026-11-26 — A hub page reports "nothing open" for a moment when another device opens a page on it (quick job 149)
**What:** After Open on…, the brain sets what the page shows at once. The page then wakes (from the start screen) and reports "nothing open" for a moment, then the page. The activity list said "went back to the hub" between the two.
**Fix:** The activity list reads only what the page reports, and "went back to the hub" waits 1.5 s (`BACK_QUIET_S`). A new page in that time cancels it.

### 2026-11-26 — A screen started from another device has had no press (quick job 139)
**What:** a browser allows full screen and sound only after a press on the page. A start screen that another device starts (a message from the brain) has had no press. Full screen fails, and Chrome keeps the page's sound off.
**Fix:** that screen goes full screen at its next tap or key. lab-os's own browser (`lab-os serve --open`, the "Start lab-os" icon) and the "Lab Hub" icon from ⚙ → This Device start Chrome with `--autoplay-policy=no-user-gesture-required`, so the startup's sound plays. A "Lab Hub" icon made before 2026-11-26 does not have it: make it again. The flag works only when Chrome was not already open with the same profile. Lab step C.5 tells.
Issue 441 (2026-12-02) replaced part of this fix: the "Lab Hub" icon starts a browser of its own, and the brain's own window goes full screen through the DevTools. See the entry of 2026-12-02.
### 2026-11-26 — All Pages could open before the hub knew its address
**What:** With `#skip`, a press on **All Pages** during startup could open `/undefined`.
**Fix:** Wait for the hub to load its page addresses before opening **All Pages**.

### 2026-11-26 — Simplifying the whole Raspbot base dropped small parts

**What:** The first mesh reduction removed the front sensor from the base mesh.
**Fix:** Simplify each connected part separately. See `models/raspbot/README.md`.

### 2026-11-26 — Older Raspbot programs stop when they receive four wheel speeds (quick job 142)

**What:** the older program unpacks exactly two speeds. A four-speed command makes it stop.
**Fix:** the program reports four-wheel support when it connects. See `docs/dev/protocol.md` → “The Raspbot page”.

### 2026-11-26 — Docker Hub does not have the Raspbot V2 image tag

**What:** Docker Hub returned `not found` for `yahboomtechnology/ros-humble:0.1.0`. Yahboom's factory disk image contains that tag. Its URDF defines continuous joints for four wheels and both camera axes. The camera joints do not enforce the physical servo limits.

**Fix:** Extract the URDF and seven binary STL meshes from the factory image's cached Docker layer. The model is in `models/raspbot/`. See [Yahboom's factory downloads](https://drive.google.com/drive/folders/1RV4pGs8N0ATYlibx3DoaTCyOxKGn9I08).

### 2026-11-25 — "Another monitor of this computer" opened on the same monitor (quick job 138)

**What:** Lab check M.7 (2026-11-24): Open on… → "Another monitor of this computer" opened a new window on the same monitor. The page asked for a place on the other monitor (`window.open` with `left` and `top` from the Window Management API), but a window manager may put a new window where it likes. Also, the API is only on a secure page: at `http://192.168.8.130:8080` on the lab desktop it is not there, so the window opens where the browser likes (localhost is secure).

**Fix:** after the window opens, the page moves it to the other monitor (`moveTo`, `resizeTo`). In lab-os's own browser (the "Start lab-os" icon), the brain also moves it through the browser's DevTools (`Browser.setWindowBounds`), and keeps full screen if it was on. On a page that is not secure, the message says to open the hub at `http://localhost:8080`. Not yet checked on the lab desktop's two monitors.

### 2026-11-25 — The Raspbot's recording saved, but no app played it (quick job 122)

**What:** Lab check R.3 gave two file names, but the builder found no video. The recording was there (`recordings/raspbot/raspbot1_2026-11-24_18-14-38.mjpeg`, 65 pictures in 6 s). It was a raw `.mjpeg`: JPEGs one after another, with no times. The lab desktop has no app for it (only Firefox opens video files, and Firefox does not play `.mjpeg`). VLC would play it at 25 pictures per second, so 6 s became 2.6 s.

**Fix:** at its end, the brain makes the recording an H.264 `.mp4` with ffmpeg, at the rate the pictures came (pictures ÷ seconds), and deletes the `.mjpeg`. Without ffmpeg, or when ffmpeg fails, the `.mjpeg` stays. A recording without pictures is deleted, and the page says so. The save no longer holds up the page's other messages, such as STOP. The old recording is converted to `raspbot1_2026-11-24_18-14-38.mp4` by hand.

### 2026-11-25 — The factory Raspbot V2 board has no documented battery reading (quick job 126)

**What:** The Raspberry Pi health log measures the Pi's 5 V input. That value cannot give the battery voltage or charge. Yahboom documents the battery specifications and the ultrasonic registers, but gives no battery register.

**Fix:** Diagnostics shows Battery as Unavailable. The distance comes from [Yahboom's ultrasonic register example](https://www.yahboom.net/study/RASPBOT-V2/12110/). See also the [Raspbot V2 firmware test](https://github.com/sandraschi/yahboom-mcp/blob/main/CHANGELOG.md).

### 2026-11-25 — Webcam teleop: a turn of the hand moved the whole arm (quick job 120)
**What:** lab check W.1 (2026-11-24): the arm followed, but it was much too sensitive (most of all toward and away), the gripper did not stay closed, and a turn of the wrist moved the whole arm. Two causes for the turn. (1) The page found the hand's distance from the least foreshortened palm line; a turned hand foreshortens them all, so the distance changed, and with it the arm's reach. In a test with perspective, even a fit of the whole hand's size was 4 cm off at a 40° tilt: the landmarks near the camera look bigger. (2) The brain keeps the gripper point still when the hand tilts (right for the Quest), so the shoulder and the elbow move too. The gripper: MediaPipe often puts the thumb and index tips 3 cm apart in a closed pinch, so the amount went up and down around the clutch's 0.6.
**Fix:** the page places MediaPipe's 3D hand (its world landmarks have the camera's axes) where the camera sees it, by least squares over all 21 landmarks (3 unknowns, a linear fit); the webcam's message asks the brain to turn the gripper about the wrist (`pivot: "wrist"`, `docs/dev/protocol.md`); the hand's moves count 0.8 times (toward and away 0.4 times); the gripper closes above 0.6 and stays closed until the amount falls under 0.25, and a fist counts as closed. Checked with tests (a drawn hand and the SO-101's kinematics), not yet on a real hand: lab step W.1.

### 2026-11-25 — The right stick press could stop Raspbot updates in VR and AR (quick job 125)
**What:** pressing the right stick cleared the camera's centre. The same frame then tried to read the centre before it set a new one.
**Fix:** read the stick press before setting the new centre from the current head pose.

### 2026-11-25 — A phone gets no microphone over http, and an iPhone has no flag for it (quick job 124)
**What:** a phone's browser gives the microphone only to a secure page. Android's Chrome has the "Insecure origins treated as secure" flag, but Safari on an iPhone has none. HTTPS with a certificate that no authority signed is half a fix: Chrome on Android accepts the warning for the page and its WebSockets, but Safari's WebSockets do not take the exception (`wss://` fails while the page loads), so the voice never connects. Also: headless Chrome lays a page out at least 500 px wide, so a 412 px screenshot is cut on the right (not a fault of the page).
**Fix:** the brain makes its own small certificate authority once (`config/local/tls/`, not in git) and a certificate for this computer's names and addresses (800 days: an iPhone refuses a longer one), and serves the hub over HTTPS on port 8443 too (`--host 0.0.0.0`; `--https-port 0` turns it off). Android: accept the warning once. iPhone: install `http://<address>:8080/lab-os-ca.crt` as a profile and turn on its full trust once. A new address gets a new certificate from the same authority, so the phone keeps trusting it.

### 2026-11-25 — `/design` lost its `?device=` on the way to `/` (quick job 131)
**What:** the old address `/design` now goes to `/`. The first redirect used `request.rel_url.with_path("/")`. In yarl, `with_path` also drops the query, so `/design?device=desk` went to `/` with no device name, and a Quest's `?flat=1` was lost.
**Fix:** `with_path("/").with_query(request.query)` (`src/lab_os/hub/server.py` → `design_page`). A test checks that `/design?device=desk` goes to `/?device=desk`.

### 2026-11-25 — "Move the arm to ready" was fast and sudden: the limits were off (quick job 118)
**What:** lab check H.1 (2026-11-24, 14:06). The arm stood at its folded rest (connected at 13:17, no move before). `config/local/venues/lab.yaml` had `per_move: false` and `speed_cap: false`, so `go_to_pose ready` ran as one move of about 87° (`wrist_roll` 87° → 0°, `shoulder_lift` −103° → −20°), at the full speed from the first tick to the last: no slow start, no slow stop. The software path did not go near `home` first: on the model the gripper point rises steadily from 0.3 cm to 6.5 cm high and from 14 cm to 26 cm out. What the builder saw as "near home first" is most likely the loaded shoulder and elbow trailing at the sudden start (their servos sag 2-3.5° when they hold the arm still, GOTCHAS 2026-11-12) while the wrist turned at once. Not checked on the real arm. With the per-move limit on, the same move goes as 3 calls (the 20:58 `home` calls).
**Fix:** a move to a named pose follows a minimum-jerk profile (`Motion(smooth=True)`): it starts slowly, speeds up and slows down at the end. Its top speed is the old constant speed (`deg_per_s` × the speed scale), so it takes about 1.9 times as long. The other moves (`move_to`, `move_joints`, `pick_at`, the wave) did not change.
**Replaced the same day:** 0.5 s ramps (`RAMP_S`) in place of the minimum-jerk profile, and the hub's chat goes to a pose in one move (`one_move`). The minimum-jerk profile made rest → `ready` 5.4 s (2.9 s before); with the per-move limit on it stopped at each 30° step. Now 3.4 s, in one move (`docs/plan/log.md`, 2026-11-25).

### 2026-11-25 — "Hand me the cube" refused a cube in front and to the side (quick job 117)
**What:** the brain's log has no line for the hand-over's answer, so the cause came from the model. The reach check and `pick_at` took only a gripper pointing straight down. On `so101-white` (on its plate), straight down reaches only about 13 to 24 cm from the base, so most of the table was "out of reach". Also, the stand camera looks over the arm from behind: at `ready` the jaws hide the table just in front of them. The finder reads the cube's near edge, so a half-hidden cube reads farther out than it is.
**Fix:** `pick_at` (`RobotTools.pick_plan`) tilts the gripper up to 60° when straight down cannot reach (about 4 to 38 cm). A cube that is not seen, or is seen less than 8 cm from the gripper point, makes the arm fold to `home` and the stand camera look again. Then the wrist camera searches from `ready` with the gripper tilted. It centres the cube by look, move, look (it learns from each move how the picture moves, so no camera calibration is needed), and follows the jaws' line to the table. Then it looks straight down from 7 cm. The assumption: the wrist camera looks along the jaws. `wrist.target` in `config/handover.yaml` (the picture's middle) is a guess, and lab check H.2 tells. The wrist search makes the answer wait (many small moves). Moves stop at STOP.
**Later (issue #692, 2026-12-08):** the arm no longer folds to `home`. `find_object` looks with both cameras, and `search_for_object` turns the arm and looks with the measured wrist camera (`lab-os arm-cameras`), so the look, move, look search is gone.

### 2026-11-25 — A page sees the card reader's keys only with the focus (quick job 113)
**What:** the card reader types like a keyboard, so its keys go to the window with the focus. A browser page cannot read keys without the focus, and Chrome's WebHID blocks keyboards. On Linux, `/dev/input/event*` belongs to the `input` group: a normal user cannot read it.
**Fix:** on Linux the brain reads the reader's own input device (`src/lab_os/hub/card_reader.py`: `kind: card-reader` USB ids in `devices.yaml`, else a device name with "card" or "reader"; never a plain keyboard). It takes the device for itself (EVIOCGRAB), so the card's data goes to no window. Then it sends `card` to the hub pages on its own computer. The builder's user must be in the `input` group once (`docs/guides/plug-in.md`). On another computer (Windows), the swipe still needs the page's focus.

### 2026-11-25 — The live device list against the 2026-11-24 log (quick job 141)
**What:** the brain's log of 2026-11-24 has these events: the white arm unplugged and plugged in again, hub screens `desk`, `newline` and one with no device name (192.168.8.116), raspbot1 connecting and disconnecting, the Quest by adb (USB serial and `192.168.8.180:5555` on Wi-Fi), the Quest's teleop page (Oculus Browser), webcam teleop, and LeRobot's teleop on the green arms. Three things were wrong in the list. (1) The lab desktop's built-in parts (the Bluetooth `8087:0033`, the keyboard light "Legion 5" `17ef:c955`) showed as unknown USB devices. (2) A Quest on Wi-Fi without adb did not show, though its teleop page was open. (3) A green arm with LeLab or LeRobot's teleop on its port showed the motor power as only "Not known".
**Fix:** a USB device that sysfs marks `removable = fixed` is left out. The teleop server keeps each open teleop page's address and browser; a page in a Quest's browser lists that Quest (by its `?device=` name or its `host` in `devices.yaml`, else "Quest at <address>"). An arm the brain does not drive shows "In use" while another program has its port (`/proc`, in a thread; the port is not opened).

### 2026-11-25 — OpenAI's voice audio has no quiet at its edges, and its speed cuts words (quick job 111)
**What:** the builder heard the answer too fast, with the start or end of a word missing. A measure of `tts-1-hd` (`fable`) showed two causes. (1) `speed: 1.15` made a sentence 2.92 s → 2.42 s (about 1.2 times faster, not 1.15), and the audio then ended with sound in its last 20 ms: the end of the last word was cut. (2) Each piece starts with sound in its first sample, and the page plays the pieces end to end, so a word edge was lost and the sentences ran together. The page joins the pieces correctly (in order, each after the one before).
**Fix:** the normal speed (no `speed:` in `config/models.yaml`). The brain adds 0.08 s of quiet before and 0.22 s after each spoken piece, with a 6 ms fade at both edges (`pad_wav`, both voice services). The greeting recordings are made again once ("v3").

### 2026-11-25 — Chrome on a laptop: "This site can't be reached", Firefox works (quick job 130)
**What:** in the lab, the builder's laptop could not open the hub in Chrome. Firefox on the same laptop opened it. The brain sends no `https://` redirect and no HSTS, and the hub pages fetch nothing from `localhost`, so nothing in lab-os makes Chrome refuse. The causes on the laptop: on macOS 15 and later, an app needs the Local Network permission to reach a `192.168.…` address (else `ERR_ADDRESS_UNREACHABLE`), and the permission can be off for Chrome only; a VPN, proxy or extension that only Chrome uses; a typed address without `http://` that Chrome changed to `https://`. Chrome's Local Network Access prompt (Chrome 141 and later) is for a page's requests, not for a typed address.
**Fix:** the steps in `docs/guides/plug-in.md` → "Open the hub on another computer". Lab step M.6 asks for the error code. If the code is not one of these, add it here.

### 2026-11-25 — The Windows desktops woke, then dropped every question (quick job 112)
**What:** in the brain's log of 2026-11-24, `windows-02` and `windows-03` heard the wake word 9 times and never logged a "question on" line. Each time, the page sent the question's audio for 6 s and then cancelled it. The page's silence watch (`web/silence.js`) counts a piece as speech only when it is 3 times the room's level and at least 0.02. On those microphones, the wake word was only 4 to 11 dB over the room (the desk: 10 to 36 dB), so the watch never heard speech and stopped after its 6 s with nothing said.
**Fix:** after the wake word, a question that the watch did not hear still goes to the transcriber; the transcriber decides. No words: the page says "I didn't hear a question.", and the log says "no words in the question on …". Conversation mode still drops a quiet turn (so that a silent room is not sent every 15 s). The answer on a quiet microphone comes about 6 s after the wake word, not after a short pause.

### 2026-11-25 — The turn model hears the tone of the voice, not the words (quick job 110)
**What:** Smart Turn (`lab_os.ai.turn`) judges a pause by the sound only. On macOS's `say` voice, "Calculate 37 times 48," scored 0.99 (finished), because that voice falls in tone at a comma; "…, and then" scored 0.01. A real person's voice usually stays up in a pause in the middle of a sentence, but a person who drops their voice at a pause can have the question cut.
**Fix:** none in the model. With the Gemini voice (words while it hears), the brain does not end a question whose words end on a comma or a word like "and", "then" or "times". With the OpenAI voice there are no words before the end. The brain logs each check ("the turn model says finished (0.97)"), so a cut question shows in `uv run lab-os logs`.

### 2026-11-25 — The Devices panel never showed what was plugged in (quick job 109)
The Devices panel read only `config/devices.yaml` (`/api/devices`), once a minute, and its Power column always said "not known". So a plug, an unplug or a connect never changed it, and the Cameras page listed only the cameras in `devices.yaml` (the webcam is not there). The brain itself saw the arm unplug (the teleop loop checks the USB every half second), but no page took that from it except Monitor's small "disconnected" chip. **Fix:** one live list in the brain (`src/lab_os/hub/live_devices.py`): it looks at `/sys` and `adb devices` every 2 s and pushes each change to every hub page. The seen devices are kept in `config/local/seen-devices.yaml`. `/sys/bus/usb/devices/<bus>-<port>` names map to the `/dev/v4l/by-path/` sockets as `usb-0:<port>`. The brain's log of 2026-11-24 is on the lab desktop: this session could not read it.


### 2026-11-25 — A camera on a USB hub never matched its `socket`, and raw pictures fill a USB 2.0 controller (quick job 115)
**What:** (1) A camera behind a hub has a longer `/dev/v4l/by-path/` name: `…-usb-0:7.2:1.0-video-index0` (socket 7, port 2 of the hub). `socket: usb-0:7` matches only `usb-0:7:`, so the white cameras on the white arm's hub were "not found". (2) OpenCV opens these cameras in their raw default format. A UVC camera then asks for a large part of a USB 2.0 controller's fixed timetable, which the other cameras and the USB microphone also need. This is a possible cause of the bad wake word with more devices plugged in (2026-11-24 entry below). It is not proven: part P of the demo run checks it.
**Fix:** a camera can be `beside: <arm>` with `hub_port: "2"`: lab-os finds the arm's hub in `/sys`, on the same controller, and the name follows the arm to any socket. The brain asks the cameras for MJPEG. `uv run lab-os usb` lists each device under its controller and warns when too many cameras and microphones share one. `docs/guides/plug-in.md`.

### 2026-11-24 — The Newline gives its microphone to the computer on its USB touch cable (lab check L.2)
**What:** on the Pi that drives the Newline (HDMI and the touch cable), `arecord -l` lists `card 2: Elite [Newline Q Pro Elite], device 0: USB Audio`. The Pi has no microphone of its own, but it can use the Newline's. The manual in `docs/device_manuals/` is for another model and says nothing about it.
**Then:** the Pi's Chrome needs the "Insecure origins treated as secure" flag for the hub's address before it may use a microphone (lab check L.2).

### 2026-11-24 — The wake word worked badly with the card reader on the USB hub
**What:** with the card reader and `so101-white` on a USB hub in the desktop's motherboard USB-C port, and the Quest in the front USB-C port, the wake word answered badly. After a restart without the card reader, it worked well. The cause is not known yet (quick job 115). Quick job 115: a possible cause and the plan, in the 2026-11-25 entry above.

### 2026-11-24 — `quest-view --wifi` gave up before the Quest's adb was back (lab check T.4)
**What:** `uv run lab-os quest-view --wifi` said "TCP mode is on, but adb can't reach 192.168.8.180:5555". The Quest was on the router's Wi-Fi at that address: a ping answered, port 5555 was open a minute later, and `adb connect 192.168.8.180:5555` then worked. After `adb tcpip 5555`, adbd on the headset restarts and needs a few seconds. The three `adb connect` tries ran one right after the other, so all three came too early.
**Fix:** up to 10 tries, 1 s apart (`CONNECT_TRIES` in `quest_view.py`).
**Then:** the next `--wifi` said "No headset is connected by USB", with the cable in. adb listed the headset, but not as `device`: after `adb tcpip` the USB link comes back for a few seconds as "no permissions" (seen here), and a headset nobody wears can stay "unauthorized" (the prompt is inside the headset). `--wifi` now names the state and what to do, and says "already ready on Wi-Fi" when adb has the headset on Wi-Fi.

### 2026-11-24 — The white arm's shoulder reads 4.7° forward; the gripper point is on the fixed jaw (quick job 106)
**What:** the builder held `so101-white` by hand with the motors off and put the closed jaw tips on the tic-tac-toe paper (B2, A1, C3, start spots 3 and 4) and 5 cm above it (ruler). The height read 0.3 cm low near the base and 1.7 cm low at A1 (32 cm out); 5 cm up, the same as on the table. So the error grows with the reach, not the height. A shoulder_lift offset of −4.7° fits all 7 points to 0.5 cm, with the table still at −1.6 cm; the model's lengths and the motors' sag (the motors were off) are not the cause. A ruler check agreed: the jaw tips at A1 were 29–30 cm from the base's turning axis; the model said 28.3 before and 29.6 after. Three more things: in the SO-101 model the jaw tips reach 0.6 cm past the gripper point (`gripper_frame_link`), so a gripper point at z 0.2 puts the tips 0.4 cm into the table. The arm's x 0 is 3.9 cm behind the base's turning axis (the URDF's `base_link`), so a ruler from the axis gives x 3.9 cm too small. Then `pick_at` at spot 3 still missed: the builder saw the fixed jaw come down on the piece's top. In the model the gripper point is on the fixed jaw's inner face (the jaws' meshes), not between the open jaws, so aiming it at the middle puts the fixed jaw over half the piece. The tic-tac-toe "spot 3 was 3.5 cm off" was partly a piece off its spot: the stand camera showed the red piece about 5 cm outside ring 3, and the camera and the arm agreed to about 1 cm.
**Fix:** `joint_offsets_deg: {shoulder_lift: -4.7}` for `so101-white` in `config/devices.yaml`: the driver adds it to the reading and takes it off the goal. The floor is 0.8 cm (the tips stop 0.2 cm above the table). `pick_at` puts the gripper point 2 cm beside the object, away from the moving jaw (any SO-101: it is the model's shape). With the wrist at 0° (the `ready` pose) the jaws open forward, so the gripper point goes 2 cm nearer the base: from start spots 1 and 5 at (4, ±16) the route then left the arm's reach, so spot 1 moved to (4, 18) and spot 5 to (15, −13) (inside the stand camera's picture). After both, `pick_at` at spot 3 held the piece on the real arm (gripper 24 % open). The lift still sags 1.5–1.6 cm short, just at `pick_at`'s 1.5 cm limit for a step. The fix moves the arm's numbers about 1.1 cm forward near the board, so the stand camera's local table map was moved by the same amount; redo the map with the sheet (lab check G.0). The sag under load (2026-11-12 entry) is still open.

### 2026-11-24 — `camera_snapshot` could not open a white camera that a page had open under the green name
**What:** during tic-tac-toe, `camera_snapshot` of `so101-white-cam-stand` and `so101-white-cam-wrist` said "couldn't open the camera". A page (probably the Cameras page) had the same two sockets (7 and 8) open under the names `so101-green-cam-stand` and `so101-green-cam-wrist`: the log said "opened for a page" with the green names. The page feeds share a socket between names (`CameraFeeds.jpeg`), but `CameraFeeds.frame(name)`, which the snapshot uses, looks only for that name, so the snapshot opened the socket a second time and failed. A snapshot with the green name worked, but without the white name's table map (no grid, no board).
**Fix:** open. Close the page that shows the cameras, then the white names work. A fix: `frame()` looks for the socket, not only for the name.
Replaced (quick job 116, 2026-11-25): `frame()` finds the camera by its socket under any name. A snapshot of a camera that is not open opens it through the same feeds (`CameraFeeds.grab`), and it stays open 5 s, so a page that asks then shares it.

### 2026-11-23 — OpenAI's `onyx` is not a British voice (quick job 100)
**What:** Quick job 100 gave J.A.R.V.I.S. `onyx` for a male voice. The builder wanted the British voice of the films. `onyx` is a deep American voice; of OpenAI's voices only `fable` sounds British. `tts-1-hd` takes no accent instruction (`style:` needs gpt-4o-mini-tts, which drifted: the entry of 2026-11-20).
**Fix:** J.A.R.V.I.S. uses `fable` again (`config/personas/jarvis.yaml`). Gemini's `Charon` has no British accent; Gemini gets no accent instruction now.

### 2026-11-23 — A hub with no device name was never in Open on…, and kit.css's [hidden] beat a Settings rule (quick job 101)
**What:** (1) Lab check V.4: the Pi that drives the Newline had the hub open, but the log said only "device (no name) connected (192.168.8.167)". The brain listed only windows with a device name, so Open on… had nothing to offer. (2) Only pages with an address of their own had "Another monitor of this computer"; the details pages (AI Spend, Commits) have none, and the plain hub had the choice nowhere. (3) Lab check 0.3: the note "Applies when the brain restarts" was to keep its place while hidden (`.row.may-restart .rs[hidden] { display: block; visibility: hidden }`), but `kit.css` has `[hidden] { display: none !important; }`, which wins. When the Restart bar showed, the row grew 21 px, and the value box (centered in the row) moved down 10.6 px under the pointer (measured in headless Chrome at 1600 × 900).
**Fix:** (1) A window with no name is listed by its address (`addr-192-168-8-167`, shown "192.168.8.167 (no device name)"). (2) A details page opens on another monitor as `/design?view=<id>`; the plain hub has the choice too (`device.js` → `openOnMonitor`). (Since quick job 131: `/?view=<id>`, and the plain hub is archived.) (3) The note is shown with a class, not `hidden`. Measured again: the box does not move. Note: a browser keeps the last device name it had, so a page with no name in the address can still be a named device.

### 2026-11-23 — A long, fast question ended while the person still talked (quick job 98)
**What:** lab checks V.25 and V.18 (the OpenAI voice: only the page's silence watch ends a question after the wake word). The watch counts a 50 ms piece as speech when it is 3 times the room's level. While the person talked, it moved the room's level toward each loud piece (a time constant of about 5 s), and toward each softer piece even faster. A fast voice with the browser's gain control has few quiet pieces, so after a few seconds the room's level was near the voice, the voice counted as quiet, and 1.6 s later the question ended. The same rise made a short pause in "37 times 48, … then add 199" count as a longer quiet.
**Fix:** the watch (`web/silence.js`, tested with node) keeps the room's level while the person talks. Only a noise that stays in one range (the loudest piece less than 2 times the quietest) for 4 s becomes the room's level. Between words the level goes down fast and up slowly. The end is 2 s of quiet (was 1.6 s). With the Gemini voice, a pause in the middle of a sentence waits 1.6 s (was 1.2 s).

### 2026-11-24 — Yahboom's Ctrl_Servo does not keep its own limits (quick job 107)
**What:** in `Raspbot_Lib` 0.0.2 on raspbot1, `Ctrl_Servo(id, angle)` makes the I2C data `[id, angle]` first, and only then limits `angle` (0 to 180, servo 2 to 110). The limited value is never sent. Yahboom's notebooks centre the camera at servo 1 = 90 and servo 2 = 25. Which way each servo turns is not checked yet.
**Fix:** `lab_os_raspbot.py` limits both angles itself (`PAN_RANGE`, `TILT_RANGE`) before it calls `Ctrl_Servo`. `PAN_SIGN` and `TILT_SIGN` turn a servo the other way (lab check R.2, `docs/guides/lab-checklist.md`).

For the current direction check, see [RB.6](../guides/lab-checklist.md#rb-the-raspbot-60-min) (it was R.16 of the after-demo list until issue #592).

### 2026-11-24 — raspbot1 checked: the software is as expected; the camera picture is dark
**What:** on raspbot1: Debian 12, Python 3.11, `Raspbot_Lib` 0.0.2 in `/usr/local/lib/python3.11/dist-packages`, OpenCV 4.10, user `pi` in the `i2c` group, the USB camera at `/dev/video0` (auto exposure on). Yahboom's `raspbot.pyc` ran and held port 6001. `Raspbot_Lib` only prints its I2C errors. Under systemd, Python holds printed lines back, so the log did not show them. The camera's pictures came (9 a second) but were black: the lens probably saw only the box. raspbot1 logs in by itself, so user services run without `loginctl enable-linger`. At start, NetworkManager turns on the "Raspbot" hotspot (priority 2) before it tries GL-B7-5G (priority 0). A hotspot is always "available", so it never changes to the router by itself.
**Fix:** the service runs `python3 -u`. No linger step. For the Wi-Fi, lab-os has a service that joins the router at start, and starts the hotspot only when the router is not found (`docs/guides/raspbot.md` → "The Raspbot's Wi-Fi at start"). Installing it needs sudo on raspbot1 once. raspbot1 stops at times: the screen goes black, the keyboard and mouse go off, and it must be switched off and on (the builder, 2026-11-24). It runs on wall power. Its log stops with no shutdown and no warning (05:55:38, with no driving, and 06:09:54, 10 s after a drive test). The supply looks good: 5.2 V, a 5 A USB-C supply, no USB over-current, `throttled=0x0`, 48 °C. The cause is not known. The Wi-Fi driver logged channel errors at 06:11, and the disk is 94 % full. Fix, 2026-11-24: lab-os-wifi installed ("joined GL-B7-5G" 15 s after the start). A health log on raspbot1 (`lab-os/health.log`, a line every 10 s, forced to disk) keeps the last minute before the next stop (`docs/guides/raspbot.md`).

### 2026-11-23 — iwer 2.8 does not replace Chrome's own WebXR unless it is told to
**What:** quick job 102. For the scripted check of the hub's VR Teleop, `new IWER.XRDevice(IWER.metaQuest3).installRuntime()` printed "a native WebXR runtime is already available on navigator.xr; skipping installRuntime". The page then said "No VR here" and Enter VR stayed grey.
**Fix:** call `installRuntime({ forceInstall: true })`. `docs/guides/quest-setup.md` → "Tests without a headset" says so.

### 2026-11-23 — The other wake words answer much less than "hey Jarvis" (lab checks V.21 to V.23)
- The desk at sensitivity 9, the builder in the chair, 5 tries each: OK computer 0, TARS 1, Hey Friday 2, Hey Jarvis 4. The heard ones scored 0.89 to 1.00 (`lab-os logs`). The misses are not in the log: the brain logs only a heard phrase. The builder thinks the tone matters (said like a question, it may not wake). Quick job 99.
- **Later (2026-11-23, quick job 99):** the brain logs each second that did not wake it, with its best score (`missed "…"? best 0.12 in this second`). It logged a score only from 0.25 up, so at sensitivity 9 (threshold 0.25) no miss showed. The Wake Word page trains openWakeWord's "custom verifier" idea on the builder's own tries (numpy, no scikit-learn): a score from 0.1 up to the threshold wakes it when the verifier agrees. A try that scores under 0.1 can't be helped by it: the log shows those. No better trained models were found for the three community words.
- **Later (2026-12-04, issue #584):** in a loud room the "missed" lines filled the terminal: 484 in the log of 2026-12-04, most with a best of 0.00. Now a loud second only counts toward one summary line for each device every 30 s (`quest-a heard no "hey Jarvis" in 26 loud seconds since 14:02:00: best 0.03 at 14:02:11 (…); loudest 31 dB over the room, typical 22 dB`). Only a near miss gets its own `missed` line: a best of at least half the score it takes (the model's threshold, or the verifier's 0.10 when the word has a verifier). A smaller score shows only as the summary's best.
- The Pi that drives the Newline (HDMI and the touch cable) has no microphone. The Newline's own microphone works only in its Android Chrome (2026-11-13), not through the Pi.

### 2026-11-25 — Raspbot diagnostics are too slow for an AI approach (quick job 127)

The older program gives the brain a distance about once per second. The current program checks clearance on the Raspbot during forward motion and gives the brain faster updates. A missing or old reading ends an AI approach. The real stop distance has a lab check in part R.

### 2026-11-23 — The Raspbot v2: Yahboom's app program holds the car, and the board has no watchdog (quick job 72)
**What:** found in Yahboom's software (github.com/YahboomTechnology/Raspbot-V2, and a copy of the factory `project_demo`), not yet on raspbot1. (1) At login, `~/.config/autostart/start_raspbot.desktop` starts Yahboom's phone-app program (`raspbot.pyc`, ports 6000 and 6001). It drives the motors and holds the camera, so a second program fights it. (2) The motor board (I2C bus 1, address 0x2B) keeps the last speed until the next command: it has no stop of its own. (3) Yahboom's PDF names the motors 1 to 4, but its code uses 0 to 3 (0 front left, 1 back left, 2 front right, 3 back right). (4) The wheels are mecanum wheels: the car can also move sideways (not used yet). (5) `ssh raspbot1` (192.168.8.175) gave "No route to host" on 2026-11-23 at 16:30: raspbot1 was off or not on the Wi-Fi.
**Fix:** stop Yahboom's program first (`killprocess.sh`, `docs/guides/raspbot.md`). lab-os's program stops the motors after 0.5 s without a command, when the brain's connection drops, and when it ends. Check the motor numbers with the wheels off the floor (lab check R.3).

### 2026-11-23 — The hub on a phone and on the Pi's touchscreen (quick job 96)
**What:** checked in headless Chrome at 390 × 844, 800 × 480 and 1024 × 600. (1) On the Pi's 800 × 480 screen, the Teleop and Monitor 3D view shrank to a thin line: the page had a fixed height, and the joint list took the room. (2) On a phone, the ask line lay over the module buttons, because it hangs under the core and the buttons came right after the core. (3) At 800 × 480 the fact panels were too narrow: words were cut, and "List all" went past the edge. (4) The docked core covered buttons on an open page. (5) Many buttons were 20 to 30 px high, because the sizes follow the screen and a small screen makes them small.
**Fix:** small-screen rules in the hub, the shared page style, Settings and the Teleop style: a minimum height for the 3D view (the page scrolls), room under the core for the ask line, a tighter grid on 800 × 480, one column of panels on a narrow phone, the docked core in its own corner, and controls of at least about 40 px. Large screens keep their layout. `docs/design/DESIGN.md` → "Screens and places".

### 2026-11-23 — raspbot1 sees only the router's 5 GHz Wi-Fi (lab check N.11)
- The router has one Wi-Fi name for each band. On raspbot1, `nmcli dev wifi list` did not show the 2.4 GHz name, so a profile for it failed ("the Wi-Fi network could not be found"). `sudo nmcli dev wifi connect "<the 5 GHz name>" password …` worked. The first try (2.4 GHz) gave "Secrets were required, but not provided". The cause of the missing 2.4 GHz name is not known. Use the 5 GHz name for the Raspbots.

### 2026-11-24 — Rerun's web viewer in the Training page crashed the browser tab
**What:** the builder pressed **Start** in "LeRobot teleop with Rerun". The brain started LeRobot and Rerun without an error (its log at 18:57). The browser tab of the Training page crashed: the desk window left at 18:59 and connected again. Rerun's web viewer (WebAssembly and WebGL, two 640×480 camera streams at 30 fps) ran inside the page's frame.
**Fix:** no frame. The brain starts Rerun's own window (`rerun --bind 127.0.0.1 --port 9876`), and LeRobot sends to it. Stop closes the window too. If the window does not start in 20 s, LeRobot opens a Rerun window itself.
**Later (2026-11-24):** Rerun's own window also closed without a picture. LeRobot ran at 60 Hz, then said "Sender has been blocked for over 5 seconds" (nobody took its data). The same window with LeRobot's own data and fake pictures stayed up for 15 s, started the brain's way too. The cause is still open. Rerun's output now goes to the brain's log (`Rerun: …`), and the card shows its warnings and its exit code. Also: while the brain's own teleop ran, the card said that the green ports were open in `lerobot-teleope`. The check now leaves out the brain's own teleop.
**Later (2026-11-24, the same evening):** with the green arms, the Rerun window that the brain started stayed open but never drew: its main thread used 0.4 s of CPU in 74 s, one other thread ran at 100%, and LeRobot's data stopped. The same window, started by the brain's code, with the real cameras or LeRobot's own data, drew without a problem. The cause is still unknown. The builder's own command (`lerobot-teleoperate … --display_data=true`, no `--display_ip`, cameras with `fourcc: MJPG`) works. So lab-os now runs the same: LeRobot starts Rerun itself (`rr.spawn`, memory limit 10%), and the cameras send MJPG. Rerun from `rr.spawn` runs in its own session and keeps LeRobot's output pipe open: the end of LeRobot is now seen by `proc.wait()`, not by the end of the pipe, and Stop leaves the window open.

### 2026-11-23 — An arm with USB but no motor power stops the brain with a traceback (lab check N.17)
**What:** `uv run lab-os serve --host 0.0.0.0` stopped twice. The white arm's USB board was connected, so the brain chose so101-white. In the first try no motor answered (`FeetechMotorsBus motor check failed … Missing motor IDs: 1–6`, found `{}`): the board gets its power from USB, the motors only from the 12 V plug. In the second try motor 2 did not answer (`ConnectionError: Failed to write 'Torque_Enable' on id_=2 … There is no status packet!`): the power was coming on, or a cable between motors was loose. A few minutes later the same command started. `_open_arm` (`teleop/cli.py`) falls back to the fake arm only for `PortNotAllowed` and `LookupError`, so LeRobot's `RuntimeError` and `ConnectionError` stopped the brain.
**Fix:** for now, connect the arm's motor power before you start the brain, or disconnect its USB cable. A clear sentence and the fake arm: quick job 94 in `docs/plan/quick-jobs.md`.

See [job 94 in the November 27 archive](../archive/quick-jobs-done-2026-11-27.md).
**Later (2026-11-23, quick job 94):** the driver says "so101-white: the motors do not answer. Is the arm's power on?" and closes the port (LeRobot leaves it open after a failed motor check). Found plugged in: the fake arm. Named with `--arm`: it stops with that sentence. LeRobot's own words are in the brain's log.

### 2026-11-22 — Full Access: pictures can't go in a tool's answer, and in-process MCP calls raise (quick job 80)
**What:** (1) OpenAI-style chat takes only text in a `tool` message, so a camera picture can't be the tool's answer. (2) The MCP library's in-process `call_tool` raises `ToolError` for a refusal; over HTTP the same refusal comes back as a result with `is_error`. Its picture field is `mime_type` (not `mimeType`, as in the protocol's JSON). (3) A conversation made outside `create_brain_app` (the tests) had no MCP tools at all, so the hub's chat in those tests never saw the read tools.
**Fix:** after a round of tool calls, the pictures follow as one `user` message with `image_url` parts (`lab_os.ai.tools.ChatTools.take_images`). `create_brain_app` gives a conversation without tools the brain's tools.

### 2026-11-22 — LeRobot's teleop with Rerun: four surprises (quick job 91)
**What:** (1) Rerun is not in `lerobot[feetech]`: it is LeRobot's `viz` extra, so `--display_data=true` failed without it. (2) Rerun 0.33 collects anonymous usage data by default (its viewer prints "Welcome to Rerun"). Its only switches are `rerun analytics disable` (the user's own setting) or a `CI` variable. (3) LeRobot's robots and teleoperators take `calibration_dir`, so LeRobot can read the training files from a copy and never touch its cache. (4) Rerun's own web viewer page links Google's fonts; offline it uses its own font.
**Fix:** the `so101` extra is `lerobot[feetech,viz]`; `CI=1` for the two programs only (a `# HACK:`, current-focus.md); `--robot.calibration_dir` and `--teleop.calibration_dir` point at a temporary copy under the ids `sheep` and `shepherd`. Rerun's page is its own, in a frame, so lab-os's pages still load nothing from the internet.
**Later (2026-11-24):** the frame went away. Rerun now opens in its own window (see the entry of 2026-11-24).

### 2026-11-22 — The community wake words: 200 KB each, and TARS scores low (quick job 90)
**What:** the three models from the community collection are about 200 KB each (the job said 1 MB). They take the same input as openWakeWord's own (16 embeddings × 96). On macOS's `say` voice, OK computer and hey Friday scored 0.88 and TARS only 0.42, under the default threshold of 0.5. A clip shorter than about 1 s scored near 0 in a test: the detector's first 5 chunks (0.4 s) are its warm-up, so the test pads the clip with quiet.
**Fix:** none in code. The lab check (V.21–V.24) decides whether TARS stays.

### 2026-11-22 — Webcam teleop: the arm can't reach down, and MediaPipe's label is right on a webcam (quick job 88)
**What:** lab check W on the laptop. (1) MediaPipe's left and right labels were right for the webcam's plain picture, though its documents say they assume a mirrored one; the 2026-11-19 choice came from a sample photo. (2) "Can't reach down": the brain's mapping reaches the table in a test with the fake arm's numbers, so the limit is the picture. At 60 cm from a 78° camera the picture is about 48 cm high, and MediaPipe loses the hand before the wrist reaches the edge. (3) MediaPipe's default confidences (0.5) let a hand that wasn't there show for seconds.
**Fix:** the label as it is; hand moves count 1.5 times and the page says to grab again to go further; confidences 0.7 and 5 frames in a row before a hand counts; the hand's turn is sent, so tilting the hand can also point the gripper down. Smoothing chosen with simulated noise (`OneEuro` 0.3 Hz, β 5; 0.2 Hz, β 3 for toward/away): not yet checked on a real hand.

### 2026-11-22 — A transcriber can return its own hint for silence (quick job 83)
**What:** lab check L.11: a push-to-talk press of 0.5 s with nothing said came back from `gpt-4o-mini-transcribe` as the `prompt` we sent ("The speaker talks English to a lab assistant called Jarvis."), and the AI answered it. Whisper-style transcribers are known to do this when the audio has no speech. The other finds of part L had plain causes in the code: the page stopped sending its microphone for the wake word while an answer played; "That's all" sent a final `heard` but no answer, so the page waited on the thinking core; the page ended a wake-word question after 1 s of quiet.
**Fix:** the brain sends no recording without speech (`speech.has_speech`: the loudest 0.1 s must be loud and 3 times the quietest), drops a transcript that repeats the hint, and the hint names the active persona. The rest: quick job 83 in `docs/plan/quick-jobs.md`.

See [job 83 in the November 23 archive](../archive/quick-jobs-done-to-2026-11-23.md).

### 2026-11-22 — The WebXR emulator gives the page a Quest's browser name (quick job 87)
**What:** lab check L.5: with Meta's Immersive Web Emulator in the desktop's Chrome, Teleop's **Desktop control** was grey. The page already told a headset by its browser (`OculusBrowser` in `navigator.userAgent`), not by WebXR support. But the emulator also changes `navigator.userAgent` to a Quest's, so the page took the desktop for a headset. The brain's own check (`hub/server.py`, the HTTP `User-Agent`) and the VR hub's (`xr-hub.js`) use the same name.
**Fix:** `teleop/web/headset.js`: a Quest's browser name is a headset only when `navigator.xr` is the browser's own code (the emulator puts a JavaScript copy in its place) and `userAgentData` doesn't name a desktop system. The other two checks are unchanged.

### 2026-11-21 — Laptop checks (lab checklist part L, on the Mac)
**What:** passed: the tests (814 passed, 5 skipped), the settings bar and arrows, All Pages, Teleop's Controls, the answer language, conversation mode, the strong model's line in AI Spend, the full-screen exit on shut down (Cmd+W line, no Close button), webcam teleop W.3–W.8 on the laptop's camera. Found (quick jobs 82–88): "Hey Jarvis" stops a thinking answer but not a playing one; the core stuck on thinking after "That's all"; a push-to-talk press with silence sent the transcriber's own hint ("The speaker talks English to a lab assistant called Jarvis.") as a question, and the AI answered; the question cut at a short pause; "Hi" answered in other languages; the voice changed now and then while the log named one model (`gpt-4o-mini-tts`, `fable`); one false wake while the builder talked to someone; the greeting over the jump after Restart; the WebXR emulator extension made Teleop take the desktop for a headset; webcam hands swapped, a small shake, no reach down, no clear wrist. AI Spend named the Mac "Mac.indy.rr.com": `socket.gethostname()` on a home network can return the internet provider's long name.
**Log of the silence case** (18:14–18:15): conversation mode on; two questions answered (`gpt-4o-mini-transcribe` → `main/gpt-6-luna` → `gpt-4o-mini-tts` `fable`, about 4 s from the end of the question to the first word); "That's all." ended conversation mode; then a push-to-talk "question" 0.5 s long was transcribed and answered.

### 2026-11-21 — Shut down didn't close the hub on the Mac (`uv run lab-os serve`)
**What:** the builder opened the hub in a normal browser tab on the Mac and shut down: the window stayed, full screen, with "lab-os is off". A browser lets a page close only a window that a script opened (Chrome also a tab with one page in its history, as a tab that a command line opened). lab-os can close its own app window ("Start lab-os"), but no tab that a person opened, on any device.
**Fix:** every page now leaves full screen at once (a page may do that without a press) and tries to close; a page that is still open shows only a small card with a big Close button, which says Cmd+W / Ctrl+W when the browser keeps the tab. Checked in headless Chrome: a script-opened window and a one-page tab closed; a tab with history showed the card.

### 2026-11-20 — A fresh copy of lab-os couldn't save a device's settings
**What:** quick job 60 (in a new `git worktree`): the first "This Device" setting failed with "No such file or directory: …/config/local/hub-devices.tmp". `config/local/` is not in git, and the brain wrote the file without making the folder. The lab desktop has the folder, so nobody saw it there.
**Fix:** `hub_devices.DeviceSettings` makes the folder on the first save.

### 2026-11-20 — A settings file broken by hand gave "500 Internal Server Error" and an empty ⚙ (quick job 45)
**What:** lab check F.14: a change to Top Speed showed `500 Internal Server Error`, no "Saved", and Restart Now did nothing; after ⚙ was opened again, the page was empty until the brain restarted. Probably a config file made invalid by hand: the settings page's writer (ruamel) raised its own error, which nothing caught, and the reader had no way to say which file.
**Fix:** a file that can't be read gives one sentence with the file and the line (`config.broken_yaml`), at the top of ⚙ and for a change; nothing on the settings endpoints answers with a bare error number. A restart that doesn't come back in 45 s says to look at the terminal.

### 2026-11-20 — The voice changed to another person between answers (quick job 47)
**What:** the lab heard the assistant's voice change between answers. Both personas use one voice setup (`main`, OpenAI `fable`), so the persona is not the cause. Two paths can change the sound: (1) with the free Gemini key, a TTS model over its limit hands over to the next model, and another model sounds like another person with the same voice name; the greeting's recording could also come from such a model and then play at every start. (2) With OpenAI, each sentence is its own `gpt-4o-mini-tts` request, and the model renders the style text again each time, so the accent can drift. Not confirmed which one the lab heard.
**Fix:** an answer keeps the model that spoke its first part when it can; a greeting from a fallback model is not saved (older recordings are made again once, "v2" in the name); the terminal names the voice and model of each answer and greeting. If the log shows one model and the sound still changes, it is (2): then try `tts-1-hd` with `fable` (no style text) in `config/models.yaml`. **2026-11-22 (quick job 83):** the log showed one model, so `main` now uses `tts-1-hd`.

### 2026-11-20 — The mic button didn't come back after the USB microphone was plugged in again
**What:** quick job 48 (lab day 2026-11-19). The button hides on "devicechange" when the microphone goes, but it stayed hidden after the microphone came back. The page counted the microphones once per "devicechange". On Linux, the browser can send that event when the USB device appears, before the sound system (PipeWire or PulseAudio) lists its microphone; then the one count finds none, and no second event comes. Likely, not proven on the lab desktop: in headless Chrome, a faked microphone listed 1 s after the event gave exactly this.

[Job 73 replaced job 48](../archive/quick-jobs-done-to-2026-11-23.md).
**Fix:** quick job 73: `web/voice.js` counts again 0.5, 2 and 5 s after each change, and every 5 s while it sees none.

### 2026-11-20 — The hub in VR could miss "lab-os is off" and start anyway
**What:** In lab check S.4, the Quest sat on the hub's start screen in VR when the desktop shut lab-os down. It never showed the off card: a press still started the startup, and the hub came up with no modules and no callouts (the brain wasn't there to give them). The hub in VR turned off only on the one "brain_off" message; why the Quest missed it is not known (its connection was perhaps reconnecting).
**Fix:** Quick job 78: the hub in VR also turns off when the brain doesn't answer (on entering, at a press after a quiet time, after two failed status reads). Its status reads have a 6 s limit: a busy page's first reads took ~2.3 s in headless Chrome, so a short limit gave a false "not reachable". A brain that's gone fails at once ("connection refused").

### 2026-11-20 — Headless Chrome on the Mac: WebGL needs ANGLE's SwiftShader
**What:** `--use-gl=swiftshader` gives "Could not create a WebGL context" on macOS, and the VR hub's preview stops at "Couldn't start". The test looks like it ran, but no scene ever drew.
**Fix:** Launch Chrome with `--use-angle=swiftshader --enable-unsafe-swiftshader`.

### 2026-11-20 — An app window counts as "standalone", so the Full screen button hid
**What:** quick job 74. The Full screen button hid in the window that "Start lab-os" opens (Chrome's `--app`). The pages counted `display-mode: standalone` as full screen, and an `--app` window matches it, with its title bar (checked in headless Chrome). Also, a browser takes a page out of full screen when that page opens a new window ("Open on…" → another monitor), and a page may go full screen again only from a press.
**Fix:** "standalone" no longer counts as full screen (`src/lab_os/web/fullscreen.js`). In lab-os's own browser, the brain puts a window in full screen through the DevTools port (`POST /api/window-state`, `Browser.setWindowBounds`). This is the browser's full screen, as F11: Esc does not leave it, and F11 does.

### 2026-11-20 — A web page can't bring its own window to the front
**What:** quick job 59 (one hub window). A page can't raise or close a window that it didn't open itself, and the browser's `--app` flag opens one more window on each call. The window manager tools (`wmctrl`, `xdotool`) are not installed on Ubuntu and do nothing on Wayland.
**Fix:** lab-os starts the hub in a browser of its own: its own profile folder (`~/.cache/lab-os/hub-browser`) and the browser's DevTools port on 127.0.0.1 only (`--remote-debugging-port=0`, the port is in the profile's `DevToolsActivePort`). A second tap asks that port for the hub page and activates it (`/json/activate/<id>`). Side effects: it is a separate browser, so the microphone permission and the browser's own settings start empty once. Any program on the brain's computer can control that one browser through the port. Shut down and Ctrl+C close its pages through the same port (`/json/close/<id>`, quick job 64).

### 2026-11-20 — Lab day: shut down, devices, the icon and the Kinect
**What:**
- Shut down (part S): the arm stopped at once and went limp, the terminal closed, and every page on the desktop said "lab-os is off". In the Quest, the "lab-os is off" card showed, but some ways of moving around in VR still showed the broken hub behind it (what it was: the entry above, quick job 78). There is no clear way to leave full screen in the Quest and get back to the browser.
- After the arm's USB was unplugged and plugged in again during S.3, the arm was not found again (quick job 73).
- Each click on "Start lab-os" opens one more hub window (three clicks, three windows, one brain). The builder wants one window, and shut down closes it, like a normal program.
- Open on… → Another monitor of this computer: the page that opened it leaves full screen, and the new page opens as a window. After that, and after F11, neither has a full screen button.
- Devices (part 11): Open on…, Back and Bring it back worked between the desk and the Newline's own Chrome. Monitor could also open on the Newline while it was open on the desk. After Ctrl+C, both hubs came back in about 3 s; meanwhile the core was grey, with no "lab-os is off". After both were switched off and on, both came back under their names, and the Newline kept its resolution.
- The Newline's own Chrome has "Install" and "Create shortcut", not "Add to Home screen". "Create shortcut" works. Its Chrome is too slow to use: the teleop page keeps redrawing.
- AI tools (mostly Sonnet 5.5) often say that the arm did not quite reach a pose, although it looks right (quick job 77).
- The Kinect (model 1414) has an adapter with a normal USB plug and a power plug. `lsusb` showed only `045e:02b0 Xbox NUI Motor`. Its power was plugged in. The Kinect is usable: the lab has shown its picture on a display before. Why `lsusb` listed only the motor is not known; a session that uses the Kinect checks it.
**Fix:** quick jobs 59, 64, 73, 74, 76, 77 and 78.

### 2026-11-20 — "Start lab-os" opened the hub with a title bar, and the start press did not go full screen
**What:** Brave on the lab desktop (GNOME, X11, two monitors) with `--app=… --start-fullscreen`: Brave showed "To exit full screen, press F11" at once, but the window kept its title bar. The hub's start press then did nothing, because Brave believed it was full screen already. Tested with a new profile: with the flag, the press gave no full screen; without it, the press gave full screen (2560×1440). F11 worked.
**Fix:** on Linux, `lab-os icon` and `--open` start the browser with `--app` only. The start press makes it full screen.

### 2026-11-20 — `lab-os serve` now takes the real arm by itself
**What:** Since quick job 61, `lab-os serve` with no `--arm` opens the SO-101 that is plugged in, and switches its torque on (it holds where it is, it does not move). A coding session that starts the brain to look at a page would take the white arm too. A brain that already has the arm keeps it: the second one says the port is in use and drives the fake arm.
**Fix:** In a coding session, start the brain with `--arm fake`. The tests never see a port (`tests/conftest.py`, `_no_arm_plugged_in`).

### 2026-11-20 — The wake word: not reproduced, but one screen could make every screen deaf for 2 minutes
**What:** (quick job 42, for the lab-day entry "the wake word stops after a settings change", now in `docs/archive/gotchas-out-of-date-2026-11-25.md`.) Tried on the Mac with the designed hub in headless Chrome, a fake microphone that says "hey Jarvis" every 7 s, and a stand-in for OpenAI (full spoken answers): the wake word kept working after a sensitivity change sent to the brain, after one made in ⚙ in the hub, after full answers, and the venue switch changes nothing for it (both personas have `hey_jarvis`; neither venue is public). Found in the code instead:
- The brain ignores the phrase on **every** screen while **any** screen is busy: the chat answering, a question being heard, or a screen still playing an answer.
- "Still playing" lasted until the page said it had played the answer, or for **120 s** after each spoken piece. A page that never says so (a second window, a tab that the browser paused, a held greeting that never played) kept every screen deaf for 2 minutes after each answer it got. A "still playing" message also added 120 s. Nothing was logged.
This fits "came back much later" (visitor mode) and maybe the others; not proven.
- The greeting delay after ⏻ and start (lab check 9.2): by design, the designed hub plays the greeting while it is typed under the title, about 6.5 s after the tap, on every start (measured 3 times).
**Fix:** "still playing" now lasts the audio's own length plus 10 s (a held greeting waits for the startup), and a "still playing" message adds 3 s. When the brain ignores a heard phrase, its terminal says why, every 10 s at most ("voice: desk heard the wake word, ignored: newline hasn't said it finished playing (8 s more)"). After Back to the start screen, the next start speaks the greeting at once (0.15 s). **2026-11-22 (quick job 84):** the builder wants it to wait for the jump again, as after the first start. If the wake word stops again, the terminal's lines say which one it was: lab check part V.

### 2026-11-20 — Tic-tac-toe: straight down reaches a thin ring, and `home` and `ready` sit over the board
**What:** (preview 1, found on the fake arm's 3D model.)
- Pointing straight down (tool angle 180), the SO-101 reaches only a ring about 17 to 22 cm from its base (from `ready`: a band about 14 to 19 cm to each side). A 3×3 grid of 6 cm cells doesn't fit in it. Tilted 15° (165), it reaches up to about 30 cm.
- The IK solves from the arm's pose now. From `home` (folded), no start spot was reachable straight down, though the same spots work from `ready`.
- `home` puts the gripper point 19 cm in front of the base and 1.6 cm high; `ready` 26 cm out and 5 cm high. Both are over a board 15 to 33 cm out, so either pose knocks pieces over.
- 12 cm above the table, straight down is out of reach at 18 cm out (the wrist would need to be about 22 cm up).
**Fix:** the board's cells are put down at 165°; the robot's pieces wait in the straight-down band beside the base, where `pick_at` works. During a game the arm waits at a park point beside its base and travels 9 cm high through one point above the board's near edge; `ready` only at the start (board empty), `home` only at the end. All in `config/games/tic-tac-toe.yaml`, tested to every cell (`tests/test_tic_tac_toe.py`).

### 2026-11-20 — A closed page could leave a Gemini Live connection open; one test waited 31 s for it
**What:** (quick job 56, faster tests.) `test_two_screens_hear_it_one_answers` spent 31 s in its teardown. When a page's `/ws/voice` connection ends, aiohttp cancels the handler, and the cancel also stopped the handler's own cleanup in `finally` (closing the page's hearing). The hearing's Live websocket to the voice service then stayed open. Closing the client session doesn't close it: aiohttp detaches a websocket's connection from the session's pool. The fake service waited for it until its shutdown timeout. In the lab the same thing could keep a Gemini session open after a tab closed. Also: pytest tore down `aiohttp_server` (the fake services) before `aiohttp_client` (the brain), so a hearing that connected just as a test ended waited the full 3 s for a goodbye from a service that had stopped answering.
**Fix:** the page's voice cleanup runs in its own task that the cancel can't stop, and the brain's shutdown waits for it (`voice_ws`). `tests/conftest.py` overrides `aiohttp_client` to set up after `aiohttp_server`, so the brain closes first. The tests also skip the robot tools' 0.5 s hold and 0.2 s settle (the fake arm arrives at once). The tests went from 136 s to about 44 s in one process.

### 2026-11-19 — Webcam teleop: MediaPipe's left and right, and an open hand that reads as a pinch
**What:** (preview 2, the webcam page, tried with MediaPipe's own sample photo of two hands as Chrome's camera.)
- MediaPipe's handedness label assumes a mirrored (selfie) picture. For a camera's plain picture it names the other hand. The labels do follow crossed arms: "the hand on the picture's left is the right hand" chose wrong on the photo, the labels chose right.
- With the Quest's pinch scale (tips 6–7 cm apart = 0), the photo's relaxed open hands read 72–87 % pinch: enough to hold the clutch (over 60 %). A hand with its thumb along the index finger still reads about 60 % at 5 cm.
**Fix:** the page uses the opposite label, and the position in the picture only when both hands carry the same label; a **Swap left and right hands** box for the lab. Pinch is now 5 cm apart = 0, 2 cm = 1 (`webcam-hands.js`). Lab check W.3 and W.4 say if that is right for a real hand. (2026-11-22, quick job 88: on a real webcam the opposite label swapped the hands, lab check W on the laptop. The page now uses MediaPipe's label as it is.)

### 2026-11-19 — A teleop test that holds the grip from its first frame fails when the loop ticks first
**What:** quick job 44's pull request. `test_stop_works_from_a_monitor` failed on GitHub, and locally only after `test_shutdown.py`. If the loop's first tick comes before the page's first frame, it freezes (no input) and then wants the grip released before it engages. The test held the grip from its first frame, so it never engaged. The race was there before; a small change in timing showed it.
**Fix:** the test (and the two-arms test like it) sends a released frame first, as a real controller does.

### 2026-11-19 — A stopping aiohttp server waits up to 60 s for open pages; the AI tools keep working meanwhile
**What:** quick job 44. `AppRunner.cleanup()` waits for every running handler (`shutdown_timeout`, 60 s by default). An open WebSocket is a running handler, and aiohttp doesn't close WebSockets by itself, so with pages open the brain stayed up about 30 s after "Shut down" (31.4 s measured). The teleop loop and the MCP server ran the whole time, so an AI tool's next small move started and the arm moved to its goal. uvicorn (the MCP server) waits the same way for an AI tool's open stream, and cutting it prints an error trace.
**Fix:** `TeleopLoop.shut_down()` refuses every move from the start of a shutdown. `on_shutdown` closes every page's WebSocket (`close_sockets`), `shutdown_timeout` is 1 s, and the MCP server ends each session before it stops (a `# HACK:`, current-focus.md). A new long-lived connection (a stream, a socket) must be closed there too.

### 2026-11-19 — Lab day: the room decides what the microphone hears, not the sensitivity
**What:** the desktop faces the wall, and the USB microphone is in its front port, about 60 cm from the chair. A dividing wall stands between the desk and the door. A loud fan on the roof makes noise above the desk at times. Without the fan, the wake word works about 9 times in 10 near the microphone, and from the front of the room with a raised voice. With the fan and more than a few feet away, it is unreliable. Sensitivities 5, 7 and 9 made little difference. Without "hey", "Jarvis" inside a sentence woke it 0 times in one minute.
**Fix:** none in code. The builder keeps the sensitivity setting. A USB extension cable can put the microphone on the table, facing the room.

### 2026-11-19 — Lab day: the Newline is smooth only by HDMI at 1600×900
**What:** in the Newline's own Chrome, the startup was not smooth at Drawing Resolution 1 or 0.5 (0.5 is also blurry). By HDMI from the desktop, Ubuntu shows 60 Hz at 1920×1080, but everything on the Newline looks like a low frame rate (the desktop's other monitors are normal). At 1600×900 it is smooth and readable from 3 m. The Newline has no "PC" or "Game" picture mode. Ubuntu and the Pi show it as "Hitevision group 32". Its USB touch cable works (the desktop's xArm cable was out from then on), but with a second monitor connected, touch did not land correctly. Its speakers play the hub's voice by HDMI. A Pi by HDMI and USB touch works the same way: smoother at 1600×900 than at 1920×1080, but less smooth than the desktop or a laptop.
**Fix:** the route is HDMI at 1600×900 with the USB touch cable (`docs/plan/log.md`, 2026-11-19). Touch with a second monitor: quick job 54.

### 2026-11-19 — Lab day: the classroom's Extron panel feeds the ceiling speakers
**What:** the teaching station has an Extron panel: Display On and Off, inputs PC, Laptop, Wireless and Wall Plate, and a volume knob. There is an HDMI cable at the station (labelled "Laptop") and an HDMI socket in a wall plate. An XLR socket labelled "mic" is at the front of the room. A laptop on the station's HDMI plays through the ceiling speakers, and a hub page on it (the desktop's address) played the startup and the greeting clearly everywhere in the room. The same input also goes to the projector.
**Fix:** none needed. Sound in the ceiling with the picture on the Newline: `docs/plan/ideas.md` → "Room sound and the Newline's picture at once".

### 2026-11-19 — Lab day: the white arm's camera cables were in each other's sockets
**What:** `so101-white-cam-wrist` showed the stand camera's view (F.1). The config was right (wrist = socket 7, stand = socket 8); the two USB cables were the wrong way round. The builder swapped them, and the names were correct. The stand camera's picture was blurry.
**Fix:** the cables, not the config. The names follow the socket until the powered USB hub arrives (`docs/plan/current-focus.md` → "Hacks to clean up"). The blur: turn the stand camera's focus ring, if it has one.

### 2026-11-19 — Lab day: smaller findings
**What:**
- Every move to `home` says "clipped" on AI Control, because two of home's numbers are past the soft limits (quick job 30). The arm still arrives where it should (F.3; quick job 50). (2026-11-20, quick job 50: home is now at the soft limits, so it no longer says "clipped".)
- The table height is right: the jaw tips touched the table at z 0.0 (F.2). Farther out (x 24.5 cm) they touched the sheet at z −0.4 (3b.1): the arm sags a little at reach.
- The cm grid saw 24 of 24 corners, worst 1.3 mm. The AI found the cube from the stand camera's picture (to about 1 cm), went above it, and picked it with `pick_at`. The jaws held the cube with their tips only (3b.5; quick job 51). The grid is a flat fit with no lens correction, so it is less exact far from the sheet (`docs/plan/ideas.md`).
- Quest view: closing the window with its own X leaves the button lit (F.12; quick job 49). (2026-11-20: the hubs asked only every 5 s, and a press acted on that old state; now they ask on focus, every second while it's open, and before a press.) The view looks like a fisheye lens. The one-eye crop showed one eye.
- In the headset, when you put the controllers down, the Quest changes to hand tracking, so the status panel never shows "No controller" (F.13).
- The startup as a video is a little smoother, but its resolution is lower (even at Maximal) and the stars do not match when it changes to the live hub (F.8). It stays off.
- Restarting `lab-os serve` by hand brings the hub back, but not full screen. A browser goes full screen only after a tap.
- When the Newline's hub speaks, the desktop's core shows the speaking animation too.
- A lot of content text is all lowercase ("clipped", "arrived", status words; quick job 53).
- People who see the hub look at "JARVIS" first, although it is in two small places.

### 2026-11-19 — Two 3D arms loaded at the same time: the second one never moved
**What:** with two arms, the teleop page loaded both SO-101 models at once. The second model stood still in its rest pose, without the frozen colour, although it got every joint angle. Most likely, three.js shares a file request that is already running, so the second loader's manager said "done" before its meshes were in, and the model was made without them.
**Fix:** `loadArmModel` loads one model at a time (a queue). The headset scene benefits too.

### 2026-11-19 — The Claude Code hook refuses a command that only names LeRobot's calibration folder
**What:** a Bash command that wrote a lab checklist step (in a heredoc) was refused, because the step's text had the path of the green arm's training calibration in it. The hook (`.claude/hooks/guard.sh`) reads the command's text, not what it does.
**Fix:** write such doc text with the editor tool instead of a shell command. Leave the hook as it is: it guards the green arms' rules.

### 2026-11-19 — colorlog treats an empty `NO_COLOR` as set, and checks a pipe only when it gets the stream
**What:** quick job 40. no-color.org says that `NO_COLOR` counts only when it is not empty, but `colorlog` checks only that the name exists. `colorlog` also colours a pipe unless you give it `stream=`.
**Fix:** `lab_os.term.use_colour` decides once (`FORCE_COLOR`, then a non-empty `NO_COLOR`, then `isatty()`) and gives `colorlog` the answer as `force_color` / `no_color`.

### 2026-11-19 — OpenAI's real cost needs an Admin key, not the key lab-os has
**What:** quick job 41. OpenAI's usage and costs endpoints (`/v1/organization/usage/…`, `/v1/organization/costs`) refuse a normal project key (a missing `api.usage.read` scope). They need an Admin key (`sk-admin-…`), and only an Organization Owner can make one. So lab-os can't read the bill with the professor's key.
**Fix:** none built. The AI Spend panel says "Estimated · this computer's brain only". `docs/archive/guides-2026-11-25/hub.md` → "AI Spend" says what the professor would have to create.

### 2026-11-19 — The settings page didn't come back after "Restart Now"
**What:** quick job 38. The hub pages and teleop pages reload once the brain is back because their live connections (`/ws/hub-device`, `/ws`) notice it. The settings page has no live connection of its own, so after a restart it kept saying "lab-os is restarting".
**Fix:** after asking for a restart or shutdown, the settings page asks `/api/status` every 2 s and reloads once it has seen the brain go and come back. A new page without a live connection needs the same.

### 2026-11-18 — A pop-up inside a hub panel is cut off, even with `position: fixed`
**What:** the ⏻ menu (quick job 6), put next to its button inside the designed hub's status strip, didn't show at all. Every `.panel` has a `clip-path` (the unfolding, the cut corners), and a clip-path clips its descendants, `position: fixed` ones included.
**Fix:** pop-ups go straight under `<body>` (the ⏻ menu is appended there by its script, like the full-screen notice), never inside a `.panel`.
### 2026-11-18 — scrcpy brings its own adb, and two adb versions stop each other
**What:** quick job 36. scrcpy's release (v5.0.1) includes adb 37.0.0. When a different adb version runs a command, it finds the other version's server on port 5037, stops it ("adb server version doesn't match this client; killing...") and starts its own, which drops every `adb reverse`: teleop's page on the Quest loses the brain. Also: Quest system versions 74 and later gave scrcpy a black or flickering picture (scrcpy issue #5913) until scrcpy v4.0 (2026-05) worked around it.
**Fix:** lab-os starts scrcpy with `ADB=` the system's adb when there is one (the one `adb reverse` was run with), the bundled one only when there's none. Pinned to scrcpy v5.0.1.

### 2026-11-18 — The system diagram got smaller each time it was opened
**What:** closing a page in the designed hub removes only `.detail` elements from the module slot; the system diagram's box (`.sysbox`) isn't one, so it stayed, and the next opening added another beside it. The two shared the width, and the redraw went to the old one: half size, on the left (a third on the third opening).
**Fix:** closing removes `.sysbox` too. Anything new put in `#mod-slot` must be removed in `closeModule` as well.

### 2026-11-18 — Recording the startup: slowing Chrome's animations also slows its frame times, and the jump's streaks depend on the frame step
**What:** quick job 34. To record the startup smoothly, the page runs 8× slower (its clock and timers patched, CSS animations slowed with the DevTools `Animation.setPlaybackRate`) while frames are captured. Two surprises: (1) `setPlaybackRate` also slows the timestamps `requestAnimationFrame` hands out, so slowing them again in the page made the drawing clock run 64× slow and the white flash never ended; (2) the jump's streaks are as long as a star moved since the last frame, so with 8× more frames each streak was 8× shorter and the jump came out black. Also checked: the concept and the real hub run the same startup code and the core follows the same curve (big at the flash, a long brake to 1.3×, a 1.6 s hold, then into place), with no frame over 40 ms on the Mac even with the CPU slowed 4×; the concept alone drops frames while loading its web fonts. So no hitch in the designed motion itself; the two-step shrink of the core is by design.
**Fix:** the recorder (`scripts/record_startup.py`) gives the page one drawn frame per 8 of the browser's, stamped with the page's slowed clock, so each drawn frame is a normal 1/60 s step.

### 2026-11-18 — The AI status blinks off while idle: one failed check showed as "not connected"
**What:** lab check 6.4: now and then, with nobody using it, the strip said the AI was disconnected and the core greyed, then it came back; no pattern. **Cause, from the code:** three things could flip it, and none logged anything. (1) The brain's AI check (every 60 s, listing the service's models, 10 s timeout) counted any single failure as "not connected", then waited 20 s to try again: one slow name lookup for `api.openai.com` or one hiccup on the campus network greys the hub for ~20 s. It fits best: the internet check uses bare IP addresses, so it stays "online" while only the AI goes off, as seen. (2) The internet check (every 30 s, 3 s timeout) counted one miss as offline for 30 s, and the AI then counts as not connected without being asked. (3) Each hub page counted one failed status poll (every 3 s) as "brain not reachable, AI not connected". **Not reproduced here:** on the builder's Mac, 82 checks over 14 minutes all answered (slowest 1.0 s), a pooled connection reused after 4–14 s idle never failed, and a headless `/design` watched for 15 minutes never blinked. So it's the lab's network, not a timer in the code.
**Fix:** quick job 32. A failed AI check while connected is asked again twice, 3 s apart, before the hub shows it; the internet check tries once more after a miss; the pages need two missed polls in a row. Every change is logged with its reason (`AI: main not reachable (HTTP 503): shown as not connected`, `AI: main answers again`, `internet: offline`), so if it still happens, the brain's terminal says why.

### 2026-11-18 — The real folded pose is past two joint limits and, in the 3D model, below the table
**What:** quick job 30. The green follower as the builder leaves it (lab check 8.16) reads shoulder_lift −103.3 and elbow_flex 97.4: 6.3° and 3.6° past the soft limits (−97.0 / 93.8), and past the URDF's own limits (−100 / 96.8) by 3.3° and 0.6°. The arm folds further than the model allows. With the other numbers (wrist_flex 75.9), the model puts the gripper point 1.3 cm below the table (0.9 cm once the two joints are clipped), so the floor refused `go_to_pose home`: the height reads 1–2 cm low near the table (2026-11-12) and the jaws really rest on it.
**Fix:** the builder's choice: `home` hovers just above the rest. The real numbers, the two joints clipped at their soft limits (the move says so; the limits aren't widened), and wrist_flex 55 instead of 75.9: the lowest point ~1.8 cm above the table (~3.4 cm on so101-white's plate). Let go of the arm and it settles into the real rest. Lab check F.3.
**2026-11-25:** this low reading is why the green follower stopped higher than `so101-white` at the same floor (part T). `lab-os measure-arm so101-green` measures it (quick job 121, lab check T.3). One reading at the rest cannot tell a shoulder offset from other errors: it would need about −11° of shoulder offset alone, which is too much (the white arm had −4.7°).

### 2026-11-18 — A failing STOP inside the teleop loop's error handler would end the loop
**What:** quick job 27. When a step failed (e.g. the arm stopped answering), the loop froze the arm, and that freeze wrote to the arm again (`stop()` holds where the motors are). With the USB gone that write fails too, inside the error handler, so the loop task would end: every page "connected", nothing moving, no message (as in the 2026-10-29 entry; a second way in). That may be part of what lab check 10.5 saw ("following" but nothing moved after replugging); the repeated "read failed" lines come from the status broadcast, which kept running. Not confirmed on the real arm.
**Fix:** a freeze never lets a failing `stop()` out (it's logged), and a failed step checks the USB at once, so an unplug is reported as one line, not a traceback per tick.

### 2026-11-17 — The Quest's wake word misses just under the line
**What:** lab check 10.4: of 10 "Hey Jarvis" on the Quest, the misses printed `a screen heard something like "hey Jarvis" (0.40; it takes 0.50 at sensitivity 5)` and `(0.47; …)`. It heard the words; the score was just short.
**Fix:** raise the Quest's sensitivity (⚙ → This device → Wake word sensitivity, 6 or 7). Lab check F.6.

### 2026-11-17 — The voice assistant heard English as another language
**What:** lab check 10.4: twice, a spoken English request was taken as another language and answered in it. Mandarin, said on purpose, worked (it opened and closed Monitor).
**Fix:** quick job 33: an input and an output language per device, each "Any" or "English". Built 2026-11-18: Output English is an instruction to the AI and works with any voice; Input English only reaches OpenAI's transcription. Gemini's live transcriber (the lab's voice at the time; OpenAI's since its key went into `.env` the same day) has no language setting; a test with English said by macOS's French, Chinese and German voices was heard right with and without an instruction, so the misheard English wasn't reproduced (`docs/archive/guides-2026-11-25/voice.md`).

### 2026-11-18 — In AR, additive blending covers the room: a black glow is a dark shape
**What:** the VR hub's cluster of dots (lab check 10.1, entry in `docs/archive/gotchas-out-of-date-2026-11-25.md`) was the network's links, drawn black while the dots wait in a tight clump far ahead for the jump. Three's `AdditiveBlending` adds colour but also writes opacity, and in AR the headset shows the room only where the picture is see-through, so black lines with opacity covered it as a dark clump (in VR: black on black, invisible). The faint stars of the start screen were dark specks the same way. Seen without a headset: `/xr?preview&passthrough` draws the AR way (transparent), over a light page.
**Fix:** every glow in the VR hub uses `GLOW` (`xr/draw.js`): it adds light like before but leaves the opacity alone (`blendSrcAlpha` zero, `blendDstAlpha` one), so a glow can only brighten the room. A test fails if `AdditiveBlending` comes back. On the Quest itself: lab-checklist F.10.

### 2026-11-17 — Hiwonder glove: all five LEDs must be lit to drive the xArm
**What:** with the glove paired to `xarm1`, only the base followed the hand; the other five servos bent to one end and clacked. Both gloves had been switched to a robot-hand mode (each finger drives its own servo, tilt drives servo 6 = the xArm's base). The arm and lab-os were fine.
**Fix:** press **K3** on the glove until **all five LEDs (D1–D5)** are lit ("robotic arm, bus servo" mode; one LED is the right-hand robot-hand mode). After every glove restart: right hand, palm down, fist; switch on; when the LEDs go off, open the hand. To re-pair, press **DEL** with the arm on. Manuals: `docs/device_manuals/Hiwonder_Wireless_Glove_*.pdf`.

### 2026-11-17 — so101-white stands on a ~1.6 cm plate, so its "z = 0" is above the table
**What:** the arm sits on the stand camera's base plate. Its z = 0 is the bottom of the arm's own base, so the real table is about z −1.6 cm (the builder measured the jaw tips 3 cm off the table at a reading of 1.4 cm). `pick_at` goes down to half the object's height *in the arm's numbers*, so it would close near the top of a 3 cm cube; the 0.5 cm floor also stops the tips ~1 cm above the real table. Done by hand instead (open, `move_to` z 0 ≈ the cube's middle, close, lift): picked and placed fine. The elbow also sags ~3° on most moves (the gripper ends ~1 cm low/short): harmless at this size.
**Fix:** quick job 28 (a table height per arm). Lab check 3.2 agrees: told z 2, the tips stopped about 0.5 cm above the top of the 3 cm cube, so about 1.5 cm higher than asked.
**2026-11-18:** built (quick job 28): `table_z_cm: -1.6` for `so101-white` in `config/devices.yaml`; every height the AI tools and teleop use is from the table. The venues' floor became 1.1 cm (from the table), the place −0.5 cm from the base put it. Lab check F.2. **2026-11-24:** the floor is 0.2 cm now (see the 2026-11-12 entry's new line). Later that day 0.8 cm, with the white arm's shoulder offset (2026-11-24 entry, quick job 106).

### 2026-11-17 — so101-white jumped far past a go_to_pose step (cause not found yet)
**What:** before the move, `arm_status` put the gripper point at z = −3.9 cm (below the table, impossible unless it was pressing on it). `go_to_pose ready` was capped to 34 % of the way (shoulder_lift 45.3° → about 23°), but the arm **jumped** and read shoulder_lift −28.7°, elbow 24°: about 52° and 22° *past* the command, beyond the ready pose itself. The builder saw the upper arm about 60° from the table, which matches the −28.7° reading (0 = straight up), so the reading *after* the move was right. The software path looked right (the cap clipped the target; the motion starts from the read position and ramps). Suspect the reading *before* the move (gripper below the table): if the start was misread, the ramp starts from the wrong place and the arm lurches. Also: the result said "short of the command … by 51.9°" though the arm *overshot*; the message ignores direction.
After that, readings were steady, a 5° shoulder test moved 5.1° smoothly, and two more `go_to_pose ready` steps arrived exactly. So the motors and calibration look fine now. But the "below the table" start may not have been a bad reading: so101-white stands on a ~1 cm plate (the stand camera's), so the real table is at z ≈ −1 cm in the arm's frame (z = 0 is the bottom of the arm's base), and the model's gripper point isn't checked against the real arm near the table. The driver already sets goals to the current position before torque goes on, so a stale goal is unlikely too. Cause still unknown.
**Fix:** none yet. If it happens again, note what ran on the arm just before (teleop, a restart, the arm being moved by hand).

### 2026-11-17 — A backtick in the button's text broke all of desktop control
**What:** the desktop-control button's text is a JavaScript template string (between backticks), so writing "` to leave" in it ended the string early: the whole `desktop-input.js` failed to load and the Desktop control button did nothing. A test that only reads the text passed anyway.
**Fix:** write it as \` inside the template. The test now runs `node --check` on the script where node is installed, and the page was tried in a headless browser.

### 2026-11-17 — The teleop readout said "outside model limits" for a joint held at its limit
**What:** lab check 8.9 on `so101-green`: `elbow_flex` read "97.4 clamped by driver → 96.8; outside model limit". The row shows the *command* (97.4°), and the "outside" note compared that command with the 3D model's URDF limit (±96.8°), so every command the driver cut to its limit was also called "outside", though the arm itself sat at the limit, inside it. The driver's own limits (the URDF narrowed by the calibration, sent in `status.limits`) weren't used at all.
**Fix:** quick job 24: the note compares the angle the driver holds with the driver's limits in force (`teleop/web/arm/joint-flags.js`, tested with node); the model's limits only until the driver's status has arrived. Lab check 8.20.

### 2026-11-17 — Startup: the core's arrival did two big jobs at once, and the jump made megabytes of garbage a frame
**What:** quick job 23 (the core stutters as it loads in, about one start in three or four, lab check 1.3). On the builder's Mac, at full speed, 6 starts at 1920×1080 in headless Chrome: every frame 16.7 ms, nothing over 50 ms, **no stutter reproduced**. With Chrome's CPU slowdown at 4× (a stand-in for a slower computer) and full traces of 3 starts: as the core arrives, the code after the jump's pause runs as one task of 15–18 ms right before a 15–22 ms frame, so at least one frame is missed every start. About half of that task was the arrival sound making 2.6 s of fresh white noise (130,000 random numbers; ~1 ms at full speed, 10 ms the first time). Separately, every jump frame built 48 new arrays of line pieces (~144,000 numbers) plus 15,000 for the impact frame and threw them away: the heap swung between 2 and 20–30 MB and ~57 garbage collections ran between the jump and a second after the arrival, a major one (7–12 ms) at a different moment each start, sometimes right on the arrival (55 ms after it in one trace). That randomness fits "one start in three or four". Other long frames found, left alone: the start press itself (~85 ms at 4×, before anything moves), removing the start screen 2.05 s in (mid-jump, ~40 ms at 4×), the end of the title decode (~33 ms at 4×).
**Fix:** the noise is made once when the page loads and every whoosh plays a random place in it (looped); the jump keeps its line batches (typed arrays) from frame to frame. After, at 4× (4 clean traces): the arrival task 8–13 ms, ~25 small collections, the heap 2–5 MB; full speed unchanged. Not checked on the lab desktop yet (lab check 1.3). Headless Chrome's own frame times are useless for this: requestAnimationFrame ticks at 16.7 ms whatever happens, so measure with CPU slowdown and a trace.

### 2026-11-17 — Settings: CSS columns in a box of fixed height spill sideways, out of reach
**What:** quick job 21 ("the AI budget isn't in the hub's ⚙"). The settings page laid its cards out with `columns:` inside a box of fixed height. A tall "This device" card filled the visible columns and every later section went into extra columns off to the right, which nothing scrolls to: 4612 px of page in a 1526 px box at 1600×900, on `/settings` too. Seen only when "This device" grew (voice, wake word, monitors, the icon rows).
**Fix:** a grid that scrolls down. With the kit's `.card { min-height: 0 }` the grid's rows shrank and cards overlapped: `grid-auto-rows: max-content`.

### 2026-11-17 — Two Claude Code sessions in one checkout: the other one switched the branch
**What:** this session created a branch in `~/Code/lab-os`; another session working in the same folder switched it back to `main` before the commit, so the commit landed on local `main` (and `git push` of the branch said "up to date").
**Fix:** moved the commit to its branch and reset local `main` (nothing pushed). Two sessions at once each work in their own `git worktree`.

### 2026-11-17 — Green arms: LeLab's two "robots" were each the whole pair, and training never used LeLab
**What:** untangling the entry of 2026-11-16 (now in `docs/archive/gotchas-out-of-date-2026-11-25.md`). A LeLab robot entry (`~/.cache/huggingface/lerobot/robots/<name>.json`) holds both arms: both ports, a leader file, a follower file, one camera. Its two entries, `SO-101_Green_Follower` and `SO-101_Green_Leader`, were the same pair. LeLab names a calibration file after the name on its calibration page (by default the entry's), so `SO-101_Green_Leader.json` was the *follower's* calibration and `SO-101_Green_Follower.json` the *leader's*; the numbers showed each in the right arm's folder. The follower folder also held a `shepherd.json` with the leader's numbers, from `lerobot-calibrate --robot.type=so101_follower --robot.id=shepherd` (unused). The training (cube-to-box, 2026-11-05) was recorded from the command line with `--robot.id=sheep --teleop.id=shepherd` (shell history), not LeLab. On the command line, when the motors hold another calibration, LeRobot asks: ENTER writes the file back into the motors, `c` recalibrates and **overwrites** it.
**Fix:** the training files are the source of truth (`docs/plan/log.md`, 2026-11-17): lab-os drives with its copy in `calibration/` and refuses if it differs; LeLab gets one entry with its own copy (`scripts/green-lelab-from-training.sh`, which backs up and moves the old entries and files to `~/green-calibration-backup/`). At the command line's calibration question, press ENTER, never `c`.

### 2026-11-16 — The training launcher started LeLab while the brain was driving the green arm
**What:** lab check 8.12: with `lab-os serve --arm so101-green` running, the "SO-101 Training (LeLab)" icon started LeLab instead of refusing. The brain then logged `so101-green: read failed (… Incorrect status packet!); using the last reading`: two programs on one port, which rule 4 forbids. The launcher skips its "is the port open elsewhere" check when LeLab's page already answers ("then it's LeLab's"), `green.check`.
**Fix (2026-11-17, quick job 17):** the launcher refuses whenever a program that isn't LeLab has a green port open, whether or not LeLab is running. LeLab is told apart by its command line (a part of it is a `lelab` folder or script: `~/.local/bin/lelab`, or LeLab's own Python in `~/.local/share/uv/tools/lelab/`), not by its page answering. Lab check: part 8b.

### 2026-11-16 — Brave: Esc still leaves full screen; in desktop control STOP can't be clicked
**What:** lab check 6.7 in Brave: Esc stopped the arm but also left full screen. Keeping Esc needs the browser's Keyboard Lock, which Chrome and Edge have and Brave doesn't. And in desktop control the pointer is captured, so the STOP button can't be clicked (8.10).
**Fix:** **X is STOP in every desktop-control mode** (already built) and leaves full screen alone. Quick job 19 shows that on the page. Use Chrome for the hub.

### 2026-11-16 — Green follower stayed stiff during `--watch`
**What:** lab check 8.8: the joints could only be moved a little by hand. `--watch` never switches the motors on or off, and LeLab had left them holding.
**Fix:** none in lab-os (it doesn't write to a borrowed arm in watch mode). Unplug and replug the arm's power to make it limp.

### 2026-11-16 — The closet router (Linksys WRK54G) is too old to be the lab router
**What:** a 2.4 GHz 802.11g router from about 2005: measured 1.46 Mbps down, 13.5 Mbps up, 7 ms. Its Wi-Fi tops out near 20 Mbps real, wired ports 100 Mbps, and it gets no security updates.
**Fix:** not for cameras, the Quest or the internet. It could carry small messages (a Raspbot reporting in) on its own, with nothing in its Internet port, as a stand-in until the real router.
**2026-11-17:** with a new cable to the wall, from the other desktop: 8.14 Mbps down, 10.9 Mbps up, 7 ms. Better, but a speed test only measures the internet through campus. For the lab network the limit is the router's own Wi-Fi: about 20 Mbps in real use, shared by every device. Enough for hub pages, chat, teleop messages from the Quest, the Raspbots and an occasional camera picture; not enough for several live camera videos at once. If it's used: a WPA2 password (if it only offers WEP, don't use it), and it's still a router on the wall port, the same question to IT. Plugging it into the wall is the same question to IT as any router.

### 2026-11-16 — An exited process still shows in `ps` on Linux until its parent collects it
**What:** Stop LeLab (quick job 7) checks that the LeLab it stops is gone by asking `ps` for its pid. In CI (Linux) the test's stand-in LeLab had exited but `ps` still listed it, `[lelab] <defunct>` with the same start time, because the test (its parent) hadn't collected it yet: a zombie. On the Mac the same test passed. Real LeLab's parent is its terminal, which collects it at once.
**Fix:** a process whose `ps` state has `Z` counts as stopped (`green.started_lelab`).

### 2026-11-16 — 1:1 teleop: the hand was measured from the wrong base on a headset without a floor
**What:** checking the 1:1 scale without the lab (quick job 13). The Quest page sends each hand's position minus the 3D arm's base. The hands are drawn under the scene's `root` exactly as WebXR gives them, but `armBase()` returned the base's *world* position. With a "local" reference space (no floor level) `root` is shifted down 1.4 m, so the brain would see the hand 1.4 m from the gripper and 1:1 could never be grabbed. With `local-floor` (the Quest's usual) the shift is 0, so it never showed. Not a scale error.
**Fix:** `armBase()` gives the base in `root`'s space, like the hands (`teleop/web/xr-scene.js`). The rest checked out, none of it a scale error: the SO-101 model's links are the real arm's (11.60 and 13.50 cm, as XLeRobot and robot_MCP measured), the gripper point is LeRobot's (`gripper_frame_link`), WebXR and the brain both use metres with no factor anywhere, the 3D arm is the URDF at real size, and a test moves the hand 6 cm and gets 6 cm. So a real 1:1 that feels off is the real arm (the elbow sag, the height offset) or the lag: lab checks 7.2–7.4.

### 2026-11-16 — LeRobot's Isaac Teleop example writes into LeRobot's cache
**What:** reading `examples/isaac_teleop_to_so101` (for `docs/dev/existing-work-teleop-ai.md`): on its first run it downloads the SO-101 URDF to `HF_LEROBOT_HOME/robot-urdfs/so101/`, and `override_reset_pose.py` saves poses to `HF_LEROBOT_HOME/reset_poses/`. By default that's `~/.cache/huggingface/lerobot/`, the folder holding the green arms' calibration (read-only for lab-os, CLAUDE.md). The leader-arm path reads the calibration from there too.
**Fix:** not used yet. If it's ever tried, run it with `HF_LEROBOT_HOME` set to a lab-os folder, and only on `so101-white`.

### 2026-11-16 — The guard hook also blocks cloning LeRobot from GitHub
**What:** `git clone https://github.com/huggingface/lerobot.git` in the same command as `mkdir` (or a `>` redirect) was denied: "The green arms' calibration in LeRobot's cache is read only". The hook matches the text `huggingface/lerobot`, which is in the GitHub URL as well as in the cache path.
**Fix:** none needed. Clone it in a command of its own, with no `mkdir` and no redirect (the clone itself is allowed).

### 2026-11-14 — The designed hub's question and answer can't simply be pinned over an open page
**What:** for the docked core on an open page (its reply beside it), the reply (`#reply`) lives inside `#hub`, which is scaled, faded to 12 % and blurred while a page is open (`body.folded #hub`). A `position: fixed` child of a transformed, filtered parent is placed and blurred with it, so it can't just be repositioned with CSS.
**Fix:** like the core itself, the element moves: into `#dock-say` (beside `#orb-dock`, outside `#hub`) when a page opens, back to its old place when it closes (both looks). It sits bottom right, left of the core: never over the page's bar with STOP (the "Open on…" rule above). It covers a corner of the page for the 14 s the answer shows.

### 2026-11-14 — openWakeWord's voice-activity filter makes a noisy room worse
**What:** for the sensitivity setting, openWakeWord 0.6's own options were tried on the recordings (its package, on the Mac). Its Silero VAD filter (`vad_threshold` 0.3 or 0.5) left a clear "hey Jarvis" alone, but with the voice at 30 % under loud noise it turned a 0.98 score into **0.00**: the filter looks at the audio 0.3–0.6 s back and decides there's no speech. Its Speex noise suppression needs `speexdsp_ns` (a Linux C package). Also measured: a quiet voice alone scores the same as a loud one (the recording at 1 % loudness: 0.999); what lowers the score is noise relative to the voice.
**Fix:** neither is used. The sensitivity slider sets openWakeWord's threshold and patience (`ai/wake.py` → `SENSITIVITY`); the browser's own noise suppression already runs on the microphone. `docs/archive/guides-2026-11-25/voice.md` → "Sensitivity".

### 2026-11-14 — The Quest's missed wake word: the page's sound can stop without telling anyone (likely cause, not yet seen in the lab)
**What:** looking for why the Quest sometimes misses "hey Jarvis" while push-to-talk always works (entry 2026-11-13, now in `docs/archive/gotchas-out-of-date-2026-11-25.md`): the page sends the microphone through its WebAudio recorder. If the browser suspends the page's sound (the headset sleeps when taken off, or the browser loses audio focus) or mutes the microphone track, the recorder stops and nothing reaches the brain; the microphone counted as "open", so nothing tried again. A push-to-talk press resumes the sound (`unlock()`), which is why push-to-talk always worked and the wake word worked again after it. Not reproduced on a real Quest (no headset here): that's the code's only path where the wake word goes deaf while push-to-talk works.
**Fix (2026-11-14):** while the wake word is on, the page checks every second: no audio for 1.5 s or the sound not running → resume it, else open the microphone again; while it can't, the dot turns orange and the brain logs `voice: quest's microphone: …`; the brain also logs gaps in the audio and near misses (a score over 0.25 but under the threshold). If the Quest still misses with audio flowing and no near misses logged, it's something else (lab checklist part 10). Other things found on the way: the old wake turns waited 0.25 s for other screens even with one, and a noisy room could keep the page's silence watch from ever ending the question (20 s), both fixed.

### 2026-11-14 — A hearing's WebSocket close could hang until the server went away
**What:** writing the warm-hearing tests, one test's teardown took 2 minutes: `GeminiHearing.close()` cancelled its reader task and closed the socket right away, and the close waited on the still-cancelling reader until the (fake) service shut down. A test on `main` already took 31 s in teardown for a similar reason (not chased further).
**Fix:** `close()` waits for its cancelled tasks first, then closes with a 3 s limit (`ai/speech.py`).

### 2026-11-14 — The AI budget wasn't read live, though the docs said so
**What:** `docs/dev/chat.md` said raising `ai_budget_usd_month` un-pauses the chat with no restart, and the Settings page said "applies when the brain restarts". The second was true: the brain read the number once at start (`SpendLog(budget_usd=…)`).
**Fix:** quick job 5: `SpendLog(budget_from=config.ai_budget)` re-reads `place.yaml` each time it checks (a broken file keeps the last good number); the Settings field says "applies from the next question". (`load_place()` wasn't used for it: it logs a warning per unknown field on every call, and `/api/spend` is polled.)

### 2026-11-14 — The "Open on…" menu covered the module page's STOP
**What:** the first version of "Open on…" (step 8) opened under its button at the top right, which is exactly where every module page (teleop, monitor, AI Control) keeps STOP. The page is an iframe, so nothing in the hub can sit under it: while the menu was open, the first tap on STOP landed on the menu. Seen in a headless screenshot, not in the lab.
**Fix:** the menu opens on the left (under Back / the title) in both looks, and a tap on the page closes it. Rule for anything the hub draws over an open module: never over the page's bar on the right.

### 2026-11-14 — Headless Chrome: background tabs slow their timers, and `/json/new` drops `#skip`
**What:** testing several hub pages as devices in one headless Chrome. (1) Pages opened as tabs (`/json/new`) are background tabs except the last; their `setTimeout`s run late, so the designed hub's 0.7 s module-close animation hadn't finished when the next step clicked, and the module looked stuck open. Real devices are each the front window of their own browser. (2) `PUT /json/new?http://…/design#skip`: the HTTP client treats `#skip` as the request's own fragment and never sends it, so the page started at its start screen.
**Fix:** open each page in a window of its own (the browser's DevTools socket, `Target.createTarget` with `newWindow: true`), and pass the address there (or escape `#` as `%23`). Also found that way: while closing, the designed hub still told the brain it showed the page; it says "nothing" from the moment Back is pressed now.

### 2026-11-13 — The Newline's own Chrome: 44–59 fps on /perf, but the startup still lags, and no mic button
**What:** the Newline on an Ethernet cable from the lab desktop, its own Chrome at `http://<desktop>:8080`. `/perf`: average **43.8 fps** over 10 s, slowest frame 50 ms, canvas 2926×1646 (1463×823 at 2×, device pixel ratio 2.625), 108 dots, 3000 stars; **59 fps with 1000 stars**. The startup itself was still very laggy, so laggy that after the tap about half the animation never showed. The Newline's microphones work (Chrome's voice search understood well), but the hub showed **no mic button**: the page is `http://<ip>`, which isn't a secure page, so the browser hides the microphone (`docs/archive/guides-2026-11-25/voice.md` → secure pages). STOP from the Newline stopped the arm on the desktop.
**Fix:** open. The mic: Chrome's flag on the Newline (`chrome://flags` → "Insecure origins treated as secure" → `http://<desktop>:8080`). The lag: `/perf` is near fine with fewer stars, so the startup does more than `/perf` (focus step 12).

### 2026-11-13 — "Don't ask again" for the arm's move tools lasted one session
**What:** during the cube pick the builder told Claude Code not to ask again for the move tools. The next session asked again: nothing was saved, and the `ask` list in `.claude/settings.json` wins over a saved "allow" anyway (in Claude Code, ask beats allow).
**Fix:** decided 2026-11-13 to stop asking; since 2026-11-14 every brain tool is on `allow` in the repo's `.claude/settings.json` and nothing on `ask` (quick job 1; a test keeps it that way).

### 2026-11-12 — AI cube pick on so101-white: the gripper closed right next to the cube (open)
**What:** Claude drove the real `so101-white` through the MCP tools: pictures from both cameras, `home`, then a blue ~2.5 cm cube on the table. 10 moves after `home` brought the open gripper down beside the cube without bumping it. It closed at a reported (28.2, 7.7, 1.0) cm, tool angle 174°, all the way (7.8 % open: nothing in the jaws). Both cameras then showed the cube still in place, just past the jaw tips. Three things showed up:
- **The height reading looks 1–2 cm too low.** At `rest`, before anything moved, the gripper point read **z = −0.9 cm**, i.e. under the table. If the offset holds, "z 1.0" at the grip was really ~2.5–3 cm: the jaws passed over the cube's top. In the wrist picture at 30 % open, the moving jaw was drawn in front of the cube's edge, which fits. `move_to` can't go lower than `min_z_cm` (1.0), so it couldn't go lower to try again. Not yet checked by eye or with a ruler.
- **The elbow stays ~3° more bent than commanded, nearly every move.** 10 of 13 moves said `stopped_short` with `elbow_flex` 2.3–3.5° short (once also `shoulder_lift` 2.7°), the same sign every time, including holding still at `home` (43.3° for 40°). Moves near the table (z < 4 cm) were 0.9 cm off with no joint listed. So the "still open" part of the 2026-11-10 entry below looks like a steady sag (load or a servo deadband), not a one-off. Side effect: since nearly every move says "Check before gripping or moving on", the warning stops meaning much. (2026-11-20, quick job 77: a joint within 4° now counts as arrived; `move_to` still checks the gripper point within 0.5 cm.)
- **Placing the cube from the overhead picture was ~8 cm off.** From `so101-white-cam-a` alone, Claude marked the cube at (24, 13) cm; the wrist camera put it at roughly (30.5, 8). The camera's position relative to the arm isn't known, so a picture gives a direction, not a place. The wrist camera got there by small steps (look, move 2 cm, look).

Also: straight down was refused at (24.6, 0.2, 9) cm with 180° and at (29.1, 8.2, 5) with 179°; 170° worked.
**2026-11-24, seen again (tic-tac-toe):** at a reported z 0.9–1.4 cm the jaws closed above a 3 cm red piece, three times (the builder watched: "not reaching low enough"). The piece the stand camera put at spot 3 (15, 13) was between the jaws only at about (18.5, 11), so x and y were also ~3.5 cm off. `pick_at` also stopped at its first step: the arm sagged 1.6 cm short above the piece. The builder lowered the floor to 0.2 cm; quick job 106 measures the real numbers.
**Fix:** open. First check how high the jaw tips really are when the tools say z = 1 (ruler), and whether the cube sat beside the jaws or in line with them. Fix ideas are in `docs/plan/ideas.md` ("AI picking: height, sag and camera placement"). **2026-11-24:** the low height is fixed (the shoulder offset, the 2026-11-24 entry "The white arm's shoulder reads 4.7° forward"); the sag under load is still open. **2026-11-28:** that entry moved to `docs/archive/ideas-archived-2026-11-28.md`; the sag fix is now in `docs/plan/ideas.md` → "SO-101 AI/VLA control robustness".

### 2026-11-12 — Asked to say each move first, the AI made most moves without a word
**What:** in the same run the builder asked: "tell me before each move what you'll do. One move at a time." Claude (Fable 5.2) said what it would do before only 3 or 4 of its 17 moves (gripper included), and in chat it didn't wait for a go-ahead between moves. Each move was still a separate, small tool call with a look in between, but the builder couldn't follow along or stop a move before it started. Bad for the 2026-11-19 demo, where people follow the arm through what the AI says.
**Fix:** open. When asked, the AI writes one line before every move ("Next: lower 1.5 cm, straight down, to just above the cube"). An idea for making the tools do it is in `docs/plan/ideas.md` (same entry as above). **2026-11-28:** that idea is now its own entry, `docs/plan/ideas.md` → "Say before moving".

### 2026-11-12 — Custom three.js shaders mix colors in linear light; the hub's canvas mixes in sRGB
**What:** the VR jump's star lines and sky (custom `ShaderMaterial`s) used the theme colors as `THREE.Color`s, which three converts to linear light, and the output was converted back to sRGB. A 15 % cyan tint (the hub's `rgba(primary, 0.15)` over black) came out as a strong teal fog, the flash as gray, and faint line tails much too bright: "mostly black and white" in the headset.
**Fix:** the shaders mix in sRGB numbers, like the hub's canvas (`srgb()` in `hub/web/xr/stars.js`), and hand three `pow(color, 2.2)` before its `colorspace_fragment`. Also: WebGL draws lines 1 pixel wide whatever `linewidth` says (and the Quest the same), so the stars are camera-facing quads with soft edges, not `LineSegments`.

### 2026-11-12 — OpenAI's speech WAV says it's 25 hours long
**What:** the first live try of the `main` voice setup (OpenAI `gpt-4o-mini-tts`, `response_format: wav`): a 2 s sentence measured 89,478 s. OpenAI streams the WAV, so its header carries the "unknown length" placeholder (0xFFFFFFFF). The spend log prices spoken seconds, so every answer would have been logged at ~$22, and the $20 budget would have paused the chat after the first one. Browsers play such a file fine, so it doesn't show by ear.
**Fix:** the brain rewrites OpenAI's WAV with a correct header, and `wav_seconds` counts the bytes really there (`ai/speech.py`; a test with the placeholder header). Found before any OpenAI turn was logged.

### 2026-11-12 — openWakeWord's package doesn't install on Linux with Python 3.12
**What:** `openwakeword` 0.6.0 requires `tflite-runtime` on Linux (`platform_system == "Linux"`), which has no Python 3.12 build, and it pulls in scipy and scikit-learn. lab-os is Python 3.12 on the lab desktop.
**Fix:** lab-os runs openWakeWord's ONNX models itself with `onnxruntime` (`src/lab_os/ai/wake.py`, ~100 lines, the same streaming steps). Checked against the package (on the Mac, where it installs): the same scores on the same recordings (0.961 / 0.999 / 0.999 for "hey Jarvis", 0.000 for other speech). The models are in `models/openwakeword/` (non-commercial license).

### 2026-11-12 — Gemini's free key: 3 speech requests a minute per TTS model
**What:** making test recordings, the 3rd `gemini-3.8-flash-lite-tts` request within a minute got HTTP 429, "Generate content requests per minute limit exceeded on Free Tier", `quotaValue: 3`, `retryDelay: 53s`. A spoken answer uses 2 requests and the greeting 1, so the demo would go silent after about one question a minute. The limit is per model. **There's a daily one too: 10 requests a day per model** (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`, hit the same day while testing; `retryDelay` ~15 h, until midnight Pacific).
**Fix:** `speak:` in `models.yaml` lists four TTS models that work on the free key (`gemini-3.8-flash-lite-tts`, `gemini-3.8-flash-tts`, `gemini-3.1-flash-tts-preview`, `gemini-2.5-flash-preview-tts`: 2.7–4.2 s a sentence, same voices); one over its limit rests for its `retryDelay` and the next speaks (`speak_any` in `ai/speech.py`). `gemini-2.5-pro-preview-tts` had no free quota. A paid key (or OpenAI's) doesn't have this.

### 2026-11-12 — Gemini: hearing through a normal model takes ~10 s; its Live transcription model ~0.4 s
**What:** sending 4 s of speech to `gemini-3.5-flash-lite` (`generateContent` with the audio inline, "transcribe this") took 7–10 s for the words, far over voice's 2–3 s budget. `gemini-3.1-flash-lite` and `gemini-3.8-flash` were overloaded (503) on the free key, `gemini-omni-1.2-flash` over quota (429). Gemini's OpenAI-compatible address has no `/audio/transcriptions` (404).
**Fix:** `gemini-3.5-transcribe-live`, a transcription model on the Live API (a WebSocket, `bidiGenerateContent`; the key goes in the `x-goog-api-key` header): the words arrive while the audio streams in, and the final words ~0.4 s after the audio ends. Each pause ends a segment with its own final text, and the next segment starts fresh, so the brain joins them (`ai/speech.py`). Also: `gemini-3.8-flash-lite-tts` answers with a whole WAV (`audio/wav`), not raw samples; the code wraps raw ones only when the type says so.

### 2026-11-12 — Headless Chrome's fake microphone was silent on macOS
**What:** for a browser check of voice, Chrome ran with `--use-fake-device-for-media-stream --use-file-for-fake-audio-capture=<question.wav>`. The page got the microphone, but every sample was 0 (also with a plain `getUserMedia({audio: true})`), so the brain "didn't catch that". Without the file, the fake device's beep came through.
**Fix:** add `--disable-features=AudioServiceOutOfProcess,AudioServiceSandbox` (the audio service then runs inside the browser and can read the file). A 48 kHz WAV, with a second of silence before the speech. Then the whole push-to-talk turn worked headless with the real Gemini key.

### 2026-11-12 — The old guard hook blocked even *reading about* the calibration
**What:** building step 11, every shell command whose text contained `huggingface/lerobot/calibration` was denied, even a `python3 script.py` heredoc that only edited lab-os's own source files, and so were commands that merely mentioned a green serial number. The rule was "never touch the calibration", and a text match can't tell reading from writing.
**Fix:** since step 11 the hook (`.claude/hooks/guard.sh`, tests in `tests/test_guard_hook.py`) allows reads (`ls`, `cat`, `jq`, `diff`, `sha256sum`) under `~/.cache/huggingface/lerobot` and denies anything that could write, move or delete there (`rm`, `mv`, `cp`, `>`, `tee`, `sed -i`, `python`, `lerobot-*`, …); the green serials aren't blocked any more. Still a text match: `jq '.x > 1' <file there>` is denied too (the `>`). Edits with the editor tools aren't checked by the hook; `.claude/settings.json` denies `Edit(…/.cache/huggingface/lerobot/**)` for those.

### 2026-11-11 — The two training cameras share one serial number
**What:** (first seen 2026-10-28: Innomaker U20CAM-1080p, USB ID `0c45:6366`, which `lsusb` calls "Microdia Webcam Vitade AF"; each shows up as two `/dev/video*` entries; the white arm's two are the same model.) `ls -l /dev/v4l/by-id/` (it lists names, opens nothing) shows only `usb-Innomaker_Innomaker-U20CAM-1080p-S1_SN0001-video-index0/1` for **two** plugged-in Innomaker cameras: both report the serial `SN0001`, so the second one has no by-id link. `/dev/v4l/by-path/` shows both: sockets `usb-0:7` and `usb-0:8`. Cheap cameras often carry a placeholder serial like this.
**Fix:** tell identical cameras apart by socket (`by-path`), never by serial or index (until 2026-11-12 the whole camera model was blocked instead; since step 11 the training cameras are `borrowed`, by socket, and refused while another program has them open). The white cameras (same model) will need fixed sockets, e.g. on their own small USB hub (the powered hub on the shopping list, `docs/plan/log.md` → "Facts about the lab").

### 2026-11-11 — `/classic/teleop` threw an error since the speed control
**What:** `teleop-page.js` (shared by `/teleop` and `/classic/teleop`) set up the speed slider without checking it's there; the classic page has none, so the script stopped at that line ("Cannot set properties of null") and everything after it in that script didn't run there. Found by a headless Chrome check of every page.
**Fix:** the slider code skips a page without it.

### 2026-11-10 — `/teleop` on the Pi: no Full screen button
**What:** on `pi01`'s Chromium the hub went full screen, but the `/teleop` page opened on its own didn't, and it showed no Full screen button. The module pages only draw that button when the browser says full screen is available (`document.fullscreenEnabled` in `web/design/kit.js`), so the Pi's Chromium most likely said no there (not checked).
**Fix (2026-11-11):** every page now has the full-screen button from one helper (`web/fullscreen.js`); where full screen isn't possible it stays and says why (tooltip, and a note when pressed) instead of hiding. Meanwhile F11 on the Pi. Still to find out *why* the Pi said no: open `/teleop` there and press the button (or hover it); the reason it gives is the answer.

### 2026-11-10 — raspbot1 Wi-Fi: IWU-AI-LAB refuses it (open), its "Raspbot" hotspot works again
**What:** raspbot1 (a Raspberry Pi 5, hostname `yahboom`, kernel 6.6.31, Wi-Fi firmware 7.45.234 from 2021, NetworkManager 1.42.4) can't join IWU-AI-LAB, and for a while its own hotspot refused phones too. Found on the way:
- IWU-AI-LAB is "Enhanced Open" (OWE). The Pi's Wi-Fi driver (brcmfmac) can't do OWE, so a profile saved as OWE never connects.
- An earlier "make it open and connect" never ran: `sudo -v && nohup sudo … &` puts the sudo password prompt in the background, so the job just stopped and waited.
- The real tries (open profile, also pinned to the open access point D8:B3:70:6C:B9:CC, also with the "minimal" firmware 7.45.241) all ended `ASSOC-REJECT status_code=16 bssid=00:…`. The driver's debug log shows the firmware itself saying no within ~50 ms; no 802.11 reason code. IT says both MACs are registered. `pi01` (also a Pi 5) joins fine with newer software: kernel 6.18.34, firmware 7.45.265 (2023), NetworkManager 1.52.1.
- Hotspot: phones "asked for the password again" and the Pi logged no join attempt at all. That was after the hotspot had been restarted many times in one boot (OWE try, radio off/on, test hotspots). It works now (wpa-psk, rsn, ccmp, pmf off, band bg, channel 6, shared 192.168.1.11/24; a phone and the desktop joined, also after a reboot). Unknown whether the profile change or the reboot fixed it.
- Not the cause (they show up when things work too): dnsmasq's "chown of PID file failed", and brcmfmac's "vndr ie set error -52" / "set chanspec fail" on every hotspot start.
- Reloading the brcmfmac driver twice in quick succession hung the Wi-Fi chip ("dongle is not responding: err=-84"). Only a reboot fixed it.
- raspbot1's logs look 13 h ahead of the desktop: its time zone is Asia/Shanghai (UTC+8). The clock is right.

**Fix:** for OWE networks on a Pi, save the profile plain open: `sudo nmcli con modify IWU-AI-LAB remove 802-11-wireless-security` (worked on `pi01`). Run sudo commands in the foreground (or in one `sudo bash -c '…'`), never behind `&`. raspbot1 on IWU-AI-LAB: open. Suspected cause is its old software; untested next step `sudo apt install firmware-brcm80211` (offered 1:20240709-2~bpo12+1+rpt4, may not contain 7.45.265). Its IWU-AI-LAB profile is open with autoconnect off; debug log `~/iwu-debug-2026-11-10.log` and profile backups `~/Raspbot-working-2026-11-10.nmconnection`, `~/IWU-AI-LAB-2026-11-10.nmconnection` are on the Pi. Left as they were: the Raspbot profile's gateway 192.168.1.0 (bogus, adds a dead default route), and the old Yahboom / Yahboom3 Wi-Fi profiles outrank Raspbot (priority 4 and 6 vs 2). Reaching it by cable: `docs/archive/guides-2026-11-25/network-setup-checklist.md` → Step 2.

### 2026-11-10 — The Pi's browser "kept loading" the hub: it was waiting for a password
**What:** on `pi01`, `http://192.168.7.72:8080/monitor` kept loading. The brain saw the Pi connect but never send a request: Chromium on Raspberry Pi OS was waiting behind a password prompt (most likely "Unlock login keyring", asked when Chromium first starts). The Pi also didn't reach the desktop by its name (`ai-comp-lab-ubuntu-76358.iwu.ai.lab`); the IP address works.
**Fix:** answer the prompt (the Pi user's password). For a screen that starts the hub by itself, start Chromium with `--password-store=basic` (or give the keyring an empty password), so nothing waits for a person.

### Seen once, 2026-11-10: one test failed in a full run on `main`, then 9 runs passed
**What:** `uv run pytest` once ended "1 failed, 341 passed" right after PR #29 was merged (the lab brain was running with `--host 0.0.0.0` at the same time); the failing test's name wasn't captured, and it never came back. Probably a timing-dependent test. If it shows up again, note its name here.

### 2026-11-10 — `move_to` said "arrived" 1.6 cm short of the target (real so101-white)
**What:** blind cube test (cube "10 cm in front"), the AI driving the real `so101-white` through the MCP tools. Close to the base, straight-down picks are out of reach (refused down to ~16 cm at 180°); the nearest the IK offered was (10.9, 0, 2.1) cm at 172°. Asked for (11, 0, 2.1), the arm reported "arrived" at (12.6, 0.1, 2.5) at 166°: elbow and wrist short of the command, the arm folded near its limits. The gripper closed 2.7 cm past where the cube would be, and the blind AI couldn't tell.
**Fix (2026-11-11, not yet tried on the real arm):** moves now read the motors after arriving and say `stopped_short` with how far (`off_by_cm`, `joints_short_deg`, a sentence) instead of "arrived" (`docs/guides/ai-control.md`). Found on the way, a likely cause: when an AI move reached its last waypoint, the next tick froze the arm, and the SO-101's freeze writes "hold where the motors are **now**". A joint still trailing its command (load, near a limit) was locked short there. Now the move keeps sending its target for 0.5 s before the freeze. Also: while driving, the SO-101 driver's `read_joints` returns where it *told* the motors to go, so "arrived" never saw the miss; the check uses `read_measured`. Still open: whether the rest of the miss is load, a servo deadband or the arm touching itself. Cameras (focus step 3) let the AI see it. **2026-11-12:** the elbow came up ~3° short on nearly every move of the cube pick (entry above), so it looks steady, not a one-off.

### 2026-11-10 — LeLab saves raw ttyACM names, and the white arm was its "leader"
**What:** the training project's LeLab keeps its ports as `/dev/ttyACM0` (leader) and `/dev/ttyACM1` (follower). With only `so101-white` plugged in, the white arm was `ttyACM0`: LeLab started then would have treated it as the green leader. The numbers follow the plug-in order.
**Fix:** the training launcher (`lab-os green`, `docs/archive/guides-2026-11-25/green-launcher.md`) refuses unless exactly the two green arms are plugged in, LeLab's ports are those two, and they're the same way round as the last good start.

### 2026-11-10 — Quest teleop: the SO-101 stretched out its elbow and went into the table
**What:** after a while of Quest teleop, `so101-white`'s elbow straightened and the arm hit the table. Reproduced offline (a wandering hand through `ClutchMapper` + the SO-101 model): with the hand 2 m forward, shoulder_lift 89°, elbow −75° (straight is −90°), the gripper 8.6 cm *below* the table. Nothing knew where the table was, and relative control lets the arm wander as the hand re-grabs. Also, each joint's speed was limited on its own, so at low speed the joints arrived at different times and the gripper didn't move along the hand's line ("doesn't follow exactly").
**Fix:** the IK mapping keeps the gripper and wrist `floor_m` (1 cm) above the base's bottom (the table) and slips there like a joint limit; a step that would dip goes as far as it can; all joints slow down together. (A rule keeping the elbow 15° from straight was tried and dropped the same day: the builder found it got in the way of some movements.) Tuning: `docs/guides/quest-setup.md` → "Tuning". Still possible: the real arm sags when stretched out flat near the table; raise `floor_m` if it touches.

### 2026-11-10 — Editing `.env` does nothing until the brain restarts
**What:** the hub's core stayed red and the brain kept trying OpenAI ("OpenAI refused the API key") although `OPENAI_API_KEY` was already commented out in `.env`: the brain had started before that edit, with a placeholder key still in `.env`. `.env` is read once, at start. The core also said "No answer" for this standing problem, and the ⏻ button couldn't clear it (the page copies the brain's state every 3 s).
**Fix:** restart the brain after editing `.env`. The designed hub now says "AI not connected" with the brain's sentence for a standing problem; "No answer" is only for a question that failed.

### 2026-11-10 — Hyperspace stutters in Firefox on Linux, smooth in Brave and VS Code
**What:** the jump draws 3000 stars as up to ~36,000 short lines per frame on a 2D canvas. Chromium (Brave, VS Code) draws canvases on the graphics card; Firefox on Linux often doesn't (`about:support` → "Canvas backend"). Headless Chromium without a GPU: 3000 stars ≈ 30 fps, 1500 ≈ 41, none ≈ 60.
**Fix:** the jump measures its own frame rate: under ~40 fps it drops a fifth of the stars at a time (not below ~1000) and keeps that for the next jump; `reduced` detail starts with half. If Firefox is still choppy, use Brave or Chrome on that screen, or check `about:support` for hardware acceleration. (Since issue #464, 2026-12-03, the browser keeps the count after a reload too: the entry of that day.)

### 2026-11-10 — A second `lab-os serve` took the first one's AI-tools port, and the whole brain quit
**What:** with one brain already running (`lab-os serve --persona jarvis`, port 8080 + MCP 8081), a second one on `--port 8090` died at start: its MCP server couldn't bind 8081, and uvicorn calls `sys.exit()` when it can't bind, which ended the whole program with a long traceback.
**Fix:** the brain now catches that, logs "AI tools (MCP) are off: port 8081 is in use …" and runs on without them (`/api/ai-calls` says `mcp: null`). A taken hub port now stops with one sentence instead of a traceback. Two brains on one computer: give the second `--port` and `--mcp-port`.

### 2026-11-10 — The side view bent when the arm turned
**What:** AI Control's side view measured each joint's distance from the URDF base origin, but the SO-101's pan axis sits 3.9 cm in front of it (and the arm 1.8 cm to the side), so at `shoulder_pan` 60° the drawing shrank by up to 2 cm.
**Fix:** distances are measured along the arm's facing direction from the pan axis (`side_view_cm` in `hub/server.py`); a test turns the arm and checks the shape stays.

### 2026-11-10 — Gemini's free model takes 6–15 s per answer
**What:** with the `backup` setup (`gemini-3.5-flash-lite`, free key) a two-word answer took ~6 s, and a question that needs a look-up (`project_status`) ~13 s: ~7 s to decide on the tool, ~6 s to answer. A check after 9 s looked like a hang.
**Fix:** none needed in code (the page says "Looking up the current focus…" meanwhile). Expect it when demoing on the free key; the paid OpenAI `main` setup is usually faster. Test scripts wait 20 s+ for an answer.

### 2026-11-10 — Steps "built and tested" still counted as not done
**What:** the Current Project panel said "Step 1 of 10" although steps 4–6 were finished: the panel only counts a step as done when its line in `docs/plan/current-focus.md` says `(done YYYY-MM-DD)` right after the bold title; the status lines underneath don't count.
**Fix:** marked 4–6 `(done 2026-11-10)`. When a step is finished, add the `(done …)` mark (step 1 waits for its Newline check).

### 2026-11-10 — The live status line floods a narrow terminal
**What:** `lab-os serve` printed teleop's status line (`right: no controller | FROZEN | arm +0.0 -20.0 …`) 10 times a second, redrawn with `\r`. In a narrow terminal (VS Code's panel) the line wraps, and `\r` only goes back to the start of the last wrapped row, so every redraw added new lines: a constant stream.
**Fix:** `lab-os serve` doesn't print it unless `--status-line` (the hub shows the state). When it's on (also `lab-os-teleop`), it's cut to the terminal's width, drawn only when it changes, and never written when the output isn't a terminal.

### 2026-11-10 — The key went into the place template's `.env`, so the chat had no key
**What:** the hub's chat said it wasn't connected although a Gemini key had been saved. The key was in `src/lab_os/place_template/.env`: the template folder has a `.env.example` that said "Copy to .env (in this folder)", so it was copied right there. The lab's place reads the `.env` in the repo's **top folder**; nothing said that file was missing. Worse, `lab-os new-place` copied everything in the template, so the real key would have been copied into every new place folder.
**Fix:** the key file moved to the repo's top folder. `new-place` never copies a `.env` (only `.env.example`); the brain logs a warning naming the `.env` it looked for when there's none, and the chat's "isn't set up" sentence names the full path. The template's `.env.example` now says to copy it in the new place's folder, not in lab-os's template.

### 2026-11-09 — Gemini refuses a tool round without its thought signature
**What:** through Gemini's OpenAI-compatible address, the first request with tools worked (the model asked for `project_status`), but sending the tool's result back failed with HTTP 400 "Function call is missing a thought_signature in functionCall parts". Gemini attaches `"extra_content": {"google": {"thought_signature": "…"}}` to each streamed tool call (and no `index`), and wants it back on the assistant message's `tool_calls`. OpenAI sends no such field. Google's thought-signature page only covers its own Interactions API.
**Fix:** the client keeps any `extra_content` of a tool call as is (`ToolCall.extra`) and the chat sends it back (`ai/chat.py`). A test's fake service sends one like Gemini.

### 2026-11-09 — Gemini's free key: gemini-3.8-flash overloaded, flash-lite answers
**What:** with the builder's free Gemini key, `gemini-3.8-flash` answered HTTP 503 "This model is currently experiencing high demand", then on retry sent nothing for 30 s. Listing the models (the brain's connection check) worked, so the status said "connected" while answers failed. `gemini-3.5-flash-lite` answered at once through the same OpenAI-compatible address, with token counts.
**Fix:** `backup` uses `gemini-3.5-flash-lite`. A 5xx now shows "… is busy or having trouble right now". The connection check only proves the address and key, not that the model has capacity.

### 2026-11-09 — OpenAI's gpt-6-luna: tools on Chat Completions only with `reasoning_effort: none`
**What:** per OpenAI's model page, `gpt-6-luna` supports function calling on Chat Completions only when `reasoning_effort` is `none` (the Responses API has no such limit). It also defaults to `medium` reasoning, which is slower and bills reasoning tokens as output. Gemini's OpenAI-compatible address wants `max_tokens`, OpenAI's newer models `max_completion_tokens`.
**Fix:** each setup in `config/models.yaml` carries its own `options` (sent as they are): `main` has `reasoning_effort: none` + `max_completion_tokens`, `backup` has `max_tokens`.

### 2026-11-09 — llama.cpp's server and the hub both default to port 8080
**What:** `llama-server` (the `local` setup's alternative to Ollama) listens on 8080 by default, which is `lab-os serve`'s hub port; whichever starts second fails.
**Fix:** start llama.cpp with `--port 8082` and use `http://127.0.0.1:8082/v1` in `models.yaml` (Ollama's 11434 doesn't clash).

### 2026-11-09 — A test that drives the CLI with a real arm's name can reach the real driver
**What:** a new test switched to a home config folder, then called `cli.main(["serve", "--arm", "so101-white"])` expecting "not at this place". But `serve` without `--config` switches back to the repo's `config/` (the lab), where `so101-white` is active, so it built the real `SO101Arm` and tried its port. On the Mac the port wasn't there (LookupError); on the lab desktop with the arm plugged in it would have opened it.
**Fix:** CLI tests pass `--config` explicitly, and tests that name a real arm replace the drivers (`SO101Arm`, `XArm`) with one that fails the test if it's ever made (`tests/test_config.py`).

### 2026-11-09 — `mcp` 2.x: FastMCP is now MCPServer, and plain exceptions lose their message
**What:** `uv add mcp` installed 2.3.0, where `mcp.server.fastmcp.FastMCP` (in most examples online) is gone: it's `mcp.server.mcpserver.MCPServer`. A tool that raises an ordinary exception reaches the AI only as "Error executing tool …", without the reason. Also, its `run_streamable_http_async()` starts uvicorn, which takes over Ctrl+C.
**Fix:** pinned `mcp>=2.3,<3`. Refusals are raised as `mcp.server.mcpserver.exceptions.ToolError("Refused: …")`, which keeps the text. The brain runs uvicorn itself with signal capture switched off (`tools/mcp_server.py`), so Ctrl+C still stops the whole brain.

### 2026-11-09 — Near full stretch, 1 cm of gripper motion needs ~20° of joint motion
**What:** On the SO-101, moving the gripper straight forward toward full reach, the IK's joint change per 1 cm grows from ~5° to ~18° (the arm is nearly straight). Moving between waypoints that far apart in joint space bends the gripper's path off the straight line, and a simple "big jump = flip" guard at 15° refused reachable points.
**Fix:** `move_to` splits any 1 cm step needing more than 5° into smaller IK-solved steps; only more than 30° per cm counts as a flip and is refused (`tools/robot.py`).

### 2026-11-09 — Ctrl+C tests: background jobs from a script ignore SIGINT
**What:** A server started with `&` from a non-interactive shell (as Claude's tool calls are) inherits SIGINT as *ignored*, so `kill -INT` does nothing and Ctrl+C handling looks broken.
**Fix:** test Ctrl+C from a launcher that resets the signal (`subprocess.Popen(..., preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))`), or in a real terminal.

### 2026-11-09 — Headless Chrome refuses full screen and pointer lock
**What:** In headless Chrome (`--headless=new`), `requestFullscreen()` and `requestPointerLock()` are refused even after a real (DevTools-sent) click. So the hub's tap 1 takes its "can't go full screen" path (straight to tap 2), and teleop's Desktop control never starts. Not a bug in the pages: the standalone `/teleop` page behaves the same.
**Fix:** for headless checks, fake both APIs before the page loads (DevTools `Page.addScriptToEvaluateOnNewDocument`: define `document.fullscreenElement` / `pointerLockElement` getters, patch `Element.prototype.requestFullscreen` / `requestPointerLock` to set them and fire `fullscreenchange` / `pointerlockchange`; patch the prototype, because `document.documentElement` doesn't exist yet when the script runs). The real two-tap check happens on the Newline. (Seen again 2026-11-10 with the designed hub, which logs `hub: no full screen` and starts anyway.)

### 2026-11-09 — `gh pr edit` fails on this repo
**What:** `gh pr edit <n>` (GitHub CLI 2.45, Ubuntu's package) stops with `GraphQL: Projects (classic) is being deprecated … (repository.pullRequest.projectCards)`: this old `gh` still asks GitHub for the retired "classic projects" field. Nothing is changed. Checked on PR #3.
**Fix:** use the REST API through `gh api`:
```bash
gh api -X PATCH repos/IWU-AI-Lab/lab-os/pulls/<n> -f body="..."      # or -f title="..."
gh api -X PUT repos/IWU-AI-Lab/lab-os/pulls/<n>/merge -f merge_method=merge
```
(`gh pr create`, `gh pr view --json …` work.) A newer `gh` (GitHub's own apt repository) likely fixes it.

### 2026-10-29 — wrist_roll turns the opposite way on the SO-101 and the xArm
**What:** The "shared convention" (`robots/xarm.py`) says +wrist_roll is counter-clockwise from above. The SO-101 URDF does the opposite: with the gripper pointing up, +wrist_roll is **clockwise** from above (checked two ways with forward kinematics). Other joints agree (+pan = the arm's right; +lift/elbow/wrist_flex tilt forward/down). Also: the SO-101's zero pose is an "L" (upper arm up, forearm and gripper forward), not upright like the xArm, and a gripper pointing straight down sits at the ±180° wrap of a plain `atan2` tilt angle.
**Fix:** each arm's kinematics carries `roll_sign` (xArm −1, SO-101 +1), used by the IK teleop instead of one global setting; the SO-101's tool angle runs −90…270 so "pointing down" (180) never wraps. Whether LeRobot's degrees match the URDF's signs is **not yet checked on the real arm**.

### 2026-10-29 — LeRobot's motor setup and calibrate do more than they say
**What (read in LeRobot 0.6.1's source, not seen on hardware):** (1) `setup_motor` looks for "the" motor with a broadcast ping and silently takes the *first* answer, so with two motors plugged in it can renumber the wrong one. (2) `lerobot-calibrate` first calls `connect()`, which writes PID/torque settings and **switches torque on** (motors hold, or jump to a stale goal) before `calibrate()` switches it off again. (3) `wrist_roll` isn't range-measured: it gets the full 0..4095 (±180°).
**Fix:** `lab_os.robots.so101_setup` scans all baud rates first and refuses unless exactly one STS3215 answers; it then verifies the new ID. Its `calibrate` only opens the bus and calls `calibrate()` (torque never on), and closes with torque off. Wrist roll limits come from the SO-101 driver's soft limits, not the calibration.

### 2026-10-29 — LeRobot is ~5 GB, and a plain `uv sync` uninstalls it
**What:** `lerobot[feetech]` 0.6.1 pulls in 61 packages, mostly PyTorch 2.11 with CUDA 13: `.venv` went from 51 MB to 4.9 GB (NVIDIA libraries 2.7 GB, torch 1.1 GB, triton 0.6 GB; LeRobot itself 7 MB). Importing LeRobot's SO-101 classes takes ~3 s and loads torch. It's the optional extra `so101`, so CI and other machines skip it. But `uv sync` makes the environment match *exactly* what was asked, so a plain `uv sync` on the lab desktop **removes** LeRobot and torch again (`uv run` doesn't remove anything).
**Fix:** on machines that drive an SO-101: `uv sync --extra so101` (or `./scripts/install.sh --so101`). Commands that need it say so: `uv run --extra so101 …`. (2026-11-26, quick job 150: `./scripts/install.sh` installs the extra by default; `--no-so101` leaves it out. `uv run` does not remove it: it only adds.)

### 2026-10-29 — The snap `uv` can't run inside Claude Code's shell
**What:** `/snap/bin/uv` (first on PATH) fails in Claude's sandbox with "snap-confine is packaged without necessary permissions". `~/.local/bin/uv` (the installer's copy) works. Same family as the sudo gotcha below (the "no new privileges" flag).
**Fix:** Claude calls `~/.local/bin/uv`. In a normal terminal either works.

### 2026-10-29 — so101-white's board looks almost like green's
**What:** The white follower's controller board is the same chip (`1a86:55d3`, "USB Single Serial") with serial `5B41532410` (until 2026-10-30 it was `5B41532183`, now the spare/leader board: the two white boards are easy to swap by accident, and lab-os then refuses the port until devices.yaml is updated); green's are `…1599` and `…3501`. All start with `5B4153`.
**Rule:** always compare the last digits; use the full `/dev/serial/by-id/` path from `config/devices.yaml`. Green and its cameras were unplugged by the builder (who also owns the green project) for the white setup.

### 2026-10-29 — xArm: the shoulder→elbow servo cable snapped during hand calibration
**What:** While the builder moved the joints to their ends by hand (servos limp) for `calibrate`, the cable from the shoulder servo to the elbow servo snapped (a spare was available). Joints pushed to their extremes stretch or twist the servo cables; the calibration also came out at (or past) the full servo range for base, elbow and wrist roll. Earlier teleop had driven base and wrist roll to ±116°.
**Fix:** calibrate only to where the cables are still slack, not the mechanical end; for teleop, keep base, shoulder, elbow and wrist roll well inside the measured range (edit `calibration/xarm1/limits.yaml`). Check cable routing before long sessions.

### 2026-10-29 — Quest IK: wrist roll was mirrored
**What:** On the Quest (software xArm), rolling the controller clockwise rolled the gripper counter-clockwise. +wrist_roll is counter-clockwise *seen from the gripper tip*; the operator looks along the gripper from behind, the opposite way.
**Fix:** `MappingConfig.ik_roll_sign = -1` for IK mode (`test_rolling_the_hand_counter_clockwise_rolls_the_gripper_the_same_way_as_seen`). Joint-space mode (SO-101 fake) still uses `signs["wrist_roll"]`; check it when the SO-101 is driven.

### 2026-10-29 — Quest 3 over USB without developer mode: only Quest Link, no adb
**What:** `adb devices` listed nothing. The desktop sees the Quest 3 (`2833:5010`), but its USB interfaces are only Quest Link ones ("XRSP", "Crosswind", "Highwind"); an adb interface (class ff, subclass 42) appears only once developer mode / USB debugging is really on. The headset setting "USB connection for apps" doesn't add it. Developer mode can only be switched on from the phone that owns the headset's Meta account, which the builder doesn't have; the Quest also can't join the university network (IT).
**Fix (done 2026-10-29):** any phone signed into the headset's Meta account can switch developer mode on: the builder installed the Meta Horizon app, signed in as the lab account (adding their own phone number, removable later), turned developer mode on, and `adb devices` then listed the headset. Other options that were considered: the account owner enables developer mode once (then the USB route works with no code), or one Quest is factory-reset onto the lab's own account (professor's call), or a private network (phone hotspot / travel router) with the laptop as brain and a guarded LAN mode. Check from Linux without opening anything: `ls /sys/bus/usb/devices/*/` for idVendor 2833 and its interfaces' `bInterfaceSubClass`.

### 2026-10-29 — xArm servos report negative positions when pushed past 0 by hand
**What:** The first hand calibration saved shoulder_pan and elbow_flex lows of −15600°. Pushed past the end of their range, the servos report a slightly negative position (e.g. −36), which the driver read as unsigned (65500). The loader then clamped −15600 to −120°, so those two joints had **no real limit** on that side.
**Fix:** positions are parsed as signed 16-bit; the calibration ignores impossible readings; the loader replaces any side that's far outside the servo range with the safe default (and logs it). Re-run the calibration to measure those two sides properly.

### 2026-10-29 — xArm jogging was choppy, needed re-pressing, and servos went limp
**What (builder):** keys moved the wrist in steps; sometimes a key had to be released and pressed again; sometimes motors went limp. **Causes:** (1) each command aimed only ~0.25° ahead with a 100 ms move, so the servo sat inside its deadband (it ignores errors of a few units) and moved in jerks; (2) every 0.25 s a real position read blocked the teleop loop for 10-100 ms (and reads compete with moves on this board), so input looked stale → dead-man freeze → "release first"; (3) limits were the servo's full ±120°, beyond where joints hit something, so a held key drove servos into hard stops → stall protection → limp. Found afterwards: base at +116.6°, wrist roll at −116.4°.
**Fix:** `XArm` now runs its USB I/O in a worker thread (never blocks the loop), doesn't read while moving (tracks where the servo should be instead), and aims `lead_s` = 0.3 s ahead while a joint moves, so servos run continuously; release/STOP sends "hold here" at once. Measured after: 18° jogs land within 0.1-0.3° (before: 1-3° short). Limits: safe defaults from the builder's grab script until `calibration/xarm1/limits.yaml` is measured by hand (`uv run python -m lab_os.robots.xarm calibrate`, servos limp, no motion).

### 2026-10-29 — A joint outside its limits jumped into range on the first key press
**What:** With the new, tighter xArm limits, the arm was found outside them (base +116°, limit 72°). The shared soft-limit helper widened the range to include the current position, then clamped it back to the limits, so the first jog pulled base 62° and wrist roll 44° toward the range (speed-capped at ~24°/s, but not what was asked). Caught in Claude's real-arm test.
**Fix:** a joint may always stay where it is and move back toward its range, never further out (`soft_bounds`, the xArm driver and the fake arm all follow this rule; `test_jogging_from_outside_the_limits_never_jumps`).

### 2026-10-29 — xArm position replies sometimes take >100 ms or skip a servo
**What:** With a 100 ms timeout only ~13/20 reads answered; with 150 ms, 18/20, and two replies lacked the shoulder servo (5). Reads now happen only in the worker thread, so a longer timeout costs nothing.
**Fix:** `read_timeout_s = 0.15`; incomplete replies still count as failed reads.

### 2026-10-29 — Headless test browsers outlived their tests for days
**What:** Headless Brave instances from Claude's 2026-10-24 tests were still running 5 days later; their pages kept auto-reconnecting to `localhost:8090`, and one took **control** of a fresh test server, so the real-arm test's input was (correctly) ignored. A plain `terminate()` of the browser leaves its renderer processes alive.
**Fix:** test scripts start the browser in its own process group and kill the group. Before a real-arm test, check who is connected: `ss -tnp | grep :8080` (or the test port), and the page's "Control" field.

### 2026-10-29 — A display bug stopped the teleop loop
**What:** The terminal status line assumed every input is a controller frame; the first `joint_input` raised inside `on_tick`, which ran outside the loop's error guard, so the loop task died silently (page "holding", arm never moving).
**Fix:** the printer handles joint input, and `on_tick` errors are logged without stopping the loop. Rule: nothing cosmetic runs unguarded in the arm loop.

### 2026-10-29 — Claude's headless browser tests connected to the builder's own server
**What:** Claude's test pages used port 8080 while the builder had `lab-os-teleop serve` running there (software arm, so harmless), and a test page took control from the builder's tab for a moment.
**Fix:** Claude's tests use another port (`--port 8090`). Check `ss -ltnp | grep 8080` before assuming a server is your own.

### 2026-10-29 — xArm IK: small reach, and tilt is the first thing given up
**What:** The xArm reaches only ~0.34 m from its shoulder (links 101 + 95 mm + 145 mm to the gripper). Near full stretch, a hand move can't keep both the gripper's position and its tilt, so the IK keeps the position and lets the tilt change; past full stretch the clutch slips (no wind-up). Tilting the gripper *about its grip point* takes big joint moves (20° of tilt ≈ elbow +34°, wrist −52°), because the wrist swings around that point. Also: upright (all zero) everything is on the base axis, so sideways hand motion can't turn the base until the arm bends forward a bit.
**Fix:** none needed; start teleop from a bent pose. If tilt-about-the-grip feels too wild on the real arm, pivot about the wrist instead (smaller `tool` length in `XArmKinematics`).

### 2026-10-29 — Brave's cache served old pages to Claude's headless checks too
**What:** A reused headless-Brave profile showed an old `index.html` (no STOP button) even after the server sent `no-cache`: files cached before the header existed stay "fresh" by the browser's own guess. Confirms the stale-cache explanation for the Firefox problem below.
**Fix:** after updating the server once, reload with Ctrl+Shift+R (or clear the site's cache) one time; from then on `no-cache` makes the browser re-check every file.

### 2026-10-29 — Teleop page broken in Firefox, fine in Brave/VS Code (cause not yet confirmed)
**What:** With `--arm xarm1`, Firefox showed "—" values, no 3D model and no clutch; the same server works in headless Brave (status, model and joints all fine). **Likely cause (?):** the server sent the page's scripts without `Cache-Control`, so Firefox kept using old cached copies (from before the xArm work) for hours. Also found: an exception in the teleop loop (e.g. the arm not answering) silently ended the loop task, so pages stayed "connected" but nothing moved.
**Fix:** every page/script/model response now has `Cache-Control: no-cache` (re-check, cheap 304); the loop freezes the arm and keeps running on errors; a failing status read is logged, not fatal. If Firefox still misbehaves: Ctrl+Shift+R, then F12 → Console for the error. Firefox can't be tested headless from Claude's sandbox (snap).

### 2026-10-28 — Two Claude sessions in one folder switch branches under each other
**What:** A coding session and a planning session both worked in `lab-os/`. The coding session switched the folder to `xarm-driver`, so the planning session's doc commits landed there instead of on its own branch (nothing lost, but confusing).
**Fix:** One folder per session, via **git worktrees** (several folders on the same repo, each on its own branch). Coding: `lab-os/`. Planning: `lab-os-planning/` on branch `planning`. See `docs/dev/dev-setup.md` → "Branches and folders".

### 2026-10-27 — xArm driver: the `hidapi` wheel can't open the arm on Linux; use `hid`
**What:** PyPI's `hidapi` ships wheels for Linux/Windows/macOS, but its Linux build uses the *libusb* backend: it needs access to `/dev/bus/usb/…` (root-only), so `enumerate()` returns empty serial/product strings and `open()` fails ("open failed"). Our udev rule only covers `/dev/hidraw*`. The `xarm` PyPI package is an unmaintained 5-file wrapper (imports `hid` without declaring it), so we don't use it.
**Fix:** use the `hid` package (ctypes over the system hidapi, MIT, "OS Independent"). On Linux it uses the hidraw backend, which the existing udev rule + `libhidapi-hidraw0` already cover; `enumerate()` then shows manufacturer/product/serial. **Open for Windows/macOS:** `hid` needs the hidapi library installed there (`hidapi.dll` on PATH / `brew install hidapi`); not yet tested. Alternative: the `hidapi` wheel (bundles the library everywhere) plus a second udev line for `SUBSYSTEM=="usb"` on Linux.

### 2026-10-27 — xArm read speed: ~29 reads/s, with periodic lost replies
**What:** One request for all six servos takes a steady ~30 ms (median 29.9, worst 32 ms), i.e. ~29–33 reads/s, so a 30 Hz limit is plausible (probably the HID polling interval). Also ~8 requests per 5 s get no reply within 100 ms (same count on three runs); the next read works. Raw positions + battery (8.07 V) read fine. Commands/s and command→motion delay are still unmeasured (motion test).
**Fix:** the driver raises `TimeoutError`; callers must tolerate it (retry). Cause of the lost replies unknown: ideas are the stale-report drain racing a late reply, or the device skipping a poll.

### 2026-10-27 — xArm ignores move commands while it's being polled fast
**What:** The first motion tests "didn't move": the board accepted every move command (no error) but no servo moved, because the test polled positions every ~0.01–0.09 s. With polls every 0.25 s (or none), every move worked: gripper, `wrist_flex` and `wrist_roll`. The command bytes are identical to the `xarm` library's (which worked on the builder's Mac), padded or not, so it wasn't the OS or library. Also: while servos move, many position replies are missing or leave out the moving servo.
**Fix:** with motion on, `XArm` paces bus reads (`min_read_interval_s = 0.25`; faster calls get the last reading) and treats incomplete replies as timeouts. The exact limit between 0.09 and 0.25 s is unmeasured.

### 2026-10-27 — xArm servos are limp after power-on; the board's "Run" button poses the arm
**What:** After switching on, all servos were limp (position reads still worked). The board's "Run" button plays its stored action and stands the arm upright (all joints ~500), which also powers the servos. Not yet checked: whether a USB move alone wakes limp servos (the tests before "Run" were also polling too fast to tell). Note "Run" **moves the arm by itself**.

### 2026-10-27 — xArm motion numbers (first test, arm upright)
- **Delay:** first visible motion 0.25–0.8 s after a 1 s move command (polling at 0.25 s, so coarse). Slow for teleop; measure it properly (e.g. camera) later.
- **Stops short:** gripper ~12–15 units of a 40-unit move (repeated cycles crept it closed 593 → 645); `wrist_flex`/`wrist_roll` 3–6 units; base/shoulder/elbow 1–5 units. Probably servo deadband/load.
- **Base, shoulder, elbow** (+40 units over 1 s and back, arm upright): all three move smoothly and track the 1 s duration, already moving at the first poll (0.26 s).
- **Streaming:** 40-unit ramps over 2 s sent as 100 ms moves at **20 and 50 commands/s** were followed and ended within ~5 units. Sending is cheap (~490 writes/s possible); the limit is the servos, not USB.

### 2026-10-27 — xArm joint directions: base and elbow are reversed vs. the SO-101 convention
**What:** Watched by the builder, +40 raw units from upright: base turns counter-clockwise from above; shoulder, `wrist_flex` tilt toward the **controller-board side**; elbow tilts away from it; `wrist_roll` turns counter-clockwise from above; gripper closes (builder's script: 302 open, 750 closed). The arm has no obvious front, so **"front" = the board side** (stand there when calibrating teleop).
**Fix:** `SIGNS` in `robots/xarm.py`: pan −1, lift +1, elbow −1, wrist_flex +1, wrist_roll +1 (shared convention: +pan to the arm's right, +lift/elbow/wrist_flex forward, +roll counter-clockwise from above). Gripper mapped 750 → 0° (closed), 302 → 90° (open).

### 2026-10-27 — The xArm 1S is a HID device, and `lsusb` calls it an "LED badge"
**What:** The xArm doesn't appear under `/dev/serial/by-id/`. It's a USB HID device (like a keyboard), `/dev/hidraw*`. `lsusb` names its ID `0483:5750` "STMicroelectronics LED badge", because that's a generic chip-maker ID that other gadgets share. Its own strings say manufacturer "Hiwonder", product "xArm", serial `720710C0D60063300023D4D4`. By default only root can open `/dev/hidraw*`.
**Fix:** Identify it by USB ID **plus** product/serial, not the ID alone. One-time setup on each Linux brain (normal terminal, not Claude's):
```bash
sudo apt install libhidapi-hidraw0 libhidapi-libusb0
echo 'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="0483", ATTRS{idProduct}=="5750", MODE="0666"' | sudo tee /etc/udev/rules.d/99-xarm.rules
sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=hidraw
```
Then unplug and re-plug the xArm's USB.

### 2026-10-27 — The lab Quests' Meta account is tied to classmates' phones
**What:** All 3 Quest 3s are owned by one informal "AI lab admin" Meta account; its sign-in/verification goes through classmates' phones; there's no lab phone. Developer mode can only be turned on by the account that owns the headset, and Meta asks for a phone number (or card) to verify a developer account.
**Fix:** "AI lab admin" becomes the lab's one Meta account, verified with the professor's phone number (decision 2026-10-28 in `docs/plan/log.md`).

### 2026-10-24 — Joint directions differ per arm: check them with forward kinematics
**What:** The first joint-space mapping had its signs picked by hand. On the SO-101, "hand up" lowered the arm (in its URDF, +shoulder_lift lowers it, +elbow_flex folds it down, +shoulder_pan swings it to its right).
**Fix:** `MappingConfig.signs`, set from forward kinematics on the URDF; `tests/test_so101_directions.py` checks up/down/right/forward with the real model. A new arm needs the same check (the xArm 3D model uses the SO-101 conventions).

### 2026-10-24 — Headless browser tests: software rendering is slow, and that trips the dead-man
**What:** In headless Brave (software WebGL), the SO-101 meshes render at ~3–5 frames/s. Input tied to frames then goes stale (> 250 ms) and the arm freezes. That's correct behavior, but it looks like a bug.
**Fix:** Desktop control sends on a 60 Hz timer (not animation frames); the 3D view renders only on change; use the stick model (`?xrarm=stick`) for headless XR tests. Meta's `iwer` runtime (the engine of the Immersive Web Emulator, npm `iwer`) can emulate a Quest 3 in a headless page for testing the real XR path.

### 2026-10-24 — `astral-sh/setup-uv` has no `@v10`-style tag
**What:** CI failed with "unable to find version `v10`". That action doesn't publish moving major-version tags.
**Fix:** Pin exact versions in `.github/workflows/ci.yml` (e.g. `@v10.3.2`). Same for `actions/checkout` for consistency.

### 2026-10-24 — WebXR needs a secure context: use `localhost`, not an IP
**What:** Browsers only allow WebXR on `https://` or `http://localhost`. Opening the page via the desktop's IP address shows "WebXR not available".
**Fix:** On the Quest, use `adb reverse tcp:8080 tcp:8080` over USB and open `http://localhost:8080` (docs/guides/quest-setup.md). Re-run `adb reverse` after every re-plug. (Since 2026-11-20, quick job 73: `lab-os serve` runs it by itself when the Quest connects.)

### 2026-10-24 — ttyACM0/ttyACM1 swap
**What:** `/dev/ttyACM0` and `/dev/ttyACM1` are numbered in plug-in order, so they can swap after a reboot or re-plug.
**Fix:** Refer to arms only by `/dev/serial/by-id/…` (stable, includes the adapter's serial number). Find them with `ls -l /dev/serial/by-id/`. `lab_os.devices` rejects raw `ttyACM`/`ttyUSB` paths.

### 2026-10-24 — The `lerobot` conda env is shared
**What:** `~/miniforge3/envs/lerobot` (+ the editable `~/lerobot` checkout) is so101-green's training setup.
**Fix:** lab-os uses its own uv environment (`.venv/`). LeRobot for so101-white gets added to lab-os with `uv add`, never installed into the conda env. `pyproject.toml` sets uv to use only uv-managed Pythons so conda's interpreter is never picked up.

### 2026-10-24 — Sudo doesn't work inside Claude Code sessions
**What:** Claude's shell runs with the "no new privileges" flag, so `sudo` fails.
**Fix:** Run `sudo` commands yourself in a normal terminal; Claude gives the exact command.

### 2026-11-29 — The trained SmolVLA has other camera names and a newer LeRobot
**What:** `smolvla_cube_v1` expects the cameras `camera1`, `camera2` (and `camera3`, `empty_camera_0`), not `stand` and `wrist`: its training used `--rename_map` (tower → camera1, wrist → camera2; "tower" is the stand camera). It was saved by LeRobot 0.6.2 from git, and lab-os's 0.6.1 refuses its `"dtype": null` and looks for its tokenizer folder in the current folder. `lerobot-rollout` also needs LeRobot's `dataset` extra, and SmolVLA the `smolvla` extra.
**Fix:** lab-os reads the map from the checkpoint's `train_config.json` and passes `--rename_map` with lab-os's names. The rollout reads a fixed copy of the checkpoint (`readable_checkpoint`). The `so101` extra has `dataset` and `smolvla`.
**Replaced the same day:** the rollout runs the training env's own `lerobot-rollout` (LeRobot 0.6.2), which reads the checkpoint as it is. The copy and the two extras are gone; the rename map stays.

### 2026-12-02 — Lag with many screens: the brain had time to spare
**What:** On 2026-12-01 the arms and Arm Control lagged with many screens open. A bench with the fake arm, four fake cameras and 16 test pages over HTTPS on the lab desktop showed no lag in the brain: the arm loop stayed at 48 ticks a second (the slowest tick 27 ms), the event loop's lag stayed under 8 ms and the brain used about 20 % of one core. But the brain sent every message to every page in turn, from one queue. A page that reads slowly (a weak computer, a busy Wi-Fi link) gets its messages later and later, and once its socket is full, the next page waits for it. Each page also got 58 messages a second and its camera pictures, about 170 kB/s. The VR Cameras panel drew its canvas again on every frame.
**Fix:** Each page has its own queue with only the newest state, a page that only watches gets fewer arm messages, Arm Control asks for fewer pictures while it only watches and none in its own VR session, and the VR Cameras panel draws only on a change (issue #454). If the lag stays, look at the Wi-Fi (the livestream) and at the slow screen itself. Later the same day: the brain did have a stall, in `/api/status` ("The brain did not have time to spare", 2026-12-02).

### 2026-12-02 — A hold button on the Pi touchscreen missed its release
**What:** On `pi-touch`, a Raspbot drive button stayed pressed after the finger lifted (practice run, 2026-12-01). The page repeats the drive command every 100 ms, so the brain's freeze never started. The button listened only to its own `pointerup`, `pointercancel` and `lostpointercapture`. A touchscreen that loses those events (a long press opens a menu, or the touch driver ends the touch elsewhere) left the button held.
**Fix:** `web/hold-pad.js` also lets go on `pointerup`, `pointercancel`, `touchend`, `touchcancel` and `contextmenu` anywhere on the page, with any pointer id (issue #448). Lab step R.21 checks it on the Pi.
**Later:** the long press (`contextmenu`) no longer lets go, because a phone sends it while the finger is still down ("A phone sends a long press while the finger is down", 2026-12-08, issue #708).

### 2026-12-02 — A stray `>>>>` line in the hub's CSS
**What:** A line with only `>>>>` was left in `hub/web/design.html`, in the upright-phone rule. The browser joined it with the next selector, so it dropped the `#dock-say` rule on a narrow phone. No test looked for leftover merge markers in the page.
**Fix:** The line is gone. `tests/test_raspbot.py` checks that the hub has no such line.

### 2026-12-02 — The VR Monitor drew an SO-101 while no arm of its kind was connected
**What:** The xArm Monitor in VR showed an SO-101 (practice run, 2026-12-01). Its hologram loads the model that the brain names for the arm, and fell back to `"so101"` while no xArm was connected. The desktop page showed no arm, so the mistake showed only in VR.
**Fix:** The hologram falls back to the page's own kind (`KINDS[kind].models[0]`, issue #449). The SO-101 leader also has its own model now (`models/so101/so101_leader_new_calib.urdf`); before, the System Map drew it with the follower's jaws.

### 2026-12-02 — Expects = English reached only one device
**What:** On 2026-12-01 the projector, a Windows desktop and the phone heard Chinese words. The log said "expects any language" on each of them, and "expects English" only on `desk`. The language was a "This device" setting, so the builder's choice on one device did not reach the others. The projector's small USB microphone also gave weak wake word scores (0.12 to 0.31), and the log had no level for a question, only the wake word's "dB over the room".
**Fix:** Expects is a lab setting now (⚙ → Assistant, place.yaml `hear_in`, English by default). A device's "" means the lab's setting; a device may choose English or Any (issue #453). The transcriber's hint also lists the lab's words, and each "question on" line gives the microphone's loudest and quietest level in dBFS. A transcript that is one of the hint's words ("The System Map.") is not taken for the hint's echo.

### 2026-12-02 — The VR core turned white while it spoke
**What:** In VR the core started white (practice run, 2026-12-01). The greeting speaks at the start, and the VR core took the speaking colour from `theme.yaml` (`assistant.speaking.color: hot`, white). The screen's hub ignores that colour: its core turns hot only in minimal (`design.html`, `q-minimal [data-state="speaking"]`).
**Fix:** `xr/core.js` keeps the main colour while it speaks, and turns hot only in minimal, like the screen (issue #450).

### 2026-12-02 — The open-vocabulary labels pick the nearest word
**What:** In the practice run (2026-12-01), a person's headphones got "VR headset", and a thing that was not a book got "book". YOLOE gives each box the word with the best score, also when no word fits well. With 30 % as the lowest score and up to 8 objects, the picture had many labels, and they covered each other.
**Fix:** The words have "headphones" (a better word for the headphones) and no "book" (issue #451). Only the 5 surest objects of 45 % or more show, and `drawLabels` puts each label where no other label is. After a change of `config/labels.yaml`, run `uv run lab-os labels build`.
**Replaced (issue #504, 2026-12-02):** the builder wants as many labels as possible. Every object of 30 % or more shows again, with no limit, and "book" is a word again. The placement decides which labels fit.

### 2026-12-02 — LeRobot's own warnings were not in the brain's log
**What:** The trained policy showed one warning many times on the Training page (practice run, 2026-12-01), but the brain's log did not have it. `lerobot_teleop._read` logged only Rerun's form (" WARN ", " ERROR "), not Python's `WARNING` (LeRobot's logging) or `UserWarning:`. Also, lab-os sent `--duration=0`, so the policy never stopped by itself.
**Fix:** Both forms go to the brain's log, each warning once, with "N times in all" when the program ends (issue #452). `trained_policy.duration` sets `--duration` (60 s by default). A likely warning is LeRobot's "Record loop is running slower … than the target FPS": with synchronous inference, SmolVLA's slow steps at each new action chunk make the loop late. The lab step A.7 checks which warning it is.

**Update (2026-12-02, the builder):** the warning is that one: "Record loop is running slower (25.9) than the target FPS (30.0 Hz)" (2026-12-01 19:06:31). Lab step A.7 is removed.

### 2026-12-02 — The xArm URDF faces +y and names its meshes by a ROS package
**What:** `models/xarm/xarm.urdf` (issue #473) bends in its y-z plane and faces +y; the boxes model faced +x. Its meshes are `package://xarm_description/meshes/stls/…`, a ROS package path that a browser cannot read. It has no gripper (servo 1). Its `<transmission>` blocks have `<joint name=…>` elements too, so a parser that reads every `joint` element by name loses the real joints.
**Fix:** `arm-model.js` turns the model -90° about z, maps lab-os's joints with signs (pan, lift, elbow and wrist_flex -1, wrist_roll +1, no zero offsets), and passes `packages: {xarm_description: "/models/xarm"}` to the URDF loader. The gripper is from boxes. `tests/test_xarm_model.py` reads only joints with a `type`.

### 2026-12-02 — The wave was not smooth: it turned back at once at each end (issue #455)
**What:** the practice run (2026-12-01, 18:33): "the wave in visitor mode is not smooth". The tool log shows the wave arrived with no problem. The wave was a list of poses, followed at one constant speed: at each end of a swing the commanded speed jumped from the top speed to the top speed the other way in one tick (20 ms). The servos then jerk. The screens do not draw the wave, so a slow screen does not cause it.
**Fix:** the wave is a pendulum move (`Motion(pendulum=True)`): between two poses the position follows half a cosine in time, so each swing starts and ends at zero speed. The top speed, in the middle of a swing, is the old constant speed, so a swing takes π/2 (about 1.6) times as long. The other moves did not change.

### 2026-12-02 — Over http, a wake-word screen said nothing about the microphone (issue #444)
**What:** the practice run (2026-12-01): a hub opened over plain http in wake-word mode did not tell the person to open the https address. The brain keeps each device's way in under its name, so a device that chose the wake word on the https address or the "Lab hub" icon keeps it over http too. There the browser gives no microphone, so the wake word stays off. The hub gave no reason, and "Hold the mic while you talk" (the push-to-talk sentence) was the only hint.
**Fix:** on a wake-word screen over http (`window.isSecureContext` false), the hub asks `/api/remote` for the https port. It shows **Open the https address** at the top (a link to the same page over https) and a note with the address once (`web/secure-address.js`). With no https port, it says to start the brain with `--host 0.0.0.0`.

### 2026-12-02 — A redraw threw away the Command Center's Settings (issue #445)
**What:** the practice run (2026-12-01): Settings opened slowly in the Command Center with many devices on. Each device's Settings waited for its own request (`/api/hub-devices/<name>/settings`). The page redraws the inspector and the ⤢ window when the device list changes, and with many devices it changes often. A redraw while the request waited threw the answer away, so Settings waited for the next redraw too. A bench with 20 hub pages, a change every 0.4 s and 300 ms of network delay: 320 to 570 ms. Without the delay, everything was fast (under 0.7 s, also at 6× slower CPU), so the lab's time came from the network and the busy brain.
**Fix:** `GET /api/hub-devices` gives each named device's `settings`. The Command Center draws them at once from the list it polls, with no request of its own: 2 to 24 ms on the same bench.

### 2026-12-02 — The grid's rows shrank every Diagnostics card (issue #446)
**What:** each card on Diagnostics scrolled inside itself, also when the page had room. `kit.css` gives `.card` `min-height: 0`. In a grid with a fixed height (here `minmax(0, 1fr)`), auto rows then shrink to share that height, and each card scrolls.
**Fix:** `#grid > .dev` sets `min-height: auto` and `max-height: clamp(18rem, 62vh, 52rem)`. A card is as tall as its content up to that height. The one-device view has no cap.

### 2026-12-02 — A block's scrollWidth is never less than its own width (issue #506)
**What:** the Devices list's headings set each column's least width from the heading's width (`scrollWidth`). The heading was `display: block`, so `scrollWidth` gave the column's width, not the text's: a column that a drag made wider could not become narrower again.
**Fix:** the heading text is `display: inline-block; max-width: 100%`. Its `scrollWidth` is now the width of the text.
**Replaced (issue #514, 2026-12-02):** the table and its headings were undone. The hand is now before the name.

### 2026-12-02 — A fixed table at 100 % gives its spare width to every column (issue #515)
**What:** the hub's Devices window sets its column widths with `<col>` and `table-layout: fixed`. The table is `width: 100%`. When the columns' widths add up to less than the table, the browser shares the rest among all the columns, so one column set to 60 px did not get narrower. In the browser test, a press in the first 0.7 s after the window opens goes to the hub below it (`#module` unfolds with `clip-path`, and a clipped part takes no press).
**Fix:** a drag gives width to one column and takes it from the columns to its right, so the sum stays the table's width. When the kept widths do not fill the table (a column came or went), the widest column gets the rest. The test waits until `#module`'s `clip-path` is `inset(0px)`.

### 2026-12-02 — The VR hub's restart, reload and second entry each could give a second greeting (issue #505)
**What:** the VR hub (`xr-hub.js`) did not use the flat hub's fixes of issues #443 and #498. Three causes, found in headless Chromium (the preview). (1) ⏻ → **Back to the start screen** did not drop the greeting that the start held, so it stayed queued on the start screen. (2) A skipped startup never played its held greeting: `voice.js` played it by itself 15 s later. (3) Each press asked for a greeting, also after a reload on the hub and while a flat screen already showed the hub. The Quest's page keeps its own sound (`own`), so the brain's 10 s guard is per voice link, and a reload makes a new link. Also, the startup's waits are on one clock for the page (`timers`), so after you left VR and entered again, the old Show's startup went on, with its voice link still open.
**Fix:** a start number (`Show.run`) stops a restarted start's steps. The restart stops the greeting and the answer (`Ask.stop`). A skip plays the greeting at once. The greeting follows the flat hub's rule (`greetOrJoin`): none when a window in `GET /api/hub-devices` shows the hub, or when `sessionStorage` says this tab was on the hub. Leaving VR closes the old Show (`dispose`). Tests: `tests/test_xr_start.py`.
**Replaced (issue #529, 2026-12-03):** the VR hub is its own device. Every start plays the greeting (`speakGreeting`), also when another screen shows the hub, after a reload and after a second entry into VR. The `GET /api/hub-devices` check and the `sessionStorage` key are gone. The other fixes stay. The screen hub keeps its rule.

### 2026-12-03 — A bare hand in VR has no grip, so a window that moves only with the grip cannot move (issue #458)
The VR Raspbot window moved only when you held the grip. On the Quest, a tracked hand gives a pointing ray and a pinch ("select"), but no grip button (`gamepad.buttons[1]`). So with hands, no window could move. Also, `xr/cameras.js` is tested in node with stand-ins for `three` and `./draw.js` (`tests/test_xr_cameras.py`): a new import in that file needs a stand-in too, or the test fails with only "CalledProcessError".
**Fix:** every movable window has a grab bar under it (`xr/grab.js`). A held trigger or pinch on the grab bar moves the window, and the grip anywhere on the window still does. The pinch state comes from `selectstart` and `selectend`, because a hand's gamepad has no reliable trigger value. The test has a stand-in for `./grab.js`.

### 2026-12-03 — The camera pictures on Arm Control flickered on slower devices (issue #463)
**What:** `cams.js` set the shown picture's `src` to the new picture's blob address, a few times a second. Until the browser decoded the new picture, the picture showed an empty frame. A fast desktop decodes a 640 × 480 JPEG in a few milliseconds, so nobody saw it. A slower device (the Pi, the Quest's browser) showed the empty frame long enough to see a blink. In headless Chromium at 6× CPU slowdown, each change of `src` left the picture not `complete`.
**Fix:** each new picture loads in its own `Image`, off screen. After `decode()`, it takes the old picture's place (`replaceWith`), and the old blob address is freed. A picture that does not decode keeps the old one on screen. Test: `tests/test_camera_feed.py::test_the_shown_picture_never_goes_blank`.

### 2026-12-03 — The Phone Remote's answer played twice, and its assistant did not know what the screens showed (issue #542)
**What:** at the demo an answer asked on the Phone Remote played on the phone and on the projector. The phone still had `solo: true` in `local/hub-devices.yaml`, from a time it was in the Command Center as a hub page. With solo and cover (before issue #457), a soloed device played on itself and on the cover devices. The Phone Remote was not in the Command Center, so the builder could not see or change it. Also, the assistant said nothing right about `rp-09` (Diagnostics): the brain knew what each screen showed, but only the `hub_screens` tool said it, and the model did not call it.
**Fix:** issue #457 dropped solo and cover, so the old key changes nothing now. The Phone Remote connects to `/ws/hub-device` with `&kind=remote`, so it is a device in the Command Center with its own speaker and microphone buttons. Every turn's instructions list what each screen shows and which device asks (`HubDevices.summary`, `Conversation.screens`). Tests: `tests/test_phone_remote.py`, `tests/test_sound_routing.py::test_the_phone_remotes_answer_plays_once`.

### 2026-12-03 — The arm cameras gave 640 × 480, and the pages got them 480 wide (issue #465)
**What:** `camera_feed._open_capture` asked for MJPEG but no size, so OpenCV took the camera's default, 640 × 480. `WIDTH_PX` then made each picture 480 wide. The Quest's Cameras panel also drew each picture in a cell about 560 pixels wide. The arm cameras (Microdia "Webcam Vitade AF", `0c45:6366`) offer MJPEG 1920 × 1080, 1280 × 960, 1280 × 720 and smaller, all at 30 fps (`lsusb -v`).
**Fix:** the brain asks for 1280 × 960 (4:3). A test on the stand camera showed the same view as 640 × 480 (no crop), so the table maps (made at 640 × 480) still fit: they scale by the width. Pages get the whole picture. Four cameras at 1280 × 960 ran at once on the lab desktop's one controller. Unpacking every 1280 × 960 frame took about 0.36 of a processor core for four cameras (640 × 480: 0.17), so a settled camera now unpacks only the frames it sends (`grab()`, then `retrieve()` only when due): 0.11. The Quest panel's canvas has 1.5 times the pixels, and is drawn once for each round of pictures, not once for each picture. LeRobot's own runs (teleop with Rerun, the trained policy) keep 640 × 480: the policy was trained on that size.

### 2026-12-04 — The Module Buttons could not get smaller: their sizes were in rem (issue #556)
**What:** every size in a Module Button (`.mod`, its icon, its name, the visitor cards) was in `rem`. `rem` follows the page's root font size only, so one button could not be made smaller without changing the whole hub. The Devices panel's "List all" also moved the right side with `alignSelf` and a margin, and it named `.side.right`: a Devices panel on the left broke it.
**Fix:** the button sizes are in `em`, and `.mod` has `font-size: calc(var(--ms) * 1rem)`. `layoutMods()` sets `--ms` on `#mods` (1 down to 0.6). The panels now stack from the top of their side, so "List all" needs no margin; it uses the side the panel is on, and the panels under it step aside while the list is open. The layout reads offsets in the hub, not screen rectangles: the folded hub is scaled while a page is open. Test: `tests/test_hub_layout.py`.

### 2026-12-04 — A plain `uv sync` has no OpenCV, so a laptop could make no camera picture (issue #563)
**What:** the camera pictures (`camera_feed._encode`, `camera_snapshot`) use OpenCV. OpenCV comes only with the `so101` extra (LeRobot), so on a laptop with a plain `uv sync` the test mode's cameras failed.
**Fix:** the test mode draws its test picture with Pillow (a base dependency), and both encoders fall back to Pillow when OpenCV is missing. A table map's grid still needs OpenCV; the test mode copies no table maps.
**Also:** the tests' `conftest.py` now replaces `config.real_local_dir` (not `local_dir`): `local_dir()` is `real_local_dir()` unless the test mode is on, and the layers read both.
**Since issue #657 (2026-12-07):** OpenCV is a base dependency (the Raspbot's exact moves), so a plain `uv sync` has it.

### 2026-12-04 — A fake screen's hub is in an iframe: the pages inside read `window.top` (issue #564)
**What:** the Simulation page's Open shows the hub in an iframe of its own tab (`/simulation/screen`), so that the hub has the fake screen's exact size. The module pages inside the hub read the device name and `?res=` from `window.top`, and `window.top` is now the tab, not the hub. `device.js` also kept the iframe's `?device=` as this browser's own name, so a plain `/` in another tab opened as the fake device.
**Fix:** the tab's own address has `?device=` too. The hub connects with `?sim-window=` (the brain's window id for that screen), and `device.js` then keeps no name in the browser. The fake microphone and speaker (`/web/sim-devices.js`) run before the hub's scripts: they change `navigator.mediaDevices` and `AudioContext` only when the page around them says `LAB_OS_SIM`.

### 2026-12-04 — A robot's memory gave a new note the name of a deleted one, and deleted it at once (issue #569)
**What:** each note in `config/local/arm-memory/<robot>/` is named by the second it was saved and a count. The first version took the lowest free count. When the memory was full, it deleted the oldest note, so the next note in the same second got that old name. The name sorted as the oldest, and the trim deleted the new note at once.
**Fix:** a new note takes the count after the highest count of that second (`lab_os.ai.robot_memory`). The count always has three digits, so the names sort in time order.

### 2026-12-04 — The AI Tasks switch did not stay on: YAML reads `on:` as True
**What:** the setting was `ai_tasks.on`. The brain reads YAML 1.1 (PyYAML), so the key `on:` becomes the boolean `True`, and the key "on" was never found. The page wrote `on: true`, and the switch showed off again. The values `on`, `off`, `yes` and `no` have the same problem: the Settings page wrote them without quotes (ruamel is YAML 1.2), so a choice such as "Wake Word in This Venue: on" came back as `true`.
**Fix:** the key is `ai_tasks.enabled` now (a file with the old key still counts). `settings.write_value` puts quotes around a text value that YAML would read as something else. Never name a YAML key `on`, `off`, `yes` or `no`.

### 2026-12-04 — The MCP server's uvicorn closes every log handler at start, and goes on using them (issue #593)
**What:** uvicorn calls `logging.config.dictConfig` when the AI tools' server starts. `dictConfig` calls `close()` on every handler that exists, but leaves them on the root logger, so they still get lines. The first version of the startup summary showed the held lines of the start in `close()`. They came out before the summary.
**Fix:** `term.TerminalHandler.close()` only says the repeat counts. The held lines show after the summary (`show_held`), or at exit when the brain stops before it (`atexit`). Do not put work in a log handler's `close()` that must happen once, at the end.

### 2026-12-05 — The robot plug-ins moved files and addresses (issue #477)
**What:** each robot kind is now a folder in `src/lab_os/plugins/`. The Raspbot's scripts moved from `/web/raspbot-*.js`, `/hub/raspbot-monitor.js` and `/hub/xr/raspbot*.js` to `/plugins/raspbot/`; the SO-101 and xArm 3D models moved out of `/static/arm/arm-model.js` to `/plugins/so101/model.js` and `/plugins/xarm/model.js`. A bookmark or an old test that names an old address gets a 404. The VR hub loads a plug-in's window with `import()`, so a module graph from `/hub/xr-hub.js` does not reach it.
**Fix:** use the new addresses. `/plugins.js` lists the plug-ins that are on (`PLUGINS`), and every plug-in's 3D models (`MODELS`): the shared fake arm is a software SO-101, so its model must load also with no SO-101 in `devices.yaml`. `/static/arm/kinds.js` is made by the brain from the arm plug-ins (the file on disk is only an example).

### 2026-12-05 — Making the light arm meshes: one simplifier stopped at half, and one xArm part fell to a sliver (issue #608)
**What:** `fast-simplification` (the quadric simplifier of pyvista) stopped at about half the triangles on the SO-101's CAD meshes, so it could not make a light copy. MeshLab's quadric edge collapse (`pymeshlab`) got to 5 %. But the xArm's `link5.stl` has many faces on the same edges (it is not a clean solid), and it fell to a thin sliver at 4 %. Keeping its open edges made jagged holes.
**Fix:** `scripts/make_light_models.py` uses `pymeshlab`. It compares each part's size before and after. A part whose size changes more than 2 mm keeps its full mesh (only `link5.stl`, 8 k triangles). Look at the light models in a browser after a new run: a test checks the size, not the look.

### 2026-12-05 — The wake word woke a second time on its own phrase, and stopped the first question (issue #603)
**What:** after a wake, `WakeDetector.reset()` cleared only its counters. The phrase's features stayed in its window. While the brain hears the question, the page's audio goes to the hearing, not to the detector. When the question ended, the audio went to the detector again, and after 5 chunks (0.4 s) the old phrase scored 0.9 or more. That second wake stopped the question just asked ("answer stopped: the wake word"). The core showed listening, then idle, then listening. The log of 2026-12-03 and 2026-12-04 has it on the phone, the Quest and the desk, always on the device that had the question. With more listening screens it showed less, because the 0.3 s wait for the other screens let new audio push the phrase out. The test mode shows it with one screen.
**Fix:** `reset()` puts the detector's audio, mel and features back to the quiet start. The line "sent no audio for the wake word" also counted the question's time as a gap; the time of the question's audio counts now.


### 2026-12-05 — The ROS 2 plug-in had no tag and no startup summary line (issue #604)
**What:** the terminal log (#593) gave each robot plug-in its tag and its summary line with `logparts.add_part(...)` in its own file. The ROS 2 plug-in (#478) merged after that and had none. Its log lines got the `HUB` tag, and the startup summary had no ROS 2 line. The Raspbot's part named its modules one by one, so `brain.py` and `checks.py` also fell back to `HUB`. Nothing failed: a missing part only gives the default tag.
**Fix:** the ROS 2 driver adds the `ROS2` part with a summary line. Each robot plug-in's part names its package (`lab_os.plugins.<name>`). `tests/test_plugins.py` → `test_each_plug_in_has_its_log_tag_and_summary_line` imports each plug-in's modules and fails when one has the `HUB` tag or no summary line (an arm plug-in: the `ARM` tag and the Arms line).

### 2026-12-05 — The VR Raspbot window took its parent's turn from `rotation.y` (issue #611)
**What:** the Raspbot window places itself in front of your head. It took its parent's turn from `parent.rotation.y`. That is right only while the parent sits straight in the room. Issue #611 puts the hub and the module windows in a new group (the hub's place) inside the stage, so the turn in the room is the stage's turn plus the place's turn. With a moved hub the window would open turned away from you.
**Fix:** `placeAt` reads the parent's turn in the room (`getWorldQuaternion`, then the Y angle). Code that turns a window toward you must use the world turn, not one parent's `rotation`.

### 2026-12-08 — A phone sends a long press while the finger is down (issue #708)
**What:** On an Android phone, a held Raspbot drive button let go after about 1 s (lab, RB.1). Chrome on Android sends `contextmenu` for a long press while the finger is still on the screen. `web/hold-pad.js` let go on `contextmenu` (issue #448), so the car stopped. The menu was not the cause of #448's stuck button: an open menu ends the touch, so the button's `pointerup` got lost. A page that stops the menu (`preventDefault`) keeps the touch, and its `pointerup` comes.
**Fix:** `contextmenu` only stops the menu while a button is held. A lifted finger still lets go by `pointerup`, `pointercancel` and `lostpointercapture` on the button, and by `pointerup`, `pointercancel`, `touchend` and `touchcancel` anywhere on the page. The held mouse or pen that moves with no button down (`buttons === 0`) also lets go. The buttons get `-webkit-touch-callout: none` and `user-select: none`, so a long press shows no callout and selects no text. Do not let go on `contextmenu` again.

### 2026-12-09 — libjpeg writes "Corrupt JPEG data" straight to the terminal (issue #695)
**What:** With the Cameras page open, the brain's terminal filled with "Corrupt JPEG data: N extraneous bytes before marker 0xd9". OpenCV unpacks each MJPEG picture with libjpeg in `cap.retrieve()`, and libjpeg prints its warning with C's `fprintf(stderr)`. Python's `logging` and `cv2.setLogLevel` do not see it, and the line does not name the camera. "Extraneous bytes before marker" means extra bytes between the picture's parts (often padding from a busy USB controller); libjpeg skips them, so the picture is usually whole.
**Fix:** `lab_os.jpeg_warnings.retrieve(cap, name)` sends file 2 to a pipe while one picture unpacks, then counts libjpeg's lines for that camera and sends every other line on to the terminal. One lock: one camera unpacks at a time, so each line has its camera. The log says it once for each camera, then at most every 5 minutes, with the count. Unpack a camera's picture with it, not with a plain `cap.retrieve()` or `cap.read()`.

### 2026-12-10 — place_at's wrist turn put the wrist camera's holder on the cup (issue #733)
**What:** `place_at` turned the wrist 46° to keep the cube's direction from the pick. The turn put the wrist camera's holder on the cup's side, and the holder hit the cup's edge. The arm stopped 1 cm above the place, under `pick_off_cm` (1.5 cm), so the gripper opened and the cube fell. The wrist roll also stayed turned, so the next pick started tilted. The place checked only the gripper and the object, not the holder.
**Fix:** `place_at` turns the wrist only when asked (`keep_direction`, `turn_deg`), by the shortest turn (the jaws look the same after 180°), and turns it back after the lift. A way down that stops more than `place_high_cm` (0.5 cm) above the place gives `not_placed` with the gripper closed.

### 2026-12-10 — pick_at said `missed` with a pen in the gripper (issue #734)
**What:** A 1 cm pen stopped the SO-101's jaws at 10 % open. `pick_at` counted only a stop above `held_pct` (15 %) as held, so it said `missed` and "the gripper shut all the way". A cube stops at about 20 %, so the cube passed. The AI then believed the label over its pictures: the tool text said that a held object fills much of the wrist picture, and a pen does not.
**Fix:** `pick_at` and `place_at` compare the stop with `empty_close_pct` (8.5 % for the SO-101; an empty close reads 7.8 %). The message gives the true number. The tool text says that a thin object shows as a thin line between the jaws, and that the stand camera shows if the object left its place.

### 2026-12-27 — Arm Control in a headset has control before anybody drives (issue #795)
**What:** The headset sends `xr_input` in each frame from the moment Arm Control opens, so the brain gives it control at once. A check "who has control" alone says that a person drives while nobody holds the grip.
**Fix:** `driven_robots` in `teleop/server.py` counts an arm as driven while a grip or a key is held in the newest input of the page that has control. A plug-in robot's `Desk` has a driver only while a button or a stick is held, so there the driver is enough.

### 2026-12-27 — A question that another part ends lost its reason (issue #806)
**What:** `Permissions._question` looks at its question every 50 ms and writes `q.why` new each time, also when it was set from outside. A switch of the venue set the reason, the next look replaced it with "", and the AI waited the full 60 seconds.
**Fix:** the loop looks only while `q.why` is empty. Code that ends a question from outside sets `q.why`, and that is enough.

### 2026-12-27 — A half-moved settings file can be looser than both the old and the new one (issue #806)
**What:** the old venue model had the place's own file and the changes in `local/` on top of it. When a move deletes the file in `local/` first and the power goes, the next start finds only the place's own file, and its values (for example `motion_allowed: true`) win over the moved `false`.
**Fix:** put the lower file away first, then the one on top. `tests/test_old_venues.py` stops the move after each write and each delete.
