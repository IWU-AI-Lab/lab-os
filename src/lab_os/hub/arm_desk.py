"""The hub's assistant moves the arm (preview 4, 2026-11-20): "Move the arm to home" and "Hand me
the cube".

The arm's AI mode decides (issue #777): in Ask, a person says yes once for each request; in
Read-only, nothing moves. Never on a public venue, and only for a question asked on the brain's own
computer, like visitor mode (other screens may be in a hallway). The AI
decides when to use the tools; it never chooses the motion:
- `move_arm_to_pose`: one of poses.yaml's named poses.
- `hand_me_the_cube`: the brain finds the blue cube with `find_object`, as the AI tools do: all
  the arm's cameras at the same time, by the object detector and by its colour (issue #692; the
  chat model takes text only). Only when no camera sees it, `search_for_object` moves the arm to
  look at the other parts of the table with the wrist camera. It picks the cube with `pick_at`
  (the wrist camera looks once more above it) and holds it out at the `handover` pose
  (config/handover.yaml).
- `let_go_of_the_cube`: opens the gripper when the person says so. It is the end of the same task as
  the hand-over, so it asks no second question.
The assistant says only what is true (issue #693): at the start, that the arm begins to bring
the cube. At the end, the brain shows and says the result on the screen that asked (`tell`): the
cube is held out, or it did not work and why, in one sentence. "Let go" is offered only when the
arm holds the cube.
With more than one arm connected, the assistant names the arm (issue #784): a call without a name is
refused, and the answer names the arms. "Let go" is for the arm that holds the cube.
Every move is a robot tool call (lab_os.tools.robot): the same checks as an AI tool's (the soft
limits, the per-call steps, the floor, the arm's Speed, one controller at a time), on the AI
Control page. STOP ends the whole request at any step, also while it waits for a picture: no
later step moves the arm (issue #625). A named pose is one smooth move, without the per-call
steps (quick job 118). The moves run in the background: the answer doesn't wait.
"""

import asyncio
import json
import logging
import math
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

import yaml

from lab_os import config
from lab_os.ai.tools import REPLACED, STOPPED
from lab_os.new_arm import NEW_ARM
from lab_os.permissions import PERMISSIONS, no_question
from lab_os.plugins.base import WhichRobot
from lab_os.stops import MARKS
from lab_os.tools import colour_search
from lab_os.tools.arm_tools import ArmTools
from lab_os.tools.robot import ENDED, Refused, RobotTools

log = logging.getLogger(__name__)

MOVE, HAND, LET_GO = "move_arm_to_pose", "hand_me_the_cube", "let_go_of_the_cube"
FILE = "handover.yaml"
STOPPED_SAY = "The request stopped. The arm does not move any more."
HELD_OUT = "The cube is held out for you. Say 'let go' when you have it."
NEARER_CM = 0.1  # a move_to again that brings the arm less than this nearer: no more tries


class NoSetup(Exception):
    """No config/handover.yaml, or one that can't be read. The message says which and why."""


@dataclass(frozen=True)
class HandOver:
    object: str  # the name that find_object looks for ("blue cube")
    height_cm: float  # its height: the cubes' side (config/colours.yaml)
    pose: str
    release_open_pct: float


def load(file: Path | None = None) -> HandOver:
    file = file or config.shared_path(FILE)
    try:
        raw = config.parse_yaml(file.read_text()) or {}
        return HandOver(
            object=str(raw.get("object", "blue cube")),
            height_cm=colour_search.load().cube_cm,
            pose=str(raw.get("pose", "handover")),
            release_open_pct=float(raw.get("release_open_pct", 100)),
        )
    except FileNotFoundError as e:
        raise NoSetup(f"{e.filename} doesn't exist") from None
    except (OSError, yaml.YAMLError, KeyError, TypeError, ValueError) as e:
        raise NoSetup(f"can't read {file}: {e}") from None


def _tool(name: str, description: str, parameters: dict | None = None) -> dict:
    params = parameters or {"type": "object", "properties": {}}
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": params},
    }


class NoCube(Exception):
    """The cube can't be found or reached. The message is a sentence for the person."""


