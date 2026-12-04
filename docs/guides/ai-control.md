# AI control: an AI tool drives the arm through the brain

The brain (`lab-os serve`) gives AI tools two sets of tools over MCP (the standard way that AI tools such as Claude Code, Codex and Claude Desktop call tools):
- the **robot tools:** read the arm, move it a little at a time, stop it;
- the **project tools:** read the docs, git and the device list.

Every move goes through the same safety path as Arm Control, and the brain writes every call to a log. Claude Code does not ask before each move (section 3), so watch the arm and keep STOP near you. Use the **fake arm** first. Then use the real `so101-white` with the builder at the arm (`SAFETY.md`, section 5).

## 1. Start the brain
In a terminal, in the `lab-os` folder, run:
```bash
uv run lab-os serve
```
The brain shows its addresses. The address for AI tools is `http://127.0.0.1:8081/mcp`. Only this computer can use it; nothing on the network can connect to it. Open **http://localhost:8080/monitor/so101** in a browser to watch the arm. To stop the brain, press **Ctrl+C**.

For another port, run `uv run lab-os serve --mcp-port 8091` and use that port below. To start the brain without the AI tools, add `--mcp-port 0`.

## 2. Connect Claude Code (one time for each computer)
In a terminal, in the `lab-os` folder, run:
```bash
claude mcp add --transport http lab-os http://127.0.0.1:8081/mcp
```
This adds the brain to Claude Code for this folder only (scope `local`, kept in your own Claude Code settings, not in git). To check it, run `claude mcp list` (it shows "connected" while the brain runs), or type `/mcp` in a Claude Code session. To remove it, run `claude mcp remove lab-os`.

Then start a Claude Code session in this folder (the VS Code extension or `claude`). Start the brain first. If the brain was not running, start it, then type `/mcp` → `lab-os` → reconnect.

**The model:** any model works. Nothing depends on one model. Type `/model` to change it.

## 3. Permissions
The repository's `.claude/settings.json` **allows every brain tool without asking**, for everyone who opens the project (decision 2026-11-13). That includes the read tools, `stop`, and the move tools (`move_joints`, `gripper`, `move_to`, `go_to_pose`, `pick_at`). Nothing waits for a click. The brain itself keeps it safe: STOP, the limits (below), and one controller at a time. A person stays at a real arm with STOP near.

