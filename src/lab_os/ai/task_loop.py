"""The brain runs the AI's loop for one task (issue #567): a task in words ("Put the blue cube in
the cup") → the model looks (camera pictures), calls a robot tool or writes a program, sees the
result, and goes on until it calls `finish`, a limit ends it, or STOP.

Swappable parts, so nothing here names a robot or a model:
- **The model:** a setup in models.yaml by its name: any OpenAI-style service (`lab_os.ai.client`; a
  model that thinks: `lab_os.ai.responses`, issue #707), or an outside program with its own loop
  (Claude Code, issue #711: `lab_os.ai.outside`). The program gets the same instructions and the
  same tools, and each of its calls comes to this loop.
- **The robot:** any robot object with `name`, `profile` (config/robots/), `ai_tools()` (the MCP
  tools that drive or read it) and `robot_arg` (the tools' argument that names it, or None). The
  loop offers only those tools, plus `run_program`, `set_max_speed` and `finish`, and tells the
  model the robot's skills: a task that needs another skill ends with "cannot". A task
  moves only its robot (issue #752): a move or a program that names another one is refused. A robot
  may also have `start_task()` (called before a task's first model request).
- **A robot that roams** (`roams`, a car; issue #658): its goal may have an end ("drive to the
  chair") or be open ("wander for 3 minutes"); the model reads that from the words. No number of
  steps ends such a task, only the time, the cost, STOP, failed steps in a row, or the robot's
  `stuck()`. After each step the model gets the time and the robot's `task_note()` (its path).
  Shortly before the time limit the robot moves no more, and the model ends the task: an open goal
  is then done.

When a service does not work (no key or login, its limit, or an error again after one new try), the
next one takes over (issue #711, models.yaml → task_order): it gets the goal, the steps so far and a
new picture. A robot task that failed, a limit of the task, May drive taken away and STOP are never
a reason for that.

Every move goes through the brain's own MCP tools, so it has every check an AI tool's call has
(STOP, the soft limits, the floor, the speed caps, one controller at a time) and shows on the AI
Control page; the loop's own steps (the task, what the AI said, the end) go in the same log.
The start of a task is a person's yes for its robot (issue #777): in the AI mode Ask, the task moves
that robot with no more questions until it ends. The Task panel's Start is that yes; for a goal in
words, the assistant's question comes before (`hub.task_desk`). A Read-only robot starts no task.
Off by default (place.yaml → ai_tasks); each task has a time and a dollar limit, and its cost goes
in the AI spend (kind "task"). Stop AI, Stop All and the STOP of the task's robot end the task at
once (`lab_os.stops`, issue #750): a model request and a tool that runs are cut off. The robot got
its stop command before, from the button. The task ends too when May drive is taken away from the
screen that started it (lab_os.asker, issue #653); no robot stops then.

The pictures (issue #674, `lab_os.ai.pictures`): the model calls the camera when it wants one. Each
request ends with its last few pictures, with how old they are. The brain keeps older ones for 1
hour, and the model can ask for them (list_pictures, get_pictures). For a model that thinks, and for
an outside program, each picture stays where it came (`Setup.keeps`).

Each task that ended is kept, to compare the models (`lab_os.ai.task_history`).

Continue (issue #694): for 1 hour after a task on a robot ends, a person can send a reply to it
(the Task panel's Continue). The reply is a new task with the same limits and permission rules; its
model gets the last task's goal (with the replies before), its steps in short, how it ended, its
last pictures, and the reply. After STOP, Continue is a new decision of a person, as Start is.

Recovery and memory (issue #569): after each step the loop checks the result (the robot's own
readings, and the model's camera check, `lab_os.ai.recovery`) and has the model try again in
another way, a limited number of times. Each robot has its own memory (`lab_os.ai.robot_memory`):
the loop gives the model the robot's notes at the start, and keeps the model's note and the last
program that worked at the end.
"""

import asyncio
import contextlib
import json
import logging
import math
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import aiohttp

from lab_os import config
from lab_os.ai import outside, pictures, recovery, responses
from lab_os.ai.claude_code import ClaudeCode
from lab_os.ai.client import AiError, Reply, ToolCall, Usage, estimate, reach, stream_chat
from lab_os.ai.models import NoSetup, Setup, load_setups, load_task_order, task_queue
from lab_os.ai.pictures import PictureStore, TaskPictures
from lab_os.ai.robot_memory import RobotMemory
from lab_os.ai.spend import SpendLog
from lab_os.ai.task_history import TaskHistory
from lab_os.ai.tools import ChatTools
from lab_os.asker import DRIVE_TAKEN, drive_taken, for_task_robot
from lab_os.new_arm import NEW_ARM, StartArm, arm_replaced, started_on
from lab_os.permissions import PERMISSIONS, REQUEST, AiRequest, ai_request
from lab_os.stops import MARKS, STOP_ENDED
from lab_os.tools.calllog import CallLog
from lab_os.tools.program import DEFAULT_LIMIT_S, ProgramSessions, not_the_tasks

log = logging.getLogger(__name__)

MAX_SPEED = "set_max_speed"  # to raise it, the brain asks a person each time (issue #777)
SESSION = "task"  # the program session of a task: it ends with the task
MAX_ROUNDS = 40  # model requests in one task (a robot that roams has no such limit)
LAST_S, LAST_PART = (
    30.0,
    0.2,
)  # roaming: the end of the time limit (at most this part) is for finish
MAX_TASK_CHARS = 500
TICK_S = 0.1  # how often a running request checks for STOP and the time limit
QUIET_S = 90.0  # a model that thinks before it answers is quiet for a while
NOTE = "Now:"  # how the note after each step begins (a robot that roams)
SEEN = "The picture comes after the tool answers."  # a camera's answer has no words
TAKEN = "May drive taken away"  # why a task ended; the page gets "stopped" and the sentence
REPLACED = "a real arm was plugged in"  # the same (issue #728)
NOT_SAID = "not started"  # the sentence before the first move was cut off (issue #659)
NOT_STARTED = "The task did not start, because something interrupted its first sentence."
NUDGES = 2  # answers with no tool call before the task ends
NO_NOTE = ("none", "no note", "n/a", "null")  # a model writes this instead of no note
GO_ON = "Go on with the tools, or call finish."
AGAIN_S = 1.0  # before the one new try after a service's error
STEP_CHARS = 500  # one step in the list that the next AI gets
COST_DIFFERS = 0.05  # our API equivalent and the program's own total: more than this is logged
# Continue (issue #694): a reply to the last task on a robot, for this long after its end
CONTINUE_S = 3600.0
CARRIED_STEPS, CARRIED_CHARS = 30, 200  # the last task's steps that a reply gets, and their length
GOAL_CHARS = 2000  # the goal and the replies so far
FINISH = "finish"
FINISH_TOOL = {
    "type": "function",
    "function": {
        "name": FINISH,
        "description": "End the task. result: done (the task is done, and you checked it), "
        "failed (you tried and can't do it), or cannot (the robot lacks a skill the task needs; "
        "name it in missing_skill). summary: one sentence for the person (an open "
        "goal: one or two, on what the robot did and saw). Say what your last pictures and the "
        "tools' answers show, not a guess. note: one fact about the robot itself that helps in "
        "other tasks and other rooms (for example 'the grip needs 1 cm lower for small "
        "bricks'). Else leave it out. keep_program: true keeps the last program that worked, "
        "for later tasks on this robot.",
        "parameters": {
            "type": "object",
            "properties": {
                "result": {"type": "string", "enum": ["done", "failed", "cannot"]},
                "summary": {"type": "string"},
                "missing_skill": {"type": "string"},
                "note": {"type": "string"},
                "keep_program": {"type": "boolean"},
            },
            "required": ["result", "summary"],
        },
    },
}
# the task's end → the outcome the AI Control page colours it by
OUTCOMES = {"done": "ok", "cannot": "refused", "stopped": "stopped"}

