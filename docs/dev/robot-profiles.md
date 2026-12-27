# Robot profiles: how to add a robot

Since issue #565 (2026-12-04). A robot profile says what one kind of robot is and what it can do. The AI tools read the profile. The shared code (`src/lab_os/tools/robot.py` with `robot_rules.py`, `robot_pick.py` and `robot_pictures.py`, `src/lab_os/plugins/raspbot/tools.py`, `src/lab_os/tools/pose_view.py`) names no robot. A new robot is a driver plus a profile.

## Where the profiles are

One YAML file for each kind of robot, in `config/robots/`:

| File | Robot | Drivers' `model` |
|---|---|---|
| `so101.yaml` | SO-101 arm | `so101` (`lab_os.plugins.so101.driver`, and the fake arm by default) |
| `xarm.yaml` | xArm 1S arm | `xarm1s` (`lab_os.plugins.xarm.driver`) |
| `raspbot.yaml` | Raspbot car | `raspbot` (`lab_os.plugins.raspbot.driver`) |
| `ros2.yaml` | A robot with a ROS 2 driver | `ros2` (`lab_os.plugins.ros2.driver`, issue #478) |
| `fake.yaml` | A bare software robot: joints and a gripper only | `fake` |

A place can add a file or replace one in its own `robots/` folder (`docs/dev/places.md`). A file with the same name replaces the repository's file. `lab_os.robots.profiles` loads them. `profile_for(model)` gives the profile for a driver's `model`. A model with no profile gets a bare profile with the skills `move_joints` and `go_to_pose`, and the brain logs a warning.

## What a profile holds

| Field | What it is |
|---|---|
| `title` | The robot's name for people and the AI ("SO-101 arm"). |
| `kind` | `arm` or `car` (more kinds can come). |
| `models` | The drivers' `model` values that this profile is for. |
| `joints` | The joints, with the shared names (`AGENTS.md` → "Shared joint names"). The limits come from the driver, which reads its calibration. |
| `kinematics` | `{urdf, tip, roll_sign, pivot}`: forward and inverse kinematics from a URDF whose joints have the shared names. Or `{class: module:Class}`: a class that is written by hand (the xArm's `lab_os.kinematics:XArmKinematics`). No `kinematics`: joint moves only. |
| `urdf` | The 3D model. `pose_view` draws it when the robot has the `pose_view` skill. |
| `follow_deg_per_s` | Arm Control's follow speed at 100 %, °/s for a joint: the 1:1 mode, and the relative mode where 1:1 is available (issue #776). Left out: the robot has no 1:1 mode. |
| `reach_cm` | Where the gripper point reaches on the table, `[near, far]` cm from the base axis. The AI reads it in `arm_status`. The IK decides each move. |
| `cameras` | Camera roles. The robot's cameras are the devices called `<robot>-cam-<role>` in `config/devices.yaml` (`so101-white-cam-stand`). `arm_status` lists the ones that exist. |
| `allowances` | `short_cm` and `short_deg`: how far from the target a move may end and still say "arrived". `short_deg` allows for a joint's steady sag. |
| `trim` | The one small correction after a move that ends off target (issue #693): `over_cm`, `gain`, `max_deg`, `max_off_cm`, `max_load_pct`. No `trim`: no correction. It needs a driver that reads the load (`read_health`). |
| `gripper` | The gripper, if the robot has one, and the numbers `pick_at` and `place_at` use: `open_dir` and `jaw_side_cm` (a gripper point on a fixed jaw), `jaw_depth_cm`, `empty_close_pct`, `pick_above_cm`, `pick_height_cm`, `pick_off_cm`, `pick_angles_deg`, `place_open_pct`, `place_high_cm`. `config/robots/so101.yaml` explains each number. |
| `skills` | What the robot can do. Arms: `move_joints`, `gripper`, `go_to_pose`, `move_to`, `pick_at`, `place_at`, `pose_view`. Cars: `drive`, `turn`, `look`, `approach`, `camera`. |

The loader checks the skills. `move_to` needs `kinematics`. `pick_at` and `place_at` need `kinematics`, `gripper` and the skills `move_to` and `gripper`. `pose_view` needs `kinematics` and `urdf`. A file with an unknown field or a missing section stops the brain with a sentence that names the file.

## What the tools do with it

- `arm_status` adds `robot`, `robot_title`, `skills`, `reach_cm` and `cameras` to its answer. Every older key stays.
- `raspbot_status` adds `robot`, `robot_title` and `skills`.
- A move or draw tool that the robot has no skill for is refused before anything moves: "fake-arm (Software robot) has no move_to skill; its skills are move_joints, gripper, go_to_pose. Nothing moved."
- `run_program` (issue #566) offers a program only the functions of the skills that a connected robot has (`move_to`, `pick_at`, `drive`, `approach`, …), so a program runs on each robot with the same skills. A function goes to the robot named by `arm=` or `robot=`, else to the only connected robot with that skill. When more than one connected robot has it, the program ends and lists their names (issue #752). In an AI task, a move goes only to the task's robot. A robot is known by its name in `config/devices.yaml`, not by its model. A new robot joins programs with a tools object that has `name`, `profile`, `connected` and `call(tool, **args)` (`lab_os.tools.program.ProgramRobot`; the Raspbot's is `RaspbotTools`).
- The Raspbot turns by degrees and drives by centimetres (issue #657): in a program, `turn(direction, degrees)`, `drive(direction, cm=20)` and `look(direction, degrees)`. A ROS 2 robot still drives for a time: `drive(direction, seconds=0.5)`, also for a turn. The time of the Raspbot's moves is gone: one tool does one thing.
- An AI task (issue #567, AI Control's Task panel) works on any robot whose tools object also has `ai_tools()` (the MCP tools of its skills) and `robot_arg` (the tools' argument that names it, or `None`). `look_now()` (optional) gives the tool calls for a new picture, for an AI that takes over in the middle of a task (issue #711). The model gets only those tools, `run_program` and `finish`, and the profile's skills; a task that needs another skill ends with "Can't do it". It may also have `start_task()` (the brain calls it before a task's first model request). A robot that drives around sets `roams` (issue #658): its task has no limit of 40 steps, its failed steps count only in a row, and the model ends an open goal as done shortly before the time limit. It then also has `stuck()` (why it cannot go on, or ""), `task_note()` (its path in words, sent to the model after each step) and `not_failures` (results that are not failed steps, such as `obstacle`). A tool that gives a camera picture returns a `Shot` (`lab_os/tools/shots.py`, issue #674): the picture, the camera's name and, if the robot knows it, where the camera looked. The task's model gets these in the picture's label.
- `find_object(label)` (issue #568) uses the profile's `cameras`: since issue #692 all of an arm's cameras at the same time (`lab_os.tools.find_object.find`; `search_for_object` for an arm with `move_to` and a `wrist` camera), the Raspbot's own camera (`raspbot_find_object`, with the `camera` skill). A camera with a table map gives cm on the table; any other camera gives places in the picture only (the Raspbot's also the direction from the car's front, `from_front`). A new robot gets it with a `find_object(label, camera)` in its tools object (`lab_os.tools.find_object.look` does the work).
- The before and after pictures of a move come from the profile's `cameras` (the devices called `<robot>-cam-<role>`; the Raspbot: its own camera).
- Every tool name and every answer that worked before stays the same.
- Every move still goes through the same safety layer: STOP, the soft limits, the floor, the speed limits, one controller at a time. A profile cannot switch any of them off.

## Add a robot

1. Write the driver in its plug-in folder, `src/lab_os/plugins/<name>/` (`docs/dev/add-a-robot.md`). It implements `Arm` (`src/lab_os/robots/base.py`) with the shared joint names, and gives a new `model`. Make it work on a fake first (`AGENTS.md` → "Fake robot first").
2. Copy `config/robots/fake.yaml` to `config/robots/<name>.yaml`. Set `title` and `models`.
3. If the robot has a URDF with the shared joint names, add `kinematics` (`urdf`, `tip`) and `urdf`. Then add `move_to` and `pose_view` to `skills`.
4. If the robot has a gripper, set the `gripper` numbers. Add `pick_at` to `skills` after the numbers are checked on the fake arm.
5. Add its named poses to `config/poses.yaml` under its `model`.
6. Add the device to `config/devices.yaml`.
7. Run `uv run pytest tests/test_robot_profiles.py`.

No change in the shared code is necessary. `tests/test_robot_profiles.py` → `test_a_new_robot_is_a_profile_file` adds an arm from a file only.

## Choices (issue #565)

- **The profiles are YAML files, not Python.** A new robot then needs no change in the code. A class that is written by hand is named by its import path.
- **The xArm keeps its hand-made kinematics.** `models/xarm/xarm.urdf` has other joint names, signs and zero positions, and no gripper. The hand-made model matches the 3D view (`web/arm/arm-model.js`). So the xArm has no `pose_view` skill.
- **The fake arm takes the profile of the model it plays** (`so101` by default). The `fake` profile is the bare robot: the template for a new robot and the tests' robot with few skills.
- **`place.yaml` keeps the floor and the limits for each call** (a venue can have other ones). They are rules of the room, not of the robot.