class Stopped(Exception):
    """STOP came during this request: no later step runs (issue #625)."""


def out_of_reach(x: float, y: float) -> NoCube:
    return NoCube(
        f"the cube is at about ({x:g}, {y:g}) cm from the arm's base, where the arm can't pick "
        "it up. Ask the person to put it nearer, about 20 cm in front of the arm."
    )


def _after_ready(robot: RobotTools) -> dict:
    """The joints the hand-over starts its pick from: the arm at `ready`."""
    return robot.arm.read_joints() | robot.poses.get("ready", {})


def _cameras(names: list[str]) -> str:
    """ "the stand camera and the wrist camera" """
    return " and ".join(f"the {n.rsplit('-cam-', 1)[-1]} camera" for n in names)


class ArmDesk:
    """The assistant's arm tools. `robot`: every open arm's robot tools (or one arm's); `setup()`:
    config/handover.yaml; `say(text)`: say a sentence aloud, for a STOP that comes after the answer;
    `tell(text, screen)`: show and say a sentence on the screen that asked (the hand-over's result,
    issue #693)."""

    moves = frozenset((MOVE, HAND, LET_GO))  # not after a STOP in the same question
    wants_screen = True  # Actions.call passes the screen that asked

    def __init__(
        self,
        robot: ArmTools | RobotTools,
        setup: Callable[[], HandOver] = load,
        say: Callable[[str], Awaitable[object]] | None = None,
        tell: Callable[[str, object], Awaitable[object]] | None = None,
    ):
        self.arms = ArmTools.of(robot)
        self.robot = self.arms.right  # the arm of the request that runs, or of the last one
        self.setup, self.say = setup, say
        self.tell = tell
        self.screen = None  # the screen that asked for the running request
        self.task: asyncio.Task | None = None
        self.doing = ""  # what the running move is doing, for "still busy"
        self.holding = False  # `robot` holds the cube out at the hand-over pose
        self._handed: dict[str, int] | None = (
            None  # the STOPs when a person permitted the hand-over
        )
        self.last = "nothing yet"  # how the last request ended

    def allowed(self, local: bool) -> bool:
        """Asked on the brain's own computer, and not a public venue."""
        return local and not self.robot.venue.public

    def tools(self, local: bool) -> list[dict]:
        if not self.allowed(local):
            return []
        poses = sorted({p for r in self.arms for p in r.poses})
        # with one arm connected, there is no name to give
        names = [r.name for r in self.arms if r.connected]
        named = {"type": "string", "enum": names, "description": "the arm's name"}
        which = {"arm": named} if len(names) > 1 else {}
        any_arm = {"type": "object", "properties": which, "required": list(which)}
        pose = {
            "type": "object",
            "properties": {"pose": {"type": "string", "enum": poses}} | which,
            "required": ["pose", *which],
        }
        return [
            _tool(
                MOVE,
                "Move the robot arm to one of its named poses, slowly, with the robot's safety "
                "checks: home (folded, where it rests), ready (the working pose, reaching "
                "forward), handover (held out to a person). Use it when someone asks you to move "
                "the arm to one of them. It starts the move and returns at once: say in a few "
                "words what the arm does now. STOP on any screen stops it.",
                pose,
            ),
            _tool(
                HAND,
                "Pick up the blue cube from the table and hold it out to the person (about half a "
                "minute). The cameras find the cube first (the arm may move to look); if they "
                "can't, the result says why: "
                "tell the person. Use it when someone asks you to hand them, give them or fetch "
                "the cube. The brain tells the person the result when the arm is done.",
                any_arm,
            ),
            _tool(
                LET_GO,
                "Open the gripper so the person can take the cube the arm holds out. Use it when "
                "they say let go, open, release, or that they have it.",
            ),
        ]

    async def call(
        self, name: str, local: bool, arguments: str = "{}", screen: object = None
    ) -> tuple[str, list[dict]]:
        """Run one: (the result for the AI, events for the asking page). `screen`: the screen
        that asked (lab_os.asker.AskingScreen), where the hand-over's result goes."""
        if not self.allowed(local) or name not in (MOVE, HAND, LET_GO):
            return f"Error: {name} isn't a tool you have here.", []
        if self.task and not self.task.done():
            return f"Error: the arm is still {self.doing}. Wait, or press STOP.", []
        try:
            self.robot = self._which(name, arguments)
        except WhichRobot as e:
            return f"Error: {e} Ask the person which arm.", []
        try:
            self.robot._check_can_move(None, asked=False)
        except Refused as e:
            return f"Error: the arm can't move now: {e}. Say so kindly.", []
        self.screen = screen
        with self.robot.request():  # one request, with the moves that run on in the background
            try:
                if self.robot.stopped():  # a STOP came after the question: nothing starts
                    raise Stopped
                return await self._permitted(name, arguments), []
            except Stopped:
                if self.robot.arm_replaced():
                    self.last = "stopped: a real arm was plugged in"
                    return REPLACED, []
                self.last = "stopped by STOP"
                return STOPPED, []

    def _which(self, name: str, arguments: str) -> RobotTools:
        """The arm that this call is for. Raises WhichRobot."""
        if name == LET_GO:
            return self.robot  # the one that holds the cube
        try:
            asked = json.loads(arguments or "{}").get("arm")
        except (ValueError, AttributeError):
            asked = None
        robot = self.arms.pick(str(asked) if asked else None)
        if self.holding and robot is not self.robot:
            raise WhichRobot(f"{self.robot.name} holds the cube out now: let go of it first.")
        return robot

    async def _permitted(self, name: str, arguments: str) -> str:
        """Run it when the arm's AI mode permits it: in Ask, after a person's yes."""
        arm = self.robot.name
        same_task = name == LET_GO and self.holding and self._handed is not None
        if same_task and not MARKS.ended(arm, self._handed):
            with no_question(arm):
                return await self._do(name, arguments)
        if why := await PERMISSIONS.ask(arm):
            if self.robot.stopped():
                raise Stopped
            return f"Error: {why}"
        if name == HAND:
            self._handed = MARKS.snapshot()
        return await self._do(name, arguments)

    async def _do(self, name: str, arguments: str) -> str:
        if name == LET_GO:
            return await self._let_go()
        if name == MOVE:
            try:
                pose = json.loads(arguments or "{}").get("pose")
            except (ValueError, AttributeError):
                pose = None
            if pose not in self.robot.poses:
                names = ", ".join(sorted(self.robot.poses))
                return f"Error: no pose {pose!r}; the poses: {names}"
            self._start(f"moving to {pose}", self._to_pose(pose))
            return f"The arm is moving to {pose} now, slowly. Say so in a few words."
        return await self._hand_over()

    def _start(self, doing: str, coro, report: bool = False) -> None:
        """Run `coro` in the background. `report`: at the end, tell the screen that asked how it
        ended (the hand-over: `coro` returns the sentence)."""
        self.doing = doing
        screen = self.screen

        async def run():
            said = None
            try:
                said = await coro
            except Refused as e:
                self.last = f"refused: {e}"
                said = f"I could not bring the cube: the arm refused a move ({e})."
                log.info("assistant arm: %s refused: %s", doing, e)
            except Exception as e:  # the arm stopped answering: logged, the chat goes on
                self.last = f"failed: {e}"
                said = f"I could not bring the cube: the arm stopped answering ({e})."
                log.warning("assistant arm: %s failed: %r", doing, e)
            if self.robot.arm_replaced():
                log.info("assistant arm: a real arm was plugged in, so it ended (%s)", doing)
                await self._end(NEW_ARM, screen)
            elif self.robot.stopped():
                log.info("assistant arm: STOP ended the request (%s)", doing)
                await self._end(STOPPED_SAY, screen)
            elif report and said:
                log.info("assistant arm: %s ended: %s", doing, said)
                await self._end(said, screen)

        self.task = asyncio.get_running_loop().create_task(run())

    async def _end(self, text: str, screen: object) -> None:
        """Show and say a sentence after the answer: on the screen that asked, else aloud."""
        if self.tell and screen is not None:
            await self.tell(text, screen)
        elif self.say:
            await self.say(text)

    async def _hand_over(self) -> str:
        try:
            s = self.setup()
        except NoSetup as e:
            return f"Error: there's no hand-over setup ({e})."
        if s.pose not in self.robot.poses:
            return f"Error: poses.yaml has no {s.pose!r} pose to hold the cube out at."
        # the cameras look; only when none sees it, the arm searches. The answer waits for it.
        self.doing = "looking for the cube"
        self.task = asyncio.get_running_loop().create_task(self._find(s))
        try:
            found = await self.task
        except (NoCube, Refused) as e:
            return f"Error: {e}"
        if self.robot.stopped():
            raise Stopped
        if found is None:
            return f"Error: the arm looked for the cube and stopped: {self.last}."
        x, y, how = found
        self.holding = False
        self._start("bringing the cube", self._fetch(x, y, s), report=True)
        return (
            f"Found the cube with {how}, about {math.hypot(x, y):.0f} cm from the arm. The arm "
            "begins to bring it now. Say only that, in a few words. Do not say that the arm holds "
            "the cube, and do not ask the person to say let go: the brain tells them the result "
            "when the arm is done (about half a minute)."
        )

    async def _find(self, s: HandOver) -> tuple[float, float, str] | None:
        """Where the cube is: find_object with all the arm's cameras (issue #692), then, when none
        sees it, search_for_object (the arm moves to look). (x, y, which cameras saw it), or
        None when a move ended (self.last says why). Raises NoCube or Stopped."""
        try:
            r = await self.robot.call("find_object", label=s.object)
        except Refused as e:
            if self.robot.stopped():
                raise Stopped from None
            raise NoCube(f"the cameras can't look for the cube: {e}.") from None
        if self.robot.stopped():
            raise Stopped
        searched, first = "", r
        if not r["found"] and not any(f["how"] == "detector" for f in r.get("out_of_reach", [])):
            try:
                r = await self.robot.call("search_for_object", label=s.object)
            except Refused as e:
                searched = f" ({e})"
            else:
                searched = f" (the arm looked from {r.get('looks', 0)} places)"
                if r.get("result") in ENDED:
                    self.last = f"{r['result']} while it looked"
                    return None
            if self.robot.stopped():
                raise Stopped
        place = next((f for f in r.get("found", []) if f.get("table_cm")), None)
        if place is None:
            far = [*r.get("out_of_reach", []), *first.get("out_of_reach", [])]
            far = next((f for f in far if f.get("table_cm")), None)
            if far is not None:
                raise out_of_reach(far["table_cm"]["x"], far["table_cm"]["y"])
            raise NoCube(
                f"I can't see the {s.object} with the arm's cameras{searched}. Ask the person to "
                "put it on the table about 20 cm in front of the arm."
            )
        x, y = place["table_cm"]["x"], place["table_cm"]["y"]
        if self.robot.pick_plan(x, y, s.height_cm, seed=_after_ready(self.robot)) is None:
            raise out_of_reach(x, y)
        return x, y, _cameras(place["cameras"])

    async def _fetch(self, x: float, y: float, s: HandOver) -> str:
        """Pick the cube and hold it out. The sentence for the person: how it ended."""
        fail = "I could not bring the cube: "
        if not await self._to_pose("ready"):
            return f"{fail}the arm did not get to its ready pose ({self.last})."
        plan = self.robot.pick_plan(x, y, s.height_cm)
        if plan is None:
            self.last = f"the cube at ({x:g}, {y:g}) cm is out of reach from ready"
            return f"{fail}it is out of the arm's reach."
        angle, above, _ = plan
        if not await self._go(*above, angle):
            return f"{fail}the arm {self.last}."
        r = await self.robot.call("pick_at", x_cm=x, y_cm=y, height_cm=s.height_cm, label=s.object)
        if r.get("result") != "holding":
            self.last = f"the pick ended: {r.get('result')} ({r.get('message', '')})"
            return f"{fail}{_pick_failed(r)}"
        self.holding = True  # the arm holds the cube: "let go" opens the gripper
        if not await self._to_pose(s.pose):
            return (
                f"The arm holds the cube, but it did not get to the hand-over pose ({self.last}). "
                "Say 'let go' to open the gripper."
            )
        self.last = "holding the cube out"
        return HELD_OUT

    async def _let_go(self) -> str:
        if not self.holding:
            return f"Error: the arm isn't holding the cube out (last: {self.last})."
        s = self.setup()
        r = await self.robot.call("gripper", open_pct=s.release_open_pct)
        if self.robot.stopped():
            raise Stopped
        if r.get("result") in ENDED:
            return f"Error: the gripper didn't open: {r.get('result')}."
        self.holding = False
        self.last = "let go of the cube"
        return "The gripper is open: the person can take the cube."

    async def _to_pose(self, name: str) -> bool:
        """go_to_pose in one smooth move (quick job 118: no stops at each max_joint_change_deg
        step). Again if it isn't there yet."""
        for _ in range(12):
            r = await self.robot.call("go_to_pose", name=name, one_move=True)
            if r.get("result") in ENDED:
                self.last = f"{r['result']} on the way to {name}"
                return False
            if not any(c.startswith("went") for c in r.get("clipped", [])):
                self.last = f"at {name}"
                return True
        self.last = f"didn't get to {name}"
        return False

    async def _go(self, x: float, y: float, z: float, angle: float, why: str = "") -> bool:
        """move_to again until it's there (at most max_move_cm a call). A try that brings it no
        nearer is not repeated (issue #693): the arm hangs a little low, and the same move ends
        the same. Then a miss within the pick's limit (`pick_off_cm`) goes on, a bigger one ends.
        """
        where = why or "above the cube"
        best = math.inf
        for _ in range(8):
            r = await self.robot.call("move_to", x_cm=x, y_cm=y, z_cm=z, tool_angle_deg=angle)
            if r.get("result") in ENDED:
                self.last = f"{r['result']} on the way {why or 'to the cube'}"
                return False
            p = r["gripper_point_cm"]
            off = math.dist((p["x"], p["y"], p["z"]), (x, y, z))
            if off < 0.6:
                return True
            if off > best - NEARER_CM:  # no nearer than the try before
                if off <= self.robot.grip.pick_off_cm:
                    log.info("assistant arm: %.1f cm off %s, near enough to pick", off, where)
                    return True
                self.last = f"stopped {off:.1f} cm from the place {where}, too far to pick"
                return False
            best = off
        self.last = f"didn't get {where}"
        return False