SYSTEM = """\
You control one robot in a lab through tools, to do one task. You work alone: nobody answers \
questions while you work.

The robot: {name} ({title}). Its skills: {skills}. The tools act on it.
This task moves only this robot. In a run_program program, a call with no name goes to it, as \
{program_arg}="{name}" does. A move that names another robot is refused and ends the program.

Work in a loop: look first (the status, camera pictures), then move with one tool or write one \
short program (run_program), then check the result. Go on until the task is done.{goal}
- Done and checked: call finish with result "done".
- Tried and can't: call finish with "failed", and say why.
- The task needs a skill this robot doesn't have: don't try. Call finish with "cannot", and name \
the skill in missing_skill.
- A result that says "stopped": call finish with "failed". Never move again after a stop.
The pictures count more than the object detector (find_object): it misses things, and at times it \
gives a thing the wrong name. When it finds nothing, look at the pictures of all cameras yourself. \
When you see the object, use what you see (an arm: table_point with the pixel where the object \
touches the table, also in the wrist camera's picture). When the detector's answer does not fit \
the picture, do not use it. Call finish with "failed" or "cannot" only after you looked yourself.
Each step costs money and time: this task ends after {minutes:g} minutes or ${dollars:.2f}. \
{steps} Write one short line before each move.

{check}

{pictures}

What earlier tasks on this robot learned (its memory; newest first). Use it: a program that \
worked can do the same task again in one step.
{memory}
At the end, look at your last pictures again. Your summary says what they show. Do not give a \
reason that you did not see.
Give finish a note only for a new fact about the robot itself that helps later, in another room \
too. No note about this room, a person, where a thing is, one disconnection, or your guess why a \
try failed. Most tasks need no note. Give keep_program true when a program did the task.

Notes on the tools (written for every AI tool; use only the tools you have):
{notes}"""


STEPS = "Prefer one program for several moves."
CHECK = """\
After each move, check it: read the numbers, call the camera when you need a picture, and call \
check_step (ok, or the problem). The brain also checks the robot's own readings. After a failed \
step, try again in another way. After {retries} tries again, the next failed step ends the task."""
PICTURES = """\
Pictures: you decide when you look. Call the camera when you need a picture. A move's answer \
brings none (its "pictures" are files, and you cannot open them). {where} Each has a \
label: how long ago it was, and which camera took it or where the camera looked. That direction is \
from the robot's front at that time, and so is the scale in the picture: after the robot moved, \
they are not from its front as it is now.
The brain keeps your older pictures for 1 hour, also those of earlier tasks. When you need one \
(for example to go back to a thing that you saw), call list_pictures, then get_pictures with up to \
{get_max} numbers in one call."""

PICTURES_LAST = (
    "At the end of the messages, you see your last pictures (up to {show}; after a step with more, "
    "all of that step)."
)
PICTURES_IN_ANSWER = "A picture comes in the answer of the tool that took it."  # `Setup.keeps`
# What an AI gets that goes on with a task that already began (issue #711)
GO_ON_WITH = """\
This task already began, and you go on with it now: the AI before you cannot continue. The robot \
is where the last step left it. Do not start again, and do not repeat a step that worked. The \
steps so far, the oldest first:
{steps}"""
# What an AI gets for Continue (issue #694): the person's reply to the last task on the robot
CONTINUED = """\
The person replies to the last task on this robot, and you go on with that task now. The robot is \
where the last task left it. Read the reply with the last task's goal: it can correct the last \
task, add to it, or answer what it said.{stop}
The last task: {goal}
How it ended: {result}. {message}
Its steps in short, the oldest first:{left_out}
{steps}
The person's reply: {reply}"""
STOP_BEFORE = (
    " A person pressed STOP in the last task. Continue is a new decision of a person: you may move "
    "again."
)
REPLIED = "The person replied:"  # between the goal and each reply, for the next Continue

# The same parts for a robot that roams (issue #658)
ROAM_GOAL = """
Read from the words which kind of goal it is:
- A goal with an end ("drive to the red chair"): go on until you are there, check it in a picture, \
then finish with "done". You are there when you see the thing large and straight ahead in a new \
picture, also when the object detector does not find it. Check the first picture for this: you can \
be there already.
- An open goal ("wander for 3 minutes", "find out where you can go"): go on until the time in the \
goal is over. Without a time, go on until you know the answer, or until the brain says that the \
time is over. Then finish with "done", and say in one or two sentences what you did and saw.
- A search ("look for a cup"): finish with "done" as soon as you see it and checked it in a \
picture. If the time is over first, it is an open goal: "done", and say that you did not find it.
After each step, the brain tells you the time, and your path as an estimate. Use the path: go to \
places where you were not yet."""
ROAM_STEPS = (
    "When you need a picture after a move, call the move and the look in one answer: they run in "
    "this order, and it saves time."
)
ROAM_CHECK = """\
The brain measures each move. An obstacle is not a failed step, and a move that ended early is not \
one: choose another direction, or go on. Call check_step only when a picture shows that a move did \
not do what its answer says (ok false, and the problem). After a failed step, try again in another \
way. After {retries} failed steps in a row, the next one ends the task. A robot that is stuck ends \
the task too."""
TIME_OVER = """\
The time is over, and the robot does not move any more. Call finish now. An open goal or a search: \
"done", and say in one or two sentences what you did and saw. A goal with an end: \
"done" if your last picture shows that you are there, else "failed", and say how far you came."""


