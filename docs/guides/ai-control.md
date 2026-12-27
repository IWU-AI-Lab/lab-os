# AI control: an AI tool drives a robot through the brain

The brain (`lab-os serve`) gives AI tools two sets of tools over MCP (the standard way that AI tools such as Claude Code, Codex and Claude Desktop call tools):
- the **robot tools:** read the robot, move it a little at a time, stop it;
- the **project tools:** read the docs, git and the device list.

Every move goes through the same safety path as Arm Control, and the brain writes every call to a log. In the AI mode Ask, the brain asks you once for each task ("AI mode"). After your yes, the robot moves with no more questions, so watch it and keep STOP near you. Use the **fake arm** first. Then use the real `so101-white` with the builder at the arm.

## 1. Start the brain
In a terminal, in the `lab-os` folder, run:
```bash
uv run lab-os serve
```
The address for AI tools is `http://127.0.0.1:8081/mcp`. Only this computer can use it. To watch the arm, open **http://localhost:8080/ai** (AI Control) or `/monitor/so101`. To stop the brain, press **Ctrl+C**. For another port, add `--mcp-port 8091`. To start the brain without the AI tools, add `--mcp-port 0`.

## 2. Connect Claude Code (one time for each computer)
In a terminal, in the `lab-os` folder, run:
```bash
claude mcp add --transport http lab-os http://127.0.0.1:8081/mcp
```
This adds the brain to Claude Code for this folder only (not in git). To check it, run `claude mcp list`, or type `/mcp` in a Claude Code session. To remove it, run `claude mcp remove lab-os`. Start the brain before the session. After a restart of the brain, type `/mcp` → `lab-os` → reconnect. Any model works (`/model`).

Any other tool that speaks MCP over "streamable HTTP" (Codex, Claude Desktop, …) can connect to the same address. Its own settings decide if it asks before a move.

