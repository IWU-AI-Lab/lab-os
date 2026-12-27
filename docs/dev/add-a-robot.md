# Add a robot kind

Since issue #477 (2026-12-05). Each kind of robot is a plug-in: one folder in `src/lab_os/plugins/`. The brain turns a plug-in on when `config/devices.yaml` has a device of one of its kinds. The shared code loops over the plug-ins that are on: the hub, All Pages, the Command Center, the System Map, VR, Monitor, Diagnostics, the Cameras page, the AI tools and `lab-os setup`. A kind with no device in `devices.yaml` adds nothing.

The kinds now: `raspbot/` (the Raspbot), `so101/` (the SO-101 arms and leaders), `xarm/` (the xArm 1S), `ros2/` (a robot with a ROS 2 driver, through rosbridge). The sample in `tests/sample_robot/` is the smallest plug-in. `tests/test_plugins.py` checks it.

**Another robot of a kind that is here needs no code:** go to "Another robot of a type that lab-os knows".

## What a plug-in is

The folder's `__init__.py` makes one `RobotPlugin` called `PLUGIN` (`src/lab_os/plugins/base.py`). The description imports nothing heavy. Each hook imports the kind's own modules only when the brain calls it.

| Part | Field | Example |
|---|---|---|
| Its name, its words, its `kind:` values | `name`, `title`, `kinds` | `"raspbot"`, `"Raspbot"`, `("raspbot",)` |
| How its robots stop (needed): it gets the app and the robot's name, or `""` for all of them | `stop` | the Raspbot's STOP; an arm's: `stop_arms(app, ("xarm1s",), robot)` |
| Every robot of its kinds in `devices.yaml` | `connect` | a list with a controller for each Raspbot |
| Its robots that have a STOP (only if `start` returns no tools and `devices.yaml` does not name them) | `robots` | `so101-green`, also while only LeRobot moves it |
| A program that moves its robot past the brain: what runs now, with the warning near STOP, and how a STOP ends it | `programs`, `end_programs` | the SO-101's LeRobot Control, trained policy and LeLab's movements |
| What Speed 100 % means | `top_speeds` | `{"Drive": "0.2 m/s", "Turn": "1 rad/s"}` |
| Its pages | `pages` (`Page`) | Raspbot Control at `/raspbot`, with its icon |
| An arm's Monitor page | `monitor` (`MonitorKind`) | `/monitor/xarm` |
| Its Command Center modules | `modules` | `("raspbot",)` |
| Its 3D model | `models` | `{"raspbot": "/plugins/raspbot/raspbot-model.js"}` |
| Its routes, tasks and AI tools, for all its robots (`Parts.robots`) | `start` | the camera relays and the `raspbot_*` tools |
| Its lines for the AI | `instructions` | how to drive the car |
| Its devices on the live list, its cards | `live`, `diagnostics`, `cameras` | raspbot1, its Diagnostics card, its camera |
| Its setup lines | `setup`, `requirements` | `ssh raspbot1`; `ffmpeg`, `ssh`, `rsync` |
| An arm's driver and its fakes | `make_arm`, `simulated_arm`, `fake_arms`, `fake_arm` | `XArm`; `fake-xarm1` |
| Its commands | `commands` | `lab-os raspbot deploy` |
| Its tag in the terminal log, its line in the startup summary | `logparts.add_part(...)` in its driver (not a field) | the tag `RASPBOT` and the summary's Raspbot line |

The web files are in the folder's `web/`. The brain serves them at `/plugins/<name>/`.

## Steps