class TaskRefused(Exception):
    """A task that can't start. The message is a sentence for the page."""


@dataclass
class _Run:
    """One task while it runs, for whichever AI works on it."""

    text: str
    robot: object
    settings: dict
    offered: list[dict]  # the robot's tools
    shown: TaskPictures
    failures: recovery.Failures
    news: Callable[[str], object] | None = None  # says which AI took over
    deadline: float = math.inf
    last: float = math.inf  # from here on, a robot that roams stands still and the AI ends the task
    result: str = ""
    message: str = ""
    learned: dict = field(default_factory=lambda: {"program": ""})
    steps: list[str] = field(default_factory=list)  # in words, for an AI that takes over
    begun: bool = False  # the robot's `start_task` ran
    before: dict | None = None  # Continue: the last task on the robot (`TaskLoop._last`)

    def __post_init__(self) -> None:
        self.roams = getattr(self.robot, "roams", False)
        self.look = {*getattr(self.robot, "look_tools", ()), MAX_SPEED}  # nothing moves
        self.not_failures = getattr(self.robot, "not_failures", frozenset())
        self.ideas = recovery.ROAM_IDEAS if self.roams else recovery.ARM_IDEAS
        self.params = {
            t["function"]["name"]: (t["function"]["parameters"] or {}).get("properties") or {}
            for t in self.offered
        }
        self.tools = [*self.offered, *pictures.TOOLS, recovery.CHECK_TOOL, FINISH_TOOL]

    def goal(self) -> str:
        """The first message: the goal (or the last task and the reply to it), and the steps when
        another AI began."""
        goal = (
            f"The task: {self.text}" if self.before is None else _continued(self.before, self.text)
        )
        return f"{goal}\n\n{GO_ON_WITH.format(steps=self.so_far())}" if self.steps else goal

    def so_far(self) -> str:
        return "\n".join(f"- {s}" for s in self.steps)


