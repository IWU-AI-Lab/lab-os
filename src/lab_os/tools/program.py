"""One short program instead of many moves (quick job 81, "Code as Policies"): the AI writes a
little Python that calls the brain's robot tools, and the brain runs it here, with no model call
between the steps. `calculate` (quick job 86) runs plain math the same way, with no robot.

The program is compiled by RestrictedPython (Zope's maintained restricted compiler: no imports,
no names or attributes that start with "_", no files; https://github.com/zopefoundation/
RestrictedPython) and runs in a worker thread with only the functions below and a few plain
builtins. Each robot call goes to the brain's event loop as `RobotTools.call`, so it has every
check an AI tool's call has (STOP, the soft limits, the floor, Robots May Move, one controller at a
time) and shows on the AI Control page. The program ends:
- at the time limit, or at a STOP of the AI or of a robot that it used (a line tracer checks both,
  also in a loop that calls nothing; a call that runs then is cut off), or when a move says it was
  stopped;
- when the screen that started it loses a robot that it used (issue #653), in the same way;
- when a real arm takes the place of the fake arm that it used (lab_os.new_arm, issue #728);
- at a refusal, or at any error (the line is reported).

Before its first move of a robot in Ask mode, the program waits for a person's yes (issue #777). The
time limit waits too.

Which robot a call goes to (issue #752): in an AI task, a move goes only to the task's robot.
Outside a task, a call with no name is refused when more than one connected robot can do it.

A program session (issue #566) keeps the program's variables, functions and pictures for the next
program, until the AI ends it (`end_session`) or the AI Control page's Forget button does. The
functions come from the robots' profiles (config/robots/): each skill some robot has gives its
function (move_to, pick_at, drive, ...), so a program runs on any robot with the same skills.
`snapshot` and `crop` take camera pictures; the newest come back to the AI with the result. Each
call shows on the AI Control page under the program's number.
"""

import asyncio
import concurrent.futures
import io
import logging
import math
import statistics
import sys
import threading
import time
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field
from types import BuiltinFunctionType, FunctionType, SimpleNamespace
from typing import Any, Protocol

from RestrictedPython import compile_restricted, safe_builtins
from RestrictedPython.Eval import default_guarded_getitem, default_guarded_getiter
from RestrictedPython.Guards import (
    full_write_guard,
    guarded_iter_unpack_sequence,
    guarded_unpack_sequence,
    safer_getattr,
)

from lab_os.asker import ASKER, DRIVE_TAKEN, TASK_ROBOT, asked_by, in_program
from lab_os.new_arm import NEW_ARM, START_ARM, StartArm
from lab_os.permissions import PERMISSIONS, REQUEST, ai_request
from lab_os.robots.profiles import Profile
from lab_os.stops import BEGAN, MARKS
from lab_os.tools.calllog import PROGRAM
from lab_os.tools.shots import Shot, now

log = logging.getLogger(__name__)

DEFAULT_LIMIT_S = 120.0
STOP_LOOK_S = 0.05  # how often a program that waits for a call looks for a STOP
MAX_LIMIT_S = 300.0
CALL_TIMEOUT_S = 90.0  # one robot call (a pick takes ~20 s on the real arm)
MAX_CODE_CHARS = 8000
MAX_PRINTED = 60  # lines kept from print()
MAX_CALLS_KEPT = 80  # calls listed in the result (all are on AI Control)
WAIT_MAX_S = 30.0
KEEP_PICTURES = 30  # pictures a session keeps (the newest), for crop
SHOW_PICTURES = 4  # pictures a run sends back to the AI (its newest)
SESSION = "main"  # the session a program uses when it names none
MOVE_SKILLS = ("move_joints", "gripper", "go_to_pose", "move_to", "pick_at", "place_at")
# The calls that move nothing; every other call is a move. CAMERA_READS always name a camera.
CAMERA_READS = ("camera_snapshot", "table_point")
READS = (*CAMERA_READS, "arm_status", "list_poses", "find_object", "preview_move")
# what a result keeps of a robot call's answer (the rest is long: joints, limits)
KEEP = (
    "result",
    "message",
    "gripper_point_cm",
    "gripper_open_pct",
    "tool_angle_deg",
    "clipped",
    "off_by_cm",
    "steps",
    "placed_cm",
    "off_by_place_cm",
    "table_cm",
    "found",
    "speed_pct",
    "speed_note",
    "turned_deg",
    "driven_cm",
    "drift",
    "forward_cm",
    "how",
    "distance_mm",
    "camera_direction",
    "camera_up_deg",
)

