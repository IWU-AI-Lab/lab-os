# 15. Methods from outside robotics, and wild cards (round 2, 2026-12-15)

Research only. Nothing here is a plan or a decision. The builder decides what goes into `docs/plan/ideas.md`.

**Marks.** `verified` = I opened the page, the arXiv abstract, the README or the GitHub API on 2026-12-15. `unverified` = a search summary only. "Speculation" = my own estimate.

**What this file is not.** It is not a list of devices to buy. Each idea takes a **method** from a field that solved a problem that lab-os has, and puts it on the robots, pages and AI tools that lab-os already has. I read round 1's `06-adjacent-tech.md`, the digest, the round-2 files 11, 12 and 13 (with their cut lists), `ideas.md` (headings and greps), `FEATURES.md`, `vision.md` and `builder-vision.md`. I do not repeat their ideas.

## Top ideas

1. **Surgeon's hands for visitors (surgery + rehabilitation + the DJ crossfader):** near the object, the Quest's hand motion scales down and a soft guide pulls the gripper onto the object. The help fades as the person gets better.
2. **See it now, not 0.4 s ago (game netcode + space telerobotics):** the page draws where the arm or the Raspbot *is going to be* at once, over the late video. Remote driving over a phone hotspot becomes usable.
3. **Feel the grip through the white leader arm (da Vinci 5's force feedback):** the leader arm's own servos push back when the follower's gripper closes on something. No force sensor, no new device.
4. **The interlocking (railway signalling):** the table is split into zones. A robot enters a zone only with that zone's token. Two arms and the Raspbot can share a table, and a lost update means "no entry", not a crash.
5. **The show console (theatre's QLab + HRI's Wizard of Oz):** the visitor demo becomes a cue list. The presenter presses GO on a phone. A missing device skips its cue. A "puppet" panel lets the builder cover for the AI.
6. **The broadcast view (TV's first-down line + the game drop shadow):** the Newline shows the stand camera's live picture with the gripper's shadow, the reach, the target and a replay. The room sees what the Quest driver sees.
7. **Levels (games with a purpose + RoboCrowd):** a task becomes a game level with a start layout, a goal zone and an automatic check. Visitors, the AI and a trained policy play the same level. Each visitor run becomes training data.
8. **Shadow mode (self-driving cars):** a second AI quietly proposes each step of a real AI task, with no motion. The builder sees how often the local model would have done the same thing, before it ever drives.

Wild cards: **Ctrl+Z for the table** (the arm puts the objects back where the "before" picture shows them), **a window into the lab on the Newline** (virtual production's tracked frustum, with a webcam), and **the lab's arm on the internet, Twitch-plays style**.

---

## 1. Surgeon's hands for visitors: motion scaling, a soft guide, and help that fades

**Inspiration.** Three fields solved "a person must place a tool precisely with a shaky hand":
- **Robotic surgery** scales the surgeon's hand motion down, so 3 cm of hand gives 1 cm of tool. A study found that the scaling, not the tremor filter, gives most of the accuracy gain (unverified, search summary of a Springer study). Under network delay, a lower scale also lowers errors, and the best scale differs for each person (Optimal Motion Scaling for Delayed Telesurgery, IROS 2025, verified abstract).
- **Shared control** blends the person's input with the robot's guess of the goal. The amount of help depends on how sure the robot is (Dragan and Srinivasa, policy blending, verified abstract).
- **Rehabilitation robots** use "assist as needed": the help gets smaller as the patient gets better.
- **The DJ crossfader** is the control for this: one slider between "you" and "the AI".

**What a person can do that they could not before.** Today a visitor with the Quest drives at scale 1 (10 cm of hand = 10 cm of gripper, `tip_m_per_hand_m = 1.0` in `src/lab_os/teleop/mapping.py`). A 3.2 cm brick needs about 1 cm accuracy, and depth is hard to judge. With this idea:
- A first-time visitor picks the brick on the first or second try. The arm feels "smart" but the person still drives.
- Far from any object, the arm moves fast at scale 1. Within about 6 cm of an object that `find_object` found, the scale falls to about 0.4. The person gets fine control exactly where it matters.
- A soft guide pulls the gripper onto the line above the object and turns `wrist_roll` to the object's axis. The person can always push out of the guide. It never moves the arm by itself.
- The help fades: after two clean picks, the guide gets weaker. An expert gets almost none. The Arm Control page shows the crossfader ("Help: 60 %").

**How it uses what lab-os has.**
- `ClutchMapper` in `mapping.py` already turns hand motion into an IK target with a scale, the slip at limits and the floor. The guide is one more step before IK: `target = hand_target + α · (closest point on the guide − hand_target)`, with α from the distance and the detector's confidence (the "timid" mode in Dragan's terms: it never takes control away).
- `find_object` (YOLOE + the table map, `src/lab_os/tools/find_object.py`, `table_map.py`) gives the object's x and y in cm. `pick_at` already turns the jaws for an object's axis (`wrist_roll_deg`, ideas.md stage 1).
- The webcam page already has One Euro filters (`webcam-hands.js`). The Quest path has none. A One Euro filter on the controller pose costs nothing.
- The soft limits, the floor, STOP and the speed caps stay as they are. The guide changes only the target inside them.

**The crazy version.** The AI's ghost: during Quest driving, the AI (or a trained policy on the lab GPU) shows a faint ghost of its next second of motion. The visitor squeezes a button to say "yes, do that", and the AI finishes the grasp. Let go, and the visitor drives again. Also: a guide shaped from the whole arm, not only the gripper. A 2026 SO-101 project kept a model of the whole arm away from the table and the objects with a control barrier function, and observed collisions fell from 0.38 to 0.09 per trial (four people, a pilot; verified README, [jatinsikka/so101-haptic-teleop](https://github.com/jatinsikka/so101-haptic-teleop), pushed 2026-12-15).

**Evidence.**
- Policy blending, help moderated by confidence: [CMU RI](https://publications.ri.cmu.edu/a-policy-blending-formalism-for-shared-control) (verified abstract). The "timid" and "aggressive" modes come from the 2012 RSS paper (unverified, search summary).
- Optimal motion scaling under delay is specific to each user: [arXiv 2506.21689](https://arxiv.org/abs/2506.21689) (verified abstract).
- Motion scaling lowers the error rate under high delay, 17 people: [arXiv 1902.03290](https://arxiv.org/abs/1902.03290) (verified abstract).
- A residual "copilot" improves novices' success and experts' speed (16 people, 2026): [arXiv 2603.17016](https://arxiv.org/abs/2603.17016) (verified abstract, no numbers on the page).
- A VLM-made virtual fixture on ordinary VR gear (Springer, 2026): unverified (the page asked for a login).

**Cost and effort.** $0. The One Euro filter on the Quest pose: under 1 session. Scale near a found object: 1 session. The guide to the object's line and axis: 2–3 sessions. The fading help and the crossfader on the page: 1–2 sessions. Fake arm first, then `so101-white`.

**Main risk.** A wrong detection pulls the hand to a wrong place. Keep α small (at most 0.5), never let the guide move the arm while the hand is still, and show the guide's target in the headset.

**First experiment (one day or less).** Add only the scale change: `tip_m_per_hand_m` falls to 0.4 when the gripper is within 6 cm of the blue cube's last `find_object` place. Time five picks by a person who never drove, with and without it, on `so101-white`.

**Label.** `New`. (Round 1 had controller vibration. Nothing in `ideas.md` changes the mapping near an object.)

---

## 2. See it now, not 0.4 s ago: prediction for slow links

**Inspiration.**
- **Game netcode.** In an online game, your own character moves the moment you press a key. The client predicts the result, and corrects itself when the server's answer comes (client-side prediction and server reconciliation, [Gambetta](https://www.gabrielgambetta.com/client-side-prediction-server-reconciliation.html), verified).
- **Space telerobotics.** With seconds of delay, operators work on a *predictive display*: a model of the robot that moves at once, drawn over the late video (Bejczy 1990; Niemeyer's model-mediated teleoperation; both unverified, cited in search results).

**What a person can do that they could not before.** Two ideas in `ideas.md` ("Drive the Raspbot across campus", "Demo away from the lab with the brain still in the lab") list the delay as a "watch out" with no answer: "teleop will feel it". With this idea:
- A person drives the Raspbot over a phone hotspot and Tailscale (50–150 ms more, often more). The Raspbot page draws the car's predicted footprint on the late video: where the car is *now*, from the commands sent since that frame. The person steers to the footprint, not to the old picture.
- A Quest driver of a far arm sees a solid marker at the gripper's target at once, a thin "tether" to the commanded arm (the ghost), and the real arm in the video. The gap between them shows the delay as a length the person can see.
- The page shows the delay in ms, measured with a round trip (the "Teleop delay graph" idea gives the number; this idea uses it).

**How it uses what lab-os has.**
- The XR ghost already shows "exactly what the driver receives" (`ArmFeed` in `teleop/web/arm/arm-feed.js`; `xr-scene.js`). It is the server's state. The predicted marker is the client's state. Both together are prediction and reconciliation.
- The Raspbot page already sends drive commands with speeds; `raspbot_drive_to` already measures moves in pictures. A footprint from the commanded speed × time since the frame needs only the frame's timestamp from the car (`robots/raspbot/lab_os_raspbot.py`).
- Generative video cannot do the prediction yet: a 2026 benchmark found that no off-the-shelf video model had low error, stable error and real-time speed together ([arXiv 2605.09670](https://arxiv.org/abs/2605.09670), verified abstract). So use geometry (the 3D model and the commanded speed), which lab-os has.

**The crazy version.** A far visitor drives the arm in another city, at 300 ms. The page shows the predicted arm over the late video, and idea 1's lower scale makes the far driver precise. A game trick removes jitter: a small input buffer with timestamps, so that a late packet does not freeze the arm. **Warning:** the freeze after 0.25 s with no input (`stale_after` in `teleop/loop.py`) is a safety rule. Any change to it is a critical pull request that stays open for the builder.

**Evidence.** Gambetta (verified). Generative predictive display benchmark (verified abstract). Delay and scale in telesurgery, [arXiv 2506.21689](https://arxiv.org/abs/2506.21689) (verified abstract). A 2026 digital twin that slows only the local virtual arm to match a predicted delay (MDPI Symmetry, unverified, search summary).

**Cost and effort.** $0. The round-trip delay number: 1 session. The predicted marker and tether in the Quest and on Arm Control: 2 sessions. The Raspbot footprint over the late video: 2–3 sessions (the car must stamp each frame).

**Main risk.** A wrong prediction is believed. The real video must stay the main picture, and the prediction a clear overlay. Turn the prediction off above a delay that the builder sets.

**First experiment (one day or less).** Add 300 ms of delay on the brain's side of the Raspbot page (a test switch on the fake Raspbot). Drive a slalom around three objects with and without a footprint drawn from the commanded speed. Count the hits.

**Label.** `Better approach to: "Drive the Raspbot across campus" and "Demo away from the lab with the brain still in the lab"` (ideas.md). Both ideas accept the delay. This one hides most of it from the driver, with no new hardware.

---

## 3. Feel the grip through the white leader arm

**Inspiration.** Robotic surgery lacked touch for 20 years. The da Vinci 5 added force feedback. In a pre-clinical study with 28 surgeons, the highest force on tissue fell by 36 %, 41 % and 55 % in retraction, dissection and suturing, at all experience levels ([PMC11458697](https://pmc.ncbi.nlm.nih.gov/articles/PMC11458697/), verified abstract).

**What a person can do that they could not before.** Today a person who drives an SO-101 sees the gripper close, but feels nothing. People squeeze soft objects flat or drop them. With this idea, the person drives `so101-white` with its own leader arm (LeRobot style), and:
- When the follower's gripper closes on an object, the leader's gripper handle stops, like a wall, with a short tap at contact. Squeeze harder, and the grip gets firmer.
- When the follower lifts a heavy object or pushes on the table, the leader's joints get stiffer.
- A visitor can pick a paper cup or a grape without crushing it.

**How it uses what lab-os has.** The leader arm uses the same STS3215 servos as the follower, so it can push back. The follower already reports position and load (`read_health`, `load_pct`; 13's "feel without sensors" gives a cleaner contact signal). The method needs no force sensor:
- A 2026 SO-101 project found contact from the gripper servo's own position telemetry and rendered it as a wall. Crushed or dropped cups fell from 0.51 to 0.13 per trial (three people, a pilot; verified README, [jatinsikka/so101-haptic-teleop](https://github.com/jatinsikka/so101-haptic-teleop)). It used a Geomagic Touch and a Hapkit. lab-os can use the leader arm that it already has.
- TacGELLO (2026-10) changed a 3D-printed leader's servo limits from the follower's joint current to simulate resistance. Commanded closure after contact fell from about 13 mm to 0.7–2.1 mm ([arXiv 2610.05583](https://arxiv.org/abs/2610.05583), verified abstract).
- Input-gated bilateral teleoperation works on low-cost leader-follower hardware with a simple controller and no force sensors ([arXiv 2509.08226](https://arxiv.org/abs/2509.08226), verified abstract).

**The crazy version.** Feel the AI's hand. While the AI drives the follower in an AI task, the leader arm moves along with it (torque on). A person who holds the leader feels each move, and can grab it to take over: the clutch moment becomes physical.

**Cost and effort.** $0 if the white leader is built (`config/devices.yaml` has `so101-white-leader` with no port yet). The leader as a lab-os input with torque off: 2 sessions. The gripper wall: 2–3 sessions. Joint stiffness from load: 2–3 sessions. **Only the white leader.** Never apply torque to the borrowed green leader.

**Main risk.** A wrong feedback sign or gain makes the leader push the person's hand hard. Start with the gripper only, a low torque limit, and the hand off the arm for the first test.

**First experiment (one day or less).** With LeRobot in lab-os's own `so101` extra, read the follower gripper's position error while it closes on a foam block. If the error jumps at contact, set the leader gripper's goal to "hold here" with a low torque limit.

**Label.** `New`. (Round 1 had Quest controller vibration, a buzz. This gives a real force, through a device that the lab owns.)

---

## 4. The interlocking: zones with tokens for every robot

**Inspiration.** Railways solved "many machines, one shared track, no crash" long before computers. A signal shows "proceed" only when the route is proven safe and locked, and it is "impossible to display a signal to proceed unless the route to be used is proven safe" ([Interlocking](https://en.wikipedia.org/wiki/Interlocking), verified). Industrial cells use the same pattern for two robots: a booking signal, an occupancy signal, and a PLC that holds the waiting robot (patents, unverified search summary).

**What a person can do that they could not before.** `ideas.md` ("The AI drives both arms at the same time") says that nothing keeps the two arms apart, and names "a shared space that only one arm may enter at a time" as one option. Round 1 proposed a clearance check with capsules from the 3D models. The interlocking is simpler and covers more:
- The builder draws zones on the table (left arm only, right arm only, the shared middle, the Raspbot's dock at the table edge) in cm on the stand camera's table map.
- Before a move, a robot asks for the zones on its path. The brain grants them all or none. Another robot that asks for a granted zone waits, and the AI hears "waiting for the middle zone".
- One AI task can drive two arms and hand a brick from one to the other through the middle zone, with no collision model.
- **Fail-safe by design:** a robot whose state is old loses its tokens' renewal and may not enter. This is the "stop on stale feedback" rule, built in.

**Why it beats capsules for lab-os.** A capsule check needs each robot's exact pose. The Raspbot has no encoders and no gyroscope, so it has no exact pose. A zone needs only "in or out". The AI also plans better with zones ("go through the middle") than with joint geometry.

**How it uses what lab-os has.** The table map gives cm for each zone (`table_map.py`). Forward kinematics gives the gripper's place (`kinematics.py`). The tools already refuse moves (soft limits, floor, "can't reach"); a zone refusal is one more reason in `RobotTools`. `preview_move` already gives the path to check. The Asker's "taken" counter (`asker.py`) is already a kind of fencing token.

**The crazy version.** Routes across robot kinds: "Raspbot, bring the cube to the dock; left arm, take it from the dock; right arm, put it in the cup". The interlocking grants the dock to the car, then to the left arm, then the middle to both arms in turn. The palm delivery zone of 12's idea 1 is one more zone, granted to the person.

**Evidence.** Interlocking principles (verified). Industrial interference-zone patents (unverified). Round 1's capsule check and RUA's "check stationary sibling clearance" (round 1, 02 D.1).

**Cost and effort.** $0. The zone table in a config file and the grant logic in the brain: 2 sessions. The checks before each move and on each tick: 2 sessions. Two fake arms first. **This changes a safety rule, so its pull request stays open for the builder.** It fits the winter-break "One safety design".

**Main risk.** A move that leaves its zone by sag or a bad IK solution. Make zones larger than the arm's error, and keep the soft limits and the floor as the real limits.

**First experiment (one day or less).** On two fake arms, give each arm a scripted path through a shared middle zone at the same time. Log the grants, and check that the second arm waits and then goes.

**Label.** `Better approach to: round 1's two-arm clearance check (02 D.3) and the "shared space" note in "The AI drives both arms at the same time"`. It needs no exact pose, so it also covers the Raspbot, and it fails safe when an update is late.

---

## 5. The show console: a cue list, a GO button and a puppet panel

**Inspiration.**
- **Theatre show control.** QLab runs a show as a cue list. One cue is on standby; GO fires it. A cue can start the next one at once or after it ends (auto-continue, auto-follow). **"Disarmed cues still honor their waits and follows but don't execute"** ([QLab 5 docs](https://qlab.app/docs/v5/fundamentals/cue-sequences/), verified). Stage automation for moving scenery uses a GO from a person, a dead-man control and a go/no-go check before each cue (PRG Stage Command, search summary, unverified).
- **Wizard of Oz** (HRI research). A hidden person controls the robot's words while the team learns what visitors need. A 2025 study used a five-day Wizard-of-Oz café deployment to design the robot's automatic cues ([arXiv 2512.07177](https://arxiv.org/abs/2512.07177), verified abstract).

**What a person can do that they could not before.** The builder's design check is: "Could the builder still give that demonstration in another room, with no internet, no speakers and one device missing?" (`builder-vision.md`). Today the demo is visitor mode, the "try this" cards and a paper script (round 1, 05 §5). With this idea:
- The builder writes the visit once, as cues: "Persona says the welcome" → "Open the System Map on the Newline" → "Arm waves" → "Hand the Quest to a visitor" → "Broadcast view on the Newline" (idea 6).
- The builder presses GO on the phone (the phone remote exists, quick job 124). The next cue shows on standby with its one-line note.
- A missing device disarms its cues by itself, and each cue may name a fallback ("no arm: show the 3D arm and say the line").
- The builder rehearses the whole visit in the test mode (`lab-os serve --simulate`) the night before, and times it.
- The puppet panel: when the AI is slow, wrong or offline, the builder taps a line or an action on the phone ("Say: That was harder than it looks", "Wave", "Open AI Spend"). The persona says and does it in its own voice. Visitors see a smooth show. Each tap is logged, so the builder learns what the AI should have done.

**How it uses what lab-os has.** Every cue is a thing the brain can already do: the hub's "Open on…", the assistant's speech, the arm's fixed poses and the wave, visitor mode, the Command Center's page moves, AI tasks. The Live Devices list knows what is missing. The venues (`venues.py`) already hold the visit-day settings. Motion cues still go through the safety layer, and a person presses GO for each motion cue.

**The crazy version.** Timecode for a whole room: the persona's speech, the Raspbot's entrance, both arms and the Newline run on one clock, like a theme-park show. A cue waits for a real event ("when the visitor grabs the cube") instead of a time. After the visit, the log becomes a two-minute highlight clip.

**Evidence.** QLab cue sequences (verified). The Wizard-of-Oz café study (verified abstract). Round 1's 10-minute show (05 §5) as the first cue list to write.

**Cost and effort.** $0. A cue list file and a runner in the brain: 2 sessions. The standby and GO page on the phone: 1–2 sessions. Disarm and fallback from Live Devices: 1 session. The puppet panel: 2 sessions.

**Main risk.** Too rigid: visitors ask things off the script. Keep the assistant live between cues, and let any cue be skipped or repeated.

**First experiment (one day or less).** Write round 1's 10-minute show as a YAML list of five cues that only open pages and make the persona speak. Fire them from a phone in `--simulate`, with one device unplugged.

**Label.** `New`. (Round 1's show is a paper script. Visitor mode and the "try this" cards are not ordered and have no fallbacks.)

---

## 6. The broadcast view: the room sees what the driver sees

**Inspiration.**
- **Sports TV.** The yellow first-down line on a football field is drawn into the live picture from a calibrated camera and a 3D model of the field, and players hide it, so it looks painted on the grass ([1st & Ten](https://en.wikipedia.org/wiki/1st_%26_Ten_(graphics_system)), verified; first used in 1998).
- **3D games.** A dark "drop shadow" under a jumping character tells the player its height. In an AR grasping study (30 people, 1,620 grasps), drop shadows cut task time and improved depth estimates (IEEE CG&A 2020, unverified, search summary).
- **Theme parks.** The on-ride photo: each rider takes home a picture of the best moment.

**What a person can do that they could not before.** The builder's first scene is "A visitor puts on the Quest and controls an arm. Everyone else can see what the visitor does and how the arm responds" (`builder-vision.md`). Today the others see the arm, and a fisheye Quest view (ideas.md: "A flat picture of what the Quest sees"). With this idea, the Newline shows the stand camera's live picture with:
- the gripper's drop shadow and a thin line down to the table, so everyone sees how high it is;
- the target object outlined, and the reach of the arm on the table;
- the AI's planned pick point, during an AI task;
- a short instant replay of the grasp, then a 10-second clip that the visitor takes home by a QR code.

The Quest driver gets the same drop shadow in AR, which helps the driver judge depth too.

**How it uses what lab-os has.** The hard part of sports AR is the camera calibration, and lab-os already has it. `TableMap.to_pixels(x_cm, y_cm)` and `raised(x, y, z)` turn table points and heights into pixels; the lens correction is in `lens.py`. Forward kinematics gives the gripper's place. `pose_view` already renders the arm model in its pose, so the brain can make the arm's silhouette and draw the overlay *behind* the arm, as the first-down line goes behind players. `draw_grid` already draws on the camera picture for the AI.

**The crazy version.** The commentator: the persona talks over the live view like a sports commentator, from the robot's real numbers ("Gripper 2 cm above the brick… contact… lift!"), with 11's live state stream. The idea of one source of truth also works backwards: a visitor taps a point on the Newline's live picture, and the arm's target goes there.

**Evidence.** 1st & Ten (verified). The drop shadow study (unverified). lab-os's own table map and lens code (read).

**Cost and effort.** $0. The live overlay (shadow, reach, target) on the stand camera stream: 2–3 sessions. The arm's silhouette mask: 1–2 sessions. The replay and the clip with a QR code: 2–3 sessions (the clip stays on the brain; the visitor's phone loads it on the travel router).

**Main risk.** The overlay is off when the stand camera moves. 13's "Check yourself" finds that. Until then, the page says "Camera moved: overlay off" when the board check fails.

**First experiment (one day or less).** Draw a dot at `to_pixels` of the gripper's (x, y) and a line to `raised(x, y, z)` on a saved stand camera picture with the arm in three poses. Check the dot under the gripper by eye.

**Label.** `New`. (12's "One hologram for everyone" is for the Quests, and 12 claims the projected table. This one is for the flat screens and the people around the driver.)

---

## 7. Levels: visitors, the AI and a policy play the same task, and the visitors' runs train the arm

**Inspiration.**
- **Games with a purpose.** A good game makes people produce useful data while they play.
- **RoboCrowd** proved it for robots: an ALOHA in a university café for two weeks, over 200 volunteers, over 800 episodes, with material rewards, interest and a leaderboard. The crowd's data improved later policies by up to 20 % ([arXiv 2411.01915](https://arxiv.org/abs/2411.01915), ICRA 2025, verified abstract).
- **Level editors and time trials.** A level has a start, a goal and a win check. Time trials show the best run as a ghost (Mario Kart).

**What a person can do that they could not before.**
- The builder makes a level: puts the bricks in a start layout, draws a goal zone on the table picture, and names the check ("all red bricks in the zone"). The level is a file.
- A visitor plays it with the Quest. A timer starts at the first grab; the brain checks the goal with `find_object` and the table map, and stops the timer by itself. The Newline shows the board of times.
- The same level runs as an AI task (any model in the Task panel) and with the trained policy. The board then says "Visitors 41 s, Claude 3 min 10 s, SmolVLA failed". Visitors see where AI is today. An expert sees a real, live benchmark on the lab's own tasks.
- Each visitor run is saved as a LeRobot episode of `so101-white`, with the level's name and the result. The level sets the start layouts, so the data covers the table (people alone always put the brick in the same place).

**How it uses what lab-os has.** Quest teleop, `find_object`, the table map, AI tasks (any model), the trained policy runner (`trained_policy.py`), the hub's modules and the Newline. Ideas 1 and 6 make the levels playable and watchable. 13's idea 4 ("AI tasks write their own training data") and idea 5 ("coach mode") get one more data source.

**The crazy version.** A ghost race: the best run plays as a see-through arm in the visitor's headset (the joint recording exists, `teleop/recording.py`). And a policy trained on last month's visitors plays this month's visitors.

**Evidence.** RoboCrowd (verified abstract). RoboTurk collected 137.5 hours and over 2,200 demonstrations from remote workers on phones ([arXiv 1811.02790](https://arxiv.org/abs/1811.02790), verified abstract).

**Cost and effort.** $0. The level file, the timer and the automatic check: 3 sessions. The board on the Newline: 1 session. The same level as an AI task: 1 session. Saving each run as a LeRobot episode (lab-os's own `so101` extra; never the `lerobot` conda env): 3–4 sessions. The ghost: 2 sessions.

**Main risk.** Visitor data is noisy: bad grasps and long pauses. Save the result with each run, and train only on the runs that passed the check. Ask the professor before keeping any data of people (the stand camera sees the table and hands, not faces).

**First experiment (one day or less).** Make one level by hand: three bricks, one goal zone. Write the check with `find_object` on a saved picture. Time the builder and one AI task on it.

**Label.** `New`. (`ideas.md` has "Our own recording and training page" for the builder's demonstrations. This makes visitors the source, with a game that controls the data's spread.)

---

## 8. Shadow mode: test a new AI on real tasks with no motion

**Inspiration.** Self-driving cars test new software in "shadow mode": it runs in the background, decides what it would do, and a comparison layer flags each disagreement with the driver or the current software. It is "the cheapest real-world exposure", but a disagreement is not always a defect (industry guide, unverified secondary source).

**What a person can do that they could not before.** lab-os has a chain of AIs for AI tasks: OpenAI → Claude Code → Gemini → local (`config/models.yaml`, `task_order`). The builder does not know how good the local model (`qwen3:4b` on Ollama) is on real lab tasks, and the builder wants no unattended physical trials ("Prometheus", `builder-vision.md`). With shadow mode:
- During each real AI task, a second model gets the same messages and pictures at each step and proposes its own tool call. The brain does **not** run it.
- The brain compares the two calls: the same tool? A target within 2 cm? The same "finish"? It logs each step.
- The Finished Tasks list shows "Local model agreed on 14 of 20 steps; it would have picked 4 cm left twice". The builder decides from real numbers when the local model may drive with no internet.
- The same works for a new prompt, a new model version, or a trained policy during Quest teleop (the policy predicts; the person drives).

**How it uses what lab-os has.** The task loop (`src/lab_os/ai/task_loop.py`) already builds the messages (`_chat`), asks a model (`_ask`) and runs a call (`_do`). The shadow is one more `_ask` with the same `sent`, with no `_do`. The AI spend already counts each call (a local shadow costs nothing). "What the AI did" already shows each step; the shadow's call goes beside it.

**The crazy version.** The lab never stops learning which AI to trust. Each night (13's "Night school"), the brain ranks every model on the day's real steps. The fallback order in `task_order` becomes a measured choice that the builder approves. During Quest teleop, a policy in shadow shows its ghost (idea 1's crazy version) only when it has agreed with the person for the last 10 seconds.

**Evidence.** Shadow mode practice (unverified, secondary). FIND (2026-09) judges each real-world attempt by comparing pictures before and after, with no human reward labels ([arXiv 2609.32069](https://arxiv.org/abs/2609.32069), verified abstract), which supports an automatic check of the result. 13's FailBench note: VLM judges reach 0.77 at best, so compare *actions* (tool and target), not the judge's words.

**Cost and effort.** $0 with the local model; a cloud shadow doubles that task's cost. The shadow call and the comparison: 2 sessions. The agreement line in Finished Tasks: 1 session. A policy in shadow during teleop: 3 sessions (lab GPU).

**Main risk.** The shadow sees the main model's pictures and history, so it copies the main model's earlier choices. The numbers then look better than the shadow alone. Report agreement on the first step of each task separately.

**First experiment (one day or less).** Replay the steps of five finished tasks from `logs/ai-tools/` offline: send each step's messages to `qwen3:4b` and compare its tool call with the logged one.

**Label.** `New`. (13's night school studies failures after the fact; this tests a second AI live, on every step, with no robot time.)

---

## Wild cards (sound crazy, physically possible for this lab in 2027)

### W1. Ctrl+Z for the table
**Inspiration.** Games with rewind (Braid, the rewind in racing games) and the undo in every editor. In robot learning, the scene's reset is the bottleneck: people reset the scene after each failure ("Leave no Trace", [arXiv 1711.06782](https://arxiv.org/abs/1711.06782), verified abstract). FIND (2026) ran 456 real episodes in about 6 hours with 30 human scene recoveries ([arXiv 2609.32069](https://arxiv.org/abs/2609.32069), verified abstract).

**What it is.** Say "undo that". The arm puts each object back where the "before" picture of the last AI task or level showed it. "Reset level 3" restores the start layout. The brain already keeps before and after pictures for each call (`logs/ai-tools/`), finds objects by name (`find_object`), and has `pick_at` and `place_at` with the object's direction (`turn_deg`). Undo is "for each object that moved: pick it here, place it there".

**Why it matters.** It makes levels (idea 7) and the lab's practice reset themselves while a person watches. That is attended practice, not unattended trials. **Cost:** $0, 3–4 sessions. **Risk:** a stack or a fallen object that the arm cannot pick; it then says which object it could not restore.

### W2. A window into the lab on the Newline
**Inspiration.** Virtual production: on an LED stage, the wall's "inner frustum" follows the tracked film camera, so the background has true parallax ([Unreal Engine in-camera VFX](https://dev.epicgames.com/documentation/en-us/unreal-engine/in-camera-vfx-overview-in-unreal-engine), verified). With a webcam that tracks one viewer's head, a normal screen does the same ("fish-tank VR"). Recent browser demos use MediaPipe Face Landmarker and an off-axis projection in Three.js ([AralimNGA/head-tracking-3d](https://github.com/AralimNGA/head-tracking-3d), MIT, 0 stars, pushed 2026-10-18; [axeljaeger/head-coupled-perspective](https://github.com/axeljaeger/head-coupled-perspective), MIT, 0 stars, pushed 2026-12-11, with Kalman and One Euro smoothing; both verified with the GitHub API).

**What it is.** The builder wants holograms and has no budget for a holographic display. The Newline becomes a window: a visitor walks past, and the live 3D arms (the real joint angles), the Starforge core and the room's model shift with the visitor's head, as if they stood behind the glass. lab-os already vendors MediaPipe Tasks Vision and Three.js (`src/lab_os/web/vendor/`) and has the live 3D arm models. **Cost:** a USB webcam on the Newline (the lab has webcams), 2–3 sessions; works offline. **Risk:** it works for one viewer only; with two faces, freeze the view (one of the repos already does this).

### W3. The lab's arm on the internet, Twitch-plays style
**Inspiration.** Twitch Plays Pokémon: up to 121,000 people played one game at once, in "anarchy" (each command goes through) or "democracy" (a vote every 30 s) ([Wikipedia](https://en.wikipedia.org/wiki/Twitch_Plays_Pok%C3%A9mon), verified). RoboTurk let remote workers teleoperate robots from phones over the internet, and poor networks did not substantially affect them (verified abstract).

**What it is.** During a lab open hour, students at another university open a page, join a queue and play a level (idea 7) on `so101-white` from their browser, with prediction (idea 2) and the soft guide (idea 1). The room's broadcast view (idea 6) streams back. In "democracy" mode, a class votes on the next move of an AI task ("left or right of the cup?"). **Rules that stay:** a person in the lab with STOP, the soft limits and the speed caps, one controller at a time, and the professor's and IT's yes for any tunnel (Tailscale Funnel or a relay). **Cost:** $0 to $5 a month for a relay, 4–6 sessions on top of ideas 1, 2 and 7. **Risk:** abuse and network security. Use a queue with codes that the builder gives out, never an open link.

---

## Cut list

- **A flight recorder / time-travel timeline for every session (Rerun, rr).** 12 cut the "flight recorder" as covered by "What the AI did" and the kept pictures; 13's night school replays logs through changed code. Nothing much better found.
- **OpenTelemetry traces for every AI decision.** Useful plumbing, but 11's conversation bench and the existing `TurnTiming` already measure the same waits. No new ability for a person.
- **CRDTs (Yjs, Automerge) for many screens.** The brain is the one source of truth, and the screens are online with it. CRDTs solve offline peers that edit at once; lab-os does not have that problem.
- **Leases and fencing tokens for many assistants.** The Asker's "taken" counter (`asker.py`) is already a fencing token, and the winter-break "One safety design" covers permissions.
- **Live coding (Sonic Pi's `live_loop`, Strudel).** A real method: the change takes effect "next time the loop goes round" ([Sonic Pi tutorial](https://sonic-pi.net/tutorial.html), verified). Cut: AI programs (`run_program`) and 11's spoken "slower, a bit left" already give most of it, and a person in the lab gains little more.
- **An AI director (Left 4 Dead) that paces the visit.** The cue list (idea 5) with a live assistant does this with the builder in control.
- **Aviation checklists and go/no-go polls run by the computer.** Close to the startup roll call and the "power-up walk" in `ideas.md`, and to the Troubleshooting suite.
- **The mode annunciator (aviation "who has control").** lab-os already shows the controller in the status; one controller at a time is a rule.
- **The surgical "time-out" before an AI move.** Same as "Say before moving" in `ideas.md`.
- **Andon cords.** Lab-os has STOP. The new part would be "ask why at each STOP" as a label for night school: too small for its own idea.
- **Poka-yoke jigs for the camera stand.** 13's "Check yourself" finds a moved camera with no jig.
- **OEE dashboards for the robots.** Covered by 13's numbers and night school.
- **Motion capture retargeting, film previs.** 12's "Show me once" and "Connor's preconstruction".
- **Explorable explanations and intelligent tutors.** 12's "The Primer" covers teaching lab-os with the robots.
- **Reflexes versus planning, animal handovers, attention.** 11 (the reflex layer), 13 (feel without sensors) and 12 (palm delivery) cover them.
- **Generative video as the predictive display.** A 2026 benchmark found no model fast and accurate enough ([arXiv 2605.09670](https://arxiv.org/abs/2605.09670)). Idea 2 uses geometry.
- **A haptic device (Geomagic Touch) for the SO-101.** Expensive; idea 3 uses the leader arm that the lab has.
- **"Skydive".** 11 found and verified it. Its two-stage safety check (a fast probe, then a slow review) is a method, and 11 already uses it.

## Method

**Read in the repo:** `AGENTS.md` rules, `docs/plan/vision.md`, `builder-vision.md`, `FEATURES.md` (greps), `ideas.md` (headings, greps for 40 terms such as replay, predict, fixture, haptic, clutch, shadow, cue, two arms, Tailscale), `config/devices.yaml`, `config/models.yaml`, `src/lab_os/teleop/mapping.py`, `loop.py`, `recording.py`, `web/arm/arm-feed.js`, `web/xr-scene.js` (greps), `webcam-hands.js` (One Euro), `src/lab_os/tools/program.py`, `table_map.py` and `lens.py` (function list), `src/lab_os/ai/task_loop.py`, `src/lab_os/asker.py`, `web/vendor/README.md`. Round 1: `00-morning-digest.md`, `06-adjacent-tech.md` (headings and top findings), `02-deeper-findings.md` (D.3). Round 2: 11, 12, 13 (top ideas and cut lists; 13's night school and 12's preconstruction in full).

**Searches (about 20):** shared autonomy and virtual fixtures in VR; model-mediated teleoperation and predictive displays; SO-101 force feedback and bilateral teleoperation; da Vinci 5 force feedback; motion scaling and tremor filtering; stage automation and GO; QLab cue sequences; live coding robots; Wizard of Oz with LLMs; AR drop shadows; industrial interference zones; policy blending; head-coupled perspective in the browser; automatic resets in robot learning; shadow mode; RoboCrowd, RoboTurk, Twitch Plays Pokémon. GitHub: `gh search repos` for SO-101 haptic, bilateral and force feedback; `gh api` for three head-tracking repos.

**Pages opened (verified):** arXiv abstracts 2509.08226, 2610.05583, 2603.17016, 2605.09670, 2506.21689, 1902.03290, 2511.00139, 2512.07177, 2411.01915, 1811.02790, 1711.06782, 2609.32069; PMC11458697; CMU RI policy blending; Gambetta's netcode article; QLab 5 docs (index and cue sequences); Sonic Pi tutorial; Wikipedia (Interlocking, 1st & Ten, Twitch Plays Pokémon); Unreal Engine in-camera VFX; the README of `jatinsikka/so101-haptic-teleop`.

**Failed:** the arXiv export API timed out (used the abstract pages instead); Intuitive's da Vinci 5 and newsroom pages returned empty (used the PMC study); Springer needed a login (the VLM virtual fixture paper stays unverified); PubMed needed cookies (the drop shadow study stays unverified); `theatrecrafts.com` moved; the QLab cue-list URL from memory gave 404 (found the right page from the docs index).