class TaskLoop:
    def __init__(
        self,
        tools: ChatTools,
        robots: Callable[[], list],
        spend: SpendLog,
        calls: CallLog,
        sessions: ProgramSessions | None = None,
        settings: Callable[[], dict] = config.ai_tasks,
        setups: Callable[[], dict[str, Setup]] = load_setups,
        memory: RobotMemory | None = None,
        store: PictureStore | None = None,
        order: Callable[[], list[str]] = load_task_order,
        programs: dict[str, outside.Program] | None = None,
        history: TaskHistory | None = None,
    ):
        """`tools`: the brain's MCP tools (only the robot's are offered). `robots()`: every robot
        a task may drive. `order()`: the
        setups that take over. `programs`: the outside programs by their names in models.yaml."""
        self.tools, self.robots, self.spend, self.calls = tools, robots, spend, calls
        self.settings, self.setups, self.order = settings, setups, order
        self.programs = programs if programs is not None else {"claude-code": ClaudeCode()}
        self.sessions = sessions if sessions is not None else ProgramSessions()
        self.memory = memory if memory is not None else RobotMemory()
        self.store = store if store is not None else PictureStore()
        self.history = history if history is not None else TaskHistory()
        self._task: asyncio.Task | None = None
        self._http: aiohttp.ClientSession | None = None
        self.state: dict = {}  # the running or last task, for the page
        self._asks = AiRequest()  # its questions to a person (issue #777)
        self._last: dict[str, dict] = {}  # each robot's last task, for Continue (issue #694)

    # ---------- what the page shows ----------

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def status(self) -> dict:
        """On or off, the limits, the setups (only those that can do a task: pictures and tools)
        and robots to choose from, and the task now (or the last one)."""
        settings = self.settings()
        try:
            setups = self.setups()
        except Exception as e:  # a half-edited models.yaml: the page says so
            log.warning("AI task: models.yaml: %s", e)
            setups = {}
        setups = {name: s for name, s in setups.items() if s.pictures and s.tools}
        for s in setups.values():
            if s.program in self.programs:
                self.programs[s.program].refresh()
        over = self._over()
        why = {s.name: self._why_not(s, over) for s in setups.values()}
        out = {
            "on": settings["on"],
            "model": settings["model"],
            "time_limit_min": settings["time_limit_min"],
            "cost_limit_usd": settings["cost_limit_usd"],
            "setups": [
                {
                    "name": s.name,
                    "where": s.where,
                    "model": s.model,
                    "usable": not why[s.name],
                    "why": why[s.name],
                }
                for s in setups.values()
            ],
            "robots": [
                {
                    "name": r.name,
                    "title": r.profile.title,
                    "skills": list(r.profile.skills),
                    "ai_mode": PERMISSIONS.own(r.name),
                }
                for r in self.robots()
            ],
            "can_continue": [r.name for r in self.robots() if self._before(r.name)],
            "running": self.running,
            "task": dict(self.state),
        }
        if self.running:
            out["task"]["seconds"] = round(time.monotonic() - self.state["_t0"], 1)
        out["task"].pop("_t0", None)
        return out

    # ---------- start and end ----------

    def start(
        self,
        text: str,
        setup_name: str | None = None,
        robot_name: str = "",
        said: Awaitable[bool] | None = None,
        ended: Callable[[dict], object] | None = None,
        news: Callable[[str], object] | None = None,
        continues: bool = False,
    ) -> dict:
        """Start a task in the background (from another screen: inside `asked_by`). Raises
        TaskRefused with the reason. `said`: nothing runs before it is True; False ends the task
        (the assistant says the goal first, issue #659). `ended(state)`: called once at the end,
        not when the brain stops. `news(sentence)`: another AI took over, and why. `continues`
        (Continue, issue #694): `text` is a reply to the last task on the robot, which ended less
        than 1 hour ago; the limits are those of a new task."""
        text, settings, robot, before, queue = self._checked(
            text, setup_name, robot_name, continues
        )
        if getattr(robot, "not_open", False):  # who starts the task opens the arm first (#784)
            raise TaskRefused(f"{robot.name} is not open yet. Start the task again.")
        setup = queue[0]
        self.state = {
            "text": text,
            "robot": robot.name,
            "setup": setup.name,
            "model": setup.model,
            "result": "running",
            "message": "",
            "cost_usd": 0.0,
            "api_equivalent_usd": 0.0,  # Claude Code: not money, and not in cost_usd
            "took_over": "",  # which AI took over, and why: a sentence
            "rounds": 0,
            "retries": 0,
            "step": "",  # what the AI said last, for "what is the robot doing?"
            "continues": before["goal"] if before else "",  # Continue: the last task's goal
            "started": time.time(),
            "_t0": time.monotonic(),
        }
        # its questions (a higher Max Speed) go to the screen that asked for the task
        asked = REQUEST.get()
        self._asks = AiRequest(setup.title, text, asked.device if asked else "", say=news)
        self._asks.allow(robot.name)
        # a real arm in its place ends the task (issue #728), and so does a STOP from now on
        with (
            started_on(StartArm(robot)),
            MARKS.request(new=True),
            ai_request(self._asks),
        ):
            self._task = asyncio.create_task(
                self._run(text, queue, robot, settings, said, ended, news, before)
            )
        return self.status()

    def check(self, text: str, setup_name: str | None, robot_name: str) -> None:
        """Raises TaskRefused when this task can't start now: before a person is asked."""
        self._checked(text, setup_name, robot_name, False)

    def _checked(
        self, text: str, setup_name: str | None, robot_name: str, continues: bool
    ) -> tuple[str, dict, object, dict | None, list[Setup]]:
        settings = self.settings()
        if not settings["on"]:
            raise TaskRefused("AI tasks are off. Switch on Settings → Assistant → AI Tasks.")
        if self.running:
            raise TaskRefused("A task is running. Wait for it to end, or press STOP.")
        text = " ".join(str(text or "").split())
        if not text:
            raise TaskRefused("Write the task first.")
        if len(text) > MAX_TASK_CHARS:
            raise TaskRefused(f"The task is too long (at most {MAX_TASK_CHARS} characters).")
        robots = self.robots()
        robot = next((r for r in robots if r.name == robot_name), None)
        if robot is None:
            names = ", ".join(r.name for r in robots) or "none"
            raise TaskRefused(f"There is no robot called {robot_name!r} (robots: {names}).")
        if not robot.profile.skills:
            raise TaskRefused(f"{robot.name} ({robot.profile.title}) has no skills to do a task.")
        if why := PERMISSIONS.why_not(robot.name, ai=True, asked=False):
            raise TaskRefused(why)
        if MARKS.ended(robot.name):  # the question that asks for it
            raise TaskRefused(STOP_ENDED)
        before = self._before(robot.name) if continues else None
        if continues and before is None:
            raise TaskRefused(
                f"No task on {robot.name} ended in the last hour, so there is nothing to continue. "
                "Click Start for a new task."
            )
        try:
            queue = task_queue(setup_name or settings["model"], self.setups(), self.order())
        except NoSetup as e:
            raise TaskRefused(str(e)) from None
        over = self._over()
        why = [self._why_not(s, over) for s in queue]
        if all(why):
            raise TaskRefused(_no_ai(why))
        return text, settings, robot, before, queue

    def _before(self, robot: str) -> dict | None:
        """The last task on this robot, when it ended less than 1 hour ago (Continue)."""
        last = self._last.get(robot)
        if self.running and self.state.get("robot") == robot:
            return None  # it runs: nothing to reply to yet
        return last if last and time.time() - last["ended"] < CONTINUE_S else None

    async def close(self) -> None:
        """The brain stops: end a running task, and close the connection."""
        if self._task and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        if self._http and not self._http.closed:
            await self._http.close()

    # ---------- the limits ----------

    def _http_(self) -> aiohttp.ClientSession:
        if self._http is None or self._http.closed:
            self._http = aiohttp.ClientSession()
        return self._http

    def _stopped(self) -> str | None:
        """A STOP of the AI or of the task's robot came since the task began."""
        return "stopped" if MARKS.ended(self.state["robot"]) else None

    def _cut(self) -> str | None:
        """What ends the task at once, also while an AI thinks or a program runs: STOP, May drive
        taken away, or a real arm in the fake one's place."""
        taken = drive_taken(self.state["robot"])
        return self._stopped() or (TAKEN if taken else REPLACED if arm_replaced() else None)

    def _why_end(self, deadline: float, limit_usd: float) -> str | None:
        if why := self._cut():
            return why
        if time.monotonic() >= deadline:
            return "time limit"
        if self.state["cost_usd"] + self.state["api_equivalent_usd"] >= limit_usd:
            return "cost limit"
        return None

    def _ends(self, run: _Run) -> str | None:
        return self._why_end(run.deadline, run.settings["cost_limit_usd"])

    # ---------- which AI ----------

    def _over(self) -> dict[bool, str]:
        """The reached limits: True → for a service that costs money, False → for Claude Code."""
        money = "This month's AI budget is used up."
        equivalent = "This month's limit for Claude Code is reached."
        return {
            True: money if self.spend.over_budget() else "",
            False: equivalent if self.spend.over_equivalent() else "",
        }

    def _why_not(self, setup: Setup, over: dict[bool, str]) -> str:
        """Why this setup can't do a task now (a sentence), as far as known with no look; or ""."""
        if not setup.pictures or not setup.tools:
            what = "use tools" if setup.pictures else "see pictures"
            return f"The model {setup.model} cannot {what}."
        if setup.program:
            program = self.programs.get(setup.program)
            if program is None:
                return f"lab-os does not know the program {setup.program}."
            return program.why_not() or over[False]
        if not setup.usable:
            return f"{setup.title} has no API key ({setup.key_env})."
        return over[True] if setup.costs_money else ""

    async def _look_at(self, setup: Setup) -> str:
        """The same, with a look: is there a login, does the local server run?"""
        if setup.program:
            return await self.programs[setup.program].check()
        why = await reach(self._http_(), setup) if setup.local else None
        if why and not why.startswith("HTTP"):  # an answer, also an error: it runs
            return f"The AI server of {setup.name} does not run."
        return ""

    async def _work(self, run: _Run, queue: list[Setup]) -> None:
        """The AIs, one after the other, until one ends the task."""
        failed: list[str] = []
        for setup in queue:
            why = self._why_not(setup, self._over())
            if not why:
                look = asyncio.create_task(self._look_at(setup))
                if ends := await self._wait(look, run.deadline):
                    run.result = ends
                    return
                why = look.result()
            if not why:
                if failed:
                    await self._take_over(run, setup, failed)
                try:
                    await self._with(run, setup)
                    return
                except AiError as e:
                    why = _reason(e)
            log.warning("AI task: %s can't go on: %s", setup.name, why)
            failed.append(why)
            if ends := self._ends(run):  # STOP and the task's limits are no reason to go on
                run.result = ends
                return
        run.result, run.message = "AI error", _no_ai(failed)

    async def _take_over(self, run: _Run, setup: Setup, failed: list[str]) -> None:
        words = f"{setup.title} took over: {_list(failed)}."
        self.state |= {"setup": setup.name, "model": setup.model, "took_over": words}
        self._asks.ai = setup.title
        self.calls.write("ai_takeover", {}, "ok", words)
        if run.news is not None:
            run.news(words)
        if run.steps:  # the robot moved or looked already: a new picture
            look = asyncio.create_task(self._new_picture(run))
            run.result = await self._wait(look, run.deadline) or run.result

    async def _new_picture(self, run: _Run) -> None:
        for name, args in getattr(run.robot, "look_now", list)():
            answer = await self.tools.call(name, json.dumps(args))
            if images := self.tools.take_images():
                run.shown.add(images)
            else:
                log.info("AI task: no new picture from %s: %s", name, answer[:200])

    async def _with(self, run: _Run, setup: Setup) -> None:
        """This AI works on the task until it ends. Raises AiError when the service fails."""
        if run.result:
            return
        if not run.begun and hasattr(run.robot, "start_task"):
            run.robot.start_task()  # not before: a goal that was not said starts nothing
        run.begun = True
        if not setup.program:
            await self._chat(run, setup)
            return
        for first in (True, False):
            try:
                await self._outside(run, setup)
                return
            except outside.ProgramError as e:
                if not (first and e.again) or self._ends(run):
                    raise
                log.warning("AI task: %s, so it starts again", e)

    def _limit(self, setup: Setup) -> None:
        """Raises AiError when this month's limit for the setup is reached."""
        if (setup.program or setup.costs_money) and (why := self._over()[not setup.program]):
            raise AiError(why)

    def _system(self, run: _Run, setup: Setup) -> str:
        robot, roams, settings = run.robot, run.roams, run.settings
        where = PICTURES_IN_ANSWER if setup.keeps else PICTURES_LAST
        show = pictures.how_many(setup.last_pictures, settings["pictures"])
        if setup.keeps and show is not None and not setup.program:
            where += f" Only your last {show} stay; an older one becomes a short text."
        return SYSTEM.format(
            name=robot.name,
            title=robot.profile.title,
            skills=", ".join(robot.profile.skills),
            program_arg="robot" if robot.profile.kind == "car" else "arm",
            minutes=settings["time_limit_min"],
            dollars=settings["cost_limit_usd"],
            notes=self.tools.server.instructions,  # with the robot plug-ins' lines
            goal=ROAM_GOAL if roams else "",
            steps=ROAM_STEPS if roams else STEPS,
            check=(ROAM_CHECK if roams else CHECK).format(retries=recovery.RETRIES),
            pictures=PICTURES.format(
                where=where.format(show="all" if show is None else show),
                get_max=pictures.GET_MAX,
            ),
            memory=self._remembered(robot.name),
        )

    # ---------- the loop ----------

    async def _run(
        self,
        text: str,
        queue: list[Setup],
        robot,
        settings: dict,
        said: Awaitable[bool] | None,
        ended: Callable[[dict], object] | None,
        news: Callable[[str], object] | None,
        before: dict | None = None,
    ) -> None:
        limit_s = settings["time_limit_min"] * 60
        roams = getattr(robot, "roams", False)
        run = _Run(
            text,
            robot,
            settings,
            await self.tools.openai_tools(only=set(robot.ai_tools()) | {"run_program", MAX_SPEED}),
            TaskPictures(self.store, robot.name, text, settings["pictures"]),
            recovery.Failures(in_a_row=roams),
            news,
            before=before,
        )
        args = {"task": text, "model": queue[0].name, "robot": robot.name}
        if before:
            run.shown.carry(before["pictures"])
            args["continues"] = before["goal"]  # "What the AI did" shows it (issue #694)
        self.calls.write("ai_task", args, "next", "")
        log.info("AI task started: %r on %s with %s", text, robot.name, queue[0].name)
        try:
            if said is not None:
                run.result = await self._wait_said(said)
                self.state["_t0"] = time.monotonic()
            run.deadline = time.monotonic() + limit_s
            run.last = run.deadline - (min(LAST_S, LAST_PART * limit_s) if roams else 0.0)
            if not run.result:
                await self._work(run, queue)
        except asyncio.CancelledError:
            run.result, run.message = "stopped", "lab-os stopped."
            raise
        except Exception as e:  # never leave the task "running"
            log.exception("AI task failed")
            run.result, run.message = "failed", f"The loop failed: {e!r}"
        finally:
            await self._end(args, run.result, run.message, settings)
            self._learn(self.state["robot"], text, run.result or "failed", run.message, run.learned)
            self._keep_last(run)
        if ended is not None:
            ended(dict(self.state))

    async def _chat(self, run: _Run, setup: Setup) -> None:
        """A chat service: this loop asks it, runs its tool calls and asks again."""
        sent: list[dict] = [
            {"role": "system", "content": self._system(run, setup)},
            {"role": "user", "content": run.goal()},
        ]
        show = run.shown.show = pictures.how_many(setup.last_pictures, run.settings["pictures"])
        nudges, ending, tried = 0, False, False
        request: list[dict] = []  # kept for the one new try after an error
        while not run.result:
            if why := self._ends(run):
                run.result = why
                return
            self._limit(setup)
            if not ending and time.monotonic() >= run.last:
                ending = True
                sent.append({"role": "user", "content": TIME_OVER})
                request = []
            if not request:
                if self._too_many(run):
                    return
                self.state["rounds"] += 1
                note = ""
                if run.roams and self.state["rounds"] > 1:
                    note = self._note(run.robot, run.last)
                if setup.keeps:
                    shown = run.shown.next_parts(False)
                    _add_now(sent, note, shown)
                    new = sum(p["type"] == "image_url" for p in shown)
                    pictures.drop_older(sent, show, new)
                    request = [*sent]
                else:
                    request = [*sent, *_now(note, run.shown.next_parts())]
            reply = Reply()
            if setup.responses:
                asking = self._ask_thinking(setup, request, reply, run.tools, ending)
            else:
                asking = self._ask(setup, request, reply, [FINISH_TOOL] if ending else run.tools)
            ask = asyncio.create_task(asking)
            why = await self._wait(ask, run.deadline if ending else run.last)
            if why or not getattr(ask.exception(), "refused", False):
                self._count(setup, request, reply)
            if why == "time limit" and time.monotonic() < run.deadline:
                request = []
                continue  # a slow answer: the model still gets its chance to end the task
            if why:
                run.result = why
                return
            try:
                ask.result()
            except AiError as e:
                if tried:
                    raise
                tried = True
                log.warning("AI task: %s: %s One new try.", setup.name, e)
                await self._wait(asyncio.create_task(asyncio.sleep(AGAIN_S)), run.deadline)
                continue
            tried, request = False, []
            self._says(run, reply.text)
            if not reply.tool_calls:
                nudges += 1
                if nudges > NUDGES:
                    run.result, run.message = "failed", "The AI stopped calling tools."
                    return
                said = {"role": "assistant", "content": reply.text or ""} | _items(reply)
                sent += [said, {"role": "user", "content": GO_ON}]
                continue
            sent.append(_assistant(reply))
            for call in reply.tool_calls:
                answer = await self._do(run, call)
                sent.append({"role": "tool", "tool_call_id": call.id, "content": answer})

    async def _outside(self, run: _Run, setup: Setup) -> None:
        """An outside program (issue #711): it asks the model itself, and its tool calls come here.
        It lives only as long as this function."""
        program = self.programs[setup.program]
        session = outside.Session(program, setup, self._system(run, setup), run.tools)
        before = self.state["api_equivalent_usd"]
        watch = asyncio.create_task(self._watch(run, session))
        nudges, finished, get = 0, False, None
        first = [{"type": "text", "text": run.goal()}, *run.shown.next_parts()]
        try:
            await session.start(first)
            while not run.result:
                get = asyncio.create_task(session.events.get())
                quiet = time.monotonic() + QUIET_S
                why = await self._wait(get, min(quiet, run.deadline))
                if why == "time limit" and time.monotonic() < run.deadline:
                    raise outside.ProgramError(f"{setup.title} didn't answer in time.", again=True)
                if why:
                    run.result = why
                    return
                event = get.result()
                # a finish counts also when its own request reached a limit (`_do` looks for STOP)
                finish = isinstance(event, outside.Call) and event.name == FINISH
                if not finish and (why := self._ends(run)):
                    run.result = why
                    return
                if isinstance(event, outside.Asks):
                    if self._too_many(run):
                        return
                    self._limit(setup)
                    self.state["rounds"] += 1
                elif isinstance(event, outside.Says):
                    self._says(run, event.text)
                elif isinstance(event, outside.Used):
                    self._spent(setup, event.usage)
                elif isinstance(event, outside.Call):
                    answer = await self._do(run, ToolCall("", event.name, event.arguments))
                    finished = finish and run.result in ("done", "failed", "cannot")
                    if run.result or event.answer.done():
                        continue
                    if time.monotonic() >= run.last:
                        answer += f"\n\n{TIME_OVER}"
                    elif run.roams:
                        answer += f"\n\n{self._note(run.robot, run.last)}"
                    parts = [{"type": "text", "text": answer}, *run.shown.next_parts(False)]
                    event.answer.set_result(outside.mcp_content(parts))
                elif isinstance(event, outside.Ended):
                    nudges += 1
                    if nudges > NUDGES:
                        run.result, run.message = "failed", "The AI stopped calling tools."
                        return
                    await session.say([{"type": "text", "text": GO_ON}])
                elif isinstance(event, outside.Failed):
                    raise outside.ProgramError(event.message, event.again)
        finally:
            watch.cancel()
            if get is not None:
                get.cancel()
            await session.close(settle=finished)
            while not session.events.empty():  # what it used until its end
                if isinstance(event := session.events.get_nowait(), outside.Used):
                    self._spent(setup, event.usage)
            if session.reader.open_usage is not None:  # a request that was cut off
                self._spent(setup, session.reader.open_usage)
            self._compare(setup, self.state["api_equivalent_usd"] - before, session)

    async def _watch(self, run: _Run, session: outside.Session) -> None:
        """STOP (or another reason in `_cut`) ends the program at once, also while a call runs."""
        while self._cut() is None:
            await asyncio.sleep(TICK_S)
        session.kill()

    def _too_many(self, run: _Run) -> bool:
        """The number of steps ends the task (not for a robot that roams)."""
        if self.state["rounds"] < MAX_ROUNDS or run.roams:
            return False
        run.result, run.message = "failed", f"It took more than {MAX_ROUNDS} steps."
        return True

    def _says(self, run: _Run, text: str) -> None:
        if text := text.strip():
            self.calls.write("ai_says", {}, "ok", text)
            self.state["step"] = text
            run.steps.append(f'The AI said: "{text[:STEP_CHARS]}"')

    async def _do(self, run: _Run, call: ToolCall) -> str:
        """One tool call of the AI, with every check: the answer for it. It can end the task."""
        answer = await self._one_call(run, call)
        asked = f"{call.name}({call.arguments[:STEP_CHARS]})"
        run.steps.append(f"{asked}: {' '.join(answer.split())[:STEP_CHARS]}")
        return answer

    async def _one_call(self, run: _Run, call: ToolCall) -> str:
        if run.result:  # finish came first, or a limit: the rest doesn't run
            return "Error: not run: the task ended."
        if call.name == FINISH and self._cut() is None:
            run.result, run.message = _finish(call.arguments)
            run.learned |= _lesson(call.arguments)
            return "The task ended."
        if why := self._ends(run):
            run.result = why
            return f"Error: not run: {why}."
        if time.monotonic() >= run.last:
            return "Error: not run: the time is over."
        if call.name in (pictures.LIST, pictures.GET):
            logged, answer = run.shown.call(call.name, _object(call.arguments))
            bad = answer.startswith("Error:")
            self.calls.write(call.name, logged, "refused" if bad else "ok", answer)
            return answer
        if call.name == recovery.CHECK:
            problem = recovery.check_answer(call.arguments)
            seen = ("error", problem) if problem else ("ok", "It worked.")
            self.calls.write("ai_check", {}, *seen)
            answer = "" if problem else "Good. Go on."
            if not problem:
                run.failures.worked(checked=True)
        else:
            remaining = run.last - time.monotonic()
            arguments = _arguments(call, run.robot, run.params, remaining)
            robot = self.state["robot"]
            other = _other_robot(call, robot) if call.name in self.tools.moves else ""
            if other:
                why = not_the_tasks(robot, other)
                self.calls.write(call.name, _object(call.arguments), "refused", why)
                answer = f"Error: Refused: {why}."
            else:
                with for_task_robot(robot):  # a program moves only this robot (issue #752)
                    asked = asyncio.create_task(self.tools.call(call.name, arguments))
                # STOP does not wait for a tool that runs (issue #750): it is cut off
                if why := await self._wait(asked, math.inf, self._stopped):
                    run.result = why
                    return f"Error: {call.name} was cut off: {why}."
                answer = asked.result()
            if images := self.tools.take_images():
                run.shown.add(images)
                answer = answer or SEEN
            problem = recovery.problem_in(call.name, answer, run.look, run.not_failures)
            if problem:
                self.calls.write("ai_check", {}, "error", problem)
            elif call.name == "run_program":
                run.learned["program"] = _program_that_ran(arguments, answer)
            if not problem and call.name not in run.look:
                run.failures.worked()
            if run.roams and self._cut() is None and (stuck := run.robot.stuck()):
                run.result, run.message, problem = "failed", stuck, None
        if problem:
            run.failures.failed()
            self.state["retries"] = min(run.failures.count, recovery.RETRIES)
            if run.failures.count > recovery.RETRIES:
                run.result, run.message = "failed", recovery.gave_up(problem)
                tail = "The task ended: too many failed steps."
            else:
                tail = recovery.try_again(problem, run.failures.count, run.ideas)
            answer = f"{answer}\n\n{tail}" if answer else tail
        return answer

    def _note(self, robot, last: float) -> str:
        """What a robot that roams gets after each step: the time and its path."""
        left = max(0.0, last - time.monotonic())
        since = time.monotonic() - self.state["_t0"]
        return (
            f"{NOTE} {_minutes(since)} since the start; the robot can move for {_minutes(left)} "
            f"more. {robot.task_note()}"
        )

    async def _wait_said(self, said: Awaitable[bool]) -> str:
        """Wait until the goal was said (""), or why the task ends before the first move."""
        waiting = asyncio.ensure_future(said)
        why = await self._wait(waiting, math.inf)
        return why or ("" if waiting.result() else NOT_SAID)

    def _keep_last(self, run: _Run) -> None:
        """Keep the task that ended, for a reply to it (Continue, issue #694): the goal with the
        replies so far, its steps in short, how it ended, and its last pictures."""
        goal = run.text
        if run.before:
            goal = f"{run.before['goal']} {REPLIED} {run.text}"[:GOAL_CHARS]
        self._last[self.state["robot"]] = {  # the name it began with: the arm can be replaced
            "goal": goal,
            "steps": [" ".join(s.split())[:CARRIED_CHARS] for s in run.steps[-CARRIED_STEPS:]],
            "left_out": max(0, len(run.steps) - CARRIED_STEPS),
            "result": self.state["result"],
            "message": self.state["message"],
            "ended": time.time(),
            "pictures": run.shown.last(),
        }

    def _remembered(self, robot: str) -> str:
        """The robot's memory for the model; the task runs on without it if it can't be read."""
        try:
            return self.memory.prompt(robot)
        except (OSError, ValueError) as e:
            log.warning("AI task: the memory of %s: %r", robot, e)
            return "No notes (the memory can't be read)."

    def _learn(self, robot: str, task: str, result: str, message: str, learned: dict) -> None:
        """Keep what the task learned in the robot's memory: the last program that worked (when
        the model asked to keep it and the task is done), else the model's note. The brain writes
        none by itself: a STOP, an error or a failed try is no fact about the robot (issue #706)."""
        if result in ("stopped", TAKEN, REPLACED, NOT_SAID, "AI error"):
            return
        note = learned.get("note") or ""
        try:
            if learned.get("keep") and learned["program"] and result == "done":
                entry = self.memory.add_program(robot, learned["program"], note or message, task)
            else:
                entry = self.memory.add_note(robot, note, task) if note else None
        except (OSError, ValueError) as e:
            log.warning("AI task: keeping a note for %s: %r", robot, e)
            return
        if entry:
            what = "A program" if entry["kind"] == "program" else "A note"
            self.calls.write("ai_memory", {"robot": robot}, "ok", f"{what}: {entry['text']}")

    async def _ask(self, setup: Setup, sent: list[dict], reply: Reply, tools: list[dict]) -> None:
        async for _piece in stream_chat(self._http_(), setup, sent, reply, tools, QUIET_S):
            pass

    async def _ask_thinking(
        self, setup: Setup, sent: list[dict], reply: Reply, tools: list[dict], ending: bool
    ) -> None:
        only = FINISH if ending else ""
        await responses.ask(self._http_(), setup, sent, reply, tools, QUIET_S, only)

    async def _wait(
        self, ask: asyncio.Task, deadline: float, cut: Callable[[], str | None] | None = None
    ) -> str | None:
        """Wait for the model's answer or a tool; cut it off at STOP (`cut`, default: all of `_cut`)
        or the time limit (why, or None)."""
        cut = cut or self._cut
        while not ask.done():
            await asyncio.wait({ask}, timeout=TICK_S)
            if ask.done():
                break
            why = cut() or ("time limit" if time.monotonic() >= deadline else None)
            if why:
                ask.cancel()
                with contextlib.suppress(asyncio.CancelledError, AiError):
                    await ask
                return why
        return None

    def _count(self, setup: Setup, sent: list[dict], reply: Reply) -> None:
        """Put one request's cost in the AI spend and in the task's total."""
        usage = reply.usage
        if not usage.tokens_in and not usage.tokens_out:
            if not reply.text and not reply.tool_calls:
                usage = Usage(estimate(sent, "").tokens_in, 0, 0, True)  # cut off: input billed
            else:
                usage = estimate(sent, reply.text)
        u = usage
        cost = setup.cost(u.tokens_in, u.tokens_out, u.tokens_cached, u.written_5m, u.written_1h)
        self.spend.write(setup.name, setup.model, usage, cost, kind="task")
        self.state["cost_usd"] = round(self.state["cost_usd"] + cost, 6)

    def _spent(self, setup: Setup, usage: Usage) -> None:
        """One request of an outside program: its API equivalent, apart from the real money."""
        u = usage
        cost = setup.cost(u.tokens_in, u.tokens_out, u.tokens_cached, u.written_5m, u.written_1h)
        self.spend.write(setup.name, setup.model, usage, cost, kind="task", equivalent=True)
        total = self.state["api_equivalent_usd"] + cost
        self.state["api_equivalent_usd"] = round(total, 6)

    def _compare(self, setup: Setup, ours: float, session: outside.Session) -> None:
        """The prices in models.yaml against the program's own total, in the log."""
        total = session.reader.total_usd
        if total is None:
            log.info("AI task: API equivalent $%.4f (%s)", ours, setup.model)
            return
        far = abs(total - ours) > COST_DIFFERS * max(total, ours)
        words = "AI task: API equivalent $%.4f (%s); the program itself says $%.4f"
        log.log(logging.WARNING if far else logging.INFO, words, ours, setup.model, total)

    async def _end(self, args: dict, result: str, message: str, settings: dict) -> None:
        result = result or "failed"
        if result == "stopped":
            message = message or "STOP ended the task."
        elif result == TAKEN:  # its move ended by itself
            result, message = "stopped", DRIVE_TAKEN
        elif result == REPLACED:  # the fake arm is gone
            result, message = "stopped", NEW_ARM
        elif result == NOT_SAID:  # nothing moved
            result, message = "stopped", NOT_STARTED
        elif result == "time limit":
            message = f"The task reached its time limit ({settings['time_limit_min']:g} min)."
        elif result == "cost limit":
            message = (
                f"The cost limit for one task (${settings['cost_limit_usd']:.2f}) ended the task. "
                "Change it in Settings → Assistant → AI Task Cost Limit."
            )
        self.sessions.end(SESSION)
        seconds = round(time.monotonic() - self.state["_t0"], 1)
        self.state |= {"result": result, "message": message, "seconds": seconds}
        if self.state["rounds"]:  # an AI worked on it
            self.history.add(self.state)
        brief = {
            "result": result,
            "message": message,
            "cost_usd": self.state["cost_usd"],
            "api_equivalent_usd": self.state["api_equivalent_usd"],
            "seconds": seconds,
        }
        self.calls.write("ai_task", args, OUTCOMES.get(result, "error"), brief)
        log.info(
            "AI task ended: %s (%s), %d step(s), %.0f s, $%.4f, API equivalent $%.4f",
            result,
            message,
            self.state["rounds"],
            seconds,
            self.state["cost_usd"],
            self.state["api_equivalent_usd"],
        )


