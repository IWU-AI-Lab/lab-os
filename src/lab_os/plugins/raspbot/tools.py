"""AI tools for the Raspbot, through the same controller and camera as the Raspbot Control page.
They read the Raspbot's robot profile (config/robots/raspbot.yaml, issue #565): raspbot_status
lists its skills, and a tool it has no skill for is refused. raspbot_find_object finds an object
by its name in the car's camera picture (issue #568): picture places only (no table map).

raspbot_turn turns by degrees and raspbot_drive drives by centimetres (issue #657, `moves.Mover`):
the brain follows the move, and the answer says what really happened. raspbot_approach has no
distance: it drives to the front stop. raspbot_look turns only the camera.

For a task with a goal (issue #658): raspbot_drive_to drives to an object by its name (`follow`),
raspbot_look_around gives pictures of every side, the pictures have a scale in degrees (`marks`),
and `Trip` keeps the task's estimated path and says when the car is stuck.

The picture counts more than the detector (issue #706): the detector does not know a chair from very
near and from below. So an answer says what the detector did, not what is there, and
raspbot_drive_to gives a new picture when the detector does not see the object. An object that was
large and near the middle before the detector lost it is "near": probably directly in front.

`RaspbotTools` is the car as a program's robot too (issue #566): `call("drive", ...)` does what
raspbot_drive does, with the same checks and the same log entry, so `run_program` drives it. A
drive takes a camera picture before and after (in the AI tool log).

The AI chooses its speed, up to Max Speed and a person's Speed slider (issue #665). It can lower Max
Speed with the tool set_max_speed, for every robot; to raise it, a person
says yes each time (issue #777).

Each car has its own `RaspbotTools` (its path, what it saw, its moves). The MCP tools are one set
for all of them, and `robot` says which car (issue #781, `which_robot`)."""

import asyncio
import contextlib
import math
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated, Literal

from mcp.server.mcpserver import Context, Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from lab_os.object_labels import shared_detector
from lab_os.plugins.base import ROBOT_FIELD, WhichRobot, which_robot
from lab_os.plugins.raspbot import marks, sight
from lab_os.plugins.raspbot.calibration import KIND, SIDES, TURNS
from lab_os.plugins.raspbot.driver import RaspbotDesk, percent
from lab_os.plugins.raspbot.follow import LOST_S, Follower
from lab_os.plugins.raspbot.moves import APPROACH_MAX_S, LEAST_S, MOVE_MAX_S, Move, Mover
from lab_os.plugins.raspbot.moves import now as clock
from lab_os.plugins.raspbot.trip import Trip, side, wrap
from lab_os.robots.profiles import profile_for
from lab_os.speeds import LIMITS
from lab_os.stops import MARKS
from lab_os.tools import find_object as finder
from lab_os.tools.calllog import CallLog
from lab_os.tools.mcp_server import MOVE, READ, STOP, mark_ai_tool
from lab_os.tools.shots import Shot, now

TurnDirection = Literal["left", "right"]
DriveDirection = Literal["forward", "back", "sideways left", "sideways right"]
LookDirection = Literal["left", "right", "up", "down", "ahead"]
MAX_DEG, MAX_CM, MAX_LOOK_DEG = 360.0, 300.0, 180.0
Degrees = Annotated[float, Field(gt=0, le=MAX_DEG, allow_inf_nan=False)]
Centimetres = Annotated[float, Field(gt=0, le=MAX_CM, allow_inf_nan=False)]
LookDegrees = Annotated[float, Field(gt=0, le=MAX_LOOK_DEG, allow_inf_nan=False)]
SpeedPct = Annotated[float, Field(ge=1, le=100, allow_inf_nan=False)]
RobotName = Annotated[str | None, Field(description=ROBOT_FIELD)]
# raspbot_drive's directions → the controller's
DRIVE_DIRECTIONS = {
    "forward": "forward",
    "back": "back",
    "sideways left": "strafe-left",
    "sideways right": "strafe-right",
}
LOOKS = {"left": (1, 0), "right": (-1, 0), "up": (0, 1), "down": (0, -1), "ahead": (0, 0)}
SAY = {v: k for k, v in DRIVE_DIRECTIONS.items()} | {"left": "left", "right": "right"}
TURN_FIRST_DEG = 10.0  # drive_to: an object further to the side needs a turn on the spot first
AFTER_TURN_DEG = 25.0  # after that turn, the object is not further than this from the front
AWAY_DEG = 15.0  # the same during the drive: the car stops, and turns to the object
MOST_TURNS = 3  # in one drive_to
# drive_to: an object that was large a short time ago is still near, when the car is at the same
# place and looks about at it
NEAR_S, NEAR_CM, NEAR_DEG = 120.0, 30.0, 30.0
SHOW = ("near", "lost", "not_seen", "obstacle")  # drive_to's results that bring a new picture
MISSED_DEG = 8.0  # a turn that misses its goal by more says so
LOOK_STEP_DEG = 60.0  # look_around: from one picture to the next, if the camera sees this much
TURN_PART_DEG, TURN_PARTS = 90.0, 4  # look_around's turn to the back: one move is not enough
PICTURE_WAIT_S = 3.0  # a drive's before and after picture: left out after this long
THERE = (  # goes to an AI task's model after each step
    "If the goal is to drive to a thing: when it fills about half of the width of your newest "
    "picture and is ahead, you are there, also with a front distance of 80 cm. Then finish, and do "
    "not move. A chair that you see whole, from its top to its wheels, is still far away: go on."
)
TIME_OVER = (
    f"One move lasts {MOVE_MAX_S:g} s at most, and the car is not there yet. Call it again to go "
    "on."
)
TOOLS = (
    "status",
    "camera",
    "find_object",
    "look",
    "look_around",
    "turn",
    "drive",
    "drive_to",
    "approach",
    "stop",
)
# each skill's MCP tool (config/robots/raspbot.yaml)
SKILL_TOOLS = {
    "camera": "raspbot_camera",
    "look": "raspbot_look",
    "drive": "raspbot_drive",
    "turn": "raspbot_turn",
    "approach": "raspbot_approach",
}