A coding session (a session that works on lab-os's code) still asks you before it runs anything that moves a real arm (`AGENTS.md`). A session that you started to drive the arm uses the tools freely.

To be asked before each move in your own Claude Code only: add the move tools as `"ask"` rules in `.claude/settings.local.json`. In Claude Code, "ask" wins over "allow".

## 4. Try it
In the Claude Code session, type for example:
> Use the lab-os tools. Check the arm, then move the gripper 3 cm lower, pointing straight down.

Or:
> Pick up the cube that's 15 cm in front of the base and put it 10 cm to the left.

Watch **AI Control** (`/ai`, or the hub's AI Control button) during the moves. It shows each call as it happens, with the result. **STOP** on any page stops an AI move immediately. The AI is then told not to move again until you say so.

## The tools
**Positions** are in cm from the arm's base:
- x: forward (where the arm points with `shoulder_pan` at 0);
- y: to the arm's left;
- z: up, with 0 at the table.

An arm on a plate has its table height in `config/devices.yaml` (`table_z_cm`; `so101-white`: −1.6). So every height that the tools take and give is from the table, not from the bottom of the base. `arm_status` says this in `frame` and `table_z_cm`.

**Tool angle:** the gripper's tilt. 0 = pointing up, 90 = forward, 180 = straight down. Joints use the shared names, in degrees.

| Tool | Tier | What it does |
|---|---|---|
| `arm_status` | read | The joints, the gripper's opening (%), the gripper's position (cm) and tool angle, the limits, who has control (`free`, `teleop`, `ai`), if it holds still, if the venue allows motion, the limits for each call. Also the robot's profile: `robot`, `skills`, `reach_cm` and `cameras` (`docs/dev/robot-profiles.md`). A tool that is not in `skills` is refused |
| `list_poses` | read | The named poses (`config/poses.yaml`). `ready`: the working pose, where Arm Control starts. `home`: the folded pose where the arm stays |
| `pose_view` | read | A **picture** of the arm's 3D model in its pose now (side and top, a cm grid, the table, the gripper point, the last `move_to` target), with optional `marks` where the AI thinks things are. No camera ("Seeing the pose" below) |
| `camera_snapshot` | read | One real picture from a camera. A camera with a table map gets the table's **cm grid** ("Table map" below). With `board: true`, the tic-tac-toe board too (`docs/archive/guides-2026-11-25/tic-tac-toe.md`) |
| `table_point` | read | One pixel of such a picture → x and y on the table, in cm |
| `find_object` | read | Finds an object by its name ("cup", "pen", "blue cube"; "cube" finds each coloured cube) in a camera's picture, with the brain's object detector. For each match: its place in the picture and, on a camera with a table map, its x and y on the table in cm ("Finding an object by its name" below) |
| `preview_move` | read | Checks a move or a path of moves and moves nothing: what would be refused or clipped, where the arm would end, its lowest point and its largest joint change ("Checking a move first" below) |
| `move_joints` | move | Some joints to angles, or by amounts (`relative: true`) |
| `gripper` | move | 0 = closed, 100 = fully open |
| `move_to` | move | The gripper point in a **straight line** to (x, y, z), with an optional tool angle. It says "can't reach" instead of a guess |
| `go_to_pose` | move | A named pose |
| `pick_at` | move | A full pick in one call: open, above, straight down, close, lift ("Picking up" below) |
| `stop` | always | Stop now and hold, for any controller |
| `run_program` | move | One short Python program that calls the robot functions, run on the brain with no model call between the steps. Its variables stay for the next program ("One program" below) |

**Project tools** (read; the hub's chat uses the same tools):
| Tool | What it does |
|---|---|
| `project_status` | The current focus: each step, done or not, and the next step |
| `list_docs`, `read_doc`, `search_docs` | The docs (one doc, or one section, for example `read_doc("ideas", "On hold")`) and a search. Includes `docs/design/` |
| `git_status`, `git_log` | The branch, the changed files, the recent commits (nothing is fetched) |
| `list_devices` | The place's device list (off limits, borrowed, active in the venue) |
| `lab_status` | The lab in one call: the arm, the devices with the hub open, voice, AI, spend, the next step, warnings |

For example: "Use the lab-os tools: what's next, and what's on hold? Then make a plan for the next step."

Each move gives back where the arm **really** stopped (joints, gripper %, position, tool angle), and a `clipped` list of what the brain limited.

## Raspbot tools

- `raspbot_status` reads the connection, control and front distance in millimetres, and the Raspbot's skills (`config/robots/raspbot.yaml`).
- `raspbot_camera` reads one picture from the Raspbot camera.
- `raspbot_find_object` finds an object by its name in the Raspbot camera's picture. It gives places in the picture only: this camera has no table map.
- `raspbot_drive` moves forward, back, left or right for up to one second.
- `raspbot_approach` drives straight ahead to the 20 cm sensor threshold.
- `raspbot_stop` presses the Raspbot Control page's **STOP**.

See [Drive with an AI tool](raspbot.md#drive-with-an-ai-tool) for the setup and the first drive.

## The hub's buttons as tools (quick job 80)
Each action that a button on a hub page does is also a tool, for Claude Code, Codex and the hub's assistant (with Full Access, `docs/archive/guides-2026-11-25/hub.md` → "Full Access"). Each tool calls the same code as its button, so it has the same checks. A tool that moves an arm goes through the same safety layer as the other move tools.

| Tool | Tier | The button |
|---|---|---|
| `hub_screens` | read | The devices with the hub open, their monitors and what each shows; the pages that can open on a device |
| `open_on_device`, `bring_back` | act | Open or close a module on another device |
| `set_up_the_room` | act | ⚙ → Set Up the Room (`room.yaml`) |
| `list_settings` | read | ⚙: every setting, its key and its value |
| `change_setting` | act | One setting of ⚙ (a setting that applies on a restart says so) |
| `change_device_setting` | act | ⚙ → This Device, on that device |
| `visitor_mode` | act | ⚙ → Visitor Mode |
| `quest_view` | act | The strip's Quest view button |
| `say_aloud` | act | Says a sentence with the assistant's voice on a screen with the hub open |
| `teleop_speed`, `teleop_mode` | act | The Arm Control page's speed and its hand → arm mode (relative or 1:1) |
| `wave_arm` | move | Visitor mode's "Ask me to wave" |
| `training_lelab`, `training_lerobot_teleop` | act | The Training page's LeLab and LeRobot Control, with their own checks |
| `restart_lab_os`, `shut_down_lab_os` | act | ⚙ → Restart Now and Shut Down (an SO-101 goes limp) |

Not tools: what only a page can do for itself (its full screen, Desktop control, Enter VR and Enter AR, Back to the start screen).

## Limits
The brain limits and refuses. It never trusts the numbers that it gets. This section is the reference for these limits; `SAFETY.md` has the rules for people.
- **The same path as Arm Control:** moves go through the Arm Control loop: the arm's soft limits (3° inside the real limits), the venue's `max_speed_scale`, and a limited speed (all joints arrive together). A move to a named pose (`go_to_pose`, and "move the arm to ready" in the chat) speeds up for 0.5 s at the start and slows down for 0.5 s at the end. Its top speed is the same limit (quick job 118).
- **Small steps for each call** (`ai_tools` in `config/venues/<venue>.yaml`): at most **30° for each joint** (`move_joints`, `go_to_pose`; not the gripper; the hub's chat moves to a named pose in one move, `SAFETY.md`) or **10 cm** (`move_to`). A larger request goes part of the way and says so. The AI then calls again.
- **The floor:** nothing goes below `min_z_cm`, in cm above the table. It is **0.8 cm** in both venues (since 2026-11-24; it was 1.1 cm from 2026-11-18, when heights started at the table). The jaw tips reach 0.6 cm below the gripper point, so at the floor they are 0.2 cm above the table. The brain checks the whole path. Arm Control uses the same number. An arm that is already lower (moved by hand) can move up, but never further down. If the real arm still touches the table (it bends down under its own weight when stretched out), make the number higher. If one arm stops higher than the other, measure it: `uv run --extra so101 lab-os measure-arm <arm>` (with the brain stopped).
- **Refused, nothing moves:** the venue has `motion_allowed: false`; **Arm Control has control** (an Arm Control page or the Quest drives); another AI move still runs; **lab-os is shutting down** (from "Shut down lab-os" or "Restart Now" until the brain stops; a move that runs then ends with "stopped"); an unknown arm, joint or pose; a point out of reach or a path where the arm would flip; anything that is not a number.
- **One controller at a time:** while an AI move runs, Arm Control input is refused ("the AI tools have control"), and the pages show the AI tools as the controller. The hub does not go back to its start screen during a move.
- **Switching limits off:** the limit for each call, the speed cap and the floor are on by default. You can set each one to `off` under `limits:` in the venue file, or in Settings → Safety Limits and Shut Down. Then restart the brain. `arm_status` then shows `"off"` for that number. A public venue or a venue with `limits_locked: true` cannot switch them off (the lab has neither). The soft joint limits, one controller at a time and STOP always stay.
- **Stopping:** `stop`, STOP on any page, or a tool call that is cancelled during a move all freeze the arm.
- **Unplugged:** if an SO-101's USB cable is removed, the move ends with `"result": "disconnected"`. `arm_status` says `"connected": false`, with the reason. Every move is refused until the arm is back. The brain connects again by itself when the cable is back (quick job 27).

## 5. On the real arm (`so101-white`, in the lab)
Do this only with the builder at the arm, with a hand near STOP. In a coding session, ask before the first real move (`AGENTS.md`). The green follower works the same way ("The green arm" below).

**One time, on the lab desktop:** the `so101` extra is LeRobot (about 5 GB). Plain `uv sync` removes it again.
```bash
cd ~/lab-os && git pull && uv sync --extra so101
ls -l /dev/serial/by-id/      # so101-white is …5B41532410-if00; the green follower …3501, its leader …1599
```

**Each time:**
1. Clear the table around the arm. Put the cube where you will describe it. Measure from the center of the base: cm in front, cm to the left.
2. Start the brain with the real arm, slowly:
   ```bash
   uv run --extra so101 lab-os serve --speed 0.3
   ```
   The brain finds `so101-white` when it is plugged in (the terminal says "Plugged in: so101-white"). It says "AI tools can move the REAL so101-white". To watch, open **http://localhost:8080/ai** (AI Control: the arm from the side, where each move goes, each call and its result, STOP) or `/monitor/so101` (3D). On a second monitor of this computer they can stay open in full screen (`docs/archive/guides-2026-11-25/hub.md` → "Other monitors"). To show the hub on the Newline at the same time, add `--host 0.0.0.0`. Other screens then only watch (their STOP works).
3. In the Claude Code session, type `/mcp` → `lab-os` → reconnect (the brain restarted).
4. Start with small steps. Claude Code does not ask before moves, so watch with STOP near:
   > Use the lab-os tools. Read the arm's status and tell me where the gripper is.

   > Go to the ready pose.

   > Move the gripper 3 cm lower, pointing straight down.

   Then the full task, with your real measurements:
   > There's a cube 15 cm in front of the base and 5 cm to the left. Pick it up and put it down 10 cm to the left of where it was. Go slowly, one move at a time, and tell me before each move what you'll do.
5. **Stop:** STOP on any page (or Esc on the Arm Control page) stops it immediately. Ctrl+C in the brain's terminal stops the brain. The SO-101 then goes limp, so hold it if it is lifted.
6. After: `logs/ai-tools/` has every call of this run. Write in `docs/plan/current-focus.md` (step 2) what worked and what did not.

### The green arm (`so101-green`)
The training set's follower, borrowed from the training project. Its rules are in `AGENTS.md` → "Hard rules". It has the same tools and limits as the white arm.
```bash
uv run --extra so101 lab-os serve --arm so101-green --speed 0.3
```
- **Close LeLab first,** and stop any recording or training run. If another program has the green port open, the brain refuses with a sentence that names it ("so101-green is in use by lelab (pid …): one program per port") and opens nothing.
- **The calibration:** lab-os drives with its own copy of the training calibration (`calibration/so101-green/so101-green.json`, and `calibration/so101-green-leader/`). It refuses with a sentence if the copy is different from the training file (the sentence gives the `cp` command to copy it again), or if the motors hold a different calibration. Then start teleop once in LeLab, or start LeRobot's command line and press ENTER at its calibration question (never `c`). `devices.yaml` names the training file (`training_calibration:`).
- **Name it:** the green arm is never the default arm, so the brain cannot use it instead of the white arm by mistake. With two arms at once (the green set as the left arm), the tools drive the green arm when they name it (`arm: "so101-green"`; quick job 80). `arm_status` lists it in `other_arms`. To only read it: `uv run --extra so101 python -m lab_os.robots.so101 so101-green --watch`.
- It is active in the `lab` and `visit-day` venues.
- When the brain connects with motion on, it writes LeRobot's usual settings (PID gains, acceleration, the gripper's current limit) to the motors, as LeLab does. Never IDs, baud rate, firmware or calibration.

**Poses:** `ready` is the working pose (reaching forward, about 5 cm up; Arm Control and the fake arm start there). `handover` holds an object out to a person, about 28 cm out and 20 cm up, and leaves the gripper as it is (the hub's assistant uses it, `docs/archive/guides-2026-11-25/hub.md`; computed on the 3D model). `home` is the folded pose where the builder leaves the arm, with the gripper a little open, just above where it rests (quick job 30). Two joints of `home` (`shoulder_lift`, `elbow_flex`) are past their soft limits by 6.3° and 3.6°, so the move stops at the limits and says so (`clipped`). `wrist_flex` is 55 instead of the real 75.9: with 75.9 the 3D model puts the gripper about 1 cm below the table, and the floor refuses the move. When the brain lets go of the arm, it settles into the real rest. The white arm passed the home check on 2026-11-19. See [the lab result](../plan/current-focus.md#until-the-demo-in-order).

## Looking through a camera (`camera_snapshot`)
`camera_snapshot(camera, width_px=640)` takes one real picture from a camera in `devices.yaml` and gives it back as a JPEG. The hub's chat does not get it (it takes text only). If another program has the camera open, the brain refuses. A page of the brain that shows the camera (the Cameras page, the Arm Control page) does not stop it: the picture and the page share the one open camera, also under the other set's name for the same socket. These cameras start black and then flash white, so the brain waits (up to about 6 s) until the brightness is stable.

The cameras:
- `so101-white-cam-stand`: the white arm's stand camera, about 60 cm up behind the arm, looking forward and down.
- `so101-white-cam-wrist`: the white arm's wrist camera, along the jaws.
- `so101-green-cam-stand` and `so101-green-cam-wrist`: the same for the green arm.

The white arm's cameras are on the white arm's USB hub, and the green set's cameras are in sockets 7 (wrist) and 8 (stand). `docs/guides/plug-in.md` tells what goes where.

## Table map: the stand camera's cm grid
A printed sheet tells lab-os where the stand camera's pixels are on the table. Then its pictures get a **cm grid** (yellow lines = x forward, blue = y, every 5 cm, numbers every 10 cm, a red dot at the center of the base). The AI reads where the cube is instead of a guess (the guess was 8 cm wrong: GOTCHAS 2026-11-12). `table_point(camera, x_px, y_px)` also changes a pixel into cm. This is Google's method (`docs/dev/existing-work-teleop-ai.md`). It is correct only on the table's surface: read the point where an object **touches** the table. The wrist camera makes the position more exact.

**Do this one time, and again when the camera or the arm moves:**
1. Print `models/charuco/calibration-sheet-letter.pdf` at **100 %** ("Actual size", not "Fit to page"). Measure one square: is it 35 mm? If not, add `--square-mm <your measurement>` in step 4.
2. Put the sheet flat in front of the arm, with the long edge pointing straight away from the arm, approximately in the center.
3. Find the sheet's **"Board origin" corner** (printed on it, top left, seen from the arm) in the arm's cm. Move the jaw tips onto it (Arm Control) and read the gripper's x and y (`/ai`, or `arm_status`). Use the arm's numbers, not a ruler: the arm's x 0 is 3.9 cm behind the base's turning axis.
4. Move the arm off the sheet. Then run (the brain can keep running; the camera opens only for a moment):
   ```bash
   uv run --extra so101 lab-os table-map so101-white-cam-stand --origin <x cm> <y cm>
   ```
   It says how many of the 24 corners it found and how far the worst corner is wrong (5 mm or less is good). It saves `config/local/table-maps/so101-white-cam-stand.yaml` and writes a picture with the grid to `logs/table-maps/`. Open the picture: the red dot must be on the base, and the lines must follow the squares.
5. Remove the sheet. From now on, `camera_snapshot` of that camera has the grid (`grid: false` gives the plain picture). The tic-tac-toe board uses the same map (`docs/archive/guides-2026-11-25/tic-tac-toe.md`).

To try it without a camera, add `--image picture.jpg` to use a saved picture.

## Finding an object by its name (`find_object`, issue #568)
`find_object(label)` takes a picture from the robot's camera and runs the brain's object detector on it (YOLOE, the same model as the Raspbot's labels). The detector knows the words in `config/labels.yaml` (for example "cup", "pen", "blue cube"). A name with no word there is refused, and the answer lists the words. To add a word, put it in `config/labels.yaml`, run `uv run lab-os labels build`, and start the brain again.
- **The camera:** an arm uses its first camera with a table map (the stand camera). Give `camera` for another one.
- **The answer:** each match, the surest first: its `score`, its place in the picture (`picture_px`, `box_px`) and, on a camera with a table map, `table_cm` (its middle on the table, as `move_to` and `pick_at` take it). A camera with no table map gives the places in the picture only, and `table` says so.
- **The middle on the table:** the box's lower edge is where the object touches the table. The middle is half the object's width further from the camera. This is correct for a cube, a cup and a pen that lies across the picture. A long object that points at the camera has its middle further away.

## One program instead of many moves (`run_program`, quick job 81)
Each single move is one round trip to the AI service: a few seconds each. With `run_program` the AI writes one short Python program, and the brain runs it at once. For example: find the cube, go to `ready`, go above the cube, `pick_at`, go to `handover`. The MCP server's instructions tell the AI to prefer one program over many single moves.
- **Functions:** `arm_status`, `list_poses`, `find_object(label)` (as the tool), `find_cube` (the surest blue cube from `find_object`, as `{"x_cm", "y_cm"}`, or `None`), `table_point`, `move_to`, `pick_at`, `gripper`, `go_to_pose`, `move_joints`, `preview_move`, `wait`. Each returns the same answer as the tool. Also `math`, `statistics`, `print` and the plain builtins (`range`, `len`, `round`, …).
- **The robot's skills (issue #566):** a program gets only the functions of the skills that a connected robot has (its profile, `docs/dev/robot-profiles.md`). The answer lists them under `functions`. A program for one robot runs on each robot with the same skills. The Raspbot gives `drive(direction, seconds)`, `approach()` and `find_object(label)` (its own camera); give `robot=` to name it.
- **Pictures:** `snapshot(camera)` takes a picture (a camera's name, or the Raspbot's name for its own camera). `crop(picture, x_px, y_px, w_px, h_px)` cuts a part of it. The newest 4 pictures come back to the AI with the answer.
- **A program remembers (issue #566):** the variables, the functions and the pictures of a program stay for the next program in the same session (`session`, default `main`). For example, one program finds the cube, and the next one picks it up with the same variable. The session ends when the AI sends `end_session: true`, when you click **Forget** on AI Control (the "What the AI did" card shows "Program memory" and the names), or when the brain stops.
- **Limits:** no imports, no files, no network, no names that start with `_`. The program is compiled by RestrictedPython (Zope's maintained restricted compiler). The time limit is 120 s by default and 300 s at most.
- **Safety:** every call goes through the same checks as a single tool call. STOP ends the program at once, also in a loop that calls nothing. A refusal, a stopped move or an error also ends it. One program at a time runs in a session.
- **On AI Control:** the program shows as "Program 3", with its code, at its start and at its end. Each of its calls shows below it, indented, with "In program 3" (issue #566; before, only the separate calls showed).
- **The answer:** done, stopped, time limit or error; each call with its result; what the program printed; the line where it stopped; and what the session keeps (`kept`).
- The hub's assistant gets `run_program` when Full Access is on.
- Claude Code runs `run_program` without asking, like the other move tools (`.claude/settings.json`). `preview_move` too.

## Picking up (`pick_at`)
`pick_at(x_cm, y_cm, height_cm=2.5, open_pct=100)` picks up the object that stands at (x, y) on the table, in one call instead of about 17 small calls. It has five steps, each through the same safety path as `gripper` and `move_to`:
1. Open the gripper.
2. Go to `height_cm` + 6 cm above the object, pointing straight down. When straight down cannot reach it, the gripper tilts by up to 60°: the steepest angle that reaches is used, and the result gives it as `tool_angle_deg` (since 2026-11-25). Straight down reaches about 13 to 24 cm from the base of `so101-white`; tilted, about 4 to 38 cm. The gripper point is on the fixed jaw, so it goes 2 cm beside the object, away from the moving jaw: the object is then between the open jaws (since 2026-11-24; before, the fixed jaw came down on the object's top).
3. Go straight down as deep as the jaws reach: 4 cm below the object's top, never below the floor (`min_z_cm`). For the 3 cm cube that is the floor. Before 2026-11-20 it went to half the height, and the cube was held with the jaw tips only.
4. Close.
5. Lift back up.

Before anything moves, it checks that both points are in reach at that angle, that the point above is within `max_move_cm` (10 cm) of the gripper (if not, use `move_to` near it first), and the usual limits. AI Control (`/ai`) shows each step ("Pick · next · 2/5 go above it…") just before it moves. The pick ends early on STOP (`stopped`), or if a step stops more than 1.5 cm wrong (the gripper stays open). The result is `holding` (the gripper stopped more than 15 % open after the lift) or `missed` (it closed fully: the real arm reads about 8 % with nothing in it), with `steps`.

The x and y come from the stand camera's grid (above). The white arm's height reading is right since 2026-11-24 (quick job 106). The sag under load (`docs/plan/ideas.md` → "AI picking") still makes some steps end 1.5 cm short.

## Seeing the pose (`pose_view`)
Without a camera, the AI cannot see the arm. `pose_view` draws the arm's 3D model (`models/so101`) in the pose that its motors report, as a picture:
- **left: the side view, in the arm's own plane.** It turns with `shoulder_pan`, so you never see the arm end-on. Across = the reach from the base's axis. Up = the height from the table. The table is the brown band (an arm on a plate stands on a gray block).
- **right: the top view,** as if you stand behind the arm. Forward (x) is up in the picture, the arm's left (+y) is on the left.
- A **red dot** at the gripper point (with a dotted line down to the table), a **magenta ×** at the last `move_to` target, and **blue marks** that the AI gives in `marks`, for example `[{"x_cm": 15, "y_cm": 5, "z_cm": 1.5, "label": "cube", "size_cm": 3}]` (at most 10). A mark with `size_cm` is a square of that size.

It knows only what the joints say: objects show only as the AI's own marks. Use it after a move and before a grip: "Look with pose_view, with a mark where the cube is, before you close the gripper." To see the same picture yourself, open http://localhost:8080/api/pose-view.png (no marks; reload for a new picture). The first picture after the brain starts takes about one second (the meshes load), then about 0.2 s. Only arms with a 3D model (the SO-101s) have it; for other arms the brain refuses.

## "Arrived" or "stopped short"
After each move, the brain holds the target for half a second (so that a slow joint can arrive). Then it reads where the motors really are and compares that with the target. The result is `arrived` when each joint is within 4° of its target and, for `move_to` and `pick_at`, the gripper point is within 0.5 cm. The 4° allows for the white arm's usual sag (2.3° to 3.5°, mostly the elbow); before 2026-11-20 it was 2°, and nearly every move said `stopped_short`. A 3.5° elbow sag moves the gripper point about 1.5 cm, so `move_to` still says `stopped_short` then. If not, it is `stopped_short`, with how far it is wrong (`off_by_cm`), which joints stopped early (`joints_short_deg`), and a sentence (`message`). A gripper that closes on something says "stopped at 30 % open instead of 0 % (it may be holding something)". AI Control (`/ai`) shows these as "short". The reason: without a camera, `move_to` once said "arrived" 1.6 cm short of the target (GOTCHAS 2026-11-10).

## The log
The brain writes every call (time, tool, arguments, result `ok`, `clipped`, `short`, `refused`, `stopped` or `error`, and the data) to `logs/ai-tools/<date>_<time>.jsonl`. It makes one file for each run of the brain (not in git). Use it to compare runs.

**Before and after pictures (issue #566):** each move tool's call (`move_joints`, `gripper`, `go_to_pose`, `move_to`, `pick_at`, and the Raspbot's `raspbot_drive` and `raspbot_approach`) takes a picture from each camera of the robot before the move and after it. The pictures are JPEG files in `logs/ai-tools/<date>_<time>/`; the call's line names them under `pictures`. The move's answer gives their full paths, so the AI can look at them. AI Control shows them below the call. A camera that is busy or does not answer in 4 s is left out; the move does not wait for it. The cameras are the robot profile's `cameras` (for `so101-white`: the stand camera and the wrist camera). A pick takes one pair for the whole pick.

## Checking a move first (`preview_move`, issue #566)
`preview_move(moves)` checks a move, or a path of up to 20 moves, with the same checks as the move tools: the soft limits, the floor, the reach, a sudden big joint swing and the limits for each call. Nothing moves. Each move starts where the move before it would end. For example: `[{"tool": "move_to", "x_cm": 22, "y_cm": 0, "z_cm": 9, "tool_angle_deg": 180}, {"tool": "pick_at", "x_cm": 22, "y_cm": 0}]`. The answer gives each move's result (`would_arrive`, `would_pick`, or `refused` and why), what would be clipped, where the arm would end, its lowest point (`lowest_cm`), its largest joint change, and a warning for a joint that would turn more than 45° in one move. It stops at the first refusal. `can_move_now` says if the arm can move now (for example, not while Arm Control drives it). The check uses the commanded joints: a real move can still stop short (load, sag).

## The brain runs the task itself (AI Control's Task panel, issue #567)
Claude Code is not necessary for a task. The brain can run the AI's loop itself, with any model in `config/models.yaml`. The loop is: the model looks (the status and camera pictures), moves with one tool or writes one program, looks again, and goes on until the task is done.

**Caution:** a task moves a real robot without a question before each move. Keep STOP near you.

1. Open Settings → Assistant. Switch on **AI Tasks**. It is off by default.
2. Open AI Control (`/ai`).
3. In the Task panel, type the task. For example: "Put the blue cube in the cup".
4. Choose the **Model** (a setup in `config/models.yaml`, `arm` first) and the **Robot**.
5. Click **Start**.

- **What you see:** each step shows in the "What the AI did" panel, as the tool calls do: "Task" at the start and at the end, "The AI said" for the model's words, and each tool call and program. The Task panel shows the step, the time and the cost so far. At the end it shows the result (Done, Failed, Can't do it, Stopped, Time limit, Cost limit or AI error), a sentence, and the cost.
- **STOP:** STOP on any page ends the task at once (the Task panel has its own STOP too). A model request in progress is cut off. A move or a program ends on STOP by itself.
- **Limits:** each task ends after **AI Task Time Limit** (5 min by default) or **AI Task Cost Limit** ($1.00 by default), both in Settings → Assistant (`place.yaml` → `ai_tasks`). The cost goes in the AI spend under the setup's name. A task does not start when the monthly AI budget is used up.
- **Safety:** every move goes through the brain's own tools: STOP, the soft limits, the floor, the speed caps and one controller at a time stay. While Arm Control drives the arm, a move is refused, and the task ends with "Failed". One task runs at a time. Only the brain's computer and the `drive_from` devices can start a task.
- **Any robot:** the model gets only the tools of the chosen robot's skills (its profile, `docs/dev/robot-profiles.md`), `run_program` and `finish`. If the task needs a skill that the robot does not have (for example a pick on the Raspbot), the task ends with "Can't do it" and names the skill.
- **Any model:** a setup in `config/models.yaml` is an address, a model name and a key name. The `arm` setup is OpenAI's `gpt-6-luna` (the free Gemini key when there is no OpenAI key). The `claude` setup is Claude Sonnet 5.5 through Anthropic's OpenAI-compatible address: add `ANTHROPIC_API_KEY` to `.env` to use it.
- **Programs:** a task's programs use their own session (`task`). It ends with the task.
- **Recovery (issue #569):** after each step, the brain checks the result. It reads the robot's own numbers in the tool's answer (for example "missed": the gripper closed on nothing, "stopped_short", a refused move). The model compares the before and after pictures and calls `check_step` (for example "the cube did not move"). After a failed step, the model tries again in another way. After 3 tries again, the next failed step ends the task with "Failed" and the last problem. "What the AI did" shows each check as "Checked the step". The Task panel shows how many times the task tried again.
- **The robot's memory (issue #569):** each robot has its own folder of notes and programs, `config/local/arm-memory/<robot>/` (not in git). A note is a `.md` file. A program that worked is a `.py` file. The model gets the robot's newest notes at the start of a task. At the end, the brain keeps the model's note, or the last program that worked when the model asks to keep it. A task that gave up keeps the reason as a note. A STOP keeps nothing. "What the AI did" shows "Kept in memory". The Task panel lists the memory of the chosen robot. Click **Delete** on a note to remove it. A robot keeps the newest 40 notes.

## Other AI tools
Any tool that speaks MCP over "streamable HTTP" can connect to `http://127.0.0.1:8081/mcp` on this computer (Codex, Claude Desktop, and others). Its own permission settings decide if it asks before a move tool. The brain's limits and STOP apply in all cases.

## Later
- Access from other computers with a token (`docs/plan/log.md` → "AI-assisted development").

The code: `src/lab_os/tools/robot.py` (the tools and their limits), `tools/table_map.py` (the cm grid), `tools/mcp_server.py` (MCP), `tools/calllog.py`, `ai/task_loop.py` (the brain's own loop), `ai/recovery.py` (its checks), `ai/robot_memory.py` (each robot's memory). The tests: `tests/test_robot_tools.py`, `tests/test_ai_task.py`, `tests/test_ai_recovery_memory.py`.