def _reason(error: AiError) -> str:
    """The first part of a service's sentence: "OpenAI is busy (HTTP 503). Try again soon." ends
    after the reason, and so does "..., so chat is paused."."""
    return re.split(r"\.\s|, so ", str(error))[0].rstrip(".") + "."


def _list(reasons: list[str]) -> str:
    """Sentences as the parts of one."""
    return "; ".join(r.rstrip(".") for r in reasons)


def _no_ai(reasons: list[str]) -> str:
    return f"No AI can do the task now: {_list(list(dict.fromkeys(reasons)))}."


def _continued(before: dict, reply: str) -> str:
    """The first message of Continue: the last task, how it ended, its steps, and the reply."""
    left = before["left_out"]
    return CONTINUED.format(
        stop=STOP_BEFORE if before["result"] == "stopped" else "",
        goal=before["goal"],
        result=before["result"],
        message=before["message"] or "",
        left_out=f" ({left} earlier steps are left out)" if left else "",
        steps="\n".join(f"- {s}" for s in before["steps"]) or "- No steps.",
        reply=reply,
    )


def _assistant(reply: Reply) -> dict:
    """The model's tool calls, sent back as they came (Gemini wants its thought_signature)."""
    return {
        "role": "assistant",
        "content": reply.text or None,
        "tool_calls": [
            {
                "id": c.id,
                "type": "function",
                "function": {"name": c.name, "arguments": c.arguments or "{}"},
            }
            | ({"extra_content": c.extra} if c.extra else {})
            for c in reply.tool_calls
        ],
    } | _items(reply)