EXTRA_BUILTINS = {
    f.__name__: f
    for f in (
        abs,
        all,
        any,
        enumerate,
        len,
        max,
        min,
        range,
        reversed,
        round,
        sorted,
        sum,
        zip,
        dict,
        list,
        tuple,
        set,
        float,
        int,
        str,
        bool,
        isinstance,
    )
}
INPLACE = {
    "+=": lambda a, b: a + b,
    "-=": lambda a, b: a - b,
    "*=": lambda a, b: a * b,
    "/=": lambda a, b: a / b,
    "//=": lambda a, b: a // b,
    "%=": lambda a, b: a % b,
    "**=": lambda a, b: a**b,
}


def _only_functions(module) -> SimpleNamespace:
    """A module's own public functions and numbers only: never a module object (statistics.sys
    would reach sys.modules, and every other module from there), nor what it imported."""
    keep = {}
    for k, v in vars(module).items():
        if k.startswith("_") or isinstance(v, bool):
            continue
        own = getattr(v, "__module__", None) == module.__name__
        if (isinstance(v, (FunctionType, BuiltinFunctionType)) and own) or isinstance(
            v, (float, int)
        ):
            keep[k] = v
    return SimpleNamespace(**keep)


MATH = _only_functions(math)
STATISTICS = _only_functions(statistics)


class Stopped(Exception):
    """STOP was pressed, a move said it was stopped, or a real arm replaced the fake one."""


class TimeUp(Exception):
    """The program ran past its time limit."""


class ProgramError(Exception):
    """A robot call was refused or failed: the message says why."""


class WrongRobot(ProgramError):
    """The call names another robot than the task's, or no robot when there is more than one."""


def not_the_tasks(task: str, name: str) -> str:
    """Why an AI task for the robot `task` does not move the robot `name`: a sentence."""
    return f"this task is for {task} and moves no other robot, so {name} did not move"


class _Printed:
    """RestrictedPython's print hook: lines go to a list (at most MAX_PRINTED)."""

    def __init__(self, lines: list[str]):
        self.lines = lines

    def __call__(self, _getattr=None):
        return self

    def _call_print(self, *args, **kwargs):
        if len(self.lines) < MAX_PRINTED:
            self.lines.append(" ".join(str(a) for a in args))


def _compile(code: str):
    if len(code) > MAX_CODE_CHARS:
        raise SyntaxError(f"the program is longer than {MAX_CODE_CHARS} characters")
    with warnings.catch_warnings():  # "prints, but never reads 'printed'": print is ours
        warnings.simplefilter("ignore", SyntaxWarning)
        return compile_restricted(code, "<program>", "exec")


OFFERED = "__offered__"  # a session's globals: the functions the last run offered (hidden)


def variables(glb: dict) -> list[str]:
    """The names a program made itself (its variables and functions), not what it was given."""
    given = {*_globals({}, []), OFFERED, *glb.get(OFFERED, ())}
    return sorted(k for k in glb if k not in given and not k.startswith("_"))


def _globals(functions: dict[str, Callable], printed: list[str]) -> dict:
    return {
        "__builtins__": {**safe_builtins, **EXTRA_BUILTINS},
        "_getattr_": safer_getattr,
        "_getitem_": default_guarded_getitem,
        "_getiter_": default_guarded_getiter,
        "_iter_unpack_sequence_": guarded_iter_unpack_sequence,
        "_unpack_sequence_": guarded_unpack_sequence,
        "_write_": full_write_guard,
        "_inplacevar_": lambda op, a, b: INPLACE[op](a, b),
        "_print_": _Printed(printed),
        "math": MATH,
        "statistics": STATISTICS,
        **functions,
    }