def _pick_failed(r: dict) -> str:
    """Why pick_at did not end holding the cube, in plain words."""
    result = r.get("result")
    if result == "missed":
        return "the gripper closed on nothing."
    if result == "disconnected":
        return "the arm was disconnected during the pick."
    if result == "stopped":
        return "the pick was stopped."
    off = (r.get("steps") or [{}])[-1].get("off_by_cm")
    if off is not None:
        return f"the arm stopped {off:.1f} cm from where the pick needs it, so it did not go on."
    return f"the pick ended ({r.get('message') or result})."


class Actions:
    """Several desks of tools for the hub's chat (visitor mode, the arm) as one: `tools(local)`
    lists them all, `call` runs the one with that name."""

    def __init__(self, *desks):
        self.desks = desks
        # the tools that move a robot: none of them runs after a STOP in the same question
        self.moves = frozenset().union(*(getattr(d, "moves", ()) for d in desks))

    def tools(self, local: bool) -> list[dict]:
        return [t for d in self.desks for t in d.tools(local)]

    async def call(
        self, name: str, local: bool, arguments: str = "{}", screen: object = None
    ) -> tuple[str, list[dict]]:
        """Run the tool `name`. `screen`: the screen that asked, for a desk that wants it."""
        for d in self.desks:
            if name in {t["function"]["name"] for t in d.tools(local)}:
                if getattr(d, "wants_screen", False):
                    return await d.call(name, local, arguments, screen=screen)
                return await d.call(name, local, arguments)
        return f"Error: {name} isn't a tool you have here.", []
