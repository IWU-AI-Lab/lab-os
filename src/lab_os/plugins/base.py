"""The description of a robot plug-in (issue #477): what one kind of robot adds to the brain.

Each kind is one folder, `src/lab_os/plugins/<name>/`, whose `__init__.py` makes one `RobotPlugin`
called `PLUGIN`. The description imports nothing heavy: each hook imports the kind's own modules
(its driver, its page) only when the brain calls it. The shared code loops over the plug-ins that
`config/devices.yaml` turns on (`lab_os.plugins.active`). How to add one: docs/dev/add-a-robot.md.

The safety layer stays shared (AGENTS.md): STOP and Resume, the freeze when input stops, one
controller at a time, who may drive, the soft limits and the speed caps. A plug-in only says how its
robot stops (`stop`, required): the shared layer calls it (`lab_os.stop_desk`), and refuses every
move while a STOP is on (`lab_os.stops`; a robot with a page derives its desk from
`lab_os.plugins.desk.Desk`).
"""

from __future__ import annotations

import importlib.util
import shutil
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lab_os import REPO_ROOT
from lab_os.asker import TASK_ROBOT

# the pages' controls and the AI tools say it alike (issue #624)
NO_MOTION = "This venue does not permit motion."
# the `robot` of a plug-in's AI tools (issue #781)
ROBOT_FIELD = (
    "The robot's name. Leave it out when there is only one robot of this type, and in a task."
)


class WhichRobot(ValueError):
    """A page or an AI does not say which robot, or names one that is not there: the message says
    what to do."""


def which_robot(names: Iterable[str], asked: str | None, title: str) -> str:
    """The robot that an AI's tool call is for (issue #781). `names`: every robot of the plug-in;
    `asked`: the call's `robot`. Left out: the AI task's robot, or the only one. It never picks one
    of several."""
    names, mine = list(names), TASK_ROBOT.get()
    listed = ", ".join(names)
    if asked and asked not in names:
        raise WhichRobot(f"There is no {title} robot called {asked!r}. The robots: {listed}.")
    if mine and (asked or mine) != mine or mine and mine not in names:
        raise WhichRobot(f"This task is for {mine}: its tools use no other robot.")
    if asked or mine:
        return asked or mine
    if len(names) == 1:
        return names[0]
    raise WhichRobot(f"Give the robot's name in `robot`. The {title} robots: {listed}.")


def devices_of(registry, kind: str) -> list:
    """Every device of this kind in devices.yaml, in its order: a robot for each (issue #781)."""
    return [d for d in registry.devices.values() if d.kind == kind and not d.off_limits]


@dataclass(frozen=True)
class Page:
    """A page that a plug-in adds. All Pages lists it, the hub can have a button for it, "Open on…"
    and the Command Center show it, and its icon is the same everywhere."""

    id: str  # the module's id: "raspbot", "monitor-raspbot" (theme hub.modules, page-groups.js)
    path: str  # its address: "/raspbot"
    title: str  # "Raspbot Control"
    line: str  # its one line in All Pages
    icon: str = "i-screen"  # an icon of /web/design/icons.svg
    file: str = ""  # its HTML file in the plug-in's web/ folder; "" = the plug-in's start adds it
    keep_open: bool = False  # the Command Center's "All to the Start Screen" leaves it open
    vr: str = ""  # its VR hub module: a script that exports `VrModule` ("" = none in VR)
    vr_icon: str = ""  # its icon in VR's module list ("" = `icon`)
    # the Monitor page has a card for it: a script that exports `watchCount(show)` (show(n): how
    # many of its robots are connected); "" = no card
    monitor_card: str = ""


@dataclass(frozen=True)
class MonitorKind:
    """An arm kind's Monitor page, /monitor/<id> (the shared teleop/web/monitor.html)."""

    id: str  # "so101": /monitor/so101 and the hub's module monitor-so101
    title: str  # "SO-101 Monitor"
    robot: str  # "SO-101 arm", as the page names one
    models: tuple[str, ...]  # the drivers' `model` values of this kind ("so101")
    line: str = ""  # its one line in All Pages


@dataclass(frozen=True)
class Requirements:
    """What the plug-in needs on the brain's computer. `RobotPlugin.check` reads it, changes
    nothing; `lab-os setup` prints what is missing."""

    extra: str = ""  # the Python extra: `uv sync --extra <extra>`
    modules: tuple[str, ...] = ()  # Python modules that the extra brings ("lerobot")
    programs: tuple[tuple[str, str, str], ...] = ()  # (program, Ubuntu package, what for)
    files: tuple[str, ...] = ()  # files of the repo that it needs (its 3D model)