def _items(reply: Reply) -> dict:
    """The answer of a model that thinks, with its thoughts, to send back as it came."""
    return {"items": reply.items} if reply.items else {}


def _object(arguments: str) -> dict:
    """A tool call's arguments as a dict ({} when they are not a JSON object)."""
    try:
        a = json.loads(arguments or "{}")
    except ValueError:
        return {}
    return a if isinstance(a, dict) else {}


def _finish(arguments: str) -> tuple[str, str]:
    """The finish call's result and the sentence for the page."""
    a = _object(arguments)
    result = a.get("result") if a.get("result") in ("done", "failed", "cannot") else "failed"
    summary = str(a.get("summary") or "").strip()
    if result == "cannot" and a.get("missing_skill"):
        summary = f"The robot has no {a['missing_skill']} skill. {summary}".strip()
    return result, summary


def _lesson(arguments: str) -> dict:
    """The finish call's note for the robot's memory, and whether to keep the last program."""
    a = _object(arguments)
    note = str(a.get("note") or "").strip()
    if note.lower().strip(".") in NO_NOTE:
        note = ""
    return {"note": note, "keep": a.get("keep_program") is True}


def _program_that_ran(arguments: str, answer: str) -> str:
    """A run_program call's code when the program ran to its end, else ""."""
    try:
        done = json.loads(answer).get("result") == "done"
        code = json.loads(arguments).get("code")
    except (ValueError, AttributeError):
        return ""
    return code if done and isinstance(code, str) else ""


