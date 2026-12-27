"""Speak (or type) a goal to the hub's assistant: it starts an AI task on a robot (issue #659).

"Drive the Raspbot to the door" → the model calls `start_robot_task` with the goal and the robot →
the brain asks for a person's yes when the robot's AI mode is Ask (issue #777), on the screen that
asked. Then `TaskDesk.start` starts the same task as AI Control's Task panel (lab_os.ai.task_loop).
The brain itself says the robot and the goal, and the robot moves only after that sentence: a new
question or a stop press during it ends the task, so a wrong understanding moves nothing. At the
end, the screen that asked shows and says the result, when nobody talks (`VoiceDesk.tell`). When
another AI takes over during the task, it says which one and why. A person can name the AI ("with
Claude Code, drive to the door"; issue #711).

The tool is offered also when something is missing, so that the assistant can say which setting:
AI Tasks, May drive of that robot for the asking screen, Robots May Move, and for an arm no public
venue, as for its other arm tools."""

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable

from lab_os.ai.task_loop import NOT_STARTED, TaskLoop, TaskRefused
from lab_os.ai.tools import DRIVE, MISSING
from lab_os.asker import AskingScreen
from lab_os.hub.voice import VoiceDesk
from lab_os.permissions import MAY_NOT, PERMISSIONS

log = logging.getLogger(__name__)

TASK = "start_robot_task"
MAX_SAID = 300  # characters of a task's message that are said
# The person's words reach the task unchanged, with each condition and limit (issue #735: "if you
# can find it" was lost when the description asked for a short goal).
GOAL = (
    "the person's request for the robot in the person's own words. Keep every condition, "
    "distance, speed and limit that the person said (for example 'if you can find it', 'very "
    "close', 'for 3 minutes'). Do not shorten or summarize it. Remove only the wake word, the "
    "robot's name when it only selects the robot, and the AI's name when it only selects the AI "
    "('with Claude Code'). For example, 'just drive the Raspbot to the chair if you can find it, "
    "and stop very close to it' gives 'just drive to the chair if you can find it, and stop very "
    "close to it'"
)

RULES = """\
With start_robot_task you start an AI task: a robot then works toward a goal by itself (it looks,
decides and moves). Use it when someone gives a robot a goal ("drive the Raspbot to the door", "make
the Raspbot look around the room"). Do not use it for what another tool of yours does in one call (a
named pose, handing over the cube, letting go, the wave), also when that tool is missing now, and
not for a question. If the person names no robot and the goal does not make it clear, ask which
robot first. When the words fit more than one connected robot ("the Raspbot", and two are
connected), ask which one, with their names. When only one of them is connected, use that one. The
robots:
{robots}
{now}
For "what is the robot doing?", answer from this."""


def spoken(robot, robots: list) -> str:
    """A robot as said aloud: "the Raspbot car", "the white SO-101 arm"; with its name when
    another robot is of the same kind."""
    title = robot.profile.title
    for model in robot.profile.models:
        if robot.name.startswith(f"{model}-"):
            return f"the {robot.name.removeprefix(f'{model}-').replace('-', ' ')} {title}"
    same = sum(r.profile.title == title for r in robots) > 1
    return f"the {title} {robot.name}" if same else f"the {title}"


def result_words(name: str, state: dict) -> str:
    """A task's end in one or two sentences. `name`: the robot as said aloud."""
    ends = {"done": "finished the task", "stopped": "stopped", "cannot": "can't do the task"}
    how = ends.get(state["result"], "did not finish the task")
    if state["message"] == NOT_STARTED:
        how = "did not move"
    why = re.split(r"(?<=[.!?])\s+", state["message"].strip())[0][:MAX_SAID]
    return f"{name[:1].upper()}{name[1:]} {how}. {why[:1].upper()}{why[1:]}".strip()