class Refused(Exception):
    """The camera gave no picture, or the arguments are wrong: the message says why."""


class NoSkill(Refused):
    """A tool the car has no skill for (its profile)."""


@dataclass(frozen=True)
class Seen:
    """Where drive_to last saw an object that was large in the picture, on the task's path."""

    label: str
    deg: float
    x: float
    y: float
    at: float


async def _no_camera() -> AsyncIterator[bytes]:
    raise LookupError("no camera")
    yield b""


class RaspbotTools:
    """The car's tools (TOOLS). Each call is logged."""

    def __init__(
        self,
        desk: RaspbotDesk,
        snapshot: Callable[[], Awaitable[bytes]],
        calls: CallLog,
        may_move: Callable[[], bool],
        stream: Callable[[], AsyncIterator[bytes]] = _no_camera,
    ):
        self.desk, self.snapshot, self.calls = desk, snapshot, calls
        self.mover = Mover(desk, stream, may_move)
        self.profile = profile_for(getattr(desk.bot, "model", "raspbot"))
        self.trip = Trip()  # the task's path
        self.seen: Seen | None = None
        self.detector: Callable[[], object] = shared_detector  # find_object's (tests replace it)

    @property
    def name(self) -> str:
        return self.desk.bot.name

    @property
    def connected(self) -> bool:
        return self.desk.bot.connected

    def start_task(self) -> None:
        """An AI task starts on the car."""
        self.desk.start_ai_task()
        self.trip = Trip()
        self.seen = None

    # An AI task may wander (issue #658): these results are news for the model, not failed steps.
    # The task ends when `stuck()` says why.
    roams = True
    not_failures = frozenset(("obstacle", "time_limit", "near", "lost", "not_seen"))

    def stuck(self) -> str:
        return self.trip.stuck()

    def task_note(self) -> str:
        """What the task's model gets after each step."""
        return f"{self.trip.words()} {THERE}"

    robot_arg = "robot"  # its MCP tools' argument that names it (issue #781)
    # The tools for looking: a recovery does not check them (#569)
    look_tools = frozenset(
        (
            "raspbot_status",
            "raspbot_camera",
            "raspbot_find_object",
            "raspbot_look",
            "raspbot_look_around",
        )
    )

    def look_now(self) -> list[tuple[str, dict]]:
        """The tool call for a new picture, for an AI that takes over a task (issue #711)."""
        return [("raspbot_camera", {})] if self.profile.has("camera") else []

    def ai_tools(self) -> list[str]:
        """The MCP tools for this car: its status, and one for each of its skills (its
        profile). An AI task offers only these (stop is the person's: STOP)."""
        out = ["raspbot_status"]
        for skill, tool in SKILL_TOOLS.items():
            if self.profile.has(skill) and tool not in out:
                out.append(tool)
        if self.profile.has("camera"):
            out.insert(out.index("raspbot_camera") + 1, "raspbot_find_object")
            if self.profile.has("look"):
                out.append("raspbot_look_around")
            if self.profile.has("approach"):
                out.append("raspbot_drive_to")
        return out

    def _need(self, skill: str, tool: str, args: dict) -> None:
        """Refuse a tool the Raspbot has no skill for (its profile)."""
        if not self.profile.has(skill):
            why = (
                f"{self.name} ({self.profile.title}) has no {skill} skill; its skills are "
                f"{', '.join(self.profile.skills) or 'none'}."
            )
            self.calls.write(tool, args, "refused", why)
            raise NoSkill(why)

    async def _move(
        self,
        direction: str,
        stops: int,
        target: float | None = None,
        *,
        speed_pct: float | None = None,
        limit_s: float = MOVE_MAX_S,
    ) -> dict:
        """`stops`: the car's STOP count when the call began. After a new STOP, nothing drives."""
        desk = self.desk
        speed = None if speed_pct is None else speed_pct / 100
        limit_before = desk.person_limit
        said, speed = self._speed_for(direction, speed)
        if said:
            return self._answer(Move(direction, "refused", said), target)
        how = {"target": target, "speed": speed, "limit_s": limit_s}
        if KIND[direction] == "turn":
            move = await self.mover.turn(direction, stops, **how)
        else:
            move = await self.mover.run(direction, stops, slow_near=True, **how)
        self.trip.add(move, target)
        out = self._answer(move, target)
        return self._with_speed_note(out, move, speed, limit_before)

    def _with_speed_note(
        self, out: dict, move: Move, speed: float | None, limit_before: float | None
    ) -> dict:
        person = self.desk.person_limit != limit_before
        if move.started is not None and (note := self._speed_note(speed, person)):
            out["speed_note"] = note
        return out

    def _speed_for(self, direction: str, speed: float | None) -> tuple[str, float | None]:
        """Why the car would not move ("" when it does), and the speed that moves it each time."""
        low = self.desk.calibration.reliable(direction)
        if not low:
            return "", speed
        if said := self._too_slow(direction, low, speed):
            return said, speed
        return "", low if speed is None and self.desk.next_ai_speed() < low else speed

    def _too_slow(self, direction: str, low: float, speed: float | None) -> str:
        """Why the car would not move each time at this speed, or ""."""
        what = f"The car goes {SAY[direction]} each time only from {percent(low)} %"
        if self.desk.ai_limit < low:
            return (
                f"{what}, and your limit is {percent(self.desk.ai_limit)} %. Ask the person to "
                f"raise the Speed slider or {LIMITS.limit_name(self.name)}."
            )
        if speed is not None and speed < low:
            return f"{what}: give speed_pct {percent(low)} or more."
        return ""

    def _answer(self, move: Move, target: float | None) -> dict:
        """What really happened, for the AI."""
        desk, cal = self.desk, self.desk.calibration
        speed = move.speed if move.started is not None else desk.speed
        out = {
            "result": move.result,
            "distance_mm": desk.bot.fresh_distance_mm,
            "message": move.message,
            "speed_pct": percent(speed),
        }
        if move.started is None:
            return out
        turn = KIND[move.direction] == "turn"
        amount = round(move.amount, 1)
        out |= {"turned_deg": amount} if turn else {"driven_cm": amount}
        if not turn:
            out["drift"] = "not seen" if move.turned_deg is None else side(move.turned_deg)
            if move.ahead_cm is not None and move.direction in SIDES:
                out["forward_cm"] = round(move.ahead_cm, 1)
        why = ""
        if not cal.measured:
            why = "the car has no calibration (a person starts it on the Raspbot Control page)"
        elif not move.seen:
            by = "camera" if turn or move.direction in SIDES else "distance sensor"
            why = f"the {by} could not follow the move, so this is from the time"
        elif not cal.at(move.direction, speed).measured:
            why = "the calibration did not measure this speed"
        out["how"] = f"estimate: {why}" if why else "measured"
        if target is not None and move.result in ("done", "time_limit") and amount < target / 5:
            out["message"] = "The car hardly moved. Is it stuck, or is the speed too low?"
        elif move.result == "time_limit" and target is not None:
            out["message"] = f"One move lasts {MOVE_MAX_S:g} s at most: it ended before the target."
        if turn and target is not None and abs(missing := round(target - amount, 1)) > MISSED_DEG:
            out["missing_deg"] = missing
            if move.result in ("done", "time_limit"):
                said = (
                    f"{missing:g}° of the {target:g}° are missing."
                    if missing > 0
                    else f"The car turned {-missing:g}° too far."
                )
                out["message"] = f"{said} {out['message']}".strip()
        return out

    def _speed_note(self, asked: float | None, person_moved: bool) -> str:
        """Why the car did not drive at the speed that the AI chose, or ""."""
        desk = self.desk
        if not person_moved and (asked is None or asked <= desk.ai_limit):
            return ""
        limit = f"{percent(desk.ai_limit)} %"
        if desk.ai_limit < desk.limit:
            return (
                f"A person set the Speed slider to {limit}: you can't drive faster. If the task "
                "needs more speed, ask the person to raise the slider."
            )
        name = LIMITS.limit_name(self.name)
        return (
            f"{name} is {limit}: you can't drive faster. If the task needs more speed, ask the "
            f"person to raise {name}."
        )

    async def _picture(self) -> dict[str, bytes]:
        """The camera's picture for the log ({car: JPEG}), or none: it never holds a drive up."""
        if not self.profile.has("camera"):
            return {}
        try:
            return {self.name: await asyncio.wait_for(self.snapshot(), PICTURE_WAIT_S)}
        except (LookupError, TimeoutError, OSError):
            return {}

    async def _logged_move(
        self, tool: str, args: dict, direction: str, target: float | None = None, **kw
    ) -> dict:
        return await self._logged(
            tool, args, lambda stops: self._move(direction, stops, target, **kw)
        )

    async def _logged(self, tool: str, args: dict, move: Callable[[int], Awaitable[dict]]) -> dict:
        """Do `move(stops)`, with a picture before and after it in the log."""
        stops = self.desk.stops  # a STOP during the first picture ends it too (issue #625)
        before = await self._picture()
        out = await move(stops)
        after = await self._picture()
        pictures = {}
        if before or after:
            pictures = {
                "before": self.calls.save_pictures("before", before),
                "after": self.calls.save_pictures("after", after),
            }
        self.calls.write(tool, args, out["result"], out, pictures)
        if pictures:
            out = out | {
                "pictures": {
                    when: [self.calls.picture_path(n) for n in names.values()]
                    for when, names in pictures.items()
                }
            }
        return out

    def _status(self) -> dict:
        """The car's status, with the speeds in percent, as the move tools take them."""
        status = self.desk.status()
        limit = status.pop("person_limit")
        status |= {"speed_pct": percent(status.pop("speed"))} | LIMITS.for_ai(self.name)
        return status | {
            "person_set_limit": limit is not None,
            "person_limit_pct": None if limit is None else percent(limit),
        }

    def _exact(self) -> dict:
        """What the AI needs to know for exact moves: the calibration."""
        cal = self.desk.calibration
        sides = (SAY[d] for d in SIDES)
        out = {
            "calibration": cal.date or "none: the numbers of the moves are estimates",
            "drive_directions": ["forward", "back", *(sides if cal.sideways else ())],
            "lowest_speed_pct": {
                f"turn {d}" if d in TURNS else SAY[d]: percent(cal.reliable(d))
                for d in cal.lowest
                if d not in SIDES or cal.sideways
            },
        }
        if cal.measured:
            at = self.desk.next_ai_speed()
            turn, drive = cal.at("right", at), cal.at("forward", at)
            out["at_this_speed"] = {
                "speed_pct": percent(at),
                "turn_deg_per_s": round(turn.rate),
                "drive_cm_per_s": round(drive.rate, 1),
            }
        return out | self._looks()

    async def status(self) -> dict:
        status = self._status() | self._exact() | self.profile.summary()
        return self.calls.write("raspbot_status", {}, "ok", status)["result"]

    async def camera(self) -> dict:
        self._need("camera", "raspbot_camera", {})
        looks = self.desk.looks
        try:
            jpeg = await self.snapshot()
        except LookupError as e:
            self.calls.write("raspbot_camera", {}, "refused", str(e))
            raise Refused(str(e)) from e
        taken = now()
        self.calls.write("raspbot_camera", {}, "ok", {"bytes": len(jpeg)})
        return await self._shot(jpeg, looks, taken)

    async def _shot(self, jpeg: bytes, looks: tuple[float, float], taken: float) -> dict:
        """A picture for the AI, with what its label needs."""
        return {
            "camera": self.name,
            "direction": marks.looks_words(looks),
            "taken": taken,
            "image_jpeg": await self._marked(jpeg, looks),
        }

    async def _marked(self, jpeg: bytes, looks: tuple[float, float]) -> bytes:
        """The picture with the scale in degrees and the front distance under it."""
        focal, mm = self.desk.calibration.focal, self.desk.bot.fresh_distance_mm
        return await self.mover.compute(marks.mark, jpeg, focal, looks, mm)

    async def look_around(self, behind: bool = False) -> dict:
        """Pictures of every side, with their directions: the camera turns, and for `behind` the car
        turns too. The JPEGs are under "images_jpeg", and what their labels need (`Shot`) under
        "shots"; "camera" is the car's name."""
        args = {"behind": behind}
        for skill in ("look", "camera", *(("turn",) if behind else ())):
            self._need(skill, "raspbot_look_around", args)
        stops, owner = self.desk.stops, object()
        sees = sight.width_deg(self.desk.calibration.focal)
        step = min(LOOK_STEP_DEG, 5 * math.floor(sees / 5))
        shots: list[tuple[float, bytes]] = []  # (the direction from the first front, the picture)
        about: list[dict] = []
        turned, why = 0.0, None
        for half in range(2 if behind else 1):
            if half:
                turned, why = await self._turn_to_the_back(stops)
            for pan in (step, 0, -step):
                why = why or self.mover.why_not(stops)
                if not why and (message := await self.mover.look(owner, pan, 0)):
                    why = "refused", message
                if why:
                    break
                looks = self.desk.looks
                if not (jpeg := await self.mover.jpeg()):
                    why = "refused", "The Raspbot's camera does not answer."
                    break
                about.append({"direction": marks.looks_words(looks), "taken": now()})
                shots.append((turned - looks[0], await self._marked(jpeg, looks)))
        why = why or self.mover.why_not(stops)
        if not why:
            await self.mover.look(owner, 0, 0)
        result, message = why or ("done", "")
        out = {
            "result": result,
            "message": message,
            "pictures": [
                f"Picture {n}: {side(wrap(deg - turned))}" for n, (deg, _) in enumerate(shots, 1)
            ],
            "directions": "from the car's front as it is now, to the middle of each picture",
            "distance_mm": self.desk.bot.fresh_distance_mm,
        }
        if behind:
            out["turned"] = side(turned)
        self.calls.write("raspbot_look_around", args, result, out)
        jpegs = [jpeg for _, jpeg in shots]
        return out | {"camera": self.name, "images_jpeg": jpegs, "shots": about}

    async def _turn_to_the_back(self, stops: int) -> tuple[float, tuple[str, str] | None]:
        """Turn the car around in a few moves. Returns how far it came, and why it ended early."""
        turned = 0.0
        for _ in range(TURN_PARTS):
            part = min(TURN_PART_DEG, 180 - turned)
            if part < 10:
                break
            out = await self._move("right", stops, part)
            turned += out.get("turned_deg", 0.0)
            if out["result"] not in ("done", "time_limit"):
                return turned, (out["result"], out["message"])
        return turned, None

    async def find_object(self, label: str, camera: str | None = None) -> dict:
        """Find an object by its name in the car's camera picture: picture places only."""
        args = {"label": label}
        self._need("camera", "raspbot_find_object", args)
        try:
            if camera not in (None, self.name):
                raise Refused(f"{self.name} has one camera, its own: leave out camera")
            finder.check_label(label)
            looks = self.desk.looks
            jpeg = await self.snapshot()
            detector = await self.mover.compute(self.detector)
            out = await self._matches(detector, jpeg, label)
            self._directions(out, looks)
            if not out["found"]:
                out["message"] = (
                    f"The detector found no {label}. It can still be there: the detector "
                    "misses things, most of all a thing that is very near. Look at a new picture "
                    "yourself (raspbot_camera) before you say that it is not there."
                )
        except (LookupError, FileNotFoundError, finder.NotFound, Refused) as e:
            self.calls.write("raspbot_find_object", args, "refused", str(e))
            raise Refused(str(e)) from e
        return self.calls.write("raspbot_find_object", args, "ok", out)["result"]

    async def _matches(self, detector, jpeg: bytes, label: str) -> dict:
        return await self.mover.compute(finder.look, detector, jpeg, label, self.name, None)

    def _directions(self, out: dict, looks: tuple[float, float]) -> None:
        """Each match's direction from the car's front, for raspbot_turn."""
        cal, w, h = self.desk.calibration, out["width_px"], out["height_px"]
        for one in out["found"]:
            x, y = one["picture_px"]["x"] / w - 0.5, (one["picture_px"]["y"] - h / 2) / w
            one["from_front"] = side(sight.direction_deg(x, y, cal.focal, *looks))
        out["from_front"] = (
            "the direction from the car's front: turn by it with raspbot_turn. "
            + ("Measured" if cal.measured else "An estimate: the car has no calibration")
            + "."
        )

    @staticmethod
    def _speed_arg(speed_pct: float | None) -> dict:
        """The speed as an argument ({} without one). Refused when it is wrong."""
        if speed_pct is None:
            return {}
        if not isinstance(speed_pct, int | float) or not 1 <= speed_pct <= 100:
            raise Refused(f"speed_pct {speed_pct!r}: give 1 to 100")
        return {"speed_pct": speed_pct}

    @staticmethod
    def _amount(name: str, value, most: float) -> float:
        if isinstance(value, bool) or not isinstance(value, int | float) or not 0 < value <= most:
            raise Refused(f"{name} {value!r}: give more than 0 and at most {most:g}")
        return value

    async def turn(self, direction: str, degrees: float, speed_pct: float | None = None) -> dict:
        speed = self._speed_arg(speed_pct)
        if direction not in TURNS:
            raise Refused(f"direction {direction!r}: give left or right")
        args = {"direction": direction, "degrees": degrees} | speed
        self._need("turn", "raspbot_turn", args)
        self._amount("degrees", degrees, MAX_DEG)
        return await self._logged_move("raspbot_turn", args, direction, degrees, **speed)

    async def drive(
        self,
        direction: str,
        cm: float | None = None,
        speed_pct: float | None = None,
        seconds: float | None = None,
    ) -> dict:
        speed = self._speed_arg(speed_pct)
        if direction in TURNS:
            raise Refused(f"drive {direction}: to turn, use turn with degrees")
        if direction not in DRIVE_DIRECTIONS:
            raise Refused(f"direction {direction!r}: give {', '.join(DRIVE_DIRECTIONS)}")
        if seconds is not None or cm is None:
            raise Refused("the Raspbot drives by centimetres: give cm, not seconds")
        args = {"direction": direction, "cm": cm} | speed
        self._need("drive", "raspbot_drive", args)
        self._amount("cm", cm, MAX_CM)
        way = DRIVE_DIRECTIONS[direction]
        if way in SIDES and not self.desk.calibration.sideways:
            why = self.desk.calibration.no_side or "The car has no calibration for it."
            self.calls.write("raspbot_drive", args, "refused", why)
            raise Refused(f"The car cannot drive sideways by centimetres. {why}")
        return await self._logged_move("raspbot_drive", args, way, cm, **speed)

    async def look(self, direction: str, degrees: float | None = None) -> dict:
        """Turn the camera only."""
        if direction not in LOOKS:
            raise Refused(f"direction {direction!r}: give {', '.join(LOOKS)}")
        args = {"direction": direction} | ({} if degrees is None else {"degrees": degrees})
        self._need("look", "raspbot_look", args)
        ahead = direction == "ahead"
        if not ahead:
            self._amount("degrees", degrees, MAX_LOOK_DEG)
        desk = self.desk
        why = self.mover.why_not(desk.stops)
        before = desk.looks
        pan, tilt = (0, 0) if ahead else (n * degrees for n in LOOKS[direction])
        message = why[1] if why else ""
        if not why:
            message = await self.mover.look(object(), pan, tilt, relative=not ahead)
        result = why[0] if why else "refused" if message else "done"
        turned = abs(desk.looks[0] - before[0]) + abs(desk.looks[1] - before[1])
        out = {"result": result, "message": message} | self._looks()
        if result == "done" and not ahead and turned < degrees - 0.5:
            out["message"] = f"The camera turned only {turned:.0f}°: this is its end."
        return self.calls.write("raspbot_look", args, result, out)["result"]

    def _looks(self) -> dict:
        """Where the camera looks, from the car's front."""
        pan, tilt = self.desk.looks
        return {"camera_direction": side(-pan), "camera_up_deg": round(tilt, 1)}

    async def approach(self, speed_pct: float | None = None) -> dict:
        speed = self._speed_arg(speed_pct)
        self._need("approach", "raspbot_approach", speed)
        return await self._logged_move(
            "raspbot_approach", speed, "forward", limit_s=APPROACH_MAX_S, **speed
        )

    async def drive_to(self, label: str, speed_pct: float | None = None) -> dict:
        """Drive to an object by its name: the camera steers the car."""
        args = {"label": label} | self._speed_arg(speed_pct)
        for skill in ("approach", "turn", "camera"):
            self._need(skill, "raspbot_drive_to", args)
        stops = self.desk.stops
        try:
            finder.check_label(label)
            detector = await self.mover.compute(self.detector)
            finder.words_for(detector, label)
        except (FileNotFoundError, finder.NotFound) as e:
            self.calls.write("raspbot_drive_to", args, "refused", str(e))
            raise Refused(str(e)) from e
        speed = None if speed_pct is None else speed_pct / 100

        async def go(_stops: int) -> dict:  # a STOP while the detector loads counts too
            return await self._drive_to(label, detector, stops, speed)

        out = await self._logged("raspbot_drive_to", args, go)
        if out["result"] in SHOW:
            with contextlib.suppress(LookupError, TimeoutError, OSError):
                looks = self.desk.looks
                jpeg = await asyncio.wait_for(self.snapshot(), PICTURE_WAIT_S)
                out |= await self._shot(jpeg, looks, now())
        return out

    def _remember(self, label: str, follower: Follower) -> None:
        """Keep where the object was, if it was large. For the next drive_to, also after a turn."""
        if follower.large:
            trip = self.trip
            self.seen = Seen(label, trip.turn + follower.deg, trip.x, trip.y, clock())
        elif follower.seen_at > -math.inf:
            self.seen = None  # it is far away now

    def _still_near(self, label: str) -> bool:
        """The last drive_to saw this object large, and the car still stands in front of it."""
        seen, trip = self.seen, self.trip
        return (
            seen is not None
            and seen.label == label
            and clock() - seen.at <= NEAR_S
            and math.dist((seen.x, seen.y), (trip.x, trip.y)) <= NEAR_CM
            and abs(wrap(seen.deg - trip.turn)) <= NEAR_DEG
        )

    async def _drive_to(self, label: str, detector, stops: int, speed: float | None) -> dict:
        desk, mover, limit_before = self.desk, self.mover, self.desk.person_limit

        def ended(result: str, message: str) -> dict:
            return self._answer(Move("forward", result, message), None)

        said, speed = self._speed_for("forward", speed)
        if said:
            return ended("refused", said)
        if why := mover.why_not(stops):
            return ended(*why)
        if message := await mover.look(object(), 0, 0):
            return ended("refused", message)
        speed = desk.next_ai_speed() if speed is None else speed
        near = (
            f"The detector does not find the {label} now. Before, the {label} was large in the "
            "picture, so it is probably directly in front of the car, too near for the detector. "
            f"Look at the new picture yourself. If you see the {label} large and straight ahead, "
            "the car is there, also when the front distance is long (the sensor looks between thin "
            "legs). If not, turn by the scale under the picture, and drive a short way."
        )
        look_yourself = (
            f"The {label} can still be there: look at the new picture yourself. If you see it, "
            "turn by the scale under the picture (raspbot_turn) and drive a short way "
            "(raspbot_drive)."
        )
        turned = driven = 0.0
        left, turns = MOVE_MAX_S, 0  # the time for all its moves together, and the turns so far

        def unseen(result: str, message: str) -> dict:
            if why := mover.why_not(stops):
                return ended(*why)
            if follower.problem:
                return ended("refused", follower.problem)
            self._remember(label, follower)
            return so_far(result, message)

        def so_far(result: str, message: str) -> dict:
            out = ended(result, message) | {"turned": side(turned)}
            return out | ({"driven_cm": round(driven, 1)} if driven else {})

        def away() -> bool:
            return turns < MOST_TURNS and abs(follower.deg) > AWAY_DEG

        def go_on() -> bool:
            return mover.why_not(stops) is None

        async def look(jpeg: bytes) -> dict:
            return await self._matches(detector, jpeg, label)

        async with Follower(mover.stream, look, desk.calibration) as follower:
            if not await follower.find(go_on=go_on):
                if self._still_near(label):
                    return unseen("near", near)
                return unseen(
                    "not_seen",
                    f"The detector found no {label} in front of the car, so the car did not move. "
                    f"{look_yourself} If you do not see it, look around.",
                )
            while True:
                if left < LEAST_S:
                    self._remember(label, follower)
                    out = so_far("time_limit", TIME_OVER)
                    return out | {"object_from_front": side(follower.deg)}
                if abs(deg := follower.deg) > TURN_FIRST_DEG and turns < MOST_TURNS:
                    way = "right" if deg > 0 else "left"
                    low = desk.calibration.reliable(way)
                    if low and (said := self._too_slow(way, low, None)):
                        return so_far("refused", said)
                    follower.pause()
                    turn = await mover.turn(
                        way, stops, target=abs(deg), speed=max(speed, low), limit_s=left
                    )
                    turns += 1
                    self.trip.add(turn, abs(deg))
                    turned += turn.amount if deg > 0 else -turn.amount
                    left -= turn.drove_s
                    if turn.result != "done":
                        message = (
                            turn.message or f"The car did not turn to the {label}. Call it again."
                        )
                        return so_far(turn.result, message)
                    if not await follower.find(AFTER_TURN_DEG, go_on):
                        if follower.large:  # the car turned to it
                            return unseen("near", near)
                        message = f"The detector does not see the {label} after the turn."
                        return unseen("lost", f"{message} {look_yourself}")
                    continue
                move = await mover.run(
                    "forward",
                    stops,
                    speed=speed,
                    limit_s=left,
                    guide=follower,
                    enough=away,
                    slow_near=True,
                )
                left -= move.drove_s
                driven += move.amount
                turned += move.turned_deg or 0.0
                if move.result != "done":
                    break
                self.trip.add(move)  # the object is far from the middle: turn to it, and go on
                if not await follower.find(AFTER_TURN_DEG, go_on, about=follower.deg):
                    message = f"The detector does not see the {label} any more."
                    return unseen("lost", f"{message} {look_yourself}")
        at_end = move.ended - follower.seen_at <= LOST_S
        arrived = move.result == "obstacle" and at_end and follower.ahead
        middle = follower.ahead or abs(follower.deg) <= AWAY_DEG
        is_near = move.result == "lost" and not follower.problem and follower.large and middle
        self.trip.add(move, arrived=arrived or is_near)
        self._remember(label, follower)
        out = self._answer(move, None)
        out.pop("drift", None)
        out["turned"] = side(turned)
        if "driven_cm" in out or driven:
            out["driven_cm"] = round(driven, 1)
        out["object_from_front"] = side(follower.deg)
        if arrived:
            out["result"] = "arrived"
            out["message"] = (
                f"The car stands in front of something, and the {label} is straight ahead in the "
                "picture. Check it in a picture."
            )
        elif move.result == "obstacle":
            out["message"] = (
                f"Something is in front of the car, and the detector does not see the {label} "
                f"straight ahead. Look at the new picture yourself. If it is the {label}, the car "
                "is there. Is it another thing? Drive around it."
            )
        elif is_near:
            out["result"], out["message"] = "near", near
        elif move.result == "lost":
            out["message"] = (
                f"The detector did not see the {label} any more, so the car stopped. "
                f"{look_yourself}"
            )
        elif move.result == "time_limit":
            out["message"] = TIME_OVER
        return self._with_speed_note(out, move, speed, limit_before)

    async def stop(self) -> dict:
        await self.desk.stop("AI tool")
        return self.calls.write("raspbot_stop", {}, "ok", self._status())["result"]

    async def call(self, tool: str, **args) -> dict:
        """A tool by its name (TOOLS), for a program."""
        if tool not in TOOLS:
            raise Refused(f"{self.name} has no {tool} tool; its tools are {', '.join(TOOLS)}")
        with MARKS.request():  # an AI's request: a STOP ends it
            return await getattr(self, tool)(**args)


