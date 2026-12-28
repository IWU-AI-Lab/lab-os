# Safety

Short and printable. Applies to every robot, every venue, every session.

## Stop
**Physical:** pull the robot's power plug, or switch off its power. Know where it is before the first motion.

**On the screens** (issue #750): a STOP stops exactly what its name says. Every screen can press each STOP, always.

| Button | It stops | Where |
|---|---|---|
| **Stop All** | Every robot, whoever moves it: a person, an AI, a program, LeRobot or LeLab | Every page, in the corner; the Phone Remote; **A and X together** on the Quest |
| **Stop <robot>** (for example **Stop so101-white**) | That one robot, whoever moves it. The AI task or the program that uses it ends | That robot's pages, also X or Space there; **A or X** in its window on the Quest. Arm Control with two arms: one button stops both |
| **Stop AI** | Everything that an AI does with a robot: the assistant, AI tasks, programs, Claude Code, Codex, a trained policy. A robot that a person drives continues | AI Control |

No STOP ends something that moves no robot: a model training, the conversation with the assistant, a page.

**Resume:** a stopped robot stays stopped until a person presses the **Resume** with the same name.
- **Resume <robot>** and **Resume AI** permit that one again. **Resume All** ends only Stop All: a robot that its own STOP stopped stays stopped.
- Make sure that the robot can move safely before you press Resume. Only a screen that may drive that robot can press it (Resume All and Resume AI: every connected robot). An AI cannot.
- Resume moves nothing and starts nothing again. Let go of the button, the stick, the grip or the key, then press again.
- A robot that you plug in while Stop All is on is stopped too. A restart of the brain ends each STOP, and nothing moves by itself.

**The green arm goes limp:** when LeRobot or LeLab moves `so101-green`, a STOP that ends this movement lets go of the motors. Hold the arm. The pages show this warning beside each STOP that does it, before you press.

| What moves `so101-green` | Stop All | Stop so101-green | Stop AI |
|---|---|---|---|
| Teleoperation or a recording (LeRobot Control or LeLab) | Stops | Stops | Continues |
| LeLab's replay of a recording | Stops | Stops | Continues |
| A trained policy (the Training page's, or LeLab's inference) | Stops | Stops | Stops |

A STOP never closes LeLab. LeLab does not know about Resume: it can move the arm again while a STOP is on.

**When a page shows red words:**
- **STOP not confirmed:** the robot can still move. Press STOP again. If the words stay, switch off the robot's power.
- **STOP not sent:** the brain did not answer. The page has no connection, or no answer came in 0.5 seconds. Press STOP on another screen. The page sends that STOP again only in the 5 seconds after the press. When the brain has it, the words go away. This does not say that the robot stopped: look at the robot.
- **"The green arm may still hold or move":** LeRobot did not end in its normal way. Hold the arm, and switch off its power.

**The brain's end:** `Ctrl+C` in the brain's terminal, or **Shut down lab-os** (only on the brain's computer), makes an SO-101 go **limp**. Hold it, or park it low first.

**Test both stops**, the physical one and Stop All, at the start of every session and every demo.

## Which arm moves
Since issue #784. Every arm that is connected and in `config/devices.yaml` is open and holds still, except a borrowed arm (`so101-green`): it opens at the start beside another arm, or when a person chooses it. A brain that starts with `--arm fake` or `--fake <plug-in>` opens no real arm, at the start or later.
- **A person** moves only the arms in Arm Control's **Right Hand** and **Left Hand** lists. Only a screen that may drive those arms can change the lists, and only while nobody drives. After a change, nothing moves until a new press or grip. An arm that is not chosen any more holds where it is.
- **An AI** can move each connected arm that its AI mode permits, also one that is in no hand. It must name the arm.
- **One at a time:** while a person drives an arm, no AI moves an arm. Two AI requests do not move two arms at the same time.
- **Warning:** nothing in lab-os keeps two arms apart. They can hit each other. Keep the space around every connected arm clear.
- Shut Down, Restart and Ctrl+C let go of every arm. Each SO-101 goes limp: hold them first.

## Dead-man rule
The arm **freezes** whenever any of these happens: clutch released · hand/controller tracking lost · headset taken off · connection drops · input stops · program crashes. Motion only continues while the operator is actively holding the clutch. After lost tracking, the arm stays still until the operator lets go of the clutch and takes it again, also when tracking comes back with the clutch held. While the Quest only estimates the position of a controller or a hand (its cameras do not see it), the arm holds still. If the real position comes back within 0.5 s, the arm follows again from the new hand position. After a longer time, or in 1:1 with the hand too far from the gripper, the operator must let go of the clutch and take it again (issue #648).

## Who may drive
**A screen** (issue #777). The brain's own computer may drive every robot. For each other device, a person chooses the robots in the Command Center (**May Drive**): **All Robots**, or a switch for each robot. All Robots includes a robot that is added later. A device with chosen robots does not get a new robot by itself. A new device has none: it only watches.

| Action | What the device needs |
|---|---|
| Drive a robot, start an AI task or program on it, change its Speed, Max Speed or AI mode | That robot |
| Drive two arms together on Arm Control | Both arms. With one of the two, it drives only that one, and the other one holds still |
| **Resume <robot>** | That robot |
| **Resume All**, **Resume AI** | Every robot that is connected |
| Every STOP, and watching | Nothing |

This is also true for a real arm that you plug in after the start. When you take a robot away from a device, its open pages of that robot become view-only at once, and the robot holds still if the device drives it. Each AI program, AI task and question that the device started ends at once for that robot (issue #653), also when you give the robot back. Its other robots continue. The programs and tasks of other screens and of the brain's own computer continue too. While **Robots May Move** is off (⚙ → Robots), no page and no AI tool moves a robot. Each STOP always works.

**An AI** (issue #777). Each robot has an **AI mode**, and every AI follows it: the assistant, AI tasks, AI programs, Claude Code, Codex and every other AI tool, and a trained policy.

| AI mode | What it means |
|---|---|
| **Read-only** | The AI reads the robot's state and sees through its cameras. Each move is refused |
| **Ask** | A person says yes once for each task. Then the AI moves the robot until the task ends |
| **Auto** | The AI moves the robot without a question, inside the limits |

- The default is **Ask** (⚙ → Robots → **AI Control of Robots**). `raspbot1` has its own mode **Auto**. Set a robot's own mode in AI Control's Task panel, beside **Robot**.
- Only a person changes a mode. No AI tool can do it, also not with Full Access.
- The question names the AI, the robot and the goal, with **Allow** and **Don't Allow**. Only a screen that may drive the robot can answer. No answer in 60 seconds counts as no. While it waits, nothing moves, and a person can drive the robot.
- **Start** in the Task panel, or on the Training page for the trained policy, is the yes for that task.
- Each STOP of the robot or of the AI ends the yes. The yes of an AI tool (Claude Code) also ends after 10 minutes with no move, and when the tool disconnects.
- A change to Read-only ends the AI's move at once, and the robot holds still. **Warning:** if a trained policy moves the green arm, the arm goes limp. Hold it first.
- In every mode, an AI asks before it raises **Max Speed**. One yes is for one change.
- **Robots May Move** (⚙ → Robots) wins over each mode. An AI's own stop is always permitted.
- `lab_os.permissions` answers both questions for every way to move a robot.

**The Command Center's lock** (issue #785): the Command Center gives these permissions. With a PIN set, it opens only with the PIN or a permitted card, and the brain refuses each of its actions before that. No AI tool can unlock it. With no PIN, each person at the brain's own computer can open it. The lock protects against accidents and visitors. It is not strong security: a person who can use the terminal or the files of the brain's computer can go around it. Stop All works while the Command Center is locked.

## Limits
- **Speed** (issue #776): each robot has a **Speed** (how fast it goes now) and a **Max Speed** (the highest that its Speed can be, for a person and for an AI), in percent of its own top speed. The **Master Max Speed** (⚙ → Robots) is one number for all robots: no robot that the brain drives goes above it. A robot's limit is the lower of the two. All of them are 100 % until a person changes them, and the brain keeps them after a restart. A venue can have other values ("Venues" below). A lower limit slows the robot at once, also during a move. A higher limit never makes a robot faster by itself: move the Speed slider. Only a screen that may drive the robot can change its Max Speed. An AI can lower Max Speed (not in Read-only). To raise it, the AI asks a person each time. It can never change the Master Max Speed. Programs that move an arm past the brain (LeRobot Control, the trained policy, LeLab) do not have these limits.
- **An arm's top speed:** 60°/s for a joint with the keys, the mouse and an AI, and 180°/s in relative mode. Arm Control's **1:1 mode** does not follow Speed. It follows the arm's limit: at a limit of 50 %, a joint turns at most 90°/s. A servo at 60 °C slows both modes down.
- **Workspace:** each joint stays 3° inside its limits (the soft limits). The gripper and the wrist stay above a floor, `min_z_cm` in `config/place.yaml`, for the AI tools and Arm Control alike: 0.8 cm above the table, so the jaw tips stop 0.2 cm above it. Each arm's `table_z_cm` in `config/devices.yaml` says where the table is. `uv run --extra so101 lab-os measure-arm <arm>` measures an arm's height (`so101-white` is measured; `so101-green` is not yet). Until an arm is measured, check its height before you trust the floor near the table. A box around the table area is not built yet.
- **The hub's wave** (visitor mode): the one arm move that the hub's assistant can start with no question in the AI mode Ask. In Read-only, it is refused. The motion is a fixed list of poses (`config/gestures.yaml`, around `ready`), only for a question from the brain's own computer. It keeps the soft limits, the floor along the whole path, the speed limit, STOP and one controller at a time. Each swing starts and ends gently.
- **The hub's moves to a named pose** ("move the arm to ready", and the poses of "Hand me the cube"): only as the arm's AI mode permits, and only from the brain's own computer. The hand-over and "let go" are one task, with one question. One move all the way, with a gentle start and end. It keeps the soft limits, the floor, the speed limit, STOP and one controller at a time.
- **The correction after an AI move** (an SO-101, issue #693): when the arm stands more than 0.3 cm from where it was sent, one small move follows, at most 4° for each joint. It keeps the soft limits, the floor, the speed limit, STOP and one controller at a time. It never goes below the floor. There is no correction when a joint's load says that something is in the way.
- **The motion executor** (issue #779, the simulated arm only): an AI's new move can replace the target of its own move. Each step keeps STOP, the speed, the soft limits and the floor. When the speed limit goes down during a move, the arm slows down smoothly to it, in about 0.2 s. The brain's code refuses a real arm there; no setting changes this. A real arm's moves work as before.
- **Limits that can be switched off:** the AI tools' limit for each call and the floor, each `on` by default (`limits:` in `config/place.yaml`, or ⚙ → Safety Limits and Shut Down; the brain prints `LIMITS OFF …` at the restart). Never with `limits_locked: true`. **Always kept:** each STOP on every screen, the soft joint limits, one controller at a time.
- **Venues** (issue #806): a venue is a real place with a name, and it can have other limits, another floor switch, Max Speeds, AI modes and arms than the lab. Each one that it does not have is the lab's. Only a person on the brain's own computer switches the venue (⚙ → Venues), because a switch can raise a limit. The brain refuses the switch while a robot moves, a person drives or an AI works, and when an open arm is not one of the venue's arms. No robot moves because of a switch, and no Speed goes up. A STOP stays on. Each yes for an AI ends. If a venue's file is missing or wrong, the brain does not start with other limits: it stops and says why.
- **No snapping:** relative (clutch) control, gentle ramps, start from the arm's current pose.

## Visitors
- One person at the controls; others stay outside the arm's reach.
- An operator stands next to the arm with the stop within reach at all times.
- Only approved demo commands; no free-form AI control of motion with visitors.
- **Visitor mode** changes what the hub shows, and nothing about a robot (issue #805). Robots May Move, each Max Speed, 1:1, the floor, the limit for each move and the AI modes stay as a person set them. Set them for the visit before you start it.

## AI tools
An AI tool (Claude Code, Codex, …) moves a robot only through the brain's tools on the brain's own computer: the same limits as Arm Control, and small steps for each call. Claude Code itself does not ask before each move (the move tools are on the repository's allow list). The brain asks, as the robot's AI mode says ("Who may drive"). `search_for_object` (issue #692) moves the arm to look for an object only through `move_joints` calls, with the same checks. A coding session still asks before it runs anything that moves a real arm (`AGENTS.md`). Someone stays near the robot with STOP in reach.
- The hub's assistant moves an arm only as its AI mode permits. **Full Access** (off by default) gives it the other tools, and never goes around a mode. It does only what the screen that asks may do: a screen that may not drive a robot cannot move it through the assistant. Training, the settings, restart and shut down need the brain's own computer.
- **AI Tasks** (AI Control's Task panel, or a goal that you say or type to the assistant) run the AI's loop on the brain with one yes for the task, and no question before each move. The assistant says the robot and the goal before the robot moves. They are off by default (⚙ → Assistant → AI Tasks), and each task has a time limit and a cost limit. Claude Code can do such a task too (issue #711): lab-os starts its program for this one task, with only the robot's tools. Stop AI, Stop All and the STOP of the task's robot end the task at once. While one of them is on, no task starts. When an AI service does not work, the next one goes on with the task. It never goes on after STOP.
- **An AI task moves only its robot** (issue #752): a move or a program in the task that names another robot is refused. Outside a task, a program that names no robot moves nothing when more than one connected robot can do the call: it ends and lists the names.
- **A real arm that you plug in later** (issue #728): when the brain takes it in place of the fake arm, each AI task, program and move on the fake arm ends. It never continues on the real arm. The next move of an AI tool that was already connected is refused once, with the reason.
- Details: `docs/guides/ai-control.md` → "Limits".

## Raspbot
Keep the Raspbot Control page's **Stop raspbot1** in reach during manual and AI drives. The pages and the AI tools share one drive controller. The brain stops the car when the page's input stops for 0.3 s; the car stops by itself when no command comes for 0.5 s. The program stops every move with a forward component at the 20 cm ultrasonic threshold. After every stop, it sends zero to all four wheels again for 0.3 s. **Max Speed** (100 % until a person changes it) or a lower Master Max Speed limits the pages, the Quest and the AI (see "Limits"). The AI starts at 25 % and chooses its speed up to this limit. To slow the AI down, also during a move, lower the **Speed** slider: the AI then cannot go faster than your value, until you move the slider again or a new AI task starts. At 0 % the car stands still for the AI. The AI never drives forward without a distance reading of 0.3 s or newer. From 1 m before an object, an AI's drive forward becomes slower (issue #706). The front stop does not change. The front sensor can look between the legs of a chair: then this slower drive starts only when the camera sees the object large. One AI move lasts 5 s at most (an approach: 10 s). A drive to an object also ends when the detector does not see the object for 0.5 s. In an AI task with a goal (issue #658), the car makes many moves by itself, for minutes: stay near it, pick up the cables, and close the way to stairs. The front sensor does not see them. The car has no distance sensor at its sides or its back. Check the clearance before you move sideways or back, or turn. **The calibration** (issue #657) moves the car by itself for 10 to 25 minutes, also back and sideways (**Straight only**: 3 to 5 minutes, forward, back and small turns). Clear 1 m around the car, stay near it, and keep **STOP** in reach. The calibration has all these rules too, and STOP ends it. The program takes commands only from the brain: it checks the brain's key (issue #630). See [the Raspbot guide](docs/guides/raspbot.md#safety). **With more than one Raspbot** (issue #781), each car has its own driver, freeze, Speed and Max Speed. The page's STOP is only for the car that the page shows: read the name on the button. **Stop All** stops every car. When you select another car, the page lets go of the first one, and the new one moves only after a new press.

## Remote mode
Remote sessions (from home, Remote Control, any off-site connection) = **no motion by default**. Read-only checks only, unless someone is physically next to the robot.

## Drones
Excluded from AI, voice and visitor control.

## The green arms (the training set)
`so101-green` is the builder's training set. lab-os may drive it like `so101-white`, with four rules (`AGENTS.md` → "Hard rules"): never change its motor IDs or firmware, its calibration is read-only, never change the `lerobot` conda env (lab-os only runs its `lerobot-rollout` for the trained policy), and never open a port that LeLab or a training run is using. Same safety as every arm: the builder present when it moves, STOP from every screen.