def _line(tb) -> int | None:
    """The program's line where an error happened (its own frames are named <program>)."""
    line = None
    while tb is not None:
        if tb.tb_frame.f_code.co_filename == "<program>":
            line = tb.tb_lineno
        tb = tb.tb_next
    return line


def run_restricted(
    code: str,
    functions: dict[str, Callable],
    time_limit_s: float,
    why_stop: Callable[[], str] = lambda: "",
    keep: dict | None = None,
    waited_s: Callable[[], float] = lambda: 0.0,
) -> dict:
    """Run `code` in this thread with `functions`; returns {"result": "done" | "stopped" |
    "time limit" | "error", "printed", "value" (the program's `result` variable, if set),
    "error", "line", "seconds"}. Call it from a worker thread: it sets that thread's tracer.
    `why_stop`: why the program must end now, or "". `waited_s`: how long it waited for a person's
    answer so far, which the time limit does not count.
    `keep`: a session's globals, used again (its variables and functions stay for the next
    program; this run's functions replace the last run's, so a kept function calls the new ones)."""
    printed: list[str] = []
    t0 = time.monotonic()
    out: dict[str, Any] = {"printed": printed}
    try:
        byte = _compile(code)
    except SyntaxError as e:
        return out | {"result": "error", "error": f"not a program it can run: {e}", "seconds": 0}
    deadline = t0 + time_limit_s
    glb = keep if keep is not None else {}
    glb.pop("result", None)  # each program's own answer
    for name in glb.pop(OFFERED, ()):  # the last run's functions (a robot may have gone since)
        glb.pop(name, None)
    glb.update(_globals(functions, printed))
    glb[OFFERED] = list(functions)

    def tracer(frame, event, arg):
        if time.monotonic() > deadline + waited_s():
            raise TimeUp(f"the time limit ({time_limit_s:g} s) was reached")
        if why := why_stop():
            raise Stopped(why)
        return tracer

    old = sys.gettrace()
    sys.settrace(tracer)
    try:
        exec(byte, glb)
        out["result"] = "done"
    except Stopped as e:
        out |= {"result": "stopped", "error": str(e), "line": _line(e.__traceback__)}
    except TimeUp as e:
        out |= {"result": "time limit", "error": str(e), "line": _line(e.__traceback__)}
    except Exception as e:  # the program's own mistake, or a refusal: say which line
        out |= {
            "result": "error",
            "error": f"{type(e).__name__}: {e}",
            "line": _line(e.__traceback__),
        }
    finally:
        sys.settrace(old)
    if "result" in glb and not callable(glb["result"]):
        out["value"] = _plain(glb["result"])
    out["seconds"] = round(time.monotonic() - t0, 2)
    return out


def _plain(v: Any, depth: int = 0) -> Any:
    """A value as JSON can carry it (a program may return anything)."""
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    if depth > 4:
        return str(v)
    if isinstance(v, dict):
        return {str(k): _plain(x, depth + 1) for k, x in list(v.items())[:50]}
    if isinstance(v, (list, tuple, set)):
        return [_plain(x, depth + 1) for x in list(v)[:100]]
    return str(v)


class ProgramRobot(Protocol):
    """A robot a program drives: an arm's RobotTools, a car's RaspbotTools, a later robot's own.
    `call(tool, **args)` runs one of its tools with every check, and logs it."""

    name: str  # its name in devices.yaml
    profile: Profile
    connected: bool

    async def call(self, tool: str, **args) -> dict: ...


