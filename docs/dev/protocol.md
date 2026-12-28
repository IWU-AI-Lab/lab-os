# Message protocol

JSON messages over a WebSocket. This is the seed of the "one standard message protocol for all clients" in the architecture sketch (docs/plan/log.md). It grows as new clients appear; add message types here when you add them in code.

Every message has a `type`. Unknown or malformed messages are ignored (logged), never fatal.

## Connection
- `ws://<host>:8080/ws`: input clients (the XR page).
- `ws://<host>:8080/ws?role=monitor`: watchers. They receive `status`; they may send `stop`, `hello` and `watch` but no input, so a monitor can never drive the arm.
- **A real arm served to the network** (`lab-os serve --host 0.0.0.0 --arm so101-white`): an input page from another computer is treated as a watcher (it's told once, `error` "view only: …"); only pages on the brain's computer (and the Quest through `adb reverse`, which arrives as that computer) can drive. Its `stop` still works. The same rule starts when the brain started on the fake arm and takes a real arm later (issue #624): the open pages of other computers become view-only at once.

**One driver at a time.** Several input pages may be connected (desktop tab, Quest, emulator), but only the page that **has control** moves the arm. A page takes control by sending `xr_input` while control is free. Other pages' `xr_input` is ignored (they get one `error` "another page has control"), and their `session_end` changes nothing. Control is **handed over, not grabbed**: it's freed only when the driving page sends `session_end` or disconnects (both freeze the arm, dead-man). `stop` works from every page.

## Client → server

### `hello`
Sent once on connect.
```json
{"type": "hello", "agent": "<browser user agent>", "device": "desk"}
```
`device`: the page's device name (empty when it has none). The other pages show it as the one with control (quick job 76).

### `watch`
What the page uses (issue #454). `link.js` sends it when the link opens, and again when a module starts to listen for more.
```json
{"type": "watch", "status": true, "arm": false}
```
`status`: the 10 Hz `status`; `arm`: `arm_command`, `arm_stop` and `arm_resume`. A page that never sends it gets everything (older pages). `brain_off` and `error` always come. The Command Center and the VR hub without an arm module get neither; the Phone Remote gets only `status`. Watchers may send it too.

### `xr_input`
Sent every XR frame (72–120 Hz on a Quest).
```json
{
  "type": "xr_input",
  "t": 123456.7,
  "hands": {
    "right": {
      "pos": [0.21, 1.05, -0.33],
      "quat": [0.0, 0.0, 0.13, 0.99],
      "trigger": 0.0,
      "grip": 0.95,
      "buttons": {"a": false, "b": false, "thumbstick": false},
      "thumbstick": [0.0, 0.0]
    },
    "left": { "...": "same shape" }
  }
}
```
- `t`: the page's XR frame time in ms. Only differences between frames mean anything; it's not synced to the server clock.
- `pos`: metres, WebXR `local-floor` space: **+x right, +y up, −z forward** (the way the user faced when the session started), **turned with the 3D arm**: when the user has turned the XR page's arm (left grip), the page rotates `pos` and `quat` about the vertical by the opposite angle, so "forward" is the arm's forward. `quat` = orientation `[x, y, z, w]` of the controller's grip.
- `frame` (optional, since 2026-11-11): `"arm"` when `pos` is measured **from the 3D arm's base** (the Quest page: from where its 3D arm stands, after the left-grip line-up, then turned as above). The 1:1 mode needs it (the gripper goes where the hand is); without it (older recordings, desktop control) only differences between frames count and 1:1 falls back to relative.
- `source` (optional): `"hands"` when the bare hands drive (Hands chosen in the Arm Control options, or "Switch to Hands by Itself" on and the controllers down; quick job 114). The page then sends the right wrist as the right "controller", with `grip` = the **left** hand's pinch (the clutch) and `trigger` = the right hand's pinch (the gripper); no buttons. The server treats it like controllers.
  `"webcam"` from the webcam page (`/webcam`, preview 2, 2026-11-19; `docs/archive/guides-2026-11-25/webcam-teleop.md`): the same as `"hands"` (`grip` = the left pinch or Space held), but only `hands.right`, no `frame` (relative only) and `quat` the hand's turn from the camera (since 2026-11-22, quick job 88; `[0, 0, 0, 1]` when it can't be measured, so the wrist holds). `pos` counts the hand's moves 0.8 times, toward and away 0.4 times (1.5 from quick job 88 to quick job 120). `pivot` is `"wrist"` (below). `trigger` is 1 from a right pinch or a fist, and stays 1 until the hand opens (quick job 120). `pos` is in metres estimated from one camera (toward/away from the hand's size in the picture). It's `null` while the right hand is out of the picture; after that the page sends `grip` 0 until the clutch is let go and pressed again. The server doesn't read `source`.
- `pivot` (optional, since 2026-11-25, quick job 120): `"wrist"` when a turn of the hand turns the gripper about the wrist (the hand moves the wrist point; only `wrist_flex` moves for a tilt). Without it the gripper point stays and the whole arm moves to tilt it (the Quest). Only a relative grab on an arm with kinematics uses it.
- `pos` / `quat` are `null` when tracking is lost. The arm holds. If the grip was held, the arm freezes, and the grip must be released and pressed again when tracking is back, as after STOP (issue #628). A missing hand key counts the same. With `source: "hands"`, the page also sends the right hand's `pos` and `quat` as `null` while the left hand (the pinch) is out of view.
- `stop` (optional, issue #772): the number of the press of A or X, in each frame until one of the buttons is let go. The brain answers it with `stop_received`, as the `number` of a `stop`. A copy of this STOP comes as a `stop` message with the same number.
- `estimated` (optional, per hand, issue #648): `true` while the headset's cameras do not see the controller or the hand, and `pos` is an estimate (WebXR's `emulatedPosition`). The arm holds at once. When the position is real again within 0.5 s and the grip is still held, the arm follows again from the new hand position (1:1: only with the hand within `capture_cm` of the gripper). After a longer gap, or with the hand too far in 1:1, the arm freezes and the grip must be released and pressed again. A release counts only with a real position. With `source: "hands"`, the right hand is `estimated` also while the left hand (the pinch) is. The buttons count as usual: A/X stops.
- `trigger`, `grip`: 0..1 (analog).
- `buttons.a` is the lower face button on **either** controller (A on the right, X on the left); `buttons.b` is the upper one (B / Y). With two arms, either one stops both arms. A press is the same as `stop`, from any page, also while the AI tools or another page have control (issue #628). The rest of the message is still ignored then.
- With an arm in each hand (issue #784): the same message. `hands.right` drives the Right Hand's arm, `hands.left` the Left Hand's (its own `grip` and `trigger`). Each hand's `pos` / `quat` is measured from its own 3D arm (the left hand from the left 3D arm). While Y is held (the grips move the 3D arms), and after it until each grip is let go, the page sends both grips as 0, so the arms hold.
- A missing hand key means that controller isn't present.

### `joint_input`
Joint jogging from a keyboard/mouse page: how fast to turn each motor, sent every ~16 ms while active (also when nothing is pressed, as a heartbeat for the dead-man rule). Never goes through IK.
```json
{"type": "joint_input", "t": 123456.7, "source": "desktop-keys", "rates": {"shoulder_pan": 1.0, "gripper": -0.3}, "held": true}
```
- `rates`: shared joint names → −1..1, a fraction of the jog speed (60 °/s × the arm's Speed). Missing joints hold still; joints the arm doesn't have are ignored (pages can stay generic across arms).
- `held`: a motor key or a mouse button is down, also when every rate is 0 (Mouse mode while the mouse rests, two opposite keys; issue #647). Missing = false.
- After any freeze, all rates must return to 0 and `held` must be false before anything moves again (like releasing the grip).
- Same control rules as `xr_input`. Switching between `xr_input` and `joint_input` freezes once and starts clean.

### `set_speed`
The Arm Control page's speed slider, or the right thumbstick in XR. From input pages only (watchers can't).
```json
{"type": "set_speed", "speed_scale": 0.3}
```
- Kept between 0.05 and the arm's limit (the lower of its Max Speed and the Master Max Speed). With two arms, both get it, and each one stops at its own limit. `status.speed_scale` says what was set. Doesn't take control.

### `choose_arms`
Arm Control's Right Hand and Left Hand lists (issue #784): the arm that each hand drives.
```json
{"type": "choose_arms", "right": "so101-white", "left": "xarm1"}
```
- `left`: `""` for None. The names come from `choices` in `status`.
- The answer goes to that page only: `{"type": "arms_chosen", "ok": false, "message": "Somebody drives an arm now. Let go first, then choose."}`. `message` is `""` when `ok` is true.
- Refused with a sentence: from a screen that may not drive each arm whose hand changes; while a grip or a key is held, another page has control, or an AI moves an arm; for one arm in both hands; for an arm that is not connected.
- A borrowed arm that is not open (the green arm) opens first, if no other program has its port. No arm closes. Nothing moves: each arm whose hand changed waits for a new press or grip.

### `set_mode`
How the hand drives the arm, from the Arm Control page's "Hand → arm" choice. From input pages only (watchers can't).
```json
{"type": "set_mode", "mode": "one_to_one"}
```
- `"relative"` (the default): the gripper moves by how far the hand moved since the grab, at the same scale (`tip_m_per_hand_m`, 1.0 since 2026-11-16; half before); limits and the table slip, so hand and arm can drift apart over a session.
- `"one_to_one"` (1:1, arms with kinematics, while Arm Control 1:1 is on (`one_to_one: true`), `xr_input` with `"frame": "arm"`): the gripper point goes where the hand is, at scale 1, as fast as the arm's limit allows (its profile's `follow_deg_per_s` × the limit, not the Speed slider). The clutch engages only with the hand within `capture_cm` (8) of the gripper point, keeping that small offset (no jump); nothing slips (out of reach, the arm waits as close as it gets). Orientation stays relative.
- A change drops the clutch: release and grip again. `status.mode` says what's set. Doesn't take control.

### `session_end`
The XR session ended (user exited, headset removed, Esc in desktop control). From the driving page: the server freezes the arm at once and frees control. The next page that takes control must let go of its grip or keys first, also when it held them before (issue #647). From any other page: ignored.
```json
{"type": "session_end"}
```

### `stop`
A STOP button, from any page of any robot, also a view-only page (issue #750). `targets`: robots' names (`devices.yaml`), `"ai"` (Stop AI) or `"all"` (Stop All). With no target, or with a robot that is not here, it is Stop All. `device`: the screen's name.
```json
{"type": "stop", "targets": ["so101-white"], "device": "pi7", "number": "1f3k2-9qz-77ab-c04"}
```
- `lab_os.stop_desk` does it. It sets the marks (`lab_os.stops`), then sends each robot's stop command at once. It waits for no running tool and no other robot. It always sends the command again, so a second STOP tries again (issue #623).
- A STOP of `so101-green`, and Stop All, also end LeRobot Control, the trained policy and LeLab's movements. Stop AI ends only the trained policy and LeLab's inference. The brain sends LeLab's own stops (`POST /stop-teleoperation`, `/stop-recording`, `/stop-replay`, `/stop-inference` on port 8000), and asks its `…-status` calls. It never stops a training or LeLab itself.
- A or X in an `xr_input` stops the arms of Arm Control. A and X together are Stop All.
- `number` (issue #772): no other STOP has it, also not from another page. The brain answers with `stop_received` before it does anything else. The same number counts once, also after a Resume: the brain answers again and presses nothing. A STOP that arrives late for the first time counts. With no number, there is no answer.
- The pages send every `stop` through `/web/stops.js` and `/web/stop.js` on this WebSocket. The page says "STOP not sent" at once when it has no connection (issue #751), and 0.5 s after the press when no answer came (issue #772). Then it closes the connection, opens a new one and sends the same STOP again, with the same number. It does this only in the 5 s after the press, and never later. A `resume` has no number, and the page never sends it again.

### `resume`
A Resume button. The brain takes it only from a screen that may drive that robot; `"all"` and `"ai"` need every connected robot (issue #777). It moves nothing and starts nothing.
```json
{"type": "resume", "targets": ["so101-white"], "device": "pi7"}
```
Each robot, and the AI, has two marks: stopped by its own button, and stopped by Stop All. Resume of a robot or of the AI clears both marks of that one. `"all"` clears only the marks of Stop All. After it, each page that holds a button, a stick, a grip or a key must let go first.

## Server → client

### `stop_received`
The answer to a `stop` with a `number`, or to an `xr_input` with a `stop` (issue #772). Only the page that sent it gets it, before all its waiting messages.
```json
{"type": "stop_received", "number": "1f3k2-9qz-77ab-c04"}
```
It says that the brain has the STOP. It does not say that a robot stopped: see `failed` in `stops`.

### `stops`
What is stopped, and the words near each STOP (issue #750). It comes when a page connects, at once after a press, and at each change.
```json
{"type": "stops", "may_resume": true,
 "all": {"stopped": false, "said": "", "warning": ""},
 "ai": {"stopped": true, "said": "Stop AI is on (pi7, 14:02)", "warning": ""},
 "robots": {"so101-white": {"stopped": false, "said": "", "warning": "", "name": "so101-white", "failed": false}}}
```
- `said`: each STOP that holds this target, with the device and the time. `may_resume`: for `all`, `ai` and each robot, true when this page's screen may press that Resume (issue #777).
- `warning`: "STOP makes the green arm go limp: hold it." while this button would end a movement of LeRobot or LeLab.
- `failed`: this robot's stop is not confirmed. The pages say "STOP not confirmed: press STOP again".
- `name`: the robot's name on the button. `raspbot1-ros` is `raspbot1` through ROS 2, so the two have one STOP.

### `status`
Broadcast to all clients at 10 Hz.
```json
{
  "type": "status",
  "connected": true,
  "frozen": false,
  "stop_failed": false,
  "stopped": "",
  "clutch": true,
  "needs_release": false,
  "speed_scale": 0.5,
  "max_speed_scale": 1.0,
  "speeds": [{"robot": "fake-arm", "speed": 0.5, "lowest": 0.05, "max_speed": 1.0, "limit": 1.0, "master": 1.0, "top": {"Keys and mouse": "60°/s for a joint"}}],
  "mode": "one_to_one", "modes": ["relative", "one_to_one"], "one_to_one": false,
  "hand_gap_cm": 14.2, "capture_cm": 8.0,
  "arm": {"name": "fake-arm", "model": "so101", "connected": true, "problem": null},
  "joints": {"shoulder_pan": -12.0, "...": 0.0},
  "limits": {"shoulder_pan": [-110.0, 110.0], "...": [0, 0]},
  "last_command": { "...": "the latest arm_command, or null" },
  "hand_mode": "one_to_one", "mode_note": "",
  "arms": [{"name": "fake-arm", "hand": "right", "...": "every open arm"}],
  "choices": [{"name": "fake-arm", "hand": "right", "connected": true, "why": ""}]
}
```
The fields of one arm are the Right Hand's arm (issue #784). `arms` has every open arm.
- `frozen`: dead-man freeze is active (input stale > 250 ms, disconnected, session ended, tracking lost with the grip held, an estimated position for more than 0.5 s with the grip held, or A/X pressed).
- `stop_failed` (issue #623): the arm is frozen, but its stop command failed, so it can still move. The pages show "STOP not confirmed: press STOP again" in red. `false` again when a STOP works, when the arm reconnects, or when something drives it.
- `stopped` (issue #750): the STOP that is on for this arm and the Resume to press ("Stop All is on. Press Resume All first."), or `""`. Also in each of `arms`, and in `/api/arm`.
- `needs_release`: after a freeze, the operator must release the grip and press it again before the arm moves.
- `speed_scale` / `max_speed_scale`: the Speed slider's value (`set_speed` changes it) and its end. With two arms: the faster arm's Speed and the higher limit.
- `speeds` (issue #776): the state of each hand's arm (first the right one), as in `/api/speed`.
- `mode` / `modes`: `"relative"` or `"one_to_one"` (`set_mode`), and which ones this arm has now (no kinematics, or Arm Control 1:1 off: relative only). `one_to_one_deg_per_s`: 1:1's top joint speed now, 180 × the arm's limit (0: no 1:1 here). `servos` (real servos only, else null): `{"max_temp_c", "hot" (≥ 60 °C: 1:1 slowed), "joints": {name: {"temp_c", "load_pct", "volts"}}}`, read every 5 s. `one_to_one`: true while a 1:1 grab is following the hand. `hand_gap_cm`: in 1:1 while not holding, how far the hand is from the gripper point (null otherwise); `capture_cm`: how close it must be to grab.
- `arm.model`: which 3D model viewers draw (`so101`, `xarm1s`; see `web/arm/arm-model.js`).
- `arm.connected`: `false` while the arm's USB is unplugged (quick job 27; drivers that can tell: the SO-101s, the fake arm); `arm.problem` says why in a sentence (unplugged, or plugged back in but not reopened, e.g. LeLab has the port). Meanwhile the arm is frozen, input is ignored and `joints` is the last reading. The brain reconnects by itself when the same `/dev/serial/by-id/` name is back; then it's still frozen until the grip is released and pressed again.
- `joints`: what the driver currently reports (degrees). The xArm driver reports where each servo *should* be while it moves (it doesn't read the board during motion) and a real reading once idle.
- `input_kind`: `"pose"` (xr_input), `"joints"` (joint_input) or `null`: which kind of input drives now.
- `clutch`: pose input: grip held; joint input: something is being jogged.
- `control`: per receiving page: `"you"` (this page drives), `"other"` (another page drives), `"free"`. Also per receiving page (quick job 76): `driver`, the device name of the page that drives when `control` is `"other"` (`""` when it has none, or when no other page drives), and `may_drive`, false for a page that may only watch (a real arm served to the network, or a monitor page). A page that may only watch because it is on another computer also gets `address`, its own address as the brain sees it (quick job 95): its line says to add it to `drive_from` in `place.yaml`. A page grays its control buttons when `control` is `"other"` or `"ai"`, or when `may_drive` is false. `may_drive` can change while the page is open (issue #624). `motion_allowed` is false while Robots May Move is off: the brain then ignores every page's input (not `stop`), and the page says why.
- `arms` (issue #784): every open arm, first the Right Hand's, then the Left Hand's, then the others: `{"name", "model", "hand", "connected", "problem", "frozen", "stop_failed", "stopped", "clutch", "needs_release", "mode", "one_to_one_deg_per_s", "one_to_one", "hand_gap_cm", "capture_cm", "joints", "limits"}`, each as above for that arm. `hand`: `"right"`, `"left"`, or `""` for an arm that no hand drives. Only pose input drives the Left Hand's arm.
- `choices`: the arms for Arm Control's lists: each arm that is connected, and each hand's arm also when it is not connected. `why`: why it can't be chosen now ("Another program uses it: lelab (pid 42)."), or `""`. A page shows the lists with two or more.
- `hand_mode`: the mode for both hands (`set_mode`); `mode` is the Right Hand's arm's own. `modes`: what at least one of the two has. `mode_note`: a sentence when only one of them has 1:1, else `""`.

### `arm_command`, `arm_stop`, `arm_resume`
Sent the moment the Arm Control loop calls the arm driver, one message per call, so viewers (3D view, later the Quest ghost arm) show **exactly what the driver received**.
```json
{"type": "arm_command", "seq": 412, "device": "fake-arm",
 "joints": {"shoulder_pan": -12.3, "...": 0.0}, "speed_scale": 0.5,
 "driver_joints": {"shoulder_pan": -12.3, "...": 0.0}}
{"type": "arm_stop", "seq": 413, "device": "fake-arm"}
{"type": "arm_resume", "seq": 414, "device": "fake-arm"}
```
- `joints` / `speed_scale`: the arguments of `Arm.move_joints(...)`, unmodified (degrees, shared joint names).
- During an AI move of a **simulated** arm (issue #779), the motion executor calls the driver 100 times a second in its own thread. The loop sends the newest command in each of its ticks (about 50 a second).
- `driver_joints`: what the driver reported right after that call. Differences = the driver clamped the command.
- `arm_stop` is sent only when the stop command worked (or the arm is disconnected). After a stop that failed, `status` has `stop_failed`. The xArm sends its stop a moment later in its own thread: there `arm_stop` can come first.
- `seq` increases by one per message; on the driving page, a gap means it missed something.
- Each page has its own queue (issue #454). A queued `status` or `arm_command` is replaced by a newer one of the same arm, so a slow page gets the newest state, not a backlog, and never holds up the other pages. `arm_stop`, `arm_resume` and the other messages keep their order. The page that drives gets every `arm_command`; every other page gets at most 25 a second for each arm (the newest always arrives). `seq` gaps are normal on those pages.
- Every open arm sends these, each with its own `device`. A page's 3D arm takes only its own arm's messages (`ArmFeed` in `web/arm/arm-feed.js`, one for each arm), so check `device` in any new viewer.

### `error`
```json
{"type": "error", "message": "replay running; live input disabled"}
{"type": "error", "message": "another page has control"}
{"type": "error", "message": "view only: the arm is driven from the brain's computer"}
{"type": "error", "message": "This device may drive the arm now."}
{"type": "error", "message": "Robots May Move is off (Settings → Robots)."}
```

## MCP tools (AI tools → the brain)
Served by `lab-os serve` on `http://127.0.0.1:8081/mcp` (MCP over streamable HTTP, this computer only; `--mcp-port`). Setup, rules and examples: `docs/guides/ai-control.md`. Positions in cm from the arm's base (x forward, y left, z up from the table: the arm's `table_z_cm`, quick job 28), angles in degrees.

| Tool | Arguments | Tier |
|---|---|---|
| `arm_status` | `arm?` | read |
| `list_poses` | `arm?` | read |
| `pose_view` | `marks?` ([{`x_cm`, `y_cm`, `z_cm`, `label?`, `size_cm?`}], ≤ 10), `arm?` | read |
| `camera_snapshot` | `camera` (a name in `devices.yaml`), `width_px?` (640; 160–1280), `grid?` (true), `board?` (false: the tic-tac-toe board drawn on it) | read |
| `move_joints` | `joints` ({name: degrees}), `relative?` (false), `arm?` | move |
| `gripper` | `open_pct` (0 closed … 100 open), `arm?` | move |
| `move_to` | `x_cm`, `y_cm`, `z_cm`, `tool_angle_deg?` (0 up, 90 forward, 180 down; default: keep), `arm?` | move |
| `go_to_pose` | `name`, `arm?` | move |
| `stop` | `arm?` | always allowed. It stops only this arm and needs no Resume. When LeRobot or LeLab moves this arm, it ends that too; the answer then has `warning`: "STOP makes the green arm go limp: hold it." |

**Project tools (read, step 6):**
| Tool | Arguments | Returns |
|---|---|---|
| `project_status` | — | the current focus: `focus`, `step`, `of`, `next`, `steps` (`n`, `title`, `done`, `done_on`) |
| `list_docs` | — | `docs`: `name`, `file`, `title` (docs/** incl. `docs/design/`, README, CHANGELOG, SAFETY, CLAUDE) |
| `read_doc` | `name`, `section?` | `text` (≤ 12,000 characters; `truncated` + `sections` when cut off) |
| `search_docs` | `text` | `hits`: `doc`, `line`, `heading`, `text` (≤ 30) |
| `git_status` | — | `branch` (with ahead/behind as of the last fetch), `changed`, `last_commit` |
| `git_log` | `count?` (15, ≤ 50), `path?` | `commits`: `hash`, `date`, `author`, `subject` |
| `list_devices` | — | the place's devices: `name`, `kind`, `off_limits`, `borrowed`, `active`, `notes` |

Unknown docs or sections are tool errors starting with `Not found:` that list what exists. The hub's own chat gets exactly the tools annotated read-only (these and `arm_status`, `list_poses`), never a move tool or `stop`, and not `pose_view` or `camera_snapshot` (their answers are pictures). Its own tools for moving the arm are not MCP tools: the wave in visitor mode, and `move_arm_to_pose`, `hand_me_the_cube` and `let_go_of_the_cube` when `place.yaml` has `assistant_moves_arm: true` (`lab_os/hub/arm_desk.py`), each on the brain's own computer only; their moves are robot tool calls. `start_robot_task` (issue #659, `lab_os/hub/task_desk.py`) is the chat's own tool too.

`pose_view` returns two content blocks: a PNG (`image/png`, 1000×470: side view in the arm's plane on the left, top view on the right, grid in cm) and the text of `{"arm", "joints_deg", "gripper_open_pct", "gripper_point_cm", "tool_angle_deg", "last_target_cm"?, "views"}` (`views`: one sentence saying what's where in the picture). The call log keeps the picture's size only. The same picture without marks: `GET /api/pose-view.png`. `camera_snapshot` returns a JPEG (`image/jpeg`) and `{"camera", "width_px", "table_grid"?, "board"?}`; a camera another program has open is refused. A camera with a measured lens (`lab-os arm-cameras`) gives the corrected picture, and `table_point` takes that picture's pixels (the wrist camera: its newest picture's). With `board: true` (tic-tac-toe, `docs/archive/guides-2026-11-25/tic-tac-toe.md`), the picture has the board's cells and the robot's start spots on it, and `board` has `cells_cm` (A1–C3), `robot_start_cm`, the colours, the piece height and how to take and put down a piece; refused without `config/games/tic-tac-toe.yaml` or a table map.

Moves return `{"result": "arrived" | "stopped_short" | "stopped" | "disconnected", "clipped": [notes], "joints_deg", "gripper_open_pct", "gripper_point_cm", "tool_angle_deg"}`, read from the motors after the move (`read_measured` where the driver has it). `"stopped_short"`: the arm ended more than 0.5 cm from the target (move_to), a joint more than 2° from its target, or the gripper more than 5 % from the opening asked for; then also `"joints_short_deg"` (target − measured, only the joints that fell short) and `"message"` (one sentence: how far, which joints). `move_to` always adds `"target_cm"`, `"target_tool_angle_deg"` and `"off_by_cm"` (the target of this call, after the per-call clipping). `"disconnected"`: the arm's USB went during the move (then `"problem"` and no position); while it's gone every move is refused and `arm_status` returns `{"connected": false, "problem"}`. `stop` returns `"stopped"`, or `"stop_not_confirmed"` with `"problem"` when the stop command failed (issue #623; `arm_status` then has `"stop_failed": true`). Refusals are tool errors whose text starts with `Refused:` and says why. While an AI move runs, `status.control` on the WebSocket is `"ai"`, Arm Control input gets the `error` "the AI tools have control", and `/api/status` lists `"ai"` in `in_use`.

## HTTP endpoints (the hub)
Served by `lab-os serve` (`src/lab_os/hub/server.py`; the endpoints of each part are in `src/lab_os/hub/*_api.py`, issue #590). Plain JSON over `GET` (the chat also uses `POST`), never cached. The hub page reads only these and `/theme.json`, and also `/api/arm` and `/api/devices`.

### `/api/status`
Polled every 3 s by the hub.
```json
{
  "start_id": "9f1c2ab04d7e6358",
  "venue": null,
  "visitors": null,
  "persona": {"id": "lab-assistant", "display_name": "Lab Assistant",
              "picture": {"type": "orb", "style": "plain", "color": "primary"},
              "voice": "main", "sounds": "default"},
  "internet": true,
  "ai": {"setup": "main", "where": "OpenAI", "model": "gpt-6-luna", "connected": true,
         "paused": null, "problem": null, "busy": false},
  "voice": {"available": true, "why": null, "setup": "backup", "where": "Gemini, free key",
            "service": "gemini", "wake": {"available": true, "why": null, "phrase": "hey Jarvis"}},
  "live": {"services": [{"id": "gemini", "title": "Gemini", "transport": "relay",
                         "note": "Free key: Google may use what it hears and sees.", "why": ""}],
           "why": "", "on": null},
  "assistant": {"state": "idle", "loudness": 0.0, "device": ""},
  "arm": {"name": "fake-arm", "connected": true, "control": "free"},
  "arms": [{"name": "fake-arm", "connected": true, "hand": "right"}],
  "in_use": [],
  "simulated": false,
  "time_ms": 1794264745533
}
```
- `assistant.device` (quick job 58): the screen that has the conversation while the state is `listening`, `thinking` or `speaking` (`""` otherwise, or when that screen has no name). The pages show those three states only when it is their own name; another screen's turn shows as `idle`.
- `visitors`: `null`, or in visitor mode (quick job 35) `{"cards": [{"say": "Ask me to wave", "ask": "Please wave hello to us"}, {"say": "Open the VR hub", "line": "Put on the headset, then say it"}], "hides_ai_spend": true}`: the "try this" cards that are switched on (`ask`: what tapping the card asks; without it the card is only read), and if the AI spend is hidden now.
- `start_id`: a random text, new at each start of the brain (issue #815). The hub in VR and AR remembers the first one that it reads after the page loaded. When another one comes, it shows a message with **Reload**: the page can be older than the brain.
- `venue`: the name of the venue in use, null for the normal values (issue #806). When it changes, the hub reads its buttons, panels and colors again. The hub in VR and AR (it reads the status every 1.5 s) reads its buttons again, and compares the look in `/theme.json` with the one that it loaded (issue #815).
- `persona`: the chosen persona (`--persona`, `$LAB_OS_PERSONA`, or `place.yaml` with the venue in use; `docs/dev/personas.md`), re-read every time; the designed hub draws `picture`.
- `internet`: `true` / `false`, or `null` until the first background check (every 30 s) has finished.
- `ai`: the chat's AI setup (`docs/dev/chat.md`; `setup` is `null` when none is usable), `connected` (`null` until the first check, then `true`/`false`), `paused` (a full sentence when the chat can't answer: no key, budget used up), `problem` (the last failure, a sentence), `busy` (a turn is running).
- `voice`: whether this brain can hear and speak now (`docs/archive/guides-2026-11-25/voice.md`): `available`, else `why` (a full sentence: the persona has no voice, no key, no internet, the chat is paused), the voice setup in use, and `wake`: `{"available", "why", "phrase"}` for the wake word (the persona's `wake_word:`, ⚙ → Assistant → Wake Word, the models). The hub shows the mic button only when it's `available` (and the page is secure and has a microphone).
- `live`: the live mode (issue #756): its `services` (`why`: a sentence when that one cannot start now), `why` (a sentence when none can start), and `on`: `null`, or `{"device", "title"}` of the screen that has the one session. The hub's Live button is off when `why` has words.
- `assistant.state`: `idle`, `listening`, `thinking`, `speaking`, `offline`, `error`; `loudness` 0–1 while speaking (a spoken answer: the loudness the page reports). `offline` while no AI is connected; `error` after a failed answer until the service answers again.
- `arm.connected`: `false` while the arm's USB is unplugged (as in `status.arm.connected`).
- `arm.control`: `taken` while an Arm Control page (in the hub or on the Quest) drives the arm, `ai` while an AI tool's move runs, else `free`.
- `arms`: every open arm, with the `hand` that drives it (`""`: none). `arm` is the Right Hand's.
- `in_use`: what's in use right now (`"teleop"`, `"ai"`, `"chat"` while an answer streams, `"voice"` from a mic press until the answer's last spoken word, `"live"` while the live mode is on); the hub never goes back to the start screen while it isn't empty.
- `simulated`: `true` in the test mode (`lab-os serve --simulate`, issue #563): the hub's Status Strip shows "Simulated". The live device list (`/api/live-devices`) then has every robot and camera of `devices.yaml`, each with `"simulated": true` and `"via": "Simulated"`.
- `time_ms`: the brain's clock (ms since 1970), so every screen shows the same time.

### `/api/project`
The Current Project panel, from the Steps list in `docs/plan/current-focus.md`.
```json
{"available": true, "focus": "The hub, voice, and AI driving the SO-101 arms", "step": 2, "of": 12,
 "next": "Robot tools for AI", "steps": [{"n": 0, "title": "Settle before coding", "done": true}, "…"]}
```
`step` is the first step that isn't done (`next` its title, `null` when all are done). `{"available": false}` when the file is missing or has no steps.

### `/api/commits?days=14`
Commits per day for the last `days` days (1–90; today included, oldest first), all local and remote branches, merges left out.
```json
{"available": true, "days": 14, "total": 84, "per_day": [{"date": "2026-10-27", "count": 9}, "…"],
 "recent": [{"hash": "1e73bd0", "date": "2026-11-10", "subject": "Personas: …"}, "…"]}
```
`recent`: the latest 8 commits (same branches, no merges), newest first. `{"available": false, "days": 14, "recent": []}` when git or the repository is missing.

### `/api/arm`
The arm the brain drives, for the designed hub's readouts (polled 4 times a second while the hub is open; real arms rate-limit their reads).
```json
{"name": "fake-arm", "model": "so101", "connected": true,
 "joints": {"shoulder_pan": 0.0, "shoulder_lift": -20.0, "elbow_flex": 40.0, "wrist_flex": 40.0, "wrist_roll": 0.0, "gripper": 30.0},
 "held": true, "stop_failed": false, "control": "free"}
```
`joints`: degrees, shared joint names. `held`: held still (dead-man; true whenever nothing drives it). `stop_failed`: the stop command of this arm, or of the left arm, failed (as in `status`). `control`: `free`, `teleop` or `ai`. Where the arm has kinematics also `gripper_point_cm` (`{x, y, z}` from the base), `gripper_open_pct`, and (SO-101) `side_cm`: every joint seen from the arm's side, `[{"name": "base", "r": 0, "z": 0}, …, {"name": "tip", "r": 25.8, "z": 4.9}]` (`r` = cm forward along the way the arm faces, `z` = cm up from the table: the base's bottom is at `-table_z_cm`, 1.6 for `so101-white` on its plate), for AI Control's drawing. `gripper_point_cm.z` is from the table too. When the arm stops answering: `{"name": …, "model": …, "connected": false, "problem": "<why>"}`.

### `/api/ai-calls?after=T`
The robot tools' calls this brain run (the last 50 after `T`, epoch seconds), for AI Control, polled once a second:
```json
{"calls": [{"time": "2026-11-10T12:44:04.120", "t": 1794336244.12, "tool": "move_to",
            "args": {"x_cm": 60, "y_cm": 0, "z_cm": 5}, "outcome": "clipped", "result": {"result": "arrived", "clipped": ["went 26% of the way: …"], "…": "…"}}],
 "mcp": "http://127.0.0.1:8081/mcp", "motion_allowed": true, "may_drive": false, "control": "free", "may_forget": true}
```
`outcome`: `ok`, `clipped`, `short` (the move ended `stopped_short`), `refused` (then `result` is the sentence why), `stopped`, `error`, `next` (a pick's step, or a program that starts). `mcp`: null when the AI tools are off (`--mcp-port 0`, or their port was taken). `motion_allowed`: Robots May Move is on; `may_drive`: the screen that asks may drive (issue #695: AI Control shows the two in two chips, **Robots** and **This screen**).

Issue #566: a call that a program made has `"program": 3` (the program's number this run); the program's own entries are `"tool": "run_program"`, one at its start (`outcome` `next`, `args` with its `code` and `session`) and one at its end (`result`: `{"result", "error", "line", "seconds", "kept"}`). A move with pictures has `"pictures": {"before": {"so101-white-cam-stand": "0007-before-so101-white-cam-stand.jpg"}, "after": {…}}`. `programs`: the program sessions, `[{"session": "main", "variables": ["cube"], "pictures": 2, "runs": 3, "started", "used"}]`.

`GET /api/ai-pictures/{name}`: one of those pictures (JPEG), `404` for a name that isn't in this run's log. `POST /api/ai-programs/end {"session": "main"}` (AI Control's **Forget**): the session's variables and pictures go; → `{"ok": true, "programs": [...]}` (`ok` false: there was no such session). Only a screen that may drive: else `403` with `message` (issue #626; `may_forget` in `/api/ai-calls` says it before).

While Stop AI, Stop All or the robot's own STOP is on, each tool that moves this robot is refused for every AI (`outcome` `refused`; issue #750): the assistant, a task, a program and every MCP client. `result` says which STOP is on and which Resume a person must press. No MCP tool presses a Resume, and `restart_lab_os` is refused while a STOP is on.

Issue #567: an AI task (the brain's own loop) writes its steps in the same log: `"tool": "ai_task"` at its start (`outcome` `next`, `args` `{"task", "model", "robot"}`) and at its end (`outcome` `ok` = done, `refused` = the robot lacks a skill, `stopped` = STOP or May drive taken away, `error` = failed, a limit or an AI error; `result` `{"result", "message", "cost_usd", "seconds"}`), and `"tool": "ai_says"` with the model's own words as `result`. The robot tools it calls are logged as usual. Issue #569 adds `"tool": "ai_check"` (a step's check: `outcome` `ok` or `error`, `result` the problem) and `"tool": "ai_memory"` (a note or program kept in the robot's memory: `args` `{"robot"}`, `result` the note). Issue #674 adds `"tool": "list_pictures"` (`args` `{}` or `{"older_than_min"}`) and `"tool": "get_pictures"` (`args` `{"numbers": "14, 12"}`): the model asked for older pictures (`outcome` `ok` or `refused`, `result` the answer in words).

### `/api/ai-task`, `/api/ai-task/start`
AI Control's Task panel (issue #567). `GET /api/ai-task` →
```json
{"on": false, "model": "sol", "time_limit_min": 5.0, "cost_limit_usd": 1.0,
 "setups": [{"name": "arm", "where": "OpenAI", "model": "gpt-6-luna", "usable": true}],
 "robots": [{"name": "so101-white", "title": "SO-101 arm", "skills": ["move_joints", "…"]}],
 "running": false, "may_start": true, "can_continue": ["so101-white"],
 "task": {"text": "…", "robot": "so101-white", "setup": "arm", "model": "gpt-6-luna", "result": "done",
          "message": "…", "cost_usd": 0.0123, "rounds": 7, "started": 1796400000.0, "seconds": 41.2}}
```
`on`, `model` and the limits: `place.yaml` → `ai_tasks`. `task`: the running task or the last one (`{}` before the first); `result` is `running`, `done`, `failed`, `cannot`, `stopped`, `time limit`, `cost limit` or `AI error`. `may_start`: this page's screen may drive at least one robot. Each robot has `may_drive` (this screen may start a task on it), `ai_mode` (its own mode: `default`, `auto`, `ask` or `read-only`) and `read_only_warning` (what a change to Read-only does to a program that an AI moves it with now); `ai_mode_default`: the default (issue #777). `setups`: only those that see pictures and use tools (issue #707). `POST /api/ai-task/start {"task", "model", "robot"}` → the same with `"ok": true`, or `{"ok": false, "message": "<why>"}` (`409`: off, a task running, no such robot or setup, the budget used up; `403`: another device). Stop AI, Stop All and the STOP of the task's robot end the task, and no new task starts until the Resume (issue #750). So does May drive taken away from the device that started it (issue #653): `result` `stopped`, and `message` says why. Since issue #711, each entry of `setups` has `why` (why it can't do a task now, `""` when `usable`), and the task has `api_equivalent_usd` (Claude Code: not money, and not in `cost_usd`) and `took_over` (which AI took over and why, a sentence, or `""`; `setup` and `model` are then the new ones). `result` `AI error` means that no AI is left. The task now has `retries` too: how many times it tried again after a failed step (issue #569), and `step`: what its AI said last (issue #659). A task from the assistant (`docs/dev/chat.md` → "A goal for a robot") shows here too; it is `running` already while the assistant says the goal. Since issue #694, `can_continue` lists the robots whose last task ended less than 1 hour ago (not the robot of a running task), and `POST /api/ai-task/start` takes `"continue": true` (**Continue**): the task is a reply to that robot's last task, with the same checks and the same `403` and `409` answers; `409` also when that robot has no task to continue. The task then has `continues`: the last task's goal (with the replies before), else `""`. The `ai_task` entries of `/api/ai-calls` have it in `args.continues`.

### `/api/ai-task/finished`
AI Control's Finished Tasks list (issue #707), to compare the models. `GET` → `{"tasks": [{"time": "2026-12-08T23:04:11", "goal", "robot", "setup", "model", "result", "message", "steps", "seconds", "cost_usd", "api_equivalent_usd", "took_over", "continues"}]}`: the newest 100, the newest first, from `logs/ai-tasks.jsonl`. `result`, the two costs and `took_over` are as in `/api/ai-task`. A task that ended before the first request to an AI is not in it.

### `/api/ai-memory`, `/api/ai-memory/delete`
AI Control's memory list (issue #569). `GET /api/ai-memory?robot=<name>` → `{"robot", "entries": [{"id", "kind": "note" | "program", "text", "task", "code"?}], "may_delete"}`, newest first. `POST /api/ai-memory/delete {"robot", "id"}` → `{"ok": true, "entries"}`, or `{"ok": false, "message"}` (`404`: no such note; `403`: not the brain's computer or a `drive_from` device).

### `/api/green`, `/api/green/start`
The training launcher (`docs/archive/guides-2026-11-25/green-launcher.md`). `GET /api/green` → `{"ok": false, "lines": [{"ok": true, "text": "nothing else on a serial port (the white arm is unplugged)"}, …], "running": false, "url": "http://127.0.0.1:8000", "here": true}`: the port check (names in `/dev/serial/by-id/` and LeLab's saved settings only; nothing is opened), `running` = LeLab already answers, `here` = this page is on the brain's computer. `POST /api/green/start` checks again and, if every line is fine, opens a terminal on the brain's computer that starts LeLab: the same answer plus `"started": true | false`. Only from the brain's computer (`403` otherwise).

### `/api/shutdown`
Quick job 6 (`docs/archive/guides-2026-11-25/hub.md` → "Shut down lab-os"). `GET` → `{"allowed": true, "why_not": null, "warning": "so101-white goes limp: if it's lifted, it drops. Put it down (home) or hold it first.", "limp": ["so101-white"]}` (`warning` null and `limp` empty when nothing drops; with two arms it names both: "so101-white and so101-green go limp …"). `POST {"from": "desk"}` → `{"ok": true, "message": "lab-os is shutting down."}`: any move stops (an AI move ends with "lab-os is shutting down"), and from then on nothing moves (quick job 44): AI moves and the wave are refused ("lab-os is shutting down: nothing moves any more"), Arm Control input is ignored, the arm's USB is not checked again (a reconnect switches the torque on), and `status` has `"shutting_down": true`. Every page gets `brain_off` (below); half a second later the brain stops as with Ctrl+C: it closes every page's WebSocket (close code 1001, "lab-os is off") and ends each AI tool's MCP session, so it ends in about a second. `403` (and `allowed: false` with `why_not`) from another computer.

**`brain_off`**, on `/ws` (every page with `/web/design/kit.js`: one with no link of its own opens `/ws?role=monitor` for it, issue #499) and `/ws/hub-device` (every hub page): `{"type": "brain_off", "from": "desk", "time_ms": 1795038737206}` (`from`: the device that asked, `""` without a name). Ctrl+C in the brain's terminal sends it too, with `from` `""`, 0.2 s before the sockets close (quick job 64). After `brain_off`, the brain refuses every new WebSocket with HTTP 503 until a new brain starts (issue #589: a link that opened in that time reloaded the page, and the message was gone). Without `restart`, the page stays full screen (issue #499; before, it left full screen by itself), shows one icon button below the message that exits full screen (only while the page is in full screen), and calls `window.close()` only in a window that a script opened (`window.opener`; elsewhere it did nothing, or left an empty view in VS Code's browser). A page still open shows a small "lab-os is off" card (a Close button only where it can close) (`src/lab_os/web/off.js`; since 2026-11-21), closes its microphone, and reloads once the brain answers again. With `restart`, it stays full screen and says "lab-os is restarting". After the brain stops, `lab-os serve` closes the pages of lab-os's own browser (`launch.close_hub_windows`, through its DevTools port), but not on a restart. In the headset the page's cover isn't seen, so the VR/AR hub (`/xr`, which listens on `/ws?role=monitor`) draws a card in front of you (`hub/web/xr/off.js`), and the Arm Control status panel says "lab-os is off" (`offMessage()` in `off.js`).
### `/api/window-state`
Full screen without a press, for a window of lab-os's own browser (quick job 74). `POST {"url": "http://localhost:8080/monitor/so101?screen=1", "state": "fullscreen"}` (`state`: `fullscreen`, `normal` or `keep`; `url`: the page's address, `location.href`, or the start of it) → `{"ok": true, "why": ""}`. Optional `"bounds": {"left", "top", "width", "height"}` (screen pixels, quick job 138): the window moves there first, as for "Open on…" → "Another monitor of this computer"; `keep` then puts it in full screen again only if it was. The brain finds the page through the browser's DevTools port and sets its window (`Browser.setWindowBounds`). `{"ok": false, "why": "…"}` when the page isn't in lab-os's own browser or the asking page isn't on the brain's computer: the page then asks for a press. `400` without `url`.

### `/api/quest-view`
What the Quest sees (quick job 36, `docs/archive/guides-2026-11-25/quest-view.md`). `GET` → `{"installed": true, "running": false, "headset": "", "via": "", "headsets": [{"name": "quest-a", "connected": true, "via": "usb", "host": "192.168.8.180"}], "why_not": null, "here": true}` (`via`: `usb`, `wifi` or none, how adb reaches the headset, and for `running`, how the window gets its picture; `host`: its Wi-Fi address from devices.yaml, quick job 103; `why_not`: a sentence when it can't start; `here`: the asking page is on the brain's computer, where the window opens). `POST /api/quest-view/start` with `{"headset": "quest-a"}` (optional: default the first one connected) → `{"ok": true, "headset": "quest-a"}` or `400 {"ok": false, "message"}`; `POST /api/quest-view/stop` → `{"ok": true, "stopped": true}`. Both only from the brain's computer (`403` otherwise). One window at a time.


### The questions of an AI, and the AI modes (issue #777)
A page that shows the questions says so in its `watch` message on `/ws`: `"questions": "ai"` (AI Control), `"hub"` or `"page"`, with its `"device"`. The brain then sends it the questions that it shows, each time they change:

```json
{"type": "ai_questions", "questions": [{"id": 3, "text": "Claude Code wants to move so101-white: pick up the red cube."}]}
```

- A question of the assistant or of an AI task goes to the pages of the screen that asked. A question of an MCP client goes to AI Control, and to the hub of the brain's computer. A page on a screen that may not drive the robot gets none.
- `POST /api/ai-questions/{id}` `{"allow": true | false}` → `{"ok", "message"}`. `409`: the question is over, or this screen may not drive the robot. A question with no answer in 60 s counts as no.
- `POST /api/ai-mode/{robot}` `{"mode": "default" | "auto" | "ask" | "read-only"}` → `{"ok", "own", "mode"}`. `403`: this screen may not drive the robot. The default is the setting `place:ai_modes.default`. No MCP tool changes them.
- For an MCP client, each tool that moves a robot also takes `goal`: what the person asked for, in a few words. The question shows it. The brain (`LabServer`) adds it and takes it out: a tool does not see it.
- `/ws` `status` has `may_drive_arms`: the arms that this page's screen may drive (with two arms, it can be one).

### `/api/speed`, `/api/speed/<robot>` (issue #776)
The speed of every robot that the brain drives, for the shared Speed slider and Max Speed box (`/web/speed.js`; `lab_os.speed_desk`). `GET /api/speed/raspbot1` → `{"robot": "raspbot1", "speed": 0.5, "lowest": 0.0, "max_speed": 0.8, "limit": 0.3, "master": 0.3, "top": {"Drive and turn": "the car program's own cap"}, "may_change": true}` (`404`: no such robot). `GET /api/speed` → `{"robots": [...]}` with the same for each robot. Each speed is 0 … 1 of the robot's top speed. `max_speed`: the robot's own Max Speed (`raspbot1` and `raspbot1-ros` are one car: they share it). `master`: the Master Max Speed. `limit`: the lower of the two. `lowest`: the slider's lowest value. `top`: what 100 % means. `may_change`: this screen may drive the robot. The pages' statuses have the same states in `speeds`, without `may_change`.

`POST /api/speed/raspbot1 {"max_speed": 0.6}` changes its Max Speed (0.01 … 1), also while an AI drives; `{"speed": 0.3}` changes its Speed. Answer: the new state with `"ok": true`, or `{"ok": false, "message"}` (`403`: this screen may not drive the robot; `400`: not a number). The brain keeps Max Speed in the place's `local/speed.yaml`, or, while a venue is in use, in that venue's file. The Master Max Speed is the setting `place:master_max_speed`, in percent (`/api/settings`): it is valid at once. An AI's `change_setting` is refused for it.

### `/api/venues`
The venues (issue #806, `docs/dev/places.md` → "Venues"). `GET` → `{"venues": [{"id": "", "name": "AI Comp Lab", "in_use": true, "problem": ""}, {"id": "doe-hall-atrium", "name": "Doe Hall Atrium", "in_use": false, "problem": "", "delete_why_not": ""}], "writable": true, "why_not": null}`: the normal values first (`id` ""), then each venue by its name. `problem`: what is wrong in its file. `delete_why_not`: why it can't be deleted now.

`POST /api/venues/use {"id"}`, `/save-as {"name"}` (makes a venue and goes to it), `/rename {"id", "name"}` and `/delete {"id"}` → the same list with `"ok": true`, or `409 {"ok": false, "message"}`: nothing changed, and the sentence says why. Only from the brain's computer, and not while visitor mode hides the settings (`403`). There is no AI tool for them.

### `/api/settings`
`GET`: `{"sections": [{"id", "title", "help", "fields": [{"key": "theme:clock", "file", "label", "kind", "help", "choices", "min", "max", "step", "unit", "applies", "value", "default", "changed", "only_in", "every_venue", "safety", "locked"}], "risky": false}], "writable": true, "why_not": null, "venue": null, "place": "AI Comp Lab", "restart_needed": ["Robots May Move"]}` (from `src/lab_os/settings.py`). `POST {"key": "theme:clock", "value": "12h"}` changes one value (comments kept), only for the venue in use if there is one: `{"ok": true, "key", "value", "applies": "reload" | "next" | "restart", "changed", "only_in"}`, or `400 {"ok": false, "message": "<why>"}`. `safety: true` marks a switchable safety limit (its `value` is `true` unless it's off); `locked` says why it can't be switched off here ("" = it can), and switching it off is then a `400`. Only from the brain's computer: `403` otherwise, and `writable: false`. Also `"visitor_mode": {"on": false, "hides": false, "here": true}` (`hides`: visitor mode is on and hides the settings; `here`: the asking page is on the brain's computer, where it can be switched). Its switches are fields of The Lab: `place:visitor_mode.hide_settings`, `place:visitor_mode.hide_ai_spend` and `place:visitor_mode.cards.<id>.show` (issue #805). While `hides` is `true`: `"sections": []`, `"writable": false`, `why_not` a sentence, and a `POST` is a `403`. Sections come in their order on the page (quick job 38); `risky: true` is the group shown apart at the bottom; `restart_needed`: labels of settings changed since the brain started that apply on a restart (for "Restart Now"). `default`: the value without this place's changes (the files below `local/`, else the setting's own default); `changed`: the place's `local/` copy has a value for it (quick job 161). In a venue (issue #806): `default` is the normal value, `changed` says that the venue has a value of its own, and `only_in` is then the venue's name (else ""). `every_venue`: one value for every venue (the two monthly limits). `venue`: the name of the venue in use, null for the normal values. An AI's `change_setting` is refused for the venue itself.

`POST /api/settings/reset {"keys": ["theme:clock", ...]}` (quick job 161, Settings' "Reset to default"): each key's line leaves the place's `local/` copy (comments kept; a section left empty goes too), so the files below decide again. In a venue, the venue's own value goes, and the normal value is valid. `{"ok": true, "values": {"theme:clock": "24h"}, "message": "1 setting back to the default.", "restart_needed", "restart_keys"}`, or `400 {"ok": false, "message"}` for a key that isn't a setting. Only from the brain's computer (`403` otherwise), and not while visitor mode hides the settings (`403`).

### `/api/restart`
`POST {"from": "desk"}` (quick job 38, Settings' "Restart Now"): as `POST /api/shutdown`, and the `brain_off` message carries `"restart": true`; then `lab-os serve` starts again by itself with the same options (without `--open`). `{"ok": true, "message": "lab-os is restarting."}`. Only from the brain's computer (`403` otherwise).

### `/api/visitor-mode`
`POST {"on": true}` or `{"on": false}` → `{"ok": true, "on": true}` (issue #805): Settings → Visitor Mode, start or exit it without asking the assistant (no welcome). It works in any venue, and changes what the hub shows and nothing about a robot. It is off after each start of the brain. Only from the brain's computer (`403` otherwise); `400` for anything else.

### `/api/devices`
The place's devices from `devices.yaml` (no ports, nothing opened or probed):
```json
{"arm": "fake-arm",
 "devices": [{"name": "so101-green", "kind": "so101", "off_limits": false, "borrowed": true, "active": true, "notes": "…", "linked": false},
             {"name": "fake-arm", "kind": "fake", "off_limits": false, "borrowed": false, "active": true, "notes": "…", "linked": true}]}
```
`linked`: the arm this brain drives. `borrowed`: another project's device that lab-os may use with its rules (`docs/dev/places.md`). What is connected now: `/api/live-devices` (below). The system diagram and the VR hub's panels use this list.

### `/api/live-devices` (quick job 109)
The brain's live device list (`src/lab_os/hub/live_devices.py`): every device seen here, connected or not. The brain looks every 2 s (Linux: `/sys`, and `adb devices`; it opens nothing). The Devices panel, the Cameras page and the assistant's `list_devices` use it.
```json
{"devices": [{"id": "so101-white", "name": "so101-white", "kind": "arm", "known": true, "connected": true,
              "what": "Follower.", "via": "USB", "driven": true, "power": "on", "volts": 12.1, "problem": null,
              "first_seen": "2026-11-25 14:02", "last_seen": "2026-11-25 14:02"},
             {"id": "usb:0c45:7403:usb-0:4", "name": "Reader", "kind": "usb", "known": false, "connected": false,
              "what": "Unknown: Card Reader (USB 0c45:7403)", "via": "USB", "last_seen": "2026-11-25 14:10"}]}
```
`kind`: `arm`, `camera` (with `names`: every name for its USB socket; a camera `devices.yaml` doesn't list is `camera-usb-<bus>-<port>`), `headset` (a Quest that adb lists, by cable or Wi-Fi), `robot` (raspbot1 while connected), `screen` (`screen:<name>`: the hub open there), `usb` (any other USB device; hubs are left out). `power` (arms the brain drives only): `on`, `off` (the motors don't answer), or `null` (not known). Connected devices come first. Off-limits devices are never listed. The seen devices are kept in the place's `local/seen-devices.yaml` (not in git).
A connected arm also has `model`: its kind in `devices.yaml` (`so101`, `so101-leader`, `xarm1s`; quick job 134, for the Command Center's Monitor module).
`POST /api/live-devices/remove` `{"id": "…"}` → `{"ok": true, "devices": […]}`; `404` when it is not on the list. A device that is connected stays off the list until it connects again. Every hub page gets the new list.

### `/api/hub`
```json
{"title": "AI Comp Lab",
 "modules": [{"id": "teleop", "title": "Arm Control", "page": "/arm-control"},
             {"id": "monitor", "title": "Monitor", "page": "/monitor"}],
 "reset_after_s": 1800,
 "here": true}
```
`here` (quick job 140): the page is on the brain's own computer; the hub then shows the Command Center's way in. `title`: the place's name (`name` in `place.yaml`, `docs/dev/places.md`), shown top left and in the startup. `modules`: the theme's `hub.modules` in order, only those with a page. `reset_after_s`: the theme's `hub.reset_after_s`. A robot plug-in's page (issue #477) is in `modules`, `pages` and `views` only while the plug-in is on, and has its `"icon"` there. The pages' scripts read the plug-ins that are on from `GET /plugins.js` (`PLUGINS`, `MODELS`, `MODEL_CHOICES`; `lab_os.plugins.plugins_js`).

### Greeting
- `GET /api/greeting` → `{"hello": "Good evening.", "news": "Step 5, Typed chat, was finished today." | null, "source": "step" | "calendar" | "commits" | "persona", "text": "<hello + news, or hello + the persona's line>"}`.
- `GET /api/personas` (quick job 151, the persona chooser) → `{"active": "lab-assistant", "personas": [{"id", "display_name", "picture", "voice", "sounds", "greeting": "Good morning. <the persona's greeting line>"}]}`: every persona (`persona_ids()`); `active` is the one the brain uses now (`--persona` at the start wins over ⚙).
- `GET /api/personas/{id}/preview` → that persona's `greeting` spoken in its own voice (`audio/wav`), from its recording when it said it before (in the place's `recordings/greetings/`), else spoken now and kept. `404` for no such persona; `503` + `{"ok": false, "message": "<a sentence>"}` when there's no voice for it now (no key, no internet, the budget used up).
- `POST /api/chat/start` → the same plus `"previous"` (as in `GET /api/chat`), and the conversation starts fresh with `text` as the assistant's first message (the hub calls it on the start press). A conversation with a question in it is put aside first. When another screen has shown the hub for 10 s or more (a reloaded page, a screen started later), the press joins that start instead (issue #443): `"joined": true`, `"previous": null`, the conversation does not change, and the page asks for no spoken greeting. Else `"joined": false`.

### Chat
- `GET /api/chat` → `{"messages": [{"role": "user" | "assistant", "content": "…"}], "status": {…same as status.ai…}, "previous": {"questions": 2, "saved_at": <epoch seconds>} | null}`: the conversation the brain holds (one per brain; the hub's reset puts it aside) and the one put aside, if any (kept `chat_keep_minutes`, `docs/dev/chat.md`).
- `POST /api/chat` with `{"text": "…", "pages": {"hub": "the hub", "teleop": "Arm Control", "spend": "AI Spend"}, "lang": {"answer": "en"}}` (text at most 2000 characters; `pages`: what the asking page can show, id → title, optional: without it there's no `open_page` tool; `lang.answer`: the device's output language, `"en"` or `""`/missing = any, since 2026-11-18; `device`: the asking screen's name, for `assistant.device`, since 2026-11-20) → one turn, streamed as **JSON lines** (`application/x-ndjson`), one event per line:
  ```
  {"type": "state", "state": "thinking"}
  {"type": "tool", "name": "project_status"}     (the assistant looks something up; 0–4 per turn)
  {"type": "state", "state": "speaking"}
  {"type": "text", "text": "Next is "}          (pieces of the answer, in order)
  {"type": "text", "text": "step 5."}
  {"type": "state", "state": "idle"}
  {"type": "done", "setup": "main", "cost_usd": 0.000164, "tools": 1}
  ```
  When the assistant opens a page: `{"type": "tool", "name": "open_page"}`, then `{"type": "open", "page": "teleop", "title": "Arm Control"}` (show it on this screen; `hub` = close what's open; for `diagnostics` also `"device": "the Raspbot"`, the words the person used, quick job 135), usually followed by the text "Here's Arm Control." with no second round.
  **Screens by name** (quick job 124): every asker's model also gets the tool `show_on_screens` (`{"page": "<a view of Open on…, or hub>", "screens": ["newline", "brain"]}`; no screens = `brain`, the brain's own computer). It opens the page on each screen like Open on… (`open` with `from: "assistant"`; `hub` sends `close`). The phone's remote (`/remote`) sends `"pages": null`, so it has no `open_page` tool, and a page with no screen named opens on the brain's computer. The Phone Remote is not one of the screens (issue #542). A headset is one (issue #795): `headset` means the one that is connected, and with two the answer asks which one. **What each screen shows** (issue #542): every turn's instructions list each device with the hub open and what each of its windows shows (`HubDevices.summary`), and the device that asks (`device` in the request), for every page that asks.
  **Visitor mode** (quick job 35): asked on the brain's computer, the model also gets the tools `start_visitor_mode` (visitor mode off) or `exit_visitor_mode` and `wave` (visitor mode on). Like any tool, each shows as `{"type": "tool", "name": …}`; then `{"type": "visitor_mode", "on": true}` (or `false`: read `/api/status` again; on a typed turn that started visitor mode, the page sends voice `say` after `done` to have the welcome spoken) or `{"type": "wave"}` (the wave started). The model then answers as usual.
  or `{"type": "error", "message": "<a full sentence for the screen>"}` (no key, budget used up, the service refused or didn't answer, "I'm still answering the last question."). One turn at a time. **Stop** (issue #543): the page closes the request (the Phone Remote's stop button). The turn ends at the next event; the question and its unfinished answer are not kept in the conversation.
- `POST /api/chat/clear` (optional `{"window": "w-…"}`, the asking hub window) → `{"ok": true, "kept": false}`: start over; the conversation is put aside (if it has a question). `kept: true` (issue #498): another window shows the hub, so the conversation stays.
- `POST /api/chat/restore` → `{"ok": true | false, "messages": […], "previous": … | null}`: bring back the conversation put aside; the current one is put aside in its place (if it has a question), so a second call swaps back. `ok: false` when there's none (or a turn is running).

### `/api/spend`
This month's AI spend (`logs/ai-spend/`), for the AI Spend panel.
```json
{"available": true, "month": "2026-11", "spent_usd": 0.0123, "budget_usd": 20.0, "chats": 7,
 "by_setup": {"main": 0.0123, "backup": 0.0}, "estimated": true, "counted_on": "lab-desktop",
 "less_exact_usd": 0.002}
```
`{"available": false}` while visitor mode hides the AI spend. `budget_usd` is `null` when the place sets none. Also `"voice_minutes"` (heard + spoken this month); `chats` counts chat turns only. Since 2026-11-19 (quick job 41): `estimated` is always `true` (lab-os calculates the cost; `docs/archive/guides-2026-11-25/hub.md` → "AI Spend"), `counted_on` is the brain's computer name (only this brain's log is counted), and `less_exact_usd` is the part from voice and from counted tokens (entries with `estimated: true`). Since issue #711: `api_equivalent_usd` (what Claude Code's AI tasks of this month would cost with the Claude API; not money, and never in `spent_usd` or `by_setup`) and `api_equivalent_limit_usd` (its monthly limit).

### Voice (`/ws/voice`)
A WebSocket per page (`docs/archive/guides-2026-11-25/voice.md`): `ws://<host>:8080/ws/voice?device=<name>` (`device`: the page's device name, for the brain's log and where its sounds play; may be left out). `&own=1`: the Quest's page, which keeps its own sound (quick job 166). Every hub page connects when the brain's status comes, also without a microphone (since quick job 166).

**Where the sound plays** (issue #457, 2026-12-03; it replaces mute, solo and cover): each device's settings may say `"plays_on": ["projector", "phone"]` (the Command Center's speaker button: device names, a page with no name by its address key; `[]` = nowhere; not set = on the device itself) and `"sound": false` (muted: Mute all). An answer, a spoken sentence or a greeting plays on each device that the asking page's device chose: on the asking page itself for its own device, on one page (the one open longest) of each other device, and once on each computer (issue #442). A chosen device with no page connected plays nothing: the device's sounds play on itself instead. Nothing plays on a muted device, and a muted device's own sounds play nowhere (no speech is made then). A greeting plays once for all the pages that ask within 10 s. An `own=1` page always plays its own, and counts for none of this. `GET /api/status` → `voice.quiet`: the connected devices whose own sounds do not play on themselves (their hub pages then make no sound of their own). The page records and plays; the brain hears, answers through the chat above, and speaks. One utterance at a time per page; the chat's one turn at a time still holds.

**The microphone** (quick job 174): a device's settings may say `"mic": false` (the Command Center's microphone button; a page with no name keeps it under its address key). Then `wake` on gets `{"type": "wake_off", "why": "Microphone off in the Command Center."}`, and `listen` and `converse` get the same sentence as an `error` (`converse` off). Turned off while the page listens: the brain sends that `wake_off`, ends a conversation and drops a question it hears, and ignores the page's audio. `GET /api/hub-devices` → each device's `mic` (true unless it is off).

**Page → brain**
- `{"type": "listen", "mode": "ask" | "dictate", "pages": {…}, "lang": {"hear": "en", "answer": ""}}`: the mic is pressed (`pages` as in `POST /api/chat`; `lang`: the device's assistant languages: `hear` for speech-to-text (`"en"`, `"any"` = no hint, `""` = the lab's setting, place.yaml `hear_in`, English by default; issue #453), `answer` for the answer (`"en"` or `""` = any); both also sent with `wake`, for questions after the wake word). Then **binary messages**: the microphone as 16-bit PCM, 16 kHz, mono (little-endian), e.g. 50 ms each. `ask` = push-to-talk (the words become a question); `dictate` = words only, nothing is asked. Held longer than 60 s, the brain ends it itself.
- `{"type": "end"}`: let go. `{"type": "cancel"}`: stop, ask nothing.
- `{"type": "stop"}` (issue #543, the Phone Remote's stop button): stop this page's answer now (its words, the AI and the speech). The brain answers `stopped`, as below; nothing comes when no answer runs.
- `{"type": "played", "loudness": 0.42}` while the answer plays (~5 per second), `{"type": "played", "done": true}` after its last word (or when it was cut short). The assistant's state stays `speaking` until then; `in_use` has `"voice"`.
- `{"type": "wake", "on": true | false, "sensitivity": 5}`: listen for the wake word: the page then streams its microphone (binary, as above) while it isn't playing an answer; the brain runs the detector on it (nothing leaves the brain). `sensitivity`: this device's setting, 1–9 (missing or invalid = 5); sent again with `on: true` when it, `pages` or `lang` changes. Answered with `{"type": "wake_on", "phrase": "hey Jarvis"}` or `{"type": "wake_off", "why": "…"}`.
- `{"type": "playing", "seq": 0}`: the page started playing that spoken piece (the brain's timing: the first word heard).
- `{"type": "wake_mic", "ok": false, "why": "the page's sound is suspended"}`: while the wake word is on, the microphone stopped giving audio and the page couldn't wake it (`ok: true` once it's back). Only logged.
- `{"type": "has_mic", "ok": false, "why": "No microphone is plugged in."}` (issue #457): whether the page can use a microphone (a secure page, a browser that gives one, one plugged in), at connect and on each change. `GET /api/hub-devices` → each device's `no_mic`: the reason when no page of the device has one, else `null`.
- `{"type": "sound_blocked"}`: the browser keeps the page's sound off until a press on that page (a screen started from another one, issue #442). The page drops the piece, shows "Click for sound" and says `played` as usual. Only logged.
- `{"type": "say"}`: speak the answer of the typed turn that started visitor mode (the welcome), once; only from the brain's computer. Answered with the audio and `audio_end` (`count: 0` when there's nothing to say or no voice).
- `{"type": "greet", "way": "push_to_talk" | "dictation" | "wake_word" | "none"}`: say the greeting: the time of day of the conversation's first message (set by `POST /api/chat/start`), never its news, and a hint how to talk (`none`: no hint, the screen has no microphone). One piece, from the place's `recordings/greetings/` when this voice said it before (no voice request), else spoken and saved. At most every 10 s for all the pages together (quick job 166; for each page before), on the device that "Where the sound plays" names; a refused greet, or one that plays on another page, gets `audio_end` with `count: 0`.

**Brain → page**
- `{"type": "listening", "mode": "ask"}`; `{"type": "heard", "text": "what is the next", "final": false}` while hearing (the words so far), then `{"type": "heard", "text": "…", "final": true}` after `end` (`""`: nothing was said; nothing is asked). `"command": true` with it: the words were "that's all" or "start a conversation", not a question, so no answer comes (the page ends the turn; quick job 83).
- Then, for `ask`, the chat's events as in `POST /api/chat` (`state`, `tool`, `text`, `open`, `done` or `error`).
- `{"type": "audio", "seq": 0, "text": "Next is step 7.", "mime": "audio/wav", "data": "<base64>"}`: the spoken answer, a sentence or a few at a time, in order (GPT-Live's come in pieces of 1 to 3 s while it speaks, so `text` can be a part of a sentence, or empty; issue #675); then `{"type": "audio_end", "count": 2}` (`"greeting": true` for the greeting; `count: 0` when nothing was spoken, or when it played on another page).
- `{"type": "audio_begin"}` (quick job 166): another page's answer or greeting plays here (that page's device plays on this device, issue #457). Its `audio` pieces and `audio_end` follow; the page answers with `played` as for its own.
- `{"type": "converse", "on": true}` from the page (with `pages` and `lang`, as `listen`): conversation mode on (quick job 68); `on: false` ends it. The brain answers `{"type": "converse", "on": true}` or `{"type": "converse", "on": false, "why": "you said \"that's all\""}`. While it is on, the brain sends `{"type": "wake", "conversation": true}` and listens (as after the wake word) at the start and after each answer has played (`played` with `done`) or a question with no words. A spoken "start a conversation" turns it on; "that's all" turns it off (only in a short sentence).
- `{"type": "stopped"}` (quick job 57): a new question (the wake word or a mic press, on any screen), or the page's `stop`, stopped this page's spoken answer. Nothing more comes for it: no more `text`, `audio` or `audio_end`. The page stops its audio and ends that turn. On the screen that asks, it comes before `wake` or `listening`.
- `{"type": "wake", "score": 0.98}`: this page heard the wake word best (others got `{"type": "wake_elsewhere"}`); the brain is already hearing (then `listening`, `heard` as above). The page ends the question with `end` (after a silence) or drops it with `cancel`. The wake phrase is taken off the start of the words.
- `{"type": "ended"}`: after `wake` only: the voice service heard the pause after the question, or the turn model (quick job 110, `lab_os.ai.turn`) heard a finished question, so the brain ended it itself (the page stops waiting for silence; don't send `end`).
- `GET /api/voice/timings` → `{"timings": [{"how": "wake word" | "push-to-talk" | "dictation", "device": "desk", "warm": true, "ended_by": "pause" | "turn model" | "page", "at": <epoch s>, "ms": {"detected": 0, "picked": 1, "listening": 2, "connected": 2, "ended": 2310, "words": 2710, "first_text": 5810, "first_audio": 8010, "playing": 8070}, "waited_ms": 5760}]}`: the last 20 voice turns, each step in milliseconds from the first (steps that didn't happen are left out). The same as the brain's "voice timing" log lines.
- `{"type": "told", "text": "The Raspbot car finished the task. …"}` (issue #659): a sentence that no question waits for, the result of an AI task that this screen asked for. The page shows it. Its `audio` and `audio_end` follow when the voice works and this screen's sounds play; the text is in `GET /api/chat` too.
- `{"type": "voice_error", "message": "…"}`: speaking failed; the answer stays on the screen. `{"type": "error", "message": "…"}`: no voice now, the service refused, or "I'm still on the last one."

### The live mode (`/ws/live`)
A WebSocket for one live session (issue #756, `docs/dev/live-mode.md`): `ws://<host>:8080/ws/live?device=<name>`. The brain permits one session at a time. The page does not learn which service runs: `transport` in `/api/status` → `live.services` says only how the sound travels. With `relay`, the sound and the pictures go through this WebSocket. With `webrtc`, they go between the page and the service, and this WebSocket has only the JSON messages.

From the page:
- `{"type": "start", "service": "gemini", "pages": {"monitor": "Monitor", …}, "lang": {"answer": ""}, "offer": ""}`: `pages` as in the chat (60 at most); `offer`: the page's SDP offer with `webrtc`.
- `{"type": "opened", "id": 1, "ok": true, "why": ""}`: the page of that `open` is on the screen, or why it is not. The model hears "it is open" only after this.
- `{"type": "camera", "on": true}`; `{"type": "picture", "on": true}` (`webrtc` only: an added picture is in the video now; `false` when it goes); `{"type": "stop"}`.
- Binary, `relay` only: one byte, then the data. `0` = microphone (16 kHz, 16-bit, mono), `1` = a camera picture (JPEG, 1 a second), `2` = an added picture (JPEG).

From the brain:
- `{"type": "ready", "answer": ""}` (`answer`: the SDP answer with `webrtc`), or `{"type": "refused", "why": "Live is on at desk."}`.
- `{"type": "heard" | "said", "turn": 3, "text": "…"}`: all the words of that turn so far. `{"type": "interrupted"}`: drop the voice that is not played yet.
- `{"type": "open", "id": 1, "page": "monitor", "title": "Monitor", "device": ""}`: show this page, then send `opened`.
- `{"type": "tool", "id": "…", "name": "lab_status", "state": "on" | "off"}`; `{"type": "cost", "usd": 0.04}` (not while visitor mode hides the AI spend); `{"type": "ended", "why": ""}`.
- Binary, `relay` only: the voice (24 kHz, 16-bit, mono).

### Devices (`/ws/hub-device`)
Focus step 8 (`docs/archive/guides-2026-11-25/hub.md` → "Devices"). Every hub page keeps one WebSocket open: `ws://<host>:8080/ws/hub-device?device=<name>&window=<id>`. `device`: the name in the page's address (lowercase letters, digits, dashes, up to 32; empty or invalid = no name: since quick job 101 the page is listed by its address, as `addr-192-168-8-167` with `"title": "192.168.8.167 (no device name)"` and `"named": false`, and it can be opened on like a named device; it keeps no settings). `window`: the id the brain gave this page last time (kept in the tab's `sessionStorage`), so after a brain restart it's the same window again; a new or already-connected id gets a fresh one. The page reconnects by itself (1 s, then up to 5 s apart). The code: `src/lab_os/hub/hub_devices.py`, `src/lab_os/web/device.js`. **A simulated screen** (issue #564, the test mode only): the brain keeps a window for each screen of the Simulation page's fake devices (id `sim-<device>-<n>`), with the screen's size, and no page. Its tab (`/simulation/screen`) opens the hub with `?device=<device>&sim-window=sim-<device>-<n>`, and the page connects with that window id: it takes the window over (the window's `screen` stays the fake screen's size), and the brain sends it `open` or `start` for what the screen showed. When the tab closes, the window stays. The Simulation page's endpoints: `src/lab_os/hub/simulation_page.py`. **The Phone Remote** (issue #542) connects the same way with `&kind=remote`: the brain lists it like a hub page (the Command Center shows it with its sound and microphone buttons), always as `stage` `hub` and showing `remote`, whatever its `hello` or `state` says. It shows no pages: `POST /api/hub-devices/open` and `close` refuse it with a sentence (HTTP 400), the assistant's `show_on_screens` and the room's set-up leave it out, and a start or `idle` never goes to it. **A page that a phone opens by its own address** (2026-12-08; `/web/design/kit.js`) connects in the same way with `&kind=page&page=/ai` (`page`: the page's address). The same rules apply, and the brain lists it as showing that page.

**Brain → page**
- `{"type": "welcome", "device": "desk", "found": false, "display_name": "Windows desktop 3", "window": "w-AbC123", "may_start": true, "settings": {"res": "0.5"}, "devices": [...], "why_no_name": ""}`: on connect. `settings`: this device's own (below); `devices`: the list as in `GET /api/hub-devices`. `display_name`: the device's display name, else its name (quick job 132). `key` (quick job 169): its device name, else its address key (`addr-127-0-0-1`); a page with no name gets only its `sound`, `plays_on` and `mic` in `settings`, kept under `key` (`POST /api/hub-devices/<key>/settings` takes only those three). `found: true`: the page came without `?device=`, and the brain gave it the name that its address last used (not on the brain's own computer); the page then opens again under that name.
- `{"type": "renamed", "device": "desk-3"}` (quick job 132): this device has a new device name (`POST /api/hub-devices/<name>/rename`); the page opens again under it.
- `{"type": "devices", "devices": [...]}`: the list changed (a page came or went, or shows something else).
- `{"type": "open", "module": "monitor", "from": "newline", "from_window": "w-…"}`: show this module now (sent from another device: "Open on…"). From the start screen too, without a startup or a new conversation; an open module gives way.
- `{"type": "close"}`: close the module at the brain’s request.
- `{"type": "card"}`: the brain read a card swipe (a plain number) on its own computer's card reader (quick job 113). Only the pages on the brain's computer get it (a loopback address, or the address the page reached the brain at). A page on its start screen starts as with a swipe there. The card's data is not in it. While the Command Center waits for a card, the swipe is only for its lock, and no page gets `card` (issue #785). The other pages on their start screen get `start` (`"how": "card"`, `"from": "the card reader"`; quick job 139).
- `{"type": "card_wait", "on": true}` (issue #785): the Command Center waits for a card (`false`: not any more). Only the hub pages of a device whose card reader is permitted get it, over https. While it is on, a swipe on that page is sent as `card` (below), and it does not start the hub.
- `{"type": "start", "how": "tap" | "card", "from": "desk"}` (quick job 139): a person started the start screen on another device (`from`: its display name, else its device name or address), or the Command Center did (`"the Command Center"`). Only the windows on their start screen get it, never the window that started. The page plays the same unlock (`card`: the card's) and startup, with "Started from desk" under the core. It starts no new conversation and speaks no greeting: it shows the conversation the other screen started. Without a press on the page, the browser allows full screen only at the next tap or key, and sound only with `--autoplay-policy=no-user-gesture-required` (lab-os's own browser and the "Lab Hub" icon have it). Since issue 441, lab-os's own window on the brain's computer goes full screen at once (the brain's `POST /api/window-state`), and a screen opened with the "Lab Hub" icon is full screen already.
- `{"type": "may_start", "on": false}` (issue #531): this device may (`true`) or may not (`false`) start lab-os from its own start screen. The welcome's `may_start` gives the first value (`true` unless the Command Center turned its key switch off; always `true` on the brain's own computer). The brain sends it when the Command Center changes the switch, and as the answer to a refused `start`. While it is `false`, a tap or a card swipe on the start screen shows "Start lab-os on the main screen." for 3 seconds and does not start. A `start` from another device or the Command Center still starts the page.
- `{"type": "idle", "from": "the Command Center"}` (quick job 168): go back to the start screen, as ⏻ → Back to the start screen does (`POST /api/hub-devices/idle` with `windows`). Only the windows that have started get it.
- `{"type": "lock", "lock": {"mode": "visitor" | "full", "id": "teleop", "title": "Arm Control"} | null}` (issue #782): the screen lock of this window. `id`: its activity (a page's or a hub window's id, `hub`, `start` for the hub's start screen, `xr` for the VR hub); the page goes there now, and stays there. `null`: unlocked. The brain sends it after the `hello` of a locked window, when the Command Center changes the lock, and when a locked window shows something else for 3 seconds. `open`, `close`, `start` and `idle` to a locked window have the same `lock` field: the new activity. The welcome's `locked` (`true` or `false`) comes first.
- `{"type": "settings", "settings": {...}}`: this device's settings changed (every window of it gets them).
- `{"type": "live-devices", "devices": [...]}` (quick job 109): the live device list changed (a plug, an unplug, a connect or a disconnect, a Remove); the list as in `GET /api/live-devices`.

**Page → brain**
- `{"type": "hello", "stage": "start" | "hub", "showing": "monitor" | null, "from": "newline", "from_window": "w-…", "screen": {"label": "DELL U2720Q", "left": 1920, "top": 0, "width": 1920, "height": 1080, "ratio": 1.25}}`: after the welcome. `showing`: the module page open there (null: none, or a chat or details page); `from`: who sent it (`""`: opened there). `screen`: which monitor (position in the desktop; `label` only where the browser already allowed "window management"; `ratio`: the browser's pixel ratio, so `width × ratio` is the monitor's resolution, quick job 134).
- `hidden_panels` (issue #556, the hub only): the ids of the panels beside the core that have no room on this screen (`project`, `spend`, `commits`, `devices`). `GET /api/hub-devices` gives them in each window, and ⚙ → Panels Beside the Core shows a warning.
- `{"type": "state", ...}`: the same fields when they change (a module opened or closed, the start screen, the reset). `stage` is `hub` from the start on (the unlock and the startup too, issue #498). A page that cannot follow a `start`, `card` or `idle` sends `state` with what it really shows.
- `{"type": "start", "how": "tap" | "card"}` (quick job 139): a person started this window's start screen (a tap, a click, a key or a card swipe). From a device with `may_start` off (issue #531), the brain refuses it: no other window starts, and the page gets `may_start` with `"on": false`. The brain sends `start` to every other window on its start screen and marks them `"stage": "hub"`. A page started by `start` or `card` does not send it.
- `{"type": "card", "number": "…"}` (issue #785): a card swiped on this page while `card_wait` is on. The brain refuses it from a device that is not permitted, over plain http, and while nothing waits. It opens the Command Center on the brain's computer, not here. This is the only message with a card's number; the brain never logs or keeps it.
- `&kind=xr` in the address (issue #782): a headset's VR page (`/xr`). It is listed with `remote` true ("Open on…", the starts and the room's layout leave it out), and its `showing` is the window open in VR or AR (`null`: the VR hub, listed as `xr`). **It can show pages** (issue #795). Its `hello` and `state` also have `pages`, its own list (`[{"id": "cameras", "title": "Cameras"}, …]`, with `hub`), and `in_xr` (the hub runs in VR or AR now). The brain has no list of VR pages. A page that sends no `pages` (an old copy) gets no `open`.
- **`open` and `close` on a headset** (issue #795) have a `number`, and `lock` when it is locked. The headset answers `{"type": "opened", "number": "…", "ok": true}`, or `"ok": false` with `"why"`: `not_in_xr`, `drives` (a hand there took a robot in the same moment) or `failed`. Nothing changes in the brain before the answer. With no answer in 5 seconds, or a lost connection, the request fails. The brain sends nothing when the page is not in the list, when `in_xr` is false, or when a person drives a robot from that device (`driven_from` in `teleop/server.py`: the same address and browser as the page that drives). For an arm, a held clutch or key counts, not only `control`: Arm Control in a headset has control from the moment it opens.
- **Locked devices** (issue #782): the brain refuses `open`, `close`, `start`, `idle` and the room's set-up from a locked device (`400`, or `ok` false, with "This screen is locked to Arm Control."), and `open` and `close` on a Fully Locked device. `start` and `idle` leave a Fully Locked device out, and their `message` names it. The start of a locked screen starts no other screen. The brain knows a locked device by its name or its address, so another `?device=` does not help. The one check is `HubDevices.may_change`.

**HTTP**
- `GET /api/hub-devices` →
  ```json
  {"devices": [{"name": "desk", "address": "192.168.1.20",
                "windows": [{"id": "w-AbC123", "label": "left monitor", "stage": "hub",
                             "showing": {"id": "monitor", "title": "Monitor"}, "from": "newline", "from_window": "w-…"}]}],
   "sent": [{"device": "desk", "window": "w-AbC123", "label": "left monitor", "showing": {"id": "monitor", "title": "Monitor"},
             "from": "newline", "from_window": "w-…"}]}
  ```
  Each device also has `title` (its display name, else its name; a page with no name: its address), `display_name` (`""` = none), `named` and `here` (true: the brain's own computer; quick job 134), `sound` (its setting: `false` = muted, else `true` or `null`), `plays_on` (its list, `null` = on itself; issue #457), `no_mic` (why it has no microphone, else `null`), `remote` (true: only the Phone Remote; each window has `remote` too; issue #542), `simulated` (true: a fake device of the Simulation page, issue #564) and `own_sound` (true: the Quest's page, which keeps its own sound; quick job 166). `settings` (issue #445): the device's own settings, as `GET /api/hub-devices/<name>/settings` gives them (`{}` for a page with no name); only in this answer, not in the `devices` messages. Each window also has `screen` (as in `hello`). A headset's window also has `pages` (id → title; `null`: it sent no list) and `in_xr` (issue #795). Windows left to right. `label`: `""` when the device has one window, else the monitor's name, `left monitor` / `right monitor`, `monitor 3`, or `window 2`. `sent`: pages opened from another device.
- `POST /api/hub-devices/open` `{"module": "monitor", "device": "desk", "window": "" , "from": "newline", "from_window": "w-…"}` → `{"ok": true, "device": "desk", "window": "w-…", "label": "", "message": "Monitor is open on desk."}` (the message uses the display name); or, when the device has two monitors free (or none), `{"ok": false, "ask": [<windows as above>], "message": "desk has 2 monitors free: which one?", "device": "desk"}`: send again with `window`. `module` may be any view id of `/api/hub` → `views` (since 2026-11-21: the module pages, `webcam`, `cameras` (since 2026-11-23), `settings`, the details pages `project`, `spend`, `commits`, `devices`, `system`, `chat`, `xr`), and a page's `showing` state may be any of them. `device` may also be a display name, in any case (quick job 132). `400 {"ok": false, "message"}`: not such a view, not a name, no hub open there. Never the window that sent it.
- `POST /api/hub-devices/close` `{"device": "desk", "window": "w-…"}` → `{"ok": true, "device", "module"}` (the page there gets `close`).
- `POST /api/hub-devices/start` `{"windows": ["w-…"]}` (quick job 139; no `windows`: every window) → `{"ok": true, "started": 2, "message": "Started 2 screens."}`: each of those windows on its start screen gets `start` (`"from": "the Command Center"`); a started window does not change (`"started": 0`, `"message": "No screen shows the start screen."`). Any page may: it only starts the hub there.
- `POST /api/hub-devices/idle` `{"windows": ["w-…"]}` (quick job 168) → `{"ok": true, "idle": 2, "message": "2 screens on the start screen."}`: each of those windows that has started gets `idle` and goes back to its start screen; one on its start screen does not change. Any page may: it only changes what the screens show.
- `POST /api/room/setup` (quick job 71) → `{"ok", "opened": [{"device", "page", "title"}], "skipped": [{"device", "page", "why"}], "message"}`: each `device: page` of the place's `room.yaml`, in order. `core` closes what the device shows (the page gets `close`); any other view opens on the device's leftmost window (`open`, `from: "room"`). A device without the hub open, or an unknown page, is skipped with the reason. The assistant's `set_up_room` tool and `lab-os room` call the same.
- `GET /api/hub-devices/<name>/settings` → `{"ok": true, "settings": {...}}`. `POST` `{"res": "0.5", "sound": false}` changes some (`""` or `null` = back to the default) → `{"ok": true, "settings": {...all of them}}`, and every window of that device gets `settings`. Keys: `quality` (`maximal` / `full` / `reduced` / `minimal`), `res` (`auto` / `1` / `0.75` / `0.5`), `sound` (false = muted: nothing plays there), `plays_on` (issue #457: a list of up to 32 device names; `[]` = nowhere; see "Voice" → "Where the sound plays"), `full` (true / false), `voice` (`push-to-talk` / `dictation` / `wake word`), `wake_sensitivity` (a number 1–9), `cameras_hidden` (since 2026-11-23: a list of up to 32 camera names that the Cameras page hides on this device; `[]` = back to the default, every camera shown), `display_name` (quick job 132: up to 40 characters, one line; two devices can't have the same one; every page gets `devices` again); anything else is `400`. `<name>` may be a display name. Kept in the place's `local/hub-devices.yaml`, with the name each address last used (`addresses`). Any page may (as before, when they were per browser).
- `POST /api/hub-devices/<name>/rename` `{"to": "desk-3"}` (quick job 132, ⚙ → This Device → Device Name) → `{"ok": true, "settings": {...}}`: the settings and the remembered addresses move to the new name (where the new name has settings already, its own values stay), and every window of the device gets `renamed`. `400`: not a name.

### Diagnostics (quick job 135)
`GET /api/diagnostics` → `{"devices": [{"id": "so101-white", "name": "so101-white", "kind": "arm", "connected": true, "what": "", "panel": {...}}]}`: every device (the brain's arms, the Raspbot, then the live list, the ones off now too with `last_seen`), connected first. `panel` fits the kind: an arm `{"model", "fake", "connected", "problem", "frozen", "health": "ok" | "no_answer" | "waiting" | "none", "read_s_ago", "motors": [{"joint", "position_deg", "temp_c", "load_pct", "volts", "errors": ["temperature", "overload"], "state": "ok" | "warn" | "bad"}]}` (`errors`: the Feetech status register's bits); the Raspbot `{"fake", "connected", "address", "round_trip_ms", "message", "pi": {...}, "distance_mm", "moving", "control", "camera", "speed"}`; a camera `{"open": true, "fps", "sent_fps", "width", "height", "error"}` (only while open); a screen `{"address", "here", "windows": [{"label", "width", "height", "stage", "showing"}]}`. Only reads. The page `/diagnostics?show=<words>` shows one device.

### The Command Center (quick job 134)
The page `/command-center` (`src/lab_os/hub/command_center.py`, `src/lab_os/hub/web/command-center.js`). It reads `GET /api/hub-devices` and `GET /api/live-devices` every 1.5 s, and its Pages list from `GET /api/hub` → `views` (quick job 148), and changes the real devices with `POST /api/hub-devices/open` (`"from": "the Command Center"`), `/close`, `/start` (quick job 139) and `/<name>/settings`. Its own endpoints answer only to the brain's own computer (else `403 {"ok": false, "message"}`), and so does the page:
- `GET /api/command-center` → `{"layout": {"places": {"d:desk": [x, y]}, "hidden": ["l:raspbot1"], "groups": {"s:desk#2": "d:pi03"}}, "drive_from": {"192.168.8.180": "all", "192.168.8.50": ["raspbot1"]}, "robots": ["so101-white", "raspbot1"], "start_off": ["192.168.8.60"]}` (`start_off`: the addresses that may not start lab-os from their own start screen, issue #531). Item keys: `d:<device name>` (a device with the hub open), `l:<live device id>` (a device of the live list), `s:<device name>#<n>` (a screen: the device's window n, left to right). `groups`: a screen grouped under another device (or under itself: on its own). `drive_from`: the addresses that may drive a real arm now.
- `POST /api/command-center/layout` `{"places", "hidden", "groups"}` → `{"ok": true, "layout"}`: the workspace's layout, kept in the place's `local/command-center.yaml`. It changes no device.
- The opening (quick job 140) plays its sounds through the hub when it is in the hub's module frame: the page sends `postMessage({"type": "lab-os-sfx", "name": "lock", "arg": 1})` to the hub, which plays its own sound of that name (`tick`, `sweep`, `lock`, `shock`, `decode`, `title`, `land`) only for its module frame. On its own screen the page plays them itself.
- `GET /api/command-center/activity` → `{"events": [{"t": 1764140000.0, "text": "pi7 opened Arm Control (from desk)", "kind": "page"}]}`: the activity list (quick job 149), newest first, at most 50. `kind`: `device` (connected or disconnected), `page` (a screen opened the hub or a page, went back to the hub, or closed the hub), `stop`. Kept in the brain's memory only (the last 100). `GET /api/activity` (quick job 173, for the Phone Remote): the same list from any computer, read only, the newest 20, an address in a line replaced by "Unnamed device".
- `POST /api/command-center/drive` `{"addresses": ["192.168.8.50"], "robot": "raspbot1", "allowed": true}` → `{"ok": true, "drive_from": {...}}`: those devices may (or may not) drive this robot (`"robot"` `"all"`, or left out: every robot, also one that is added later; issue #777). `drive_from`: each address → `"all"` or the robots' names; `robots`: the robots to choose from. The change is valid at once and after a restart (`drive_from` in the place's `local/place.yaml`; a name there that stands for the address goes too). The open Arm Control, Raspbot Control and ROS 2 Control pages of those devices follow it at once (issue #624): their status has the new `may_drive`. A page that drove loses control, and its robot holds still. After the permission comes back, it must let go of its input (`release`, the grip or the key) before it drives again. The AI programs, AI tasks and questions with moves that those devices started end too (issue #653): their results are `stopped`, with the reason.
- `POST /api/command-center/start` `{"addresses": ["192.168.8.60"], "allowed": false}` → `{"ok": true, "start_off": [...]}` (issue #531): those devices may (or may not) start lab-os from their own start screen, at once and after a restart (`start_off` in the place's `local/place.yaml`). Their hub pages get `may_start`.
- `POST /api/command-center/lock` `{"devices": ["pi-touch"], "mode": "unlocked" | "visitor" | "full"}` → `{"ok": true, "locked": ["Pi touchscreen"], "message": "Pi touchscreen: Visitor Lock."}` (issue #782): the screen lock of those devices (their `name` in `GET /api/hub-devices`), kept in the place's `local/screen-locks.yaml`. Only from the brain's own computer (`403` otherwise). The brain's own computer has no screen lock: it is left out, and `message` says so (`400` when nothing changed). In `GET /api/hub-devices`, each device has `lock`: `{"mode", "title"}` or `null`.
- `GET /api/screen-lock?path=/cameras` → `{"lock": {"mode", "id", "title"} | null, "back": "/"}` (issue #782, any computer): the lock of the device that asks, for a page with no `/ws/hub-device`. `back`: where to go when `path` is not its activity (`""`: stay). A `GET` of another page's address from a locked device is redirected there (`302`).
- **The lock** (issue #785, `src/lab_os/hub/center_lock.py`): with a PIN set, every address that starts with `/api/command-center` answers `403 {"ok": false, "locked": true, "message"}` without the unlock, except the two `unlock` ones. The unlock is a random key in an `HttpOnly` cookie; the brain keeps the valid keys in memory. `GET /command-center` then gives the unlock view. No answer has a PIN, a card's number or a hash.
  - `POST /api/command-center/unlock` `{"pin": "…"}` or `{"card": "…"}` → `{"ok": true}` with the cookie, or `403 {"ok": false, "message": "Wrong PIN.", "left": 0}`. `left`: seconds to wait before the next try.
  - `POST /api/command-center/unlock/wait` `{"id", "on"}`: the unlock view asks every second. `on`: it waits for a card now (3.5 s without a question ends that). → `{"open": true}` (with the cookie when a card opened it), or `{"open": false, "said", "left", "card": {"ready", "keys"}}`. `said`: what the last card did. `ready`: the brain or another computer reads a card. `keys`: the page itself takes the keys, so it needs the focus.
  - `GET /api/command-center/access` → `{"pin": true, "lock_after": 0, "cards": [{"id", "name", "opens"}], "readers": ["192.168.8.60"], "plain": {"192.168.8.60": "https://192.168.8.130:8443/?device=win-76359"}}`. `readers`: the addresses whose card reader may open the Command Center. `plain`: the devices that show the hub over http, with their secure address (`""`: the brain has none). The next ones answer with the same fields:
  - `POST …/access/pin` `{"pin": "1234"}` (4 to 8 digits; `""` removes it), `…/access/lock-after` `{"minutes": 0 | 5 | 10 | 30 | 60}`, `…/access/card` `{"id", "name"?, "opens"?, "remove"?}`, `…/access/reader` `{"addresses", "allowed"}`.
  - `POST …/access/add` `{"id"}` every second while Add a Card waits → `{"ok", "swiped", "message"}`; with `"card"`: the keys that the window took; with `"name"` and `"opens"`: put the swiped card in the list; `"on": false`: cancel.
  - `POST …/access/input` (a person uses the page: Lock After counts from now), `POST …/access/lock-now`.

## The Raspbot Control page (quick job 72)
`WS /ws/raspbot` serves **Raspbot** at `/raspbot`. **Raspbot Monitor** at `/monitor/raspbot` uses `WS /ws/raspbot?role=monitor`. It receives the same status with `may_drive: false`. A page on this connection drives nothing. `GET /api/raspbot/camera.mjpg` sends the camera's newest picture as MJPEG (`multipart/x-mixed-replace; boundary=frame`). The brain keeps one connection to the camera for every page, recording and the labels; a slow page skips pictures. Page → brain: With more than one Raspbot (issue #781), `?robot=raspbot2` in the address of the page, the WebSocket and the camera says which one. Without it: the first one that is connected, else the first in `devices.yaml`. For a name that is not there, the WebSocket sends `{"type": "no_robot", "message": "There is no robot called …", "robots": […]}` and closes, and the camera answers `404`. The status has `robots`: `[{"name": "raspbot1", "connected": true}, …]`, for the page's Robot list.
- `{"type": "drive", "dir": "<direction>"}`: sent every 100 ms while a button is held. The first page that drives has control. `forward`, `back`, `strafe-left`, `strafe-right`, `forward-left`, `forward-right`, `back-left` and `back-right` move the car. `left` and `right` turn it in place.
- `{"type": "set_speed", "speed": 0.3}`: the Speed slider, 0 (none) … 1 (the program's cap), at most the car's limit; one speed for every page and the AI. Only a page that may drive; it needs no control of the car. Once the AI has driven, the value is the AI's limit too (`person_limit`), until the next `set_speed` or a new AI task (issue #665).
- Max Speed is not on this WebSocket: `POST /api/speed/<name>` (above).
- `{"type": "release"}`: every button let go; the car stops and control is free.
- STOP and Resume are not on this WebSocket: every page sends them on `/ws` (`stop` and `resume`, above). While the car is stopped, `drive` and `look` get an `error` that names the Resume. Every page that held a button or a stick, also one whose `drive` was refused, must send `release` before it drives (issue #647). A look stick was let go when it sent nothing for 0.5 s.
- `{"type": "drive", "dir": "stick", "stick": [forward, sideways, turn]}`: held stick input (each axis −1 … 1). Positive values drive forward, move right or turn right. `[forward, turn]` also works and sets sideways to zero.
- `{"type": "look", "pan": 20.0, "tilt": -5.0}`: turn the camera, degrees from its centre (pan + = left, tilt + = up), at most 90. With optional `"relative": true`, add these degrees to the last camera target and keep the servo limits. It never takes control. The brain refuses it while another page has control, or while the car is stopped. While Robots May Move is off, `drive` and `look` get the `error` "Robots May Move is off (Settings → Robots)." (issue #624).
- `{"type": "picture"}`, `{"type": "record", "on": true | false}`: save a picture or start / end a recording on the brain's computer (`recordings/raspbot/`). Answer: `{"type": "saved", "what": "picture" | "recording", "on": …, "path": "<the file>"}`, or an `error` without a camera. A recording also ends when the page that started it closes. The end's `path` is an `.mp4` (an `.mjpeg` without ffmpeg); a recording without pictures is deleted and the answer is an `error` (quick job 122).
- `{"type": "program", "action": "start-yahboom" | "stop-yahboom" | "start-lab" | "stop-lab" | "deploy"}`: start or stop a program on the Raspbot (issue #583; `lab_os.plugins.raspbot.programs`, over ssh). Only a page on the brain's own computer (issue #626). The brain stops the car first. Start stops the other program first; `deploy` copies the brain's program and starts it. Answer: `{"type": "programs", "message": "Stopped the Yahboom program. Started the lab-os program."}` (or why not: another computer, busy, or no answer).
- `{"type": "calibrate"}`: start the calibration (issue #657), only from a page that may drive. With `"only": "straight"`: only the straight drive (issue #705; its `parts` are 3). It is refused without a full calibration. Refused: `{"type": "calibration", "message": "<why>"}`. While it runs, `control` is `other` for every page, and each `drive` and `look` is refused. `stop` from any page ends it. So does the end of the page that started it, or May drive taken away from it.
- `{"type": "labels", "on": true | false}`: labels on what the camera sees (quick job 128; the Raspbot Control page and the VR Raspbot; also from a page that only watches). The brain's detector (`lab_os.object_labels`, the words in `config/labels.yaml`) runs while a page has them on. Answer, for each detected picture (about 6 a second): `{"type": "labels", "state": "loading" | "ready" | "failed", "found": [{"name": "cup", "score": 0.82, "box": {"x": 0.4, "y": 0.3, "w": 0.1, "h": 0.2}}], "why": "<the reason: no model, no camera>"}`. The box is in fractions of the picture, from its top left. The page puts the ultrasonic distance on the object in front itself (`/web/object-labels.js`).

Brain → page, every 0.2 s, and at once when the wheel speeds (issue #460), the speed or its limit change: `{"type": "raspbot_status", "name": "raspbot1", "fake": false, "connected": true, "moving": "" | "<dir>", "control": "free" | "you" | "other", "camera": true, "speed": 0.5, "speeds": [<the state in `/api/speed`>], "person_limit": null | 0.1 (the AI's limit that a person set with the slider), "pan_deg": 20.0, "tilt_deg": -5.0, "wheel_speeds": [0.5, -0.5, -0.5, 0.5], "distance_mm": 325 | null (the last reading, up to 1.5 s old), "obstacle_stop_mm": 200 | null, "may_drive": true, "message": "<why not connected>", "address": "<a view-only page's address>", "recording": "<file name>" | "", "recording_seconds": 0 | null, "folder": "<where pictures go>", "programs": {"runs": "yahboom" | "lab" | "both" | "none" | "" (not known), "busy": false, "message": "<why not known: no answer>"}, "may_program": true}`. `calibration` (issue #657): `{"running": false, "step": "Turns" | "", "part": 3, "parts": 10, "message": "<how the last one ended>", "date": "2026-12-08 10:00" | "" (none), "lines": ["Turn 90° left: 88° to 93°", …], "above": "<Max Speed is above the measured speeds>" | ""}`. `may_program`: this page may use the program buttons (the brain's own computer). `programs.runs` is checked every 5 s while a Raspbot Control page is open. `recording_seconds` is the number of whole seconds since the recording started, or `null` when idle. A refused `drive` gets `{"type": "error", "message": "Another page has control."}`. The brain stops the car when a driver's input stops for 0.3 s.

`pan_deg` and `tilt_deg` give the last camera target in degrees from the centre, after the servo limits. Positive pan turns left. Positive tilt points up. Both start at zero and keep their values when the wheels stop.

`wheel_speeds` gives the last drive command as four signed fractions of the motor speed cap after the Speed slider. The order is front left, rear left, front right, rear right. All four values are zero when the brain stops the drive, when the Raspbot reports a drive stop, or while the Raspbot is disconnected. The values come from commands.

After the key (below), the program on the Raspbot can advertise on TCP port 8765 `"diagnostics": true` and `"look_limits": [[-90, 90], [-25, 85]]` in its hello. The limits are degrees from the centre for pan and tilt. The current hello includes `"obstacle_stop_mm": 200` and `"mecanum": true`. The brain sends `{"diagnostics": true}` every 0.1 s to the current program, and once per second to older programs. The reply gives `distance_mm` (a number or null) and can give `drive_stop` (an empty string, `obstacle`, `sensor_unavailable` or `input_timeout`). Since quick job 135 it can also give `"pi": {"power": "ok", "input_v": 5.1, "temp_c": 48.3, "wifi_quality": 58, "wifi_dbm": -52}`: the Pi's health, read every 5 s (`power`: `ok`, `low` = under-voltage now, `was_low` = since the start, `?`). The brain times each question and its answer (the Diagnostics page's round trip). Only drive commands refresh the motor watchdog.

### The Wake Word page (quick job 99, `hub/wake_clips.py`)
Only from the brain's computer (else `403`). `{word}` is a key of `PHRASES` in `ai/wake.py` (else `404`).
- `GET /api/wake-word` → `{"active": "hey_jarvis", "here": true, "need_word": 8, "need_other_s": 20, "words": [{"id", "phrase", "word_clips", "other_s", "trained": null | {training result}}]}`.
- `POST /api/wake-word/{word}/clip?kind=word|other`, the body raw 16-bit 16 kHz mono PCM (0.5 to 4 s for `word`, to 15 s for `other`) → the word's summary plus `"score"` (the word model's best score in the clip).
- `POST /api/wake-word/{word}/train?sensitivity=9` → `{"ok", "tries", "word_before", "word_now", "other_s", "other_before", "other_now", "checked_other", "sensitivity", "at", "summary"}` (the counts are held-out checks), or `400` with `"message"` when there are too few clips.
- `POST /api/wake-word/{word}/clear` → the clips and the verifier are deleted; the summary.

`GET /api/raspbot/camera.mjpg`: the Raspbot's camera (`multipart/x-mixed-replace` JPEGs), relayed from the Raspbot's port 8766; `404` without a camera. The brain sends its key to that port in the header `Authorization: Bearer <key>`; without a right key, the Raspbot answers `401`.

**The key (issue #630):** the first line on TCP port 8765 is always `{"key": "<key>"}`. The program looks for the key in `~/.config/lab-os/raspbot-keys` on the Raspbot (one line for each device: `<name> <key>`; `lab-os raspbot deploy` writes the line `brain`). A right key gets the hello, with `"key": true`. A wrong key, another first line, or no line for 5 s gets `{"refused": "key"}`, and the connection closes; the brain's own connection is not touched. When the brain gets `refused`, or a hello without `"key": true` (a program from before the key), it does not drive, and the status `message` is "Deploy the Raspbot program again." How to add another device's key: the text at the top of `robots/raspbot/lab_os_raspbot.py`.

Brain → the program on the Raspbot (`robots/raspbot/lab_os_raspbot.py`, TCP port 8765), one JSON line each: `{"drive": [front_left, rear_left, front_right, rear_right]}` (motor IDs 0–3, each −1.0 … 1.0 of the speed cap), `{"stop": true}`, or `{"look": [pan, tilt]}` (the camera's servos, degrees from their centre; the program keeps each servo's limits and leaves the wheels as they are). `{"drive": [left, right]}` still works and applies each value to both wheels on that side. The brain uses this form if the hello omits `"mecanum": true`. It refuses sideways and diagonal commands until the current program is deployed. The program answers once, after the key: `{"hello": "<hostname>", "key": true, "camera_port": 8766 | 0}`. It stops the motors after 0.5 s without a command, when the connection drops, and for a line it does not understand. A new connection with a right key replaces the old one. The current program stops any movement with a forward component at the ultrasonic threshold, including forward diagonals. An AI drive adds `"require_clear": true`. It also stops forward motion if the sensor gives no reading. After the car stops an AI drive for either reason or a timeout, a stop command clears that drive before the next one starts.

## The ROS 2 Control page (issue #478)
`WS /ws/ros2` serves **ROS 2 Control** at `/ros2` (`lab_os.plugins.ros2.page`). `?robot=<name>`, `robots` in the status and `no_robot` are as for the Raspbot, also for `/api/ros2/status` and `/api/ros2/camera.mjpg`. Page → brain:
- `{"type": "drive", "dir": "forward" | "back" | "left" | "right"}`: sent every 100 ms while a button is held. The first page that drives has control. `left` and `right` turn on the spot. The first drive after a connection starts the stop check; the answer is then `{"type": "error", "message": "Checking that <name> stops when the commands stop…"}`. While Robots May Move is off, the answer is the `error` "Robots May Move is off (Settings → Robots).", with no stop check (issue #624).
- `{"type": "set_speed", "speed": 0.3}`: the Speed slider, 0 … 1 of the top speeds (`max_linear`, `max_angular`), at most the robot's limit. Only a page that may drive.
- `{"type": "release"}`: every button let go; the brain sends a zero velocity and control is free. It also cancels a stop check that this page started, and so does closing the page (issue #629). The next `drive` starts a new check.
- STOP and Resume are not on this WebSocket: every page sends them on `/ws` (`stop` and `resume`, above). STOP sends a zero velocity at once and cancels the stop check. Every page that held a button, also one whose `drive` was refused, must send `release` before it drives or starts the check (issue #647).

Brain → page, every 0.2 s: `{"type": "ros2_status", "name": "raspbot1-ros", "fake": false, "connected": true, "address": "ws://192.168.8.175:9090", "moving": "" | "<dir>", "control": "free" | "you" | "other", "speed": 0.5, "speeds": [<the state in `/api/speed`>], "camera": true, "distance_mm": 800 | null, "battery_v": 7.9 | null, "stop_check": "not_yet" | "checking" | "ok" | "failed", "urdf": "/models/…urdf" | "", "may_drive": true, "message": "<why not connected, or why it may not drive>", "page_address": "<a view-only page's address>"}`. A refused `drive` gets `{"type": "error", "message": …}`. `GET /api/ros2/status` gives the same status once. `GET /api/ros2/camera.mjpg` sends the camera topic's pictures as MJPEG; `404` without a camera topic or a connection.

Brain → rosbridge (`lab_os.plugins.ros2.rosbridge`, the [rosbridge protocol](https://github.com/RobotWebTools/rosbridge_suite/blob/ros2/ROSBRIDGE_PROTOCOL.md)): `advertise` of the drive topic as `geometry_msgs/msg/Twist`, `subscribe` (with `throttle_rate` and `queue_length: 1`) to the camera, range, battery and odometry topics, and `publish` of a `Twist` with `linear.x` and `angular.z` for each drive command, STOP and the freeze.

## Recording files (`.jsonl`)
One line per received message: `{"dt": <seconds since recording start>, "msg": <message>}`. Written by `lab-os-teleop serve --record`, read by `lab-os-teleop replay`.
