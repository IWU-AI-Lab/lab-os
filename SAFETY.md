# Safety

Short and printable. Applies to every robot, every venue, every session.

## Stop
- **Physical:** pull the arm's power plug. Know where it is before the first motion.
- **Software:** the STOP button (every page, any screen; A/X on the Quest in Arm Control, also while an AI tool moves the arm) freezes the arm and holds it. If a page shows **STOP not confirmed** in red, the arm did not take the command and can still move. Press STOP again. If the red text stays, pull the power plug. `Ctrl+C` in the brain's terminal ends the program: the SO-101 then goes **limp** (torque off), so hold it or park it low first. **Shut down lab-os** (⏻, or ⚙ → Safety Limits and Shut Down) does the same, after a confirmation that names each arm that goes limp. Only the brain's own computer can shut lab-os down.
- **STOP on the green arm while LeRobot drives it:** while LeRobot Control or the trained policy runs (the Training page), STOP on any page (also a Raspbot page; also A/X on the Quest) ends that program. LeRobot then lets go of the motors, so the green follower goes **limp**: hold it. If the brain had that arm before, it takes the arm again about a second later and holds it where it is. Every page that shows STOP shows this warning near it while the program runs. STOP does not end LeLab: it has its own stop.
- **After STOP, let go and press again** (issue #647): each page that holds a drive button, a stick, a grip or a key when someone presses STOP must let go first. This is true for every robot, and also for a page that waited because another page had control.
- **STOP ends the whole request, not only the move** (issue #625): when the hub's assistant, a program or an AI task works in steps, STOP between two moves (for example while a camera takes a picture) ends it too. No later step moves a robot until someone asks again.
- **After STOP, an AI tool outside lab-os needs Resume** (issue #652): after a person presses STOP, Claude Code, Codex and every other connected AI tool cannot start a move or a program on any robot. A person must press **Resume** on AI Control first, on a screen that may drive. Resume moves nothing. Before you press it, make sure that the robots can move safely. The hub's assistant, AI tasks and driving by hand do not need Resume. A restart of the brain also ends this.
- **Test both stops** at the start of every session and every demo.

## Dead-man rule
The arm **freezes** whenever any of these happens: clutch released · hand/controller tracking lost · headset taken off · connection drops · input stops · program crashes. Motion only continues while the operator is actively holding the clutch. After lost tracking, the arm stays still until the operator lets go of the clutch and takes it again, also when tracking comes back with the clutch held.

## Who may drive
Only the brain's own computer and the devices with **May drive** (the Command Center) drive a real robot. Every other screen watches and can press STOP. This is also true for a real arm that you plug in after the start. When you turn May drive off, that device's open pages become view-only at once, and a robot that they drive holds still. Each AI program, AI task and question to the assistant that the device started, and that moves a robot, ends at once too (issue #653): the robot holds still, and no later step moves it, also when you turn May drive on again. The programs and tasks of other screens and of the brain's own computer continue. When the venue does not permit motion (`motion_allowed: false`), no page and no AI tool moves a robot. STOP always works.

## Limits
- **Speed:** capped per venue (`max_speed_scale` in `config/venues/*.yaml`). Visitor mode (the visit-day venue) has the lab's settings. Arm Control's **1:1 mode** has its own cap, `one_to_one_max_deg_per_s` (180°/s per joint in both venues); a servo at 60 °C slows it down.
- **Workspace:** each joint stays 3° inside its limits (the soft limits). The gripper and the wrist stay above a floor, `min_z_cm` in the venue, for the AI tools and Arm Control alike: 0.8 cm above the table in both venues, so the jaw tips stop 0.2 cm above it. Each arm's `table_z_cm` in `config/devices.yaml` says where the table is. `uv run --extra so101 lab-os measure-arm <arm>` measures an arm's height (`so101-white` is measured; `so101-green` is not yet). Until an arm is measured, check its height before you trust the floor near the table. A box around the table area is not built yet.
- **The hub's wave** (visitor mode): the one arm move that the hub's assistant can start without a setting. The motion is a fixed list of poses (`config/gestures.yaml`, around `ready`), only for a question from the brain's own computer. It keeps the soft limits, the floor along the whole path, the speed cap, STOP and one controller at a time. Each swing starts and ends gently.
- **The hub's moves to a named pose** ("move the arm to ready", and the poses of "Hand me the cube"): only with ⚙ → Robots → The Assistant May Move the Arm, and only from the brain's own computer. One move all the way, with a gentle start and end. It keeps the soft limits, the floor, the speed cap, STOP and one controller at a time.
- **Limits that can be switched off:** the AI tools' limit for each call, the speed cap and the floor, each `on` by default (`limits:` in the venue file, or ⚙ → Safety Limits and Shut Down; the brain prints `LIMITS OFF …` at the restart). Never on a public venue or one with `limits_locked: true`. **Always kept:** STOP on every screen, the soft joint limits, one controller at a time.
- **No snapping:** relative (clutch) control, gentle ramps, start from the arm's current pose.

## Visitors
- One person at the controls; others stay outside the arm's reach.
- An operator stands next to the arm with the stop within reach at all times.
- Only approved demo commands; no free-form AI control of motion with visitors.

## AI tools
An AI tool (Claude Code, Codex, …) moves a robot only through the brain's tools on the brain's own computer: the same limits as Arm Control, and small steps for each call. Claude Code does not ask before each move (the move tools are on the repository's allow list), because STOP on every screen is enough. A coding session still asks before it runs anything that moves a real arm (`AGENTS.md`). Someone stays near the robot with STOP in reach.
- The hub's assistant moves an arm only with **Full Access** or **The Assistant May Move the Arm** (both off by default), or for the wave. An AI task that the assistant starts on an arm always needs **The Assistant May Move the Arm**. With Full Access, it does only what the screen that asks may do: a screen without **May drive** cannot move a robot through it. Training, the settings, restart and shut down need the brain's own computer.
- **AI Tasks** (AI Control's Task panel, or a goal that you say or type to the assistant) run the AI's loop on the brain with no question before each move. The assistant says the robot and the goal before the robot moves. They are off by default (⚙ → Assistant → AI Tasks), and each task has a time limit and a cost limit.
- Details: `docs/guides/ai-control.md` → "Limits".

## Raspbot
Keep the Raspbot Control page's **STOP** in reach during manual and AI drives. The pages and the AI tools share one drive controller. The brain stops the car when the page's input stops for 0.3 s; the car stops by itself when no command comes for 0.5 s. The program stops every move with a forward component at the 20 cm ultrasonic threshold. After every stop, it sends zero to all four wheels again for 0.3 s. **Max Speed** (50 % until a person changes it) is the speed limit for the pages, the Quest and the AI. The brain enforces it, and only a screen that may drive can change it. The AI starts at 25 % and chooses its speed up to Max Speed. It cannot change Max Speed. To slow the AI down, also during a move, lower the **Speed** slider: the AI then cannot go faster than your value, until you move the slider again or a new AI task starts. At 0 % the car stands still for the AI. The AI never drives forward without a distance reading of 0.3 s or newer. One AI move lasts 5 s at most (an approach: 10 s). A drive to an object also ends when the camera does not see the object for 0.5 s. In an AI task with a goal (issue #658), the car makes many moves by itself, for minutes: stay near it, pick up the cables, and close the way to stairs. The front sensor does not see them. The car has no distance sensor at its sides or its back. Check the clearance before you move sideways or back, or turn. **The calibration** (issue #657) moves the car by itself for 10 to 25 minutes, also back and sideways. Clear 1 m around the car, stay near it, and keep **STOP** in reach. The calibration has all these rules too, and STOP ends it. The program takes commands only from the brain: it checks the brain's key (issue #630). See [the Raspbot guide](docs/guides/raspbot.md#safety).

## Remote mode
Remote sessions (from home, Remote Control, any off-site connection) = **no motion by default**. Read-only checks only, unless someone is physically next to the robot.

## Drones
Excluded from AI, voice and visitor control.

## The green arms (the training set)
`so101-green` is the builder's training set. lab-os may drive it like `so101-white`, with four rules (`AGENTS.md` → "Hard rules"): never change its motor IDs or firmware, its calibration is read-only, never change the `lerobot` conda env (lab-os only runs its `lerobot-rollout` for the trained policy), and never open a port that LeLab or a training run is using. Same safety as every arm: the builder present when it moves, STOP from every screen.