@dataclass
class ProgramSession:
    """What a program keeps for the next one (issue #566): its variables and functions, and its
    pictures. One per session name, until the AI or the AI Control page ends it."""

    name: str
    glb: dict = field(default_factory=dict)
    pictures: dict[int, dict] = field(default_factory=dict)  # number: {jpeg, camera, ...}
    next_picture: int = 1
    runs: int = 0
    started: float = field(default_factory=time.time)
    used: float = field(default_factory=time.time)
    busy: threading.Lock = field(default_factory=threading.Lock)
    robots: set[str] = field(default_factory=set)  # the robots that its last program used

    def keep_picture(self, jpeg: bytes, about: dict, shot: dict) -> dict:
        """Keep a picture (at most KEEP_PICTURES, the newest); what the program gets for it.
        `shot`: what its label needs (`Shot`)."""
        n = self.next_picture
        self.next_picture += 1
        h, w = _jpeg_size(jpeg)
        about = {"picture": n} | about | {"width_px": w, "height_px": h}
        self.pictures[n] = about | {"jpeg": jpeg, "shot": shot}
        while len(self.pictures) > KEEP_PICTURES:
            self.pictures.pop(min(self.pictures))
        return about

    def summary(self) -> dict:
        return {
            "session": self.name,
            "variables": variables(self.glb),
            "pictures": len(self.pictures),
            "runs": self.runs,
            "started": round(self.started, 3),
            "used": round(self.used, 3),
        }


class ProgramSessions:
    """Every program session of this brain run (they end when the brain stops)."""

    def __init__(self):
        self._sessions: dict[str, ProgramSession] = {}
        self._lock = threading.Lock()
        self.programs = 0  # programs run so far: each one's number on the AI Control page

    def get(self, name: str) -> ProgramSession:
        with self._lock:
            if name not in self._sessions:
                self._sessions[name] = ProgramSession(name)
            return self._sessions[name]

    def end(self, name: str) -> bool:
        """Forget a session's variables and pictures. False: there was none."""
        with self._lock:
            return self._sessions.pop(name, None) is not None

    def running_on(self, robot: str) -> bool:
        """A program that used this robot runs now."""
        with self._lock:
            return any(s.busy.locked() and robot in s.robots for s in self._sessions.values())

    @property
    def running(self) -> bool:
        """A program runs now."""
        with self._lock:
            return any(s.busy.locked() for s in self._sessions.values())

    def number(self) -> int:
        with self._lock:
            self.programs += 1
            return self.programs

    def summary(self) -> list[dict]:
        with self._lock:
            return [s.summary() for s in self._sessions.values()]


def _jpeg_size(jpeg: bytes) -> tuple[int, int]:
    """A JPEG's (height, width) in pixels, or (0, 0)."""
    from PIL import Image

    try:
        with Image.open(io.BytesIO(jpeg)) as img:
            return img.height, img.width
    except OSError:
        return 0, 0


def _crop(jpeg: bytes, x: int, y: int, w: int, h: int) -> bytes:
    """A part of a JPEG (its pixels), as a JPEG."""
    from PIL import Image

    out = io.BytesIO()
    with Image.open(io.BytesIO(jpeg)) as img:
        img.convert("RGB").crop((x, y, x + w, y + h)).save(out, "JPEG", quality=85)
    return out.getvalue()