1. Make the folder `src/lab_os/plugins/<name>/`.
2. Write the driver and its fake in the folder. Test the fake first (AGENTS.md: fake robot first).
3. Write `__init__.py` with `PLUGIN = RobotPlugin(...)`. Give `name`, `title`, `kinds`, `stop` and `top_speeds`.
4. Add a robot profile in `config/robots/` for the AI tools (`docs/dev/robot-profiles.md`).
5. Add the pages: a `Page` for each. Put a simple page's HTML in `web/` and give its name in `file`.
6. Add the 3D model's script in `web/`. It exports `loadModel(model, { style })` and returns an object with `object` (a three.js object). Put the model files in `models/<name>/`.
   - A page with a VR version: give its `Page` a `vr` (a script in `web/` that exports `VrModule`). The VR hub then has its button, and the headset puts the page in the list that it sends to the brain. So the Command Center and the assistant can open it on the headset with no other change (issue #795). If the window drives the robot, give `VrModule` a `driving` getter: true while a hand drives (example: `plugins/raspbot/web/xr/raspbot.js`).
7. Take every robot of your kind (issue #781). Never use only the first one: a test fails then (`tests/test_many_robots.py`).
   - `connect(registry)` returns a list: a robot for each device (`devices_of`, `lab_os.plugins.base`), connected or not. In the test mode, return a simulated one for each device. Do not wait for a robot here: each one connects in its own task.
   - `start` gets the list in `parts.robots`. It is empty with `--fake`: then make your fake robot. Keep the robots by their names (`app[MINE] = {robot.name: robot}`).
   - The page's address names its robot (`?robot=<name>`). Use `page_robot`, `robot_list` and `no_robot` (`lab_os.plugins.robot_pages`) in its WebSocket, and `robotList` (`/web/robot-list.js`) on the page. With one robot, the page has no list.
   - `live`, `diagnostics`, `cameras`, `simulate` and the startup summary give one item for each robot. A camera's `stream` has `?robot=<name>`.
   - **An arm plug-in** (`live_kind="arm"`) needs none of these. It gives `arm_kinds`, `make_arm` and `simulated_arm`, and lab-os gives it the rest (issue #784): the Right Hand and Left Hand lists, its own loop, STOP, Speed, the AI tools by its name. If the arm has no serial port, give `arm_plugged_in(device)` too: is it there now? It only looks. **`connect()` must never move the arm:** the brain opens each connected arm by itself. For 1:1 in the headset, the 3D model has an object with the name `gripper_frame_link` at the gripper point.
8. Add the AI tools in `start`: `parts.server.tool()` adds a tool. Make one set of tools. Give each tool an argument `robot`, and find the robot with `which_robot` (`lab_os.plugins.base`): it takes the task's robot or the only one, and never picks one of several. Return a list with the tools of each robot, if a program or an AI task may drive them.
9. Add `live` and `diagnostics`, so that the Command Center, the System Map and Diagnostics show the robot.
10. Add a device of the new kind to `config/devices.yaml`.
11. Start the brain with the fake robot: `uv run lab-os serve --fake <name>`. No real arm opens in that brain, except one that `--arm` names.
12. Give the plug-in its tag in the terminal log and its line in the startup summary. Call `logparts.add_part(...)` in its driver with the package's name (`lab_os.plugins.<name>`) and a `summary` (`docs/dev/dev-setup.md` → "The terminal log"). An arm plug-in has the `ARM` tag and the summary's Arms line instead (`src/lab_os/logparts.py`). The test `test_each_plug_in_has_its_log_tag_and_summary_line` in `tests/test_plugins.py` fails when a plug-in has no tag or no summary line.
13. Add a test like `tests/test_plugins.py` → the sample plug-in.

## The sample

`tests/sample_robot/__init__.py` is a fake robot of kind `sample-bot`:

```python
PLUGIN = RobotPlugin(
    name="sample",
    title="Sample",
    kinds=("sample-bot",),
    stop=stop,
    pages=(
        Page("sample", "/sample", "Sample Control", "Drive the sample robot.", file="sample.html"),
    ),
    modules=("sample",),
    models={"sample-bot": "/plugins/sample/model.js"},
    web=Path(__file__).parent / "web",
    connect=connect,
    start=start,
    live=live,
    diagnostics=diagnostics,
)
```

With a `sample-bot` device in the registry, the hub lists Sample Control, the Command Center shows `sample1` with the Sample Control module, and the System Map draws its box.

## Another robot of a type that lab-os knows

Since issue #781. A second, third or tenth robot of a type needs only an entry in `config/devices.yaml`. All of them work at the same time. This part adds `raspbot2`, a second Raspbot, as the example. An arm of a model that lab-os knows: see "Another arm" below.

1. Switch the car on, and connect it to the router's Wi-Fi.
2. On the router's page, find the car in the list of clients. Reserve its address, so that it stays the same. Write the address down.
3. Add the entry to `config/devices.yaml`. The name is the robot's name on each page, and its `ssh` name:

   ```yaml
     raspbot2:
       kind: raspbot
       host: <the reserved address>
       port: 8765
       speed: 0.5
       notes: Yahboom Raspbot v2, the second one. ssh raspbot2.
       ports: []
   ```

4. Run `uv run lab-os setup`. It adds the name `raspbot2` to `~/.ssh/config`. It prints the command for the ssh key (`ssh-copy-id raspbot2`) if the car does not know this computer.
5. Run `uv run lab-os raspbot deploy raspbot2`. It copies lab-os's program and the brain's key to the car, and starts the program. The car does not move. All cars use the one key of the brain.
6. Start the brain again. The startup summary has a line for each Raspbot.
7. Open **Raspbot Control**. Select `raspbot2` in the **Robot** list at the top. The address of the page is then `/raspbot?robot=raspbot2`: you can keep it as a bookmark.
8. Calibrate the car (`docs/guides/raspbot.md` → "Calibrate the car"). Each car has its own calibration. A car without one drives with estimates.
9. Set its **Max Speed** on the page. Set its **AI mode** in AI Control's Task panel. In the Command Center, **May Drive** has a switch for it.

A car that is off is "Not connected". It does not slow the brain or the other cars. For the car's Wi-Fi at its start, see `docs/guides/raspbot.md`.

### Another arm
Since issue #784. Any number of arms of any model can be connected at the same time.

1. Add its entry to `config/devices.yaml`, with its USB serial number (an SO-101 also with its port in `/dev/serial/by-id/`).
2. Add its name to `active_devices` in the venue's file (`config/venues/lab.yaml`).
3. Calibrate it. The files are in `calibration/<name>/`.
4. Plug it in. A brain that runs opens it in a few seconds, with no restart. The arm holds where it is.
5. Open **Arm Control**, and select the arm in the **Right Hand** or **Left Hand** list.

A borrowed arm (`borrowed: true`, the green one) opens only when a person selects it there or gives it to an AI task.

A robot with a ROS 2 driver works in the same way: add another `kind: ros2` entry (the next part). If its `host` is the address of a Raspbot, the two names are one robot: they have one STOP, one Max Speed and one AI mode.

## A robot with a ROS 2 driver

Since issue #478. A robot that has a ROS 2 driver needs no new plug-in. The `ros2` plug-in (`src/lab_os/plugins/ros2/`) talks to `rosbridge_server` on the robot's computer: JSON over a WebSocket. The brain needs no ROS. The robot gets the **ROS 2 Control** page (`/ros2`), the AI tools `ros2_status`, `ros2_camera`, `ros2_drive` and `ros2_stop`, a box on the System Map, a Diagnostics card and its camera on the Cameras page.

### On the robot

1. Start the robot's ROS 2 driver. It must read `geometry_msgs/msg/Twist` on a drive topic (usually `/cmd_vel`).
2. Start rosbridge beside it: `ros2 launch rosbridge_server rosbridge_websocket_launch.xml`. It listens on port 9090.
3. Run `ros2 topic list`. Find the drive topic and the other topics.

Do not install anything on a robot without asking the builder. On raspbot1, Yahboom's ROS 2 driver and lab-os's Raspbot program use the same motor board. Run only one of them: stop the lab-os program first (Raspbot Control → Programs).

### In `config/devices.yaml`

```yaml
  raspbot1-ros:
    kind: ros2
    host: 192.168.8.175   # the robot's computer
    port: 9090            # rosbridge's port
    speed: 0.5            # the Speed slider at start
    ros2:
      cmd_vel: /cmd_vel                  # geometry_msgs/msg/Twist
      camera: /image_raw/compressed      # sensor_msgs/msg/CompressedImage (JPEG); "" = none
      range: /ultrasonic                 # sensor_msgs/msg/Range: the distance ahead
      battery: /battery                  # BatteryState (voltage) or Float32, in volts
      odom: /odom                        # nav_msgs/msg/Odometry: for the stop check
      urdf: models/raspbot/Raspbot-V2.urdf   # the 3D model, a file in models/
      max_linear: 0.2                    # m/s at Speed 100 %
      max_angular: 1.0                   # rad/s at Speed 100 %
      cmd_vel_timeout_s: 0               # see "The stop check"
```

Leave out a topic that the robot does not have. The brain drives every `kind: ros2` device. `lab-os serve --fake ros2` starts a fake rosbridge with recorded messages (`fake.py`, `recorded.json`) for each one, in place of the robot. The test mode does the same.

### The stop check

The shared safety layer stays in charge. STOP sends a zero velocity at once. A page drives only while it sends its button again and again (every 100 ms). The brain sends a zero velocity when that input stops for 0.3 s, and when the page closes.

When the brain or the Wi-Fi stops, nobody sends the zero. So the robot's own driver must stop when the commands stop (a `cmd_vel` timeout). The plug-in checks this before the first drive after each connection:
- **With an `odom` topic:** the plug-in sends a slow pulse for 0.4 s (20 % of the top speed, or the robot's limit if that is lower), then no command. The odometry must show the motion, and then the stop within `cmd_vel_timeout_s` (1 s if it is 0) plus 0.5 s.
- **With no `odom` topic:** `cmd_vel_timeout_s` above 0 tells the plug-in that the lab saw the robot stop by itself. To check, run `ros2 topic pub --times 5 -r 10 /cmd_vel geometry_msgs/msg/Twist "{linear: {x: 0.1}}"` on the robot. The robot must stop within about 1 s after the last message.
- **Neither:** the plug-in does not drive the robot. The page says why.

The check moves the robot, so hold the button until it ends. If you let go, close the page or press STOP, the check ends at once with a zero velocity (issue #629). The next press starts a new check. After STOP, every page that holds a button must let go first (issue #647).

If the robot does not stop, the plug-in refuses to drive it until the next connection. The page's **Stops without commands** fact shows the result.

### What we chose

We looked at `roslibpy`, the rosbridge suite's Python client. It runs a Twisted reactor in its own thread, and that reactor cannot start again after it stops. The brain runs on asyncio. The plug-in uses four rosbridge messages (advertise, publish, subscribe and the incoming publish) on aiohttp, which the brain already has (`rosbridge.py`).

## A plug-in from another package

A package outside this repository can add a kind. Give it an entry point in the group `lab_os.plugins` (its `pyproject.toml`: `[project.entry-points."lab_os.plugins"]`, `mykind = "my_package:PLUGIN"`). Install it in the brain's environment.

## What stays shared

The safety layer stays shared (`AGENTS.md`, `SAFETY.md`): STOP for every robot, the freeze when input stops, one controller at a time, who may drive, the soft limits and the speed limits. A plug-in cannot leave out `stop`. The brain calls each plug-in's `stop` when it ends.

**STOP and Resume** (issue #750): a plug-in has no rules of its own for them. The brain gives each robot a **Stop <robot>** with its Resume (`lab_os.stop_desk`), and one place keeps what is stopped (`lab_os.stops`). Do these three things:
- Derive the robot's controller from `Desk` (`lab_os.plugins.desk`), and give the page and the AI tools the same one. `Desk` then refuses `press` and `look` while a STOP is on, and makes each page let go after it. `stop` returns `False` when the command did not go out: the pages say "STOP not confirmed". A robot without a `Desk` is stopped too, also by Stop AI, because nobody knows who drives it.
- Give each AI tool that moves the robot the annotation `MOVE` (`lab_os.tools.mcp_server`). The brain then refuses it for every AI while a STOP is on. A tool that takes several steps asks `MARKS.ended(name)` between them: a STOP came since the request began.
- On the robot's page, call `stopButton(button, () => [name])` (`/web/stops.js`). It gives the button its words, its Resume and the lines under it. Send no STOP on the page's own WebSocket.

**Speed and Max Speed** (issue #776): with `top_speeds`, the robot gets its Speed, its own Max Speed, the limit of the Master Max Speed, the AI tool `set_max_speed`, the box in AI Control's Task panel and `/api/speed/<name>`. Write no code for them. Do these two things:
- Drive at `speed` × the top speed. `Desk` has `speed` (0 … the limit), `set_speed` and `limit`. It takes the limit's changes itself. For a robot with no `Desk`, read `app[SPEED_DESK].robot(name).speed` (`lab_os.teleop.server`) for each command. A move that the driver makes by itself obeys `limit` too.
- On the robot's page, use `speedSlider` and `maxSpeedBoxes` (`/web/speed.js`). Give them the robot's state from `/api/speed/<name>`, or put it in the page's status as `speeds` (example: `plugins/ros2/page.py`).

**Who may drive, and the AI mode** (issue #777): a plug-in has no rules of its own for them (`lab_os.permissions`).
- A desk from `Desk` refuses each move from a screen that may not drive the robot, and each move of an AI that the AI mode does not permit. It also holds still when a person takes the robot away from the screen that drives it, or makes the robot Read-only during an AI's move. Give the desk `hold(page)` (hold still and free the control); without it, the brain calls `stop`.
- A tool with `annotations=MOVE` waits for the person's question in Ask, and is refused in Read-only. A tool that moves the robot only sometimes calls `await parts.server.permit(tool, args, robot)` itself.
- An AI's long move asks `PERMISSIONS.why_ended(robot)` in its loop, and ends with that sentence (example: `plugins/ros2/tools.py`).
- The page shows `robot_may_drive(request, robot, fake)` (`lab_os.teleop.server`) as its `may_drive`, and checks `MOTION_ALLOWED` for each message.
- The page calls `add_robot_page(request, ws, check)` when it connects and `remove_robot_page(app, ws)` when it closes (`lab_os.teleop.server`). The brain runs the check when May Drive changes: use it for the page's own parts, such as a recording (example: `plugins/raspbot/page.py`). The brain also knows from this which device drives the robot, and opens no other page on a headset that drives it (issue #795; the robot needs a `Desk`).

The arms drive through the shared teleop loop (`lab_os.teleop`), the shared arm tools (`lab_os.tools.robot`) and the shared kinematics (`lab_os.kinematics`). The shared fake arm (`--arm fake`, `lab_os.robots.simulated.SimulatedArm`) is a software SO-101 whose servos are late and hang low, like real ones (issue #779). Give your arm plug-in's `simulated_arm` and `fake_arms` a `SimulatedArm` too. `lab_os.robots.fake.FakeArm` arrives at once: use it in tests. It is a device of kind `fake` in `devices.yaml`, not a plug-in.

## What we chose (prior work)

We looked at Home Assistant's integrations (a folder with a `manifest.json` each), Viam's modules (a separate program for each) and Python entry points. lab-os uses a folder for each kind, as Home Assistant does. The description is Python (a `RobotPlugin`), not JSON, because the hooks are Python functions. Plug-ins from other packages use Python entry points. Viam's separate programs are too much for a lab with three kinds.
