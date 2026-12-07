"""Speak (or type) a goal to the hub's assistant: it starts an AI task on a robot (issue #659).

"Drive the Raspbot to the door" → the model calls `start_robot_task` with the goal and the robot →
`TaskDesk.start` starts the same task as AI Control's Task panel (lab_os.ai.task_loop). The brain
itself says the robot and the goal, and the robot moves only after that sentence: a new question or
a stop press during it ends the task, so a wrong understanding moves nothing. At the end, the screen
that asked shows and says the result, when nobody talks (`VoiceDesk.tell`).

The tool is offered also when something is missing, so that the assistant can say which setting:
AI Tasks, May drive for the asking screen, Robots May Move, and for an arm The Assistant May Move
the Arm (and no public venue, as for its other arm tools)."""

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable

from lab_os import config
from lab_os.ai.task_loop import NOT_STARTED, TaskLoop, TaskRefused
from lab_os.ai.tools import DRIVE, MISSING
from lab_os.asker import AskingScreen
from lab_os.hub.voice import VoiceDesk

log = logging.getLogger(__name__)

TASK = "start_robot_task"
MAX_SAID = 300  # characters of a task's message that are said

RULES = """\
With start_robot_task you start an AI task: a robot then works toward a goal by itself (it looks,
decides and moves). Use it when someone gives a robot a goal ("drive the Raspbot to the door", "make
the Raspbot look around the room"). Do not use it for what another tool of yours does in one call (a
named pose, handing over the cube, letting go, the wave), also when that tool is missing now, and
not for a question. If the person names no robot and the goal does not make it clear, ask which
robot first. The robots:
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
        moves_arm: Callable[[], bool] = lambda: config.assistant_moves_arm(),
    ):
        self.task, self.voice, self.moves_arm = task, voice, moves_arm
        self.motion_allowed, self.public = motion_allowed, public
        self._tells: set[asyncio.Task] = set()

    def _robots(self) -> list:
        return [r for r in self.task().robots() if r.profile.skills]

    def tool(self) -> dict | None:
        names = [r.name for r in self._robots()]
        if not names:
            return None
        goal = (
            "the goal in the person's own words, short, without the robot's name (for example "
            '"drive to the door")'
        )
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
                        "goal": {"type": "string", "description": goal},
                        "robot": {"type": "string", "enum": names},
                    },
                    "required": ["goal", "robot"],
                },
            },
        }

    def about(self) -> str:
        """The robots and the task now (or the last one), for the assistant's instructions."""
        robots = "\n".join(
            f"- {r.name}: {r.profile.title} ({', '.join(r.profile.skills)})" for r in self._robots()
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
        return RULES.format(robots=robots or "- none", now=now)

    def call(self, arguments: str, screen: AskingScreen, over: Awaitable[bool]) -> tuple[str, str]:
        """The model's call: (the result for the model, the sentence to say now or ""). `over`: the
        turn's end, True when its answer was all sent."""
        try:
            args = json.loads(arguments or "{}")
            goal, robot = str(args.get("goal") or ""), str(args.get("robot") or "")
        except (ValueError, AttributeError):
            return "Error: the arguments aren't valid JSON.", ""
        if not robot:
            return "Error: no robot. Ask the person which robot.", ""
        try:
            line = self.start(goal, robot, screen, over)
        except TaskRefused as e:
            log.info("assistant: no task on %s: %s", robot, e)
            return f"Error: {e} Nothing moves. Tell the person why.", ""
        return f'The task starts. You already said: "{line}" Do not say it again.', line

    def start(self, text: str, robot_name: str, screen: AskingScreen, over: Awaitable[bool]) -> str:
        """Start a task from text, for the screen that asks: the sentence to say before the robot
        moves. The robot waits for it: until `over` is True (it was sent), and until a spoken one
        has played. The screen gets the result. Raises TaskRefused with what is missing."""
        robots = self._robots()
        robot = next((r for r in robots if r.name == robot_name), None)
        if missing := self._missing(robot, screen):
            raise TaskRefused(" ".join(missing))
        name = spoken(robot, robots) if robot else ""  # no such robot: the loop says so
        said = screen.link.all_said(over) if screen.link is not None else over

        def ended(state: dict) -> None:
            tell = asyncio.create_task(self.voice().tell(result_words(name, state), screen))
            self._tells.add(tell)
            tell.add_done_callback(self._tells.discard)

        try:
            status = self.task().start(text, None, robot_name, said=said, ended=ended)
        except TaskRefused:
            if screen.link is not None:
                said.close()  # nothing waits for it
            raise
        return f"I start a task with {name}: {status['task']['text'].rstrip(' .!?')}."

    def _missing(self, robot, screen: AskingScreen) -> list[str]:
        """Each setting or permission that is missing, as a sentence."""
        out = []
        if not self.task().settings()["on"]:
            out.append("AI tasks are off. Switch on Settings → Assistant → AI Tasks.")
        if not screen.may_drive():
            out.append(f"{MISSING[DRIVE][:1].upper()}{MISSING[DRIVE][1:]}.")
        if not self.motion_allowed():
            out.append("This venue does not permit motion (Settings → Robots → Robots May Move).")
        if robot is not None and robot.profile.kind == "arm":
            if not self.moves_arm():
                out.append(
                    "The assistant may not move an arm. Switch on Settings → Robots → The "
                    "Assistant May Move the Arm."
                )
            elif self.public():
                out.append("The assistant does not move an arm in a public venue.")
        return out

    async def close(self) -> None:
        """The brain stops: no result waits any more."""
        tells = list(self._tells)
        for tell in tells:
            tell.cancel()
        await asyncio.gather(*tells, return_exceptions=True)