class ProgramRunner:
    """Runs a robot program for the MCP tool `run_program`. `robots()`: the robots it can drive
    now, the default first; each offers the functions of its profile's skills (a program written
    for one robot runs on any robot with the same skills). `session`: what the program keeps for the
    next one; `number`: the program's number in the call log."""

    def __init__(
        self,
        robots: Callable[[], list[ProgramRobot]],
        loop: asyncio.AbstractEventLoop,
        session: ProgramSession | None = None,
        number: int | None = None,
    ):
        self.robots, self.loop = robots, loop
        # the STOPs so far: now, not when the worker thread starts (issue #625)
        self.began = MARKS.snapshot() if BEGAN.get() is None else BEGAN.get()
        self.asker = ASKER.get()  # the screen that started it (issue #653)
        self.request = REQUEST.get()  # the AI's request that it is part of (issue #777)
        # the arms now, before any other takes their place (issue #728); those that count: the
        # AI task's that runs it, and each arm that the program used
        self.arms = [StartArm(r) for r in robots()]
        self.used = [s for s in (START_ARM.get(),) if s is not None]
        self.task = TASK_ROBOT.get()  # the robot of the AI task that runs it, or "" (issue #752)
        self.session = session or ProgramSession("once")
        self.number = number

    def functions(self, use: Callable[..., dict], snapshot, crop, wait) -> dict:
        """The program's functions: those of the skills some robot has now, and the rest."""
        robots = self.robots()
        skills = {s for r in robots for s in r.profile.skills}
        arms = any(r.profile.kind == "arm" for r in robots)
        out: dict[str, Callable] = {"wait": wait, "snapshot": snapshot, "crop": crop}
        if arms:
            out |= {
                "arm_status": lambda arm=None: use("arm_status", arm, "arm"),
                "list_poses": lambda arm=None: use("list_poses", arm, "arm"),
                "table_point": lambda camera, x_px, y_px, width_px=640, arm=None: use(
                    "table_point",
                    arm,
                    "arm",
                    camera=camera,
                    x_px=x_px,
                    y_px=y_px,
                    width_px=width_px,
                ),
            }
        if robots:  # by its name, on any robot's camera (issue #568); find_cube: the blue cube
            out["find_object"] = lambda label, camera=None, arm=None, robot=None: use(
                "find_object", robot or arm, "arm", label=label, camera=camera
            )
            find = out["find_object"]

            def find_cube(arm=None, robot=None) -> dict | None:
                try:
                    return _surest_cube(find("blue cube", arm=arm, robot=robot))
                except WrongRobot:
                    raise
                except ProgramError:  # no picture, no model: as "not found" (the call says why)
                    return None

            out["find_cube"] = find_cube
        if arms and "move_to" in skills:  # it moves the arm to look (issue #692)
            out["search_for_object"] = lambda label, arm=None: use(
                "search_for_object", arm, "move_to", label=label
            )

        def place_at(
            x_cm, y_cm, below_cm=0.0, turn_deg=0.0, height_cm=None, arm=None, keep_direction=False
        ):
            return use(
                "place_at",
                arm,
                "place_at",
                x_cm=x_cm,
                y_cm=y_cm,
                below_cm=below_cm,
                turn_deg=turn_deg,
                height_cm=height_cm,
                keep_direction=keep_direction,
            )

        each = {
            "move_joints": lambda joints, relative=False, arm=None: use(
                "move_joints", arm, "move_joints", joints=joints, relative=relative
            ),
            "gripper": lambda open_pct, arm=None: use("gripper", arm, "gripper", open_pct=open_pct),
            "go_to_pose": lambda name, arm=None: use("go_to_pose", arm, "go_to_pose", name=name),
            "move_to": lambda x_cm, y_cm, z_cm, tool_angle_deg=None, arm=None: use(
                "move_to",
                arm,
                "move_to",
                x_cm=x_cm,
                y_cm=y_cm,
                z_cm=z_cm,
                tool_angle_deg=tool_angle_deg,
            ),
            "pick_at": lambda x_cm, y_cm, height_cm=2.5, open_pct=100.0, arm=None, label=None: use(
                "pick_at",
                arm,
                "pick_at",
                x_cm=x_cm,
                y_cm=y_cm,
                height_cm=height_cm,
                open_pct=open_pct,
                label=label,
            ),
            "place_at": place_at,
            # the Raspbot drives by cm (issue #657), a ROS 2 robot for seconds
            "drive": lambda direction, seconds=None, robot=None, speed_pct=None, cm=None: use(
                "drive",
                robot,
                "turn" if direction in ("left", "right") else "drive",
                direction=direction,
                seconds=seconds,
                speed_pct=speed_pct,
                cm=cm,
            ),
            "turn": lambda direction, degrees, robot=None, speed_pct=None: use(
                "turn", robot, "turn", direction=direction, degrees=degrees, speed_pct=speed_pct
            ),
            "look": lambda direction, degrees=None, robot=None: use(
                "look", robot, "look", direction=direction, degrees=degrees
            ),
            "approach": lambda robot=None, speed_pct=None: use(
                "approach", robot, "approach", speed_pct=speed_pct
            ),
        }
        out |= {name: f for name, f in each.items() if name in skills or _turn(name, skills)}
        if skills & set(MOVE_SKILLS) and arms:
            out["preview_move"] = lambda moves, arm=None: use(
                "preview_move", arm, "arm", moves=moves
            )
        return out

    def run(self, code: str, time_limit_s: float = DEFAULT_LIMIT_S) -> dict:
        """Blocking: run it from a worker thread (asyncio.to_thread)."""
        session = self.session
        if not session.busy.acquire(blocking=False):
            return {
                "result": "error",
                "error": f"another program of the session {session.name!r} is still running",
                "printed": [],
                "calls": [],
            }
        try:
            return self._run(code, time_limit_s)
        finally:
            session.runs += 1
            session.used = time.time()
            session.busy.release()

    def _run(self, code: str, time_limit_s: float) -> dict:
        limit = max(1.0, min(float(time_limit_s), MAX_LIMIT_S))
        calls: list[dict] = []
        shown: list[int] = []  # pictures this run made, for the AI
        stopped = threading.Event()
        session = self.session
        session.robots = set()

        def why_stop() -> str:
            used = {self.task, *list(session.robots)} - {""}
            if self.asker is not None and any(self.asker.lost(name) for name in used or {""}):
                return DRIVE_TAKEN
            if any(s.replaced for s in self.used):
                return NEW_ARM
            return "STOP was pressed" if stopped.is_set() or pressed() else ""

        def pressed() -> bool:
            """A STOP of the AI, or of a robot that the program (or its task) uses."""
            used = {self.task, *list(session.robots)}
            return any(MARKS.ended(name, self.began) for name in used)

        def which(name: str | None, skill: str, tool: str, camera: str = "") -> ProgramRobot:
            moves = tool not in READS
            if self.task and moves and name and name != self.task:
                raise WrongRobot(not_the_tasks(self.task, name))
            robots = self.robots()
            if not robots:
                raise ProgramError("no robot is connected")
            if name:
                for r in robots:
                    if r.name == name:
                        return r
                names = ", ".join(r.name for r in robots)
                raise ProgramError(f"no robot called {name!r}; the robots now: {names}")
            able = [  # the robots with the skill (the arms, for the arm's reads)
                r
                for r in robots
                if r.profile.has(skill) or (skill == "arm" and r.profile.kind == "arm")
            ]
            for r in able:  # a robot's camera has the robot's name in its own name
                if camera.startswith(f"{r.name}-cam-"):
                    return r
            if self.task:
                own = next((r for r in robots if r.name == self.task), None)
                if own is None and (moves or tool == "find_object"):
                    raise WrongRobot(f"{self.task}, the robot of this task, is not here now")
                if moves and own not in able:
                    raise WrongRobot(f"this task is for {self.task}, and it has no {skill} skill")
                if own in able or tool == "find_object":  # a car has its own find_object
                    return own
            elif tool not in CAMERA_READS:
                here = [r for r in able if r.connected]
                if len(here) > 1:
                    names = " or ".join(
                        f'{"arm" if r.profile.kind == "arm" else "robot"}="{r.name}"' for r in here
                    )
                    raise WrongRobot(
                        f"{tool} needs a robot's name, because {len(here)} connected robots can do "
                        f"it: give {names}"
                    )
                if here:
                    return here[0]
            return (able or robots)[0]  # none can: it refuses with its own sentence

        waited, waiting = [0.0], []  # for a person's answer: so far, and since when now

        def waited_s() -> float:
            return waited[0] + sum(time.monotonic() - at for at in waiting)

        def permit(r: ProgramRobot, tool: str, args: dict) -> None:
            """Before a move of a robot in Ask mode, wait for a person's yes (issue #777)."""

            async def ask() -> str:
                with asked_by(self.asker), MARKS.request(self.began), ai_request(self.request):
                    return await PERMISSIONS.ask(r.name)

            session.robots.add(r.name)  # its STOP ends the program, also during the question
            waiting.append(time.monotonic())
            fut = asyncio.run_coroutine_threadsafe(ask(), self.loop)
            try:
                while not concurrent.futures.wait([fut], STOP_LOOK_S).done:
                    if why := why_stop():
                        raise Stopped(why)
            finally:
                fut.cancel()  # nothing to do when it has its answer
                waited[0], waiting[:] = waited_s(), []
            if why := fut.result(0):
                if ended := why_stop():
                    raise Stopped(ended)
                if (log_of := getattr(r, "calls", None)) is not None:
                    log_of.write(tool, args, "refused", why)
                calls.append({"call": tool, "args": args, "error": why})
                raise ProgramError(f"{tool} {why}")

        def go(r: ProgramRobot, tool: str, args: dict) -> dict:
            if why := why_stop():
                raise Stopped(why)
            args = {k: v for k, v in args.items() if v is not None}
            if tool not in (*READS, "camera"):
                permit(r, tool, args)
            number = self.number

            async def tagged():  # the call log shows the call under this program
                PROGRAM.set(number)
                # looked at here, on the brain's loop: no arm changes before the call begins
                self.used += [s for s in self.arms if s.robot is r and s not in self.used]
                session.robots.add(r.name)
                if any(s.replaced for s in self.used):
                    raise Stopped(NEW_ARM)
                if pressed():  # also a STOP of this robot before the program used it
                    raise Stopped("STOP was pressed")
                with (
                    asked_by(self.asker),
                    MARKS.request(self.began),
                    ai_request(self.request),
                    in_program(id(self)),
                ):
                    return await r.call(tool, **args)

            fut = asyncio.run_coroutine_threadsafe(tagged(), self.loop)
            until = time.monotonic() + CALL_TIMEOUT_S
            while not concurrent.futures.wait([fut], STOP_LOOK_S).done:
                if pressed():  # the robot stopped already: the call must not hold the end up
                    fut.cancel()
                    raise Stopped("STOP was pressed")
                if time.monotonic() > until:
                    break
            try:
                out = fut.result(0)
            except Stopped:
                raise
            except Exception as e:
                calls.append({"call": tool, "args": args, "error": str(e)})
                raise ProgramError(f"{tool} {e}") from None
            return out

        def use(tool: str, who: str | None, skill: str, /, **args) -> dict:
            r = go(which(who, skill, tool, str(args.get("camera") or "")), tool, args)
            brief = {k: r[k] for k in KEEP if k in r}
            if len(calls) < MAX_CALLS_KEPT:
                calls.append({"call": tool, "args": args, "result": brief})
            if r.get("result") == "stopped" and tool != "stop":
                stopped.set()
                raise Stopped(f"{tool} was stopped: {r.get('message', 'STOP')}")
            if r.get("result") == "refused" and tool != "preview_move":  # said, not raised
                raise ProgramError(f"{tool} refused: {r.get('message', '')}")
            return r

        def snapshot(camera: str, width_px: int = 640, grid: bool = True) -> dict:
            """A camera's picture (a camera's name), or a robot's own camera (the robot's name)."""
            robots = {r.name: r for r in self.robots()}
            if camera in robots:  # a robot with a camera of its own (a car)
                r = go(robots[camera], "camera", {})
                about = {"camera": camera}
            else:
                r = go(
                    which(None, "arm", "camera_snapshot", str(camera)),
                    "camera_snapshot",
                    {"camera": camera, "width_px": width_px, "grid": grid},
                )
                about = {"camera": camera} | (
                    {"table_grid": r["table_grid"]} if "table_grid" in r else {}
                )
            jpeg = r.get("image_jpeg")
            if not jpeg:
                raise ProgramError(f"snapshot: no picture from {camera}")
            calls.append({"call": "snapshot", "args": {"camera": camera}})
            shot = {"direction": r.get("direction", ""), "taken": r.get("taken") or now()}
            picture = session.keep_picture(jpeg, about, shot)
            shown.append(picture["picture"])
            return picture

        def crop(picture, x_px: int, y_px: int, w_px: int, h_px: int) -> dict:
            """A part of a picture this session took (its dict or its number), in its pixels."""
            n = picture.get("picture") if isinstance(picture, dict) else picture
            kept = session.pictures.get(n)
            if kept is None:
                raise ProgramError(f"crop: no picture {n!r} in this session")
            x, y, w, h = (int(v) for v in (x_px, y_px, w_px, h_px))
            x, y = max(0, x), max(0, y)
            w, h = min(w, kept["width_px"] - x), min(h, kept["height_px"] - y)
            if w < 8 or h < 8:
                raise ProgramError(
                    "crop: the part must be at least 8 × 8 pixels inside the picture"
                )
            about = {"camera": kept["camera"], "crop_of": n, "at_px": [x, y]}
            shot = kept["shot"] | {"part": True}
            part = session.keep_picture(_crop(kept["jpeg"], x, y, w, h), about, shot)
            shown.append(part["picture"])
            return part

        def wait(seconds: float) -> None:
            end = time.monotonic() + max(0.0, min(float(seconds), WAIT_MAX_S))
            while time.monotonic() < end:
                if why := why_stop():
                    raise Stopped(why)
                time.sleep(0.05)

        functions = self.functions(use, snapshot, crop, wait)
        out = run_restricted(code, functions, limit, why_stop, session.glb, waited_s)
        if out["result"] != "done":
            log.info("program: %s (%s)", out["result"], out.get("error"))
        kept = variables(session.glb)
        pictures = [
            {k: v for k, v in session.pictures[n].items() if k not in ("jpeg", "shot")}
            for n in shown
            if n in session.pictures
        ]
        return out | {
            "calls": calls,
            "session": session.name,
            "kept": kept,
            "functions": sorted(functions),
            "pictures": pictures,
        }

    def images(self, out: dict) -> list[Shot]:
        """The newest pictures this run made (at most SHOW_PICTURES), for the AI."""
        numbers = [p["picture"] for p in out.get("pictures", [])][-SHOW_PICTURES:]
        kept = [self.session.pictures[n] for n in numbers if n in self.session.pictures]
        return [Shot(p["jpeg"], p["camera"], **p["shot"]) for p in kept]


