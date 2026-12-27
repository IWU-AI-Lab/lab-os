# The motion executor

An AI's arm move can change its target while the arm moves (issue #779). **The simulated arm only.** A real arm's moves work as before.

The code: `src/lab_os/teleop/executor.py` (the executor), `src/lab_os/robots/simulated.py` (the simulated arm), `src/lab_os/teleop/loop.py` (`start_goal`, `brake`) and `src/lab_os/tools/robot.py` (the AI's tools).

## See it
```bash
uv run python scripts/motion_executor_experiment.py --show
```
This starts a brain in the test mode with one simulated arm, and changes the arm's target during its moves. Open `http://localhost:8090/monitor/so101` (the SO-101 Monitor) and look at the arm. The terminal shows each new target and each result. Press Ctrl+C to end it. It opens no real device.

## How it works
- **One goal at a time:** joints, or the points of the straight line to a gripper point. A new goal replaces the old one at the next step.
- **100 steps a second, in its own thread.** The thread lives only while there is a goal. The pages get the newest command from the brain's loop.
- **Ruckig** (MIT) plans the brake and the way along the curve. The speed, the acceleration (300°/s²) and the jerk (3,000°/s³) stay under their limits. Never use its intermediate waypoints: the free version sends them to a cloud service.
- **A new target:** each joint brakes, and at the same time the arm starts on a new curve from the point where that brake would end. The two are added. Each has half of the limits, so the sum keeps them.
- **The gripper stays on the line of `move_to`:** the points of the line become one smooth curve. In 25 moves from rest, the commands were at most 0.1 cm off the line.
- **A brake** (`TeleopLoop.brake()`) ends a goal with a smooth stop, and the arm holds. No tool and no page uses it yet.
- **A computer with no Ruckig package** (for example a Raspberry Pi): the brain starts, and the simulated arm uses the old way.

| The AI's call during a move | What happens |
|---|---|
| `move_joints`, `move_to`, `go_to_pose` or `gripper` of the same AI | It replaces the target. The earlier call returns `replaced` at once |
| One of these, below the floor or out of reach | Refused with the reason. The arm goes on to its last target |
| `pick_at`, `place_at` or `search_for_object` | Refused, as before |
| A move of another AI | Refused, as before |

"The same AI" is one MCP session, one AI task, one program, or the brain's own assistant. A `pick_at` whose step was replaced ends too: it does not take the arm back.

## The rules on each step
- **STOP** never goes through the smooth plan. The brain's loop drops the goal and freezes the arm. The thread also looks at each STOP before each step, so it stops while the loop is busy.
- **The speed** is the arm's Speed at that moment. **When Speed goes down during a move, the arm slows down smoothly to the new limit.** For that short time it is above the new limit. The jerk limit makes this necessary.
- **The soft limits:** the goal is clipped, and each command is clamped.
- **The floor:** the whole planned path is checked before a goal is taken. A second check looks at each command, and freezes the arm when the command would be below the floor.
- **A real arm:** `Executor` accepts only a `SimulatedArm`. There is no setting for it.

## The simulated arm
The test mode and `--arm fake` use it. Its numbers are **estimates**, all at the top of `robots/simulated.py`: a delay of 45 ms, an acceleration limit of 2,210°/s², a top speed of 270°/s, and a sag of 2° at the shoulder and the elbow. The tests that need an arm that arrives at once use `FakeArm`.

## The experiment
```bash
uv run python scripts/motion_executor_experiment.py
```
It takes about 25 minutes. The results of 2026-12-27, on a MacBook Pro (Apple M3 Pro, macOS 27.2.1, Python 3.12.11, Ruckig 0.19.4), at 30°/s, with no open pages. Other programs ran on the Mac at the same time. **Two values fail, by a little.**

| Measure | Must be | Executor | Result | Old way |
|---|---|---|---|---|
| Commands outside a soft limit, below the floor, or above the speed limit (87,630 commands: 1,000 new targets and 200 brakes) | 0 | 0 | Pass | Not counted |
| New target → its first changed command, 99 % | 20 ms or less | **21.6 ms** (median 8.6, longest 44.1) | **Fail** | 4.4 s (median 2.0 s): it waits for the end of the move before |
| Between two steps, 99 % | 12 ms or less | **12.3 ms** (median 10.1, longest 78.4) | **Fail** | 22.5 ms (median 21.4) |
| Jerk | 3,000°/s³ or less, also at a new target | 3,000°/s³ | Pass | About 67,600°/s³ |
| STOP → the freeze | One step (10 ms) or less | 9.8 ms at most, no command after it (200 STOPs) | Pass | Not measured |

More results:
- A brake from 30°/s: median 0.2 s, longest 0.6 s. The furthest joint turned 3.0° (median), 3.6° at most.
- The speed limit goes from 30 to 12°/s during a move: the arm is above the new limit for 0.17 s (median), 0.21 s at most.
- The time to the new target starts at the AI's call. It has the plan of the whole path, then the wait for the next step (0 to 10 ms).
- In the parts with STOPs and with a lower speed limit, the second floor check froze the arm one time. The likely reason (not proved): the path after a brake or a new speed limit is not exactly the path that was checked before. The arm did not go below the floor.
- The brain's loop was late by up to 1.8 s in this run. The cause is not known. The experiment did not run on the lab desktop, or beside the brain's other work (cameras, voice). `--pages 16` adds the work of 16 open pages. It is not measured.

## What `so101-white` needs in the next job
1. **The thread must own the USB port.** Today the loop reads and writes the servos. With two threads, each read, write and STOP needs one lock or one owner. A lost answer holds the port for about 50 ms: STOP must not wait for it.
2. **The two times that fail above.** Measure them on the lab desktop, with the brain's cameras and voice on. A step that comes late is a wait, not a jump: the next one never comes early.
3. **The servos' real numbers.** Measure the delay, the acceleration and the sag with small moves at 30°/s. Then correct `robots/simulated.py`.
4. **A read of the position and the load in each step.** Then a move can say that something is in the way. Now the executor does not look at the motors during a move.
5. **The driver's own speed cap** (120°/s × Speed, for each command) counts from the last write. The executor must stay below it, or a late step makes the move uneven.
6. **What happens when the brain's loop stops.** Before, a loop that hangs also ended the move. Now the thread goes on to the target, and a STOP button cannot reach a loop that hangs. The thread needs a limit, for example a brake when the loop gave no sign for 0.25 s.
7. **The check on the arm's name and the lab steps,** with a hand at STOP. This changes a safety rule for a real arm.

## What the simulated arm cannot show
- **Contact:** a table, an object or a person in the way. It has no load to read.
- **The USB port:** lost answers, slow answers, two programs at one port.
- **The real sag:** it changes with the pose and with an object in the gripper. Here it is always the same.
- **Vibration and play in the gears** at a new target, and the heat of the motors after many of them.
- **The lab desktop:** its processor and its work (cameras, voice, pages) are different from the computer above. Run the experiment there first.