def add_raspbot_tools(server: MCPServer, cars: list[RaspbotTools]) -> None:
    """Register the tools, one set for every car. They share each page's controller and stream."""
    by_name = {car.name: car for car in cars}

    async def run(tool: str, robot: str | None, **args) -> dict:
        try:
            car = by_name[which_robot(by_name, robot, "Raspbot")]
            return await car.call(tool, **args)
        except (NoSkill, WhichRobot) as e:
            raise ToolError(f"Refused: {e}") from e
        except Refused as e:
            raise ToolError(str(e)) from e

    @server.tool(annotations=READ)
    async def raspbot_status(robot: RobotName = None) -> dict:
        """Read the Raspbot's connection, control, motion, camera and front distance in mm,
        and its skills (drive, turn, look, approach, camera): a tool it has no skill for is refused.
        Also the speed (speed_pct), your limit (speed_limit_pct: the lower of the car's Max
        Speed, max_speed_pct, and the lab's master_max_speed_pct), and whether a person set a
        lower limit with the Speed slider (person_set_limit, person_limit_pct). "calibration" is
        the date when the car measured itself, "none" without one. "lowest_speed_pct": a slower
        move is refused, because the car does not move each time. "drive_directions": what
        raspbot_drive can do now. "camera_direction" and "camera_up_deg": where the camera looks
        from the car's front."""
        return await run("status", robot)

    @server.tool(annotations=READ)
    async def raspbot_camera(robot: RobotName = None) -> Image:
        """See one JPEG picture from the Raspbot's camera. Keep the robot still while looking.
        Under the picture is a scale: the degrees to the left and right of the car's front, and the
        front distance. To go to a thing that you see, read the degrees under its middle, and turn
        by them with raspbot_turn. What you see counts more than the object detector."""
        r = await run("camera", robot)
        return Shot(r["image_jpeg"], r["camera"], r["direction"], r["taken"])

    @server.tool(annotations=READ)
    async def raspbot_find_object(label: str, robot: RobotName = None) -> dict:
        """Find an object by its name ("cup", "blue cube") in the Raspbot's camera picture, with
        the brain's object detector. Returns each match, the surest first, with its place in the
        picture ("picture_px", the box's middle, and "box_px") and its direction from the car's
        front ("from_front", for example "12° left": turn by that with raspbot_turn). This camera
        has no table map. A name the detector has no word for is refused with its words.
        The detector makes mistakes. No match means that the detector did not find it, not that it
        is not there: a thing that is very near is hard for it. Look at a picture yourself."""
        return await run("find_object", robot, label=label)

    @server.tool(annotations=MOVE)
    async def raspbot_look(
        ctx: Context,
        direction: LookDirection,
        degrees: LookDegrees | None = None,
        robot: RobotName = None,
    ) -> dict:
        """Turn only the camera by degrees, from where it looks now: left, right, up or down. The
        car does not move. "ahead" (no degrees): straight ahead. A turn and a drive first turn the
        camera straight ahead by themselves. Returns where the camera looks from the car's front."""
        mark_ai_tool(ctx)
        return await run("look", robot, direction=direction, degrees=degrees)

    @server.tool(annotations=MOVE)
    async def raspbot_look_around(
        ctx: Context, behind: bool = False, robot: RobotName = None
    ) -> list:
        """Look around in one call: 3 pictures (left, ahead, right), each with its direction from
        the car's front and a scale in degrees. Only the camera turns. behind true: the car also
        turns around on the spot (the sides must be clear), and you get 3 more pictures. The car
        then looks to where its back was; every direction is from its front as it is now."""
        mark_ai_tool(ctx)
        out = await run("look_around", robot, behind=behind)
        images, name = zip(out.pop("images_jpeg"), out.pop("shots"), strict=True), out.pop("camera")
        return [out, *(Shot(jpeg, name, **about) for jpeg, about in images)]

    @server.tool(annotations=MOVE)
    async def raspbot_turn(
        ctx: Context,
        direction: TurnDirection,
        degrees: Degrees,
        speed_pct: SpeedPct | None = None,
        robot: RobotName = None,
    ) -> dict:
        """Turn the car on the spot to the left or right by degrees, then stop. The brain follows
        the turn in the camera pictures, and turns the rest when the car stopped too early. One turn
        lasts 5 s at most, then it ends and says how far it came. Returns "turned_deg" (what really
        happened), "missing_deg" (only when it missed by more than 8°; negative: it went too far),
        "how" ("measured", or "estimate" with why) and the front distance. The car has no distance
        sensor at its sides or its back: a person checks the clearance. speed_pct: as for
        raspbot_drive.
        To turn to a thing in a picture: read the degrees under its middle on the scale. For
        example, its middle is above "10° right": direction "right", degrees 10."""
        mark_ai_tool(ctx)
        return await run("turn", robot, direction=direction, degrees=degrees, speed_pct=speed_pct)

    @server.tool(annotations=MOVE)
    async def raspbot_drive(
        ctx: Context,
        direction: DriveDirection,
        cm: Centimetres,
        speed_pct: SpeedPct | None = None,
        robot: RobotName = None,
    ) -> dict:
        """Drive straight by centimetres, then stop: forward or back, and sideways when
        raspbot_status lists it in "drive_directions". The brain holds the direction with the
        camera. One move lasts 5 s at most, then it ends and says how far it came. Forward also
        ends at 20 cm in front of an object ("obstacle"), and needs a current distance. From 1 m
        before an object, the brain drives slower by itself.
        Returns "driven_cm" (what really happened), "drift" (the turn that nobody asked for), "how"
        ("measured", or "estimate" with why) and the front distance. Check the camera and the
        distance first. The car has no distance sensor at its sides or its back: a person checks
        the clearance there.
        speed_pct: the speed, from 1 (slow) to speed_limit_pct (raspbot_status). Without it,
        the speed stays as it is (or goes up to the lowest that moves the car); you start at 25. A
        person can change the speed at any time, also during a move. You can lower Max Speed
        (set_max_speed). When the task needs more speed, raise it with the same tool: the brain asks
        a person each time."""
        mark_ai_tool(ctx)
        return await run("drive", robot, direction=direction, cm=cm, speed_pct=speed_pct)

    @server.tool(annotations=MOVE)
    async def raspbot_drive_to(
        ctx: Context, label: str, speed_pct: SpeedPct | None = None, robot: RobotName = None
    ) -> list:
        """Drive to an object by its name ("chair", "backpack"; the names of raspbot_find_object, so
        "chair" and not "red chair": with more than one chair, turn to the red one first).
        The brain finds it in the camera's picture, turns to it, and steers so that it stays in the
        middle. If it gets far from the middle, the car stops, turns to it and goes on. The
        object must be in the picture with the camera straight ahead: turn to it first.
        With more than one, it takes the one that is nearest to the car's front.
        "arrived": the object is in front of the car, at the front sensor's 20 cm. "time_limit": the
        5 s of one move are over: call it again to go on. "near": the object was large in the
        picture, and then the detector lost it. It is probably directly in front of the car (the
        sensor looks between a chair's legs). "lost": the detector did not see the object for 0.5 s.
        "not_seen": the detector did not find it, and the car did not move. "obstacle": something is
        in front of the car, and the detector does not see the object there.
        With these four you get a new picture. It counts more than the detector: when you see the
        object large and straight ahead, at about 30 to 60 cm, the car is there. When you see it
        further away, turn to it by the scale under the picture, and use raspbot_drive.
        speed_pct: as for raspbot_drive."""
        mark_ai_tool(ctx)
        out = await run("drive_to", robot, label=label, speed_pct=speed_pct)
        if "image_jpeg" not in out:
            return [out]
        about = {k: out.pop(k) for k in ("camera", "direction", "taken")}
        return [out, Shot(out.pop("image_jpeg"), **about)]

    @server.tool(annotations=MOVE)
    async def raspbot_approach(
        ctx: Context, speed_pct: SpeedPct | None = None, robot: RobotName = None
    ) -> dict:
        """Drive straight toward an object already aligned ahead, with no distance to give (for a
        distance, use raspbot_drive; for an object that the detector knows, raspbot_drive_to).
        Stop at the front sensor's 20 cm threshold, on loss of the reading, or after at most 10
        seconds. Inspect the camera first. An obstacle result means the sensor saw an object, which
        may be a different one. From 1 m before it, the car drives slower.
        speed_pct: as for raspbot_drive."""
        mark_ai_tool(ctx)
        return await run("approach", robot, speed_pct=speed_pct)

    @server.tool(annotations=STOP)
    async def raspbot_stop(robot: RobotName = None) -> dict:
        """Stop the Raspbot now, whoever has control. Only this robot stops. It does not press a
        person's STOP button, and it cannot press a Resume."""
        return await run("stop", robot)