def _surest_cube(r: dict) -> dict | None:
    """find_cube's answer: the surest blue cube's place on the table, or None."""
    for one in r.get("found", []):
        if one.get("table_cm"):
            return {"x_cm": float(one["table_cm"]["x"]), "y_cm": float(one["table_cm"]["y"])}
    return None


def _turn(name: str, skills: set[str]) -> bool:
    """drive is offered to a robot that can only turn, too."""
    return name == "drive" and "turn" in skills


CALC_LIMIT_S = 5.0


def calculate(code: str, time_limit_s: float = CALC_LIMIT_S) -> dict:
    """Plain math for the hub's assistant (quick job 86): `math`, `statistics` and the plain
    builtins in the same restricted compiler, with no robot functions; the answer is the
    program's `result` variable (and what it prints). Runs in a thread of its own, so its line
    tracer touches nothing else."""
    box: dict = {}

    def go():
        box["out"] = run_restricted(code, {}, time_limit_s)

    t = threading.Thread(target=go, name="lab-os-calculate", daemon=True)
    t.start()
    t.join(time_limit_s + 2)
    if "out" not in box:  # stuck inside one C call (a huge power): left behind, a daemon thread
        return {"result": "time limit", "error": "the calculation took too long", "printed": []}
    return box["out"]