class TaskDesk:
    """`task()`: the brain's task loop; `voice()`: the brain's voice, which says the result."""

    def __init__(
        self,
        task: Callable[[], TaskLoop],
        voice: Callable[[], VoiceDesk],
        motion_allowed: Callable[[], bool],
        public: Callable[[], bool],
        open_arm: Callable[[str], Awaitable[str]] | None = None,
    ):
        """`open_arm(name)`: opens a borrowed arm that a person gives to a task (issue #784), and
        returns why it did not open, or ""."""
        self.open_arm = open_arm
        self.task, self.voice = task, voice
        self.motion_allowed, self.public = motion_allowed, public
        self._tells: set[asyncio.Task] = set()

    def _robots(self) -> list:
        return [r for r in self.task().robots() if r.profile.skills]

    def tool(self) -> dict | None:
        names = [r.name for r in self._robots()]
        if not names:
            return None
        ais = self.task().status()["setups"]
        which = (
            "only when the person names the AI that must do the task (for example 'with Claude "
            "Code'): " + "; ".join(f"{s['name']} = {s['where']}" for s in ais)
        )
        named = {"type": "string", "enum": [s["name"] for s in ais], "description": which}
        return {
            "type": "function",
            "function": {
                "name": TASK,
                "description": "Start an AI task: a robot works toward a goal by itself. Write "
                "nothing before this call: the brain says the robot and the goal. If something is "
                "missing, the result says what: tell the person.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "goal": {"type": "string", "description": GOAL},
                        "robot": {"type": "string", "enum": names},
                    }
                    | ({"ai": named} if ais else {}),
                    "required": ["goal", "robot"],
                },
            },
        }

    def about(self) -> str:
        """The robots and the task now (or the last one), for the assistant's instructions."""
        robots = "\n".join(
            f"- {r.name}: {r.profile.title} ({', '.join(r.profile.skills)}), "
            f"{'connected' if r.connected else 'not connected'}"
            for r in self._robots()
        )
        status = self.task().status()
        t = status["task"]
        if not t:
            now = "No task runs now, and none ran since lab-os started."
        elif status["running"]:
            now = (
                f'A task runs now: {t["robot"]}, the goal "{t["text"]}", for {t["seconds"]:.0f} s, '
                f"step {t['rounds']}."
            )
            if t["step"]:
                now += f' What its AI said last: "{t["step"][:MAX_SAID]}"'
        else:
            now = (
                f'No task runs now. The last one: {t["robot"]}, the goal "{t["text"]}". It ended: '
                f"{t['result']}. {t['message']}"
            )
        if t and t["took_over"]:
            now += f" Another AI took over during the task. {t['took_over']}"
        return RULES.format(robots=robots or "- none", now=now)

    async def call(
        self, arguments: str, screen: AskingScreen, over: Awaitable[bool]
    ) -> tuple[str, str]:
        """The model's call: (the result for the model, the sentence to say now or ""). `over`: the
        turn's end, True when its answer was all sent. In Ask, it waits for a person's yes."""
        try:
            args = json.loads(arguments or "{}")
            goal, robot = str(args.get("goal") or ""), str(args.get("robot") or "")
            ai = str(args.get("ai") or "")
        except (ValueError, AttributeError):
            return "Error: the arguments aren't valid JSON.", ""
        if not robot:
            return "Error: no robot. Ask the person which robot.", ""
        try:
            self._check(robot, screen)
            self.task().check(goal, ai or None, robot)  # no question for a task that can't start
            if why := await PERMISSIONS.ask(robot, goal):
                raise TaskRefused(why)
            if self.open_arm is not None and (why := await self.open_arm(robot)):
                raise TaskRefused(why)
            line = self.start(goal, robot, screen, over, ai)
        except TaskRefused as e:
            log.info("assistant: no task on %s: %s", robot, e)
            return f"Error: {e} Nothing moves. Tell the person why.", ""
        return f'The task starts. You already said: "{line}" Do not say it again.', line

    def start(
        self,
        text: str,
        robot_name: str,
        screen: AskingScreen,
        over: Awaitable[bool],
        ai: str = "",
    ) -> str:
        """Start a task from text, for the screen that asks (a person said yes already): the
        sentence to say before the robot moves. `ai`: the setup that the person named (default:
        place.yaml's). The robot waits for the sentence: until `over` is True (it was sent), and
        until a spoken one has played. The screen gets the result. Raises TaskRefused with what is
        missing."""
        robots = self._robots()
        robot = self._check(robot_name, screen)
        name = spoken(robot, robots) if robot else ""  # no such robot: the loop says so
        said = screen.link.all_said(over) if screen.link is not None else over

        def say(words: str) -> None:
            tell = asyncio.create_task(self.voice().tell(words, screen))
            self._tells.add(tell)
            tell.add_done_callback(self._tells.discard)

        def ended(state: dict) -> None:
            say(result_words(name, state))

        try:
            status = self.task().start(
                text, ai or None, robot_name, said=said, ended=ended, news=say
            )
        except TaskRefused:
            if screen.link is not None:
                said.close()  # nothing waits for it
            raise
        by = next((s["where"].split(",")[0] for s in status["setups"] if s["name"] == ai), "")
        with_ai = f" and {by}" if by else ""
        return f"I start a task with {name}{with_ai}: {status['task']['text'].rstrip(' .!?')}."

    def _check(self, robot_name: str, screen: AskingScreen):
        """The robot, or None when there is none of this name. TaskRefused: what is missing."""
        robot = next((r for r in self._robots() if r.name == robot_name), None)
        if missing := self._missing(robot, robot_name, screen):
            raise TaskRefused(" ".join(missing))
        return robot

    def _missing(self, robot, name: str, screen: AskingScreen) -> list[str]:
        """Each setting or permission that is missing, as a sentence."""
        out = []
        if not self.task().settings()["on"]:
            out.append("AI tasks are off. Switch on Settings → Assistant → AI Tasks.")
        if not screen.may_drive(name if robot is not None else ""):
            why = MAY_NOT.format(robot=name) if robot is not None else MISSING[DRIVE]
            out.append(f"{why[:1].upper()}{why[1:]}.")
        if not self.motion_allowed():
            out.append("This venue does not permit motion (Settings → Robots → Robots May Move).")
        if robot is not None and robot.profile.kind == "arm" and self.public():
            out.append("The assistant does not move an arm in a public venue.")
        return out

    async def close(self) -> None:
        """The brain stops: no result waits any more."""
        tells = list(self._tells)
        for tell in tells:
            tell.cancel()
        await asyncio.gather(*tells, return_exceptions=True)