@dataclass
class Parts:
    """What the brain gives a plug-in's `start`: the parts it may add to."""

    server: Any  # the MCP server (tools.mcp_server.LabServer): the plug-in adds its tools
    calls: Any  # the AI tools' call log (lab_os.tools.calllog.CallLog)
    motion_allowed: Callable[[], bool]  # the venue allows motion now
    # its robots from `lab-os serve` (`connect`), one for each device; empty: start makes its fake
    robots: list = field(default_factory=list)


@dataclass(frozen=True)
class Program:
    """A program that moves a robot past the brain now (LeRobot Control, the trained policy, a
    movement in LeLab)."""

    robot: str  # the robot that it moves: "so101-green"
    ai: bool = False  # an AI moves it: Stop AI ends it too
    warning: str = ""  # what the pages say near each STOP that ends it
    # a STOP asked it to end, and it did not say that it ended: "STOP not confirmed"
    stop_failed: bool = False


def stop_arms(app, models: tuple[str, ...], robot: str, why: str = "STOP") -> None:
    """An arm plug-in's stop: the shared teleop loop freezes the arm with this name, or with "" each
    arm of these driver models (the driver must let go and take the clutch again)."""
    from lab_os.teleop.server import ARMS

    for each in app.get(ARMS) or ():
        if each.arm.model in models and robot in ("", each.arm.name):
            each.stop(why)


def arm_top_speeds(model: str) -> dict[str, str]:
    """What 100 % means for an arm of this driver model: `RobotPlugin.top_speeds` of an arm."""
    from lab_os.robots.profiles import profile_for
    from lab_os.teleop.jog import JogMapper
    from lab_os.teleop.mapping import MappingConfig
    from lab_os.tools.robot_rules import AiLimits

    out = {
        "Keys and mouse": f"{JogMapper().jog_deg_per_s:g}°/s for a joint",
        "AI moves and named poses": f"{AiLimits().deg_per_s:g}°/s for a joint",
    }
    if follow := profile_for(model).follow_deg_per_s:
        out["Relative mode and 1:1"] = f"{follow:g}°/s for a joint"
        out["Relative mode with no 1:1"] = f"{MappingConfig().max_deg_per_s:g}°/s for a joint"
    else:
        out["Relative mode"] = f"{MappingConfig().max_deg_per_s:g}°/s for a joint"
    return out


async def _no_stop(_app, _robot) -> None:  # pragma: no cover (a plug-in must give its own)
    return None