## Permissions
The repository's `.claude/settings.json` **allows every brain tool without a question**, for everyone who opens the project. That includes the move tools and `run_program`. The brain keeps it safe: the robot's AI mode ("AI mode"), STOP, the limits (below), and one controller at a time. A person stays at a real robot with STOP near.
- A coding session (a session that works on lab-os's code) still asks before it runs anything that moves a real arm (`AGENTS.md`). A session that you started to drive the arm uses the tools freely.
- To get a question before each move in your own Claude Code only, add the move tools as `"ask"` rules in `.claude/settings.local.json`. "ask" wins over "allow".

## 3. Try it
In the Claude Code session, type for example:
> Use the lab-os tools. Check the arm, then move the gripper 3 cm lower, pointing straight down.

> Pick up the cube that's 15 cm in front of the base and put it 10 cm to the left.

Watch **AI Control** (`/ai`) during the moves. It shows each call as it happens, with the result. **Stop AI** there stops each AI move at once.

## AI mode: Auto, Ask or Read-only
Each robot has an AI mode (issue #777). Every AI follows it.

| AI mode | What the AI does |
|---|---|
| **Read-only** | It reads the robot's state and looks through its cameras. Each move is refused. |
| **Ask** | You say yes once for each task. Then the AI moves the robot until the task ends. |
| **Auto** | It moves the robot without a question. |

To set the mode of one robot:
1. Open **AI Control**. In the Task panel, select the robot.
2. Select the **AI mode** beside **Robot**. **Default** uses the mode in Settings.

To set the default, open ⚙ → Robots → **AI Control of Robots**. It is **Ask** at first. `raspbot1` has its own mode, **Auto**.

When an AI asks, press **Allow** or **Don't Allow**:
- The question of the assistant shows on the screen that asked. When you spoke to it, it also says the question.
- The question of Claude Code or Codex shows on AI Control, and on the hub of the brain's computer.
- **Start** in the Task panel is your yes for that task.
- No answer in 60 seconds counts as no. Nothing moves while the question waits.
- Your yes ends at the end of the task and at each STOP. For Claude Code and Codex, it also ends after 10 minutes with no move.
- For another robot, the AI asks again.
- In every mode, the AI asks before it raises **Max Speed**.

A change to **Read-only** ends the AI's move at once. No AI can change a mode.

## Stop AI, and Resume AI
**Stop AI** on AI Control stops everything that an AI does with a robot, on every robot: the assistant, AI tasks, programs, Claude Code, Codex and a trained policy. A robot that a person drives by hand continues. **Stop All** and a robot's own STOP also stop the AI, but for every robot, or for that one (`SAFETY.md` → "Stop").
1. Make sure that the robots can move safely.
2. Press the **Resume** with the same name as the STOP: **Resume AI**, **Resume All**, or **Resume so101-white**. Nothing moves.
3. Tell the AI to start again. The task, the program or the move that was stopped does not come back.

- While a STOP is on, a move that it stops is refused. The refusal tells the AI which STOP is on and which Resume a person must press.
- The assistant continues to answer and to open pages. The tools that move no robot, `preview_move` and `stop` continue to work.
- An AI's own `stop` stops only its robot, and it needs no Resume.
- Only a screen that may drive the robot can press its Resume. **Resume AI** and **Resume All** need every connected robot. No AI tool can do it, and an AI tool cannot restart lab-os while a STOP is on.
- After a restart of the brain, no STOP is on.

## Claude Code does an AI task
Claude Code can also do a task from lab-os itself (issue #711), without its own window: from AI Control's Task panel, the hub's text line, the voice and the Phone Remote.
1. Switch on ⚙ → Assistant → **AI Tasks**.
2. On AI Control, in the Task panel, select the model `claude-code` and the robot.
3. Type the task. Click **Start**. The task starts only when no STOP is on for the AI and for the robot.

With the assistant, say the AI's name in the goal: "(wake word), with Claude Code, drive the Raspbot to the chair." To use it for each goal, set `ai_tasks:` → `model: claude-code` in `config/local/place.yaml`.

- **The program:** lab-os finds Claude Code on the PATH, in `~/.local/bin`, or in the VS Code extension. It starts the program for one task and ends it with the task. STOP ends it at once.
- **Its tools:** only the tools of the selected robot. It has no terminal, no files, no web, no other MCP servers, and it does not read `CLAUDE.md`.
- **The login:** lab-os uses the Claude login of the person who is logged in on the brain's computer. It does not read the login. With no login, the Task panel shows "Claude Code is not logged in on the brain's computer."
- **Before a handover:** this uses a personal login. Before other people use lab-os, change it to an API key (the setup `claude`), or ask the university for a plan. Anthropic does not permit developers to offer their Claude login to other people in a product.
- **The cost:** the plan costs nothing for each call. The Task panel and AI Spend show the **API equivalent**: what the same tokens cost with the Claude API. It is never in the real total. ⚙ → Assistant → **Monthly Claude Code Limit** (50 dollars at first) and **AI Task Cost Limit** count it. The plan's own usage limit ends it too.
- **The model:** `config/models.yaml` → `claude-code` → `model`. When you change the model, change its prices too.

### When an AI service does not work
An AI task then goes on with the next AI: OpenAI (`sol`) → Claude Code → Gemini → local (`task_order` in `config/models.yaml`). The model that you select is always first. Then lab-os tries all others from the top. Each service gets one turn in a task.
- **The next one takes over** when a service has no key or login, when its limit is reached, or when it gives an error again after one new try.
- **It gets** the goal, the steps so far and a new picture.
- **The Task panel and the assistant say** which AI took over, and why.
- **Nothing takes over** after STOP, at the task's own limits, or when the AI says that the robot task failed.
- A model that cannot see pictures or use tools is skipped. The local model `qwen3:4b` cannot see pictures.

## The tools
**Positions** are in cm from the arm's base: x forward (where the arm points with `shoulder_pan` at 0), y to the arm's left, z up from the table. An arm on a plate has its table height in `config/devices.yaml` (`table_z_cm`; `so101-white`: −1.6). **Tool angle** is the gripper's tilt: 0 = up, 90 = forward, 180 = straight down. Joints use the shared names, in degrees.

| Tool | Tier | What it does |
|---|---|---|
| `arm_status` | read | The joints, the gripper (% open, position in cm, tool angle), the limits, who has control (`free`, `teleop`, `ai`), if motion is allowed, and the robot's profile: `robot`, `skills`, `reach_cm`, `cameras` (`docs/dev/robot-profiles.md`). A tool that is not in `skills` is refused |
| `list_poses` | read | The named poses (`config/poses.yaml`): `ready` (the working pose), `handover` (holds an object out to a person), `home` (folded) |
| `pose_view` | read | A **picture** of the arm's 3D model in its pose now, with optional `marks` ("Seeing the pose") |
| `camera_snapshot` | read | One real picture from a camera, with the table's **cm grid** when the camera has a table map. `board: true` adds the tic-tac-toe board |
| `table_point` | read | One pixel of such a picture → x and y on the table, in cm. For the wrist camera: a pixel of its newest picture |
| `find_object` | read | Finds an object by its name with all the arm's cameras at the same time. Nothing moves ("Finding an object by its name") |
| `preview_move` | read | Checks a move or a path of moves, and moves nothing ("Checking a move first") |
| `move_joints` | move | Some joints to angles, or by amounts (`relative: true`) |
| `gripper` | move | 0 = closed, 100 = fully open |
| `move_to` | move | The gripper point in a **straight line** to (x, y, z), with an optional tool angle. It says "can't reach" instead of a guess |
| `go_to_pose` | move | A named pose |
| `pick_at` | move | A full pick in one call ("Picking up") |
| `place_at` | move | Puts the held object down in one call, on the table or on a thing there ("Putting down") |
| `search_for_object` | move | Finds an object. When no camera sees it, the arm turns and looks at the table with the wrist camera ("Finding an object by its name") |
| `run_program` | move | One short Python program that calls the robot functions ("One program") |
| `stop` | always | Stop now and hold, for any controller. It also ends LeRobot Control and the trained policy: the green arm then goes limp, and the answer says so |

Each move gives back where the arm **really** stopped, and a `clipped` list of what the brain limited. With more than one arm connected, give a tool's `arm` (for example `"xarm1"`), also for an arm that no hand drives on Arm Control. A call without the name is refused, and the answer names the arms. `arm_status` lists the others in `other_arms`. **One arm moves at a time:** a move is refused while an AI moves another arm, or while a person drives one.

**Project tools** (read; the hub's chat uses them too): `project_status` (the current focus), `list_docs`, `read_doc`, `search_docs` (also `docs/design/`), `git_status`, `git_log`, `list_devices`, and `lab_status` (the lab in one call). For example: "Use the lab-os tools: what's next? Then make a plan for the next step."

**Raspbot tools:** `raspbot_status` (connection, control, front distance in mm, speed, Max Speed, whether a person set the limit, skills), `raspbot_camera` (one picture, with a scale under it: the degrees left and right of the car's front, and the front distance), `raspbot_look_around` (3 pictures with their directions; with `behind`, the car also turns around and gives 3 more), `raspbot_find_object` (places in the picture, and each object's direction in degrees from the car's front), `raspbot_look` (only the camera, by degrees), `raspbot_turn` (left or right by degrees), `raspbot_drive` (forward or back by centimetres; also sideways, when the calibration could measure it), `raspbot_drive_to` (to an object by its name: the camera steers, and the car stops at the 20 cm sensor threshold, or when the detector does not see the object for 0.5 s; see "The picture counts more than the detector" below), `raspbot_approach` (straight ahead to the 20 cm sensor threshold) and `raspbot_stop`. A turn or a drive lasts 5 s at most. Its answer says how far the car really came (`turned_deg`, `driven_cm`), the drift of a drive, and `how`: `measured` or `estimate` with the reason. [Calibrate the car](raspbot.md#calibrate-the-car) first. `raspbot_turn`, `raspbot_drive`, `raspbot_drive_to` and `raspbot_approach` take `speed_pct`: the AI starts at 25 % and goes up to the car's limit (`speed_limit_pct` in `raspbot_status`). From 1 m before an object, the car becomes slower by itself. Setup and the first drive: [Drive with an AI tool](raspbot.md#drive-with-an-ai-tool).

**More than one robot of a type** (the Raspbot and ROS 2 tools): each tool takes `robot`, the robot's name. With one robot, the AI can leave it out. In an AI task, the tools move only the task's robot. In all other cases, a tool without a name is refused, and the refusal names the robots: the brain never picks one. "Drive the Raspbot to the door" with two cars connected: the assistant asks which one.

**The picture counts more than the detector (the Raspbot):** the object detector does not know a chair from very near and from below. "Not found" means that the detector did not find the thing, not that it is not there.
- `raspbot_drive_to` says `near` when the object was large and near the middle of the picture, and then the detector lost it. The object is probably directly in front of the car. The front sensor can look between the legs of a chair and measure a longer distance.
- With `near`, `lost`, `not_seen` and `obstacle`, the AI gets a new picture and looks itself.
- "Drive to the chair" is done when the AI sees the chair large and straight ahead, at about 1 to 2 ft.
- The AI can also drive by what it sees, without the detector. It reads the degrees under the thing on the picture's scale, turns by them (`raspbot_turn`) and drives a short way (`raspbot_drive`).

## The hub's buttons as tools
Each action of a button on a hub page is also a tool, for Claude Code, Codex and the hub's assistant (with Full Access). Each tool calls the same code as its button, with the same checks. The hub's assistant uses only the tools that the screen that asks may use. Moves need **May Drive** for that robot, and its AI mode ("AI mode"). Training, settings, restart and shut down need the brain's computer. The assistant says which permission is missing.

| Tool | Tier | The button |
|---|---|---|
| `hub_screens` | read | The devices with the hub open, their monitors and what each shows |
| `open_on_device`, `bring_back` | act | Open or close a module on another device |
| `set_up_the_room` | act | ⚙ → Set Up the Room (`room.yaml`) |
| `list_settings`, `change_setting`, `change_device_setting` | read, act | ⚙, and ⚙ → This Device on a device |
| `visitor_mode` | act | ⚙ → Visitor Mode. It changes what the hub shows, and nothing about a robot |
| `quest_view` | act | The strip's Quest view button |
| `say_aloud` | act | Says a sentence with the assistant's voice on a screen |
| `set_max_speed` | act | Change a robot's **Max Speed** (robot, percent). To raise it, the brain asks you each time. No tool changes the **Master Max Speed** or an AI mode: only a person can (issues #776 and #777) |
| `teleop_speed`, `teleop_mode` | act | Arm Control's speed and its hand → arm mode |
| `wave_arm` | move | Visitor mode's "Ask me to wave" |
| `training_lelab`, `training_lerobot_teleop` | act | The Training page's LeLab and LeRobot Control |
| `restart_lab_os`, `shut_down_lab_os` | act | ⚙ → Restart Now and Shut Down (an SO-101 goes limp) |

What only a page can do for itself (full screen, Desktop control, Enter VR and Enter AR, Back to the start screen) is not a tool.

## Limits
The brain limits and refuses. It never trusts the numbers that it gets. `SAFETY.md` has the rules for people.
- **The same path as Arm Control:** the soft limits (3° inside the real limits), the arm's **Speed** up to its limit, and at most 60°/s for a joint (all joints arrive together). A move to a named pose speeds up for 0.5 s at the start and slows down for 0.5 s at the end.
- **Small steps for each call** (`ai_tools` in `config/place.yaml`, or ⚙ → Robots): at most **30° for each joint** (`move_joints`, `go_to_pose`; not the gripper) or **10 cm** (`move_to`). A larger request goes part of the way and says so.
- **The floor:** nothing goes below `min_z_cm` (0.8 cm above the table in the lab). The jaw tips then stop 0.2 cm above the table. The brain checks the whole path. An arm that is already lower can move up, never down. If one arm stops higher than the other, stop the brain and measure it: `uv run --extra so101 lab-os measure-arm <arm>`.
- **Refused, nothing moves:** the robot is Read-only, or a person did not allow the task ("AI mode"); a STOP is on for the AI or for the robot ("Stop AI, and Resume AI"); **Robots May Move** is off; Arm Control has control; another AI move still runs; lab-os is shutting down; an unknown arm, joint or pose; a point out of reach or a path where the arm would flip; anything that is not a number.
- **One controller at a time:** while an AI move runs, Arm Control input is refused, and the pages show the AI tools as the controller.
- **Switching limits off:** the limit for each call and the floor are on by default. Set each one to `off` under `limits:` in `config/place.yaml`, or in ⚙ → Safety Limits and Shut Down, then restart the brain. With `limits_locked: true`, nobody can switch them off. STOP, the soft joint limits and one controller at a time always stay.
- **Venues:** a venue can have other limits, Max Speeds and AI modes (⚙ → **Venues**). An AI's change of a setting is only for the venue in use. Only a person switches, makes, renames or deletes a venue. After a switch, the AI must ask again.
- **Stopping:** `stop`, Stop AI, Stop All, the arm's own STOP, or a cancelled tool call freezes the arm. After a person's STOP, a person must press its **Resume**.
- **A real arm plugged in later:** when the brain takes a real arm in place of the fake arm, a program or a move that runs ends with "A real arm was plugged in, so this task ended. Start it again to use the real arm." The next move of an AI tool that was already connected is refused once with this sentence. The move after that goes to the real arm.
- **Unplugged:** the move ends with `"result": "disconnected"`, and every move is refused until the arm is back. The brain connects again by itself.

## 4. On the real arm (`so101-white`, in the lab)
Do this only with the builder at the arm, with a hand near STOP. In a coding session, ask before the first real move (`AGENTS.md`).
1. One time: run `uv sync --extra so101` (LeRobot, about 5 GB; plain `uv sync` removes it).
2. Clear the table around the arm. Measure where the cube is from the center of the base: cm in front, cm to the left.
3. Start the brain slowly: `uv run --extra so101 lab-os serve --speed 0.3`. The terminal says "Plugged in: so101-white" and "AI tools can move the REAL so101-white". To show the hub on other screens too, add `--host 0.0.0.0`. Other screens only watch, and their STOP works.
4. In Claude Code, type `/mcp` → `lab-os` → reconnect.
5. Start with small steps: "Read the arm's status", "Go to the ready pose", "Move the gripper 3 cm lower, pointing straight down". Then give the full task with your real measurements.
6. To stop, press **Stop AI**, **Stop so101-white** or **Stop All**. To continue, press the **Resume** with the same name. Ctrl+C stops the brain, and the SO-101 goes limp: hold it if it is lifted.

**Poses:** `ready` reaches forward, about 5 cm up (Arm Control and the fake arm start there). `handover` holds an object out to a person, about 28 cm out and 20 cm up. `home` is the folded pose where the builder leaves the arm. Two joints of `home` are past their soft limits, so the move stops at the limits and says so (`clipped`). When the brain lets go of the arm, it settles into the real rest.

### The green arm
`so101-green` is the training set's follower. Its rules are in `AGENTS.md` → "Hard rules". It has the same tools and limits as the white arm: `uv run --extra so101 lab-os serve --arm so101-green --speed 0.3`.
- **Close LeLab first,** and stop any recording or training run. If another program has the green port open, the brain refuses with a sentence that names it, and opens nothing.
- **The calibration:** lab-os drives with its own copy of the training calibration (`calibration/so101-green/`, `calibration/so101-green-leader/`). It refuses if the copy is different from the training file (the sentence gives the `cp` command), or if the motors hold a different calibration.
- **A person opens it:** the brain opens the green arm by itself only beside another arm at the start, as the left hand's arm. Else, select it on Arm Control, or give it to an AI task. An AI tool cannot open it. When it is open, the tools name it. To only read it: `uv run --extra so101 python -m lab_os.plugins.so101.driver so101-green --watch`.
- When the brain connects, it writes LeRobot's usual settings (PID gains, acceleration, the gripper's current limit) to the motors, as LeLab does. Never IDs, baud rate, firmware or calibration.

## Looking through a camera
`camera_snapshot(camera, width_px=640)` gives one real picture as a JPEG. If another program has the camera open, the brain refuses. A page of the brain that shows the camera does not stop it: they share the one open camera. The brain waits up to about 6 s until the picture's brightness is stable. The cameras are `so101-white-cam-stand` (about 60 cm up behind the arm, looking forward and down), `so101-white-cam-wrist` (along the jaws), and the same two for `so101-green`. Where each one is plugged in: `docs/guides/plug-in.md`.

## Table map
A printed sheet tells lab-os where the stand camera's pixels are on the table. Then its pictures get a **cm grid** (yellow lines = x, blue = y, every 5 cm, a red dot at the center of the base), and `table_point` changes a pixel into cm. It is correct only on the table's surface: read the point where an object **touches** the table.

**The two ways to make it:**
- **`lab-os arm-cameras`** measures the lens and the place of both cameras of an arm. Use it for `so101-white`. The grid is then correct on the whole table, and the wrist camera has a grid too. `so101-white` was measured on 2026-12-08.
- **`lab-os table-map`** uses one picture of the sheet. Without a measured lens, its grid is correct only near the sheet.

### Measure both cameras (`lab-os arm-cameras`)
Do this again when a camera moved on its mount, or when you change the arm's `joint_offsets_deg` or `table_z_cm` in `config/devices.yaml`. It takes about 15 minutes. Nothing moves by itself: the arm's motors are off, and you move the arm by hand.
1. Print the sheet (step 1 of "One picture of the sheet" below).
2. Hold the arm, and stop the brain (Ctrl+C).
3. Run `uv run --extra so101 lab-os arm-cameras so101-white`.
4. Do what the command says. It has three parts: the wrist camera looks at the sheet from 20 places, the stand camera looks at the same sheet, and you hold the sheet on a stiff book in front of the stand camera at 40 places. The command takes the pictures by itself and counts the good ones.
5. Read the errors in mm at the end. On 2026-12-08, the wrist camera had 5 mm and the stand camera 0.1 mm on the sheet.
6. Open the picture that the command names. The table's edges and the grid's lines must be straight.

It saves `config/local/arm-cameras/<camera>.yaml` for each camera. The pictures stay in `logs/arm-cameras/`. To calculate again from them, add `--pictures <folder>`. To go back to the old table map, move the stand camera's file out of the folder.

**What you see then:** each picture that an AI tool gets from these cameras is the corrected one, with a thin black border. The wrist camera's grid is calculated from the joint angles at the moment of the picture. If the arm moves during the picture, the picture has no grid, and the answer says so.

### One picture of the sheet (`lab-os table-map`)
Do this one time, and again when the stand camera or the arm moves. If the camera has a measured lens, the command keeps the lens and measures only the camera's place:
1. Print `models/charuco/calibration-sheet-letter.pdf` at **100 %** ("Actual size"). Measure one square. If it is not 35 mm, add `--square-mm <your measurement>` in step 4.
2. Put the sheet flat in front of the arm, with the long edge pointing straight away from the arm.
3. Move the jaw tips onto the sheet's **"Board origin" corner** (Arm Control). Read the gripper's x and y on AI Control or with `arm_status`. Use the arm's numbers, not a ruler.
4. Move the arm off the sheet. Run `uv run --extra so101 lab-os table-map so101-white-cam-stand --origin <x cm> <y cm>`. It says how many of the 24 corners it found and the worst error (5 mm or less is good). It saves `config/local/table-maps/so101-white-cam-stand.yaml` (with a measured lens: the file in `config/local/arm-cameras/`) and a picture with the grid in `logs/table-maps/`.
5. Open the picture. The red dot must be on the base, and the lines must follow the squares. Remove the sheet.

To try it without a camera, add `--image picture.jpg`.

## Finding an object by its name
`find_object(label)` runs the brain's object detector (YOLOE, the same model as the Raspbot's labels) on the pictures of all the arm's cameras, taken at the same time. Nothing moves. It knows the words in `config/labels.yaml` (for example "cup", "pen", "blue cube"; "cube" finds each coloured cube). A name with no word there is refused, with the list of words. To add a word, put it in `config/labels.yaml`, run `uv run lab-os labels build`, and start the brain again.
- **Two cameras:** when both cameras see the object at about the same place (2.5 cm), the answer has one match with both camera names (`cameras`). When the places are different, the answer has two matches, and its `message` says so. Give `camera` to look with one camera only.
- **The colour:** in a picture where the detector finds nothing, a name with a colour ("blue cube") is also looked for by its colour. The colours and the cubes' size are in `config/colours.yaml`. A patch with a size that does not fit a cube is not a cube (a pen, a part of a robot). The colour also checks the detector: on 2026-12-08 it called the blue cube "green cube". `how` says how each match was found: `detector` or `colour`. Without the detector's model, only the colour finds things.
- **Only `found` is for a pick:** each match gives `table_cm` (its middle on the table, as `move_to` and `pick_at` take it), its place in the picture, and the other camera's under `also`. A match that the arm cannot reach is in `out_of_reach`. A match on the arm itself, cut off by the edge of the picture, or with the wrong colour or size is in `ignored`, with the reason.
- **The place:** for a box of the detector, the middle is half the object's width behind the box's lower edge: correct for a cube, a cup and a pen that lies across the picture. In the wrist camera's picture, it is the middle of the box, half the object's size above the table. For a cube with a colour patch, the patch gives the middle (about 0.5 cm exact on the pictures of 2026-12-08).
- **The picture counts more than the detector (the arm, issue #694):** the detector and the colour miss things. When `find_object` finds nothing, its answer tells the AI to look at the pictures of all cameras itself, and to give `table_point` the pixel where the object touches the table. This works for the wrist camera too. When a match does not fit the picture (for example a part of an arm), the AI does not use it. An AI task gives up only after the AI looked itself.

`search_for_object(label)` first does the same as `find_object`. Only when no camera sees the object, the arm turns and looks at the other parts of the table with the wrist camera, about 15 cm above the table. It does not fold away first. It stops as soon as a camera sees the object, after 75 s, or when it has seen the table that the arm reaches. Each move is a `move_joints` call with its checks: STOP, the soft limits, the floor, one controller at a time. The answer says `found`, `out_of_reach`, `not_found` (with `seen_pct`) or `stopped`. It needs the wrist camera measured with `lab-os arm-cameras`. "Hand me the cube" uses the same two steps.

## One program
With `run_program`, the AI writes one short Python program, and the brain runs it at once, with no model call between the steps. The MCP server tells the AI to prefer one program over many single moves.
- **Functions:** the tools of the connected robots' skills, for example `arm_status`, `list_poses`, `find_object`, `find_cube` (the surest blue cube, or `None`), `search_for_object` (it moves the arm to look), `table_point`, `move_to`, `pick_at`, `place_at`, `gripper`, `go_to_pose`, `move_joints`, `preview_move`, `wait`; the Raspbot's `turn(direction, degrees)`, `drive(direction, cm=20)`, `look`, `approach` and `find_object` (give `robot=`). Also `snapshot(camera)`, `crop(…)`, `math`, `statistics`, `print` and the plain builtins. The answer lists them under `functions`.
- **Which robot:** when only one connected robot can do a call, the call needs no name. When more than one can do it, give `arm=` or `robot=` with the name from `config/devices.yaml`. Without a name, the program ends with a sentence that lists the names (issue #752). In an AI task, a program moves only the task's robot.
- **Memory:** the variables, functions and pictures stay for the next program in the same `session` (default `main`). The session ends with `end_session: true`, with **Forget** on AI Control (only on a screen that may drive), or when the brain stops.
- **Limits:** no imports, no files, no network, no names that start with `_` (RestrictedPython). The time limit is 120 s by default, 300 s at most. One program runs at a time in a session.
- **Safety:** every call has the same checks as a single tool call. Stop AI, Stop All and the STOP of the program's robot end the program at once, also in a loop that calls nothing. A refusal, a stopped move or an error also ends it.
- AI Control shows the program ("Program 3") with its code, and each of its calls below it.

## Picking up
`pick_at(x_cm, y_cm, height_cm=2.5, open_pct=100, label=None)` picks up the object at (x, y) in one call, in five steps, each through the same safety path:
1. Open the gripper.
2. Go 6 cm above the object, pointing straight down. Where straight down cannot reach, the gripper tilts by up to 60° (`tool_angle_deg` in the result). The gripper point is on the fixed jaw, so it goes 2 cm beside the object. There, the wrist camera looks for the object (`label`, or the name that `find_object` gave for that place). When it sees the object up to 3 cm from (x, y), the arm goes above the place that it sees (`last_look` in the result).
3. Go straight down, 4 cm below the object's top, never below the floor.
4. Close.
5. Lift back up.

Before anything moves, it checks the reach, that the point above is within 10 cm of the gripper, and the usual limits. AI Control shows each step just before it moves. The result is `holding` or `missed`. The result is `holding` when the gripper stops above the reading of an empty close (`empty_close_pct` in `config/robots/so101.yaml`, 8.5 % for the SO-101). Thus a thin object, for example a pen, counts as held. The message gives where the gripper stopped. The pick ends early on STOP, or when a step stops more than 1.5 cm wrong.

## Putting down
`place_at(x_cm, y_cm, below_cm=0, turn_deg=0, height_cm=None, keep_direction=False)` puts the held object down with its middle at (x, y), in one call (issue #709). It is the partner of `pick_at`: the normal way is `pick_at`, then `place_at`. `below_cm` is the height of the thing below the place: 0 for the table, 3.2 for the top of a Duplo brick. The steps:
1. Turn the wrist, only when the person asks for a direction (issue #733). `keep_direction=True` turns it by as much as the base turned since the pick, so that the object keeps its direction on the table ("put it down the same way"). `turn_deg` turns it more ("turn it to face the cup"). The turn is the shortest one: the jaws look the same after 180°. When the turn is more than 30°, this step has more than one move. Without a direction, the wrist does not turn.
2. Go 6 cm above the place, at the tool angle of the pick. Where that is too high to reach, the arm goes lower, to 2 cm at least. The gripper point goes 2 cm beside the object's middle, as in `pick_at`.
3. Go straight down, until the object's bottom is on the thing below.
4. Open the gripper 15 % more than it holds the object (`place_open_pct` in `config/robots/so101.yaml`).
5. Go straight up.
6. Turn the wrist back to where it was before step 1 (only after a turn in step 1).

It needs something in the gripper. It uses the height and the tool angle that `pick_at` took. Give `height_cm` only when `pick_at` did not take the object. Before anything moves, it checks the reach, that the point above is within 10 cm of the gripper, and the usual limits. AI Control shows each step just before it moves. The result is one of these:
- `placed`: `placed_cm` is the object's middle (from the joints), and `off_by_place_cm` is its distance from (x, y). When the wrist cannot turn far enough, `turned_deg` and the `message` say how far the object is turned.
- `not_placed`: a step stopped more than 1.5 cm wrong, or step 3 stopped more than 0.5 cm above the place (`place_high_cm` in `config/robots/so101.yaml`). Then something under the gripper or the wrist camera's holder stopped the arm. The arm stays there and does not open the gripper: the object is still in it.
- `stopped` or `disconnected`, with the step.

## Seeing the pose
`pose_view` draws the arm's 3D model in the pose that its motors report. On the left is the side view in the arm's own plane. On the right is the top view, as seen from behind the arm. It shows a **red dot** at the gripper point, a **magenta ×** at the last `move_to` target, and the AI's own **blue marks** (`marks`, at most 10, for example `{"x_cm": 15, "y_cm": 5, "z_cm": 1.5, "label": "cube", "size_cm": 3}`). It knows only what the joints say. To see it yourself, open http://localhost:8080/api/pose-view.png. Only arms with a 3D model (the SO-101s) have it.

## "Arrived" or "stopped short"
After each move, the brain holds the target for 0.5 s, then reads where the motors really are. The result is `arrived` when each joint is within 4° of its target and, for `move_to` and `pick_at`, the gripper point is within 0.5 cm. Otherwise it is `stopped_short`, with `off_by_cm`, `joints_short_deg` and a `message`. The white arm's usual sag (up to 3.5°, mostly the elbow) can still make `move_to` say `stopped_short`. AI Control shows these as "short".

**On a simulated arm only (issue #779):** the AI can send a new `move_joints`, `move_to`, `go_to_pose` or `gripper` call during its own move. The arm then goes to the new target at once, and the earlier call returns `replaced`. There is no wait of 0.5 s: the brain reads the position when the motors are still.

**The arm that hangs low (issue #693):** an SO-101 holds the target of its last move. The next move starts from that target, not from where the motors hang. When the arm stands more than 0.3 cm from where it was sent, the brain sends one small correction: each joint of the move gets 60 % of its miss more, at most 4°. The correction keeps the soft limits, the floor, the speed, STOP and one controller at a time. There is no correction when the miss is more than 3 cm, when a joint's load is more than 80 % (something may be in the way), or when it would go below the floor. The answer's `sag_trim` says what happened. The numbers are in `config/robots/so101.yaml` → `trim`.

## Checking a move first
`preview_move(moves)` checks a move, or a path of up to 20 moves, with the same checks as the move tools. Nothing moves. For example: `[{"tool": "move_to", "x_cm": 22, "y_cm": 0, "z_cm": 9, "tool_angle_deg": 180}, {"tool": "pick_at", "x_cm": 22, "y_cm": 0}, {"tool": "place_at", "x_cm": 22, "y_cm": 8}]`. The answer gives each move's result (`would_arrive`, `would_pick`, `would_place`, or `refused` and why), what would be clipped, where the arm would end, its lowest point and its largest joint change. It stops at the first refusal. `can_move_now` says if the arm can move now.

## The log
The brain writes every call (time, tool, arguments, result and data) to `logs/ai-tools/<date>_<time>.jsonl`, one file for each run of the brain (not in git). Each move also takes a picture from each of the robot's cameras before and after the move. The pictures are in `logs/ai-tools/<date>_<time>/`; the move's answer and AI Control show them. A camera that is busy or does not answer in 4 s is left out.

## The brain runs the task itself (AI Tasks)
The brain can run the AI's loop itself, with any model in `config/models.yaml`: the model looks, moves with one tool or writes one program, checks the result, and goes on until the task is done.

**Caution:** **Start** is your yes. After it, the task moves a real robot without a question before each move. Keep STOP near you.

1. Open ⚙ → Assistant. Switch on **AI Tasks** (off by default).
2. Open AI Control (`/ai`).
3. In the Task panel, type the task, for example "Put the blue cube in the cup".
4. Select the **Model** and the **Robot**.
5. Click **Start**.

You can also give the goal to the assistant, on the hub or on the Phone Remote. Say or type it, for example "(wake word), drive the Raspbot to the door".
- The assistant says the robot and the goal first. The robot moves after that sentence. If the sentence is wrong, press STOP, or say the wake word: then the task does not start.
- At the end, the assistant says the result on the screen that asked. It waits until nobody talks.
- Ask "What is the Raspbot doing?" while the task runs.
- In the AI mode **Ask**, the assistant asks you first. Press **Allow**. If a setting or **May Drive** for the robot is missing, the assistant says which one, and nothing moves.
- The task uses the model in `place.yaml` → `ai_tasks`.

For each task:
- **What you see:** each step shows in "What the AI did". The Task panel shows the step, the time and the cost so far, and at the end the result (Done, Failed, Can't do it, Stopped, Time limit, Cost limit or AI error) and the cost.
- **Stop AI**, **Stop All** and the STOP of the task's robot end the task at once.
- **Continue** (issue #694): for 1 hour after a task on the selected robot ends, the Task panel shows **Continue** beside **Start**. Type a reply, for example a correction ("The blue cube is there. Only one face is blue."), and click **Continue**. The AI gets the last task's goal, its steps in short, its result, its last pictures and your reply. **Start** begins a new task, as before. A reply has the same limits and the same permission rules as a new task. After STOP, **Continue** is a new decision, as **Start** is. "What the AI did" shows "Task, continued".
- **May Drive:** if you take the robot away from the device that started the task, the task ends at once and the robot holds still. The Task panel says why.
- **Limits:** each task ends after **AI Task Time Limit** (5 min by default) or **AI Task Cost Limit** ($1.00 by default), both in ⚙ → Assistant. A task does not start when the monthly AI budget is used up. One task runs at a time. Only the brain's computer and the `drive_from` devices can start a task.
- **Max Speed:** the Task panel shows the **Max Speed** of the robot that you selected, the same number as on its page. You can change it while the task runs. The AI can lower it. To raise it, it asks you each time ([the Raspbot's AI speed](raspbot.md#drive-with-an-ai-tool)).
- **Only its robot** (issue #752): a task moves only the robot that you selected. A move or a program that names another robot is refused, with a sentence that says which robot the task is for. A program can still read another robot's camera or state.
- **Any robot:** the model gets only the tools of the robot's skills, `run_program` and `finish`. A task that needs another skill ends with "Can't do it".
- **The models:** the **Model** menu lists each setup in `config/models.yaml` that sees pictures and uses tools. A setup with no key shows what is missing.
  - `sol` (GPT-6.2 Sol) is the first choice. It thinks before each step. A long task (44 steps) costs about $0.60.
  - `astra` (GPT-6.2 Astra) is OpenAI's strongest model. The same task costs about $2.50, so **AI Task Cost Limit** ends it at $1.00. To let it go on, set a higher limit in ⚙ → Assistant.
  - `arm` (GPT-6 Luna) is small, fast and cheap. `strong` is the same model, and it thinks.
  - `claude-code` is Claude Code ("Claude Code does an AI task"). `claude` needs `ANTHROPIC_API_KEY` in `.env`.
- **Compare the models:** in the Task panel, click **Finished Tasks**. For each task, the list shows the result, the goal, the model, the robot, the steps, the time and the cost. Point at a task to read its last message. When another AI took over, the list says so: do not compare that task. The brain keeps the list in `logs/ai-tasks.jsonl` (not in git), also after a restart.
- **An error** says the reason that the AI service gave. "Try again in a moment" shows only when the error can go away by itself.
- **Recovery:** after each step, the brain checks the robot's own numbers (for example "missed"), and the model takes a new picture when it needs one. After a failed step, the model tries another way, 3 times at most.
- **Pictures:** the model decides when it looks. In each step it sees its last 3 pictures. Change the number in ⚙ → Assistant → **AI Task Pictures** (1 to 8). More pictures cost more for each step. After a step that gives more pictures (a look around), the model sees all of them once. Each picture has a label: how long ago it was, and where the camera looked from the robot's front at that time ("12 s ago, the camera looked 30° left"). For an arm, the label has the camera's name.
- **The number of pictures for each model:** in `config/models.yaml`, give a setup `last_pictures:` with a number from 0, or `all`. That number then counts for this model, not **AI Task Pictures**. With 0, the model sees the pictures of a step only once, in the next step.
  - `sol`, `astra` and `strong` have `all`: the service reads the repeated part from its cache, at a lower price. With a number, lab-os changes each older picture to a short text. The cache then ends there, and the model forgets its earlier thoughts, so each step costs more.
  - Claude Code always sees all pictures: it keeps them in its own conversation.
- **Older pictures:** the brain keeps each picture that the model got for 1 hour, in `config/local/ai-pictures/` (not in git, 200 MB at most). Then it deletes the picture. If the brain is off at that time, it deletes the picture at its next start. The model can list the pictures (`list_pictures`), also those of earlier tasks, and see up to 8 of them in one call (`get_pictures`).
- **The Raspbot's goals:** a goal can have an end ("Drive to the red chair") or be open ("Wander around the room for 3 minutes", "Look for a cup"). The model reads this from your words. An open goal ends as Done when its time is over, and the message says what the car did and saw. If **AI Task Time Limit** comes first, the car stands still for the last 30 s (less for a short limit), and the model ends the task. An obstacle is not a failed step: the car turns and goes on. Only failed steps in a row count. A car that is stuck ends the task as Failed. How to start: [Give the Raspbot a goal](raspbot.md#give-the-raspbot-a-goal).
- **Memory:** each robot has its own notes and programs that worked, in `config/local/arm-memory/<robot>/` (not in git). The model reads the newest notes at the start of a task, and the brain keeps a note or a program at the end. A note is a fact about the robot that helps later, also in another room. The model gets the instruction to write no note about one room, a person or a guess why a try failed, and the brain writes no note by itself. The Task panel lists the notes, each with **Delete**.

The code: `src/lab_os/tools/robot.py` (the tools), `tools/robot_rules.py` (their limits and numbers), `tools/robot_pick.py` (`pick_at`, `place_at`), `tools/robot_pictures.py` (the pictures), `tools/mcp_server.py` (MCP), `tools/program.py`, `tools/table_map.py`, `tools/lens.py` and `tools/arm_camera.py` (the measured cameras), `tools/arm_camera_setup.py` (`lab-os arm-cameras`), `tools/calllog.py`, `ai/task_loop.py`, `ai/recovery.py`, `ai/pictures.py` (a task's pictures), `ai/robot_memory.py`.