def _other_robot(call: ToolCall, robot: str) -> str:
    """The name of another robot that the call gives, or ""."""
    args = _object(call.arguments)
    return next((str(n) for k in ("arm", "robot") if (n := args.get(k)) and n != robot), "")


def _arguments(call, robot, params: dict, remaining_s: float) -> str:
    """The call's arguments, aimed at the task's robot: its name in the robot argument, and a
    program in the task's own session, within the time left."""
    try:
        args = json.loads(call.arguments or "{}")
    except ValueError:
        return call.arguments  # the tool call says it isn't valid JSON
    if not isinstance(args, dict):
        return call.arguments
    # set_max_speed says its robot itself: another robot's is refused there, not changed to this one
    if robot.robot_arg in params.get(call.name, {}) and call.name != MAX_SPEED:
        args[robot.robot_arg] = robot.name
    if call.name == "run_program":
        asked = args.get("time_limit_s")
        asked = asked if isinstance(asked, int | float) and asked > 0 else DEFAULT_LIMIT_S
        args |= {
            "session": SESSION,
            "end_session": False,
            "time_limit_s": max(1.0, min(asked, remaining_s)),
        }
    return json.dumps(args)


def _minutes(seconds: float) -> str:
    return f"{int(seconds // 60)} min {int(seconds % 60)} s"


def _now(note: str, shown: list[dict]) -> list[dict]:
    """The end of a request: the note and the pictures. It is new for each request and does not stay
    in the messages: each picture costs tokens, and the times and the note change."""
    parts = [*([{"type": "text", "text": note}] if note else []), *shown]
    return [{"role": "user", "content": parts}] if parts else []


def _add_now(sent: list[dict], note: str, shown: list[dict]) -> None:
    """The same for a model that keeps its messages (`Setup.keeps`): they go in the last tool answer
    (a message after it would start a new turn), or in a message of their own."""
    for message in _now(note, shown):
        if sent[-1]["role"] == "tool":
            answer = {"type": "text", "text": sent[-1]["content"]}
            sent[-1]["content"] = [answer, *message["content"]]
        else:
            sent.append(message)