@dataclass(frozen=True)
class RobotPlugin:
    """One kind of robot. Only `name`, `title`, `kinds` and `stop` are needed; every other part
    is there only when the kind has it."""

    name: str  # its folder: "raspbot"
    title: str  # as a page says it: "Raspbot"
    kinds: tuple[str, ...]  # the `kind:` values in devices.yaml that turn it on
    # how its robots stop (STOP, the brain's end): the shared layer calls it, always. It gets the
    # app and the robot's name, or "" for all of them. It returns False when the command did not go
    # out: the pages say "STOP not confirmed"
    stop: Callable[[Any, str], Awaitable[bool | None]]
    # the names of its robots that have a STOP. Default: the robot tools that `start` returned, else
    # its devices in devices.yaml. The arms of the teleop loop need no hook
    robots: Callable[[Any], Iterable[str]] | None = None
    # what Speed 100 % means, for each way to drive: {"Drive": "0.2 m/s"}, or a function of the
    # robot's name. With it, its robots have the Speed slider and the Max Speed box (issue #776;
    # lab_os.speed_desk)
    top_speeds: Mapping[str, str] | Callable[[str], dict[str, str]] = field(default_factory=dict)
    # the programs that move its robots past the brain now: what the pages say near STOP
    programs: Callable[[Any], list[Program]] | None = None
    # a STOP: end the programs that move this robot. Gets the app, the robot, the words of the STOP
    # ("Stop All on pi7") and True for Stop AI: then only the programs in which an AI moves the
    # robot. What did not end stays in `programs`, with `stop_failed`
    end_programs: Callable[[Any, str, str, bool], Awaitable[None]] | None = None
    # the kind of device the Command Center and Diagnostics show: "arm" or "robot"
    live_kind: str = "robot"
    pages: tuple[Page, ...] = ()
    monitor: MonitorKind | None = None
    # the Command Center: the modules a device of the live kind opens (more than the shared ones)
    modules: tuple[str, ...] = ()
    # its 3D models: the driver's `model` → a script (exports `loadModel(model, {style})`)
    models: dict[str, str] = field(default_factory=dict)
    requirements: Requirements = Requirements()
    instructions: str = ""  # its lines in the instructions to the AI
    tool_titles: dict[str, str] = field(default_factory=dict)  # AI Control's words for its tools
    remote_refused: frozenset[str] = frozenset()  # chat actions only from the brain's computer
    web: Path | None = None  # its web/ folder: served at /plugins/<name>/
    # the brain starts it: routes, tasks and AI tools. Returns the robot tools of each of its robots
    # ([] or None: it has none)
    start: Callable[[Any, Parts], list | None] | None = None
    # `lab-os serve`: every robot of its kinds in devices.yaml, connected or not (issue #781); start
    # gets them in Parts.robots
    connect: Callable[[Any], list] | None = None
    diagnostics: Callable[[Any], list[dict]] | None = None  # its Diagnostics cards
    cameras: Callable[[Any], list[dict]] | None = None  # its Cameras page entries
    # its devices on the live device list (gets the app and the registry)
    live: Callable[[Any, Any], list[dict]] | None = None
    # the test mode: its fake robots plugged in or not (gets the app and the unplugged names)
    simulate: Callable[[Any, set[str]], None] | None = None
    # `lab-os setup`: its lines (gets the registry, and False for --no-<extra>)
    setup: Callable[[Any, bool], list] | None = None
    # `lab-os <command>`: add its sub-commands (gets the parsers), returns {command: run(args)}
    commands: Callable[[Any], dict[str, Callable[[Any], int]]] | None = None
    # arms: the kinds it drives as an arm → how the welcome says one aloud ("SO-101 arm")
    arm_kinds: dict[str, str] = field(default_factory=dict)
    leader_kinds: tuple[str, ...] = ()  # arms: its leader arms' kinds (they drive nothing)
    # arms: a driver for a device of its arm kinds (name, device) → Arm. The brain opens each arm
    # that is connected (issue #784), so its `connect()` must never move the arm
    make_arm: Callable[[str, Any], Any] | None = None
    # arms: is this device plugged in now? It only looks, and opens nothing. Default: one of the
    # device's serial ports (`ports`) is there. An arm with no serial port gives its own
    arm_plugged_in: Callable[[Any], bool] | None = None
    # arms: the test mode's software arm for a device of its kinds (name) → Arm
    simulated_arm: Callable[[str], Any] | None = None
    # arms: the 3D model choices of the arm view's menu: (model, style, label)
    model_choices: tuple[tuple[str, str, str], ...] = ()
    # arms: its software arms by name ("fake-xarm1"), for `--arm` and `--fake`
    fake_arms: dict[str, Callable[[str], Any]] = field(default_factory=dict)
    # the arm (driver name) that `lab-os serve --fake <name>` drives; "" for a robot with a page
    fake_arm: str = ""
    labels: bool = False  # its camera uses the object labels (config/labels.yaml)
    picture_tools: frozenset[str] = frozenset()  # read tools that answer with a picture

    def __post_init__(self) -> None:
        if not self.name or not self.kinds:
            raise ValueError("A robot plug-in needs a name and at least one kind.")
        if self.stop is None or self.stop is _no_stop:
            raise ValueError(f"The {self.name} plug-in has no stop: every robot must stop.")

    def check(self) -> list[str]:
        """What is missing on this computer, one sentence each. Only reads."""
        req = self.requirements
        out = []
        for m in req.modules:
            if importlib.util.find_spec(m) is None:
                how = f": uv sync --extra {req.extra}" if req.extra else ""
                out.append(f"The Python module {m} is missing{how}.")
        for program, package, why in req.programs:
            if shutil.which(program) is None:
                out.append(f"The program {program} is missing ({why}): apt package {package}.")
        for f in req.files:
            if not (REPO_ROOT / f).is_file():
                out.append(f"The file {f} is missing.")
        return out

    def all_pages(self) -> tuple[Page, ...]:
        """Its pages, with its Monitor page (an arm kind's) first."""
        m = self.monitor
        if m is None:
            return self.pages
        page = Page(f"monitor-{m.id}", f"/monitor/{m.id}", m.title, m.line)
        return (page, *self.pages)
