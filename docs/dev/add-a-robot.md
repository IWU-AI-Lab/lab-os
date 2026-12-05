# Add a robot kind

Since issue #477 (2026-12-05). Each kind of robot is a plug-in: one folder in `src/lab_os/plugins/`. The brain turns a plug-in on when `config/devices.yaml` has a device of one of its kinds. The shared code loops over the plug-ins that are on: the hub, All Pages, the Command Center, the System Map, VR, Monitor, Diagnostics, the Cameras page, the AI tools and `lab-os setup`. A kind with no device in `devices.yaml` adds nothing.

The three kinds now: `raspbot/` (the Raspbot), `so101/` (the SO-101 arms and leaders), `xarm/` (the xArm 1S). The sample in `tests/sample_robot/` is the smallest plug-in. `tests/test_plugins.py` checks it.

## What a plug-in is

The folder's `__init__.py` makes one `RobotPlugin` called `PLUGIN` (`src/lab_os/plugins/base.py`). The description imports nothing heavy. Each hook imports the kind's own modules only when the brain calls it.

| Part | Field | Example |
|---|---|---|
| Its name, its words, its `kind:` values | `name`, `title`, `kinds` | `"raspbot"`, `"Raspbot"`, `("raspbot",)` |
| How its robot stops (needed) | `stop` | the Raspbot's STOP; an arm's: `stop_arms(app, ("xarm1s",))` |
| Its pages | `pages` (`Page`) | Raspbot Control at `/raspbot`, with its icon |
| An arm's Monitor page | `monitor` (`MonitorKind`) | `/monitor/xarm` |
| Its Command Center modules | `modules` | `("raspbot",)` |
| Its 3D model | `models` | `{"raspbot": "/plugins/raspbot/raspbot-model.js"}` |
| Its routes, tasks and AI tools | `start` | the camera relay and the `raspbot_*` tools |
| Its lines for the AI | `instructions` | how to drive the car |
| Its devices on the live list, its cards | `live`, `diagnostics`, `cameras` | raspbot1, its Diagnostics card, its camera |
| Its setup lines | `setup`, `requirements` | `ssh raspbot1`; `ffmpeg`, `ssh`, `rsync` |
| An arm's driver and its fakes | `make_arm`, `simulated_arm`, `fake_arms`, `fake_arm` | `XArm`; `fake-xarm1` |
| Its commands | `commands` | `lab-os raspbot deploy` |

The web files are in the folder's `web/`. The brain serves them at `/plugins/<name>/`.

## Steps

1. Make the folder `src/lab_os/plugins/<name>/`.
2. Write the driver and its fake in the folder. Test the fake first (AGENTS.md: fake robot first).
3. Write `__init__.py` with `PLUGIN = RobotPlugin(...)`. Give `name`, `title`, `kinds` and `stop`.
4. Add a robot profile in `config/robots/` for the AI tools (`docs/dev/robot-profiles.md`).
5. Add the pages: a `Page` for each. Put a simple page's HTML in `web/` and give its name in `file`.
6. Add the 3D model's script in `web/`. It exports `loadModel(model, { style })` and returns an object with `object` (a three.js object). Put the model files in `models/<name>/`.
7. Add the AI tools in `start`: `parts.server.tool()` adds a tool. Return the robot's tools if a program or an AI task may drive it.
8. Add `live` and `diagnostics`, so that the Command Center, the System Map and Diagnostics show the robot.
9. Add a device of the new kind to `config/devices.yaml`.
10. Start the brain with the fake robot: `uv run lab-os serve --fake <name>`.
11. Add a test like `tests/test_plugins.py` → the sample plug-in.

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
    start=start,
    live=live,
    diagnostics=diagnostics,
)
```

With a `sample-bot` device in the registry, the hub lists Sample Control, the Command Center shows `sample1` with the Sample Control module, and the System Map draws its box.

## A plug-in from another package

A package outside this repository can add a kind. Give it an entry point in the group `lab_os.plugins` (its `pyproject.toml`: `[project.entry-points."lab_os.plugins"]`, `mykind = "my_package:PLUGIN"`). Install it in the brain's environment.

## What stays shared

The safety layer stays shared (`AGENTS.md`, `SAFETY.md`): STOP for every robot, the freeze when input stops, one controller at a time, who may drive, the soft limits and the speed caps. A plug-in cannot leave out `stop`. The brain calls each plug-in's `stop` when it ends.

The arms drive through the shared teleop loop (`lab_os.teleop`), the shared arm tools (`lab_os.tools.robot`) and the shared kinematics (`lab_os.kinematics`). The shared fake arm (`--arm fake`, `lab_os.robots.fake.FakeArm`) is a software SO-101. It is a device of kind `fake` in `devices.yaml`, not a plug-in.

## What we chose (prior work)

We looked at Home Assistant's integrations (a folder with a `manifest.json` each), Viam's modules (a separate program for each) and Python entry points. lab-os uses a folder for each kind, as Home Assistant does. The description is Python (a `RobotPlugin`), not JSON, because the hooks are Python functions. Plug-ins from other packages use Python entry points. Viam's separate programs are too much for a lab with three kinds.
