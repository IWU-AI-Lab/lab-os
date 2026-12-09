"""The brain runs the AI's loop for one task (issue #567): a task in words ("Put the blue cube in
the cup") → the model looks (camera pictures), calls a robot tool or writes a program, sees the
result, and goes on until it calls `finish`, a limit ends it, or STOP.

Swappable parts, so nothing here names a robot or a model:
- **The model:** a setup in models.yaml by its name (any OpenAI-style service, `lab_os.ai.client`).
- **The robot:** any robot object with `name`, `profile` (config/robots/), `ai_tools()` (the MCP
  tools that drive or read it) and `robot_arg` (the tools' argument that names it, or None). The
  loop offers only those tools, plus `run_program` and `finish`, and tells the model the robot's
  skills: a task that needs another skill ends with "cannot". A robot may also have `start_task()`
  (called before a task's first model request) and `max_speed_api` (the address of its Max Speed,
  for the Task panel's box; issue #665).
- **A robot that roams** (`roams`, a car; issue #658): its goal may have an end ("drive to the
  chair") or be open ("wander for 3 minutes"); the model reads that from the words. No number of
  steps ends such a task, only the time, the cost, STOP, failed steps in a row, or the robot's
  `stuck()`. After each step the model gets the time and the robot's `task_note()` (its path).
  Shortly before the time limit the robot moves no more, and the model ends the task: an open goal
  is then done.

Every move goes through the brain's own MCP tools, so it has every check an AI tool's call has
(STOP, the soft limits, the floor, the speed caps, one controller at a time) and shows on the AI
Control page; the loop's own steps (the task, what the AI said, the end) go in the same log.
Off by default (place.yaml → ai_tasks); each task has a time and a dollar limit, and its cost goes
in the AI spend (kind "task"). STOP on any page ends the task at once: a model request is cut
off; a running move or program ends on STOP by itself. It ends in the same way when May drive is
taken away from the screen that started it (lab_os.asker, issue #653); no other robot stops then.

The pictures (issue #674, `lab_os.ai.pictures`): the model calls the camera when it wants one. Each
request ends with its last few pictures, with how old they are. The brain keeps older ones for 1
hour, and the model can ask for them (list_pictures, get_pictures).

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
import time
from collections.abc import Awaitable, Callable

import aiohttp

from lab_os import config
from lab_os.ai import pictures, recovery
from lab_os.ai.client import AiError, Reply, Usage, estimate, stream_chat
from lab_os.ai.models import NoSetup, Setup, load_setups, pick
from lab_os.ai.pictures import PictureStore, TaskPictures
from lab_os.ai.robot_memory import RobotMemory
from lab_os.ai.spend import SpendLog
from lab_os.ai.tools import ChatTools
from lab_os.asker import DRIVE_TAKEN, drive_taken
from lab_os.tools.calllog import CallLog
from lab_os.tools.program import DEFAULT_LIMIT_S, ProgramSessions

log = logging.getLogger(__name__)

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
NOT_SAID = "not started"  # the sentence before the first move was cut off (issue #659)
NOT_STARTED = "The task did not start, because something interrupted its first sentence."
NUDGES = 2  # answers with no tool call before the task ends
NO_NOTE = ("none", "no note", "n/a", "null")  # a model writes this instead of no note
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
In a run_program program, name it in each robot call: {program_arg}="{name}".

Work in a loop: look first (the status, camera pictures), then move with one tool or write one \
short program (run_program), then check the result. Go on until the task is done.{goal}
- Done and checked: call finish with result "done".
- Tried and can't: call finish with "failed", and say why.
- The task needs a skill this robot doesn't have: don't try. Call finish with "cannot", and name \
the skill in missing_skill.
- A result that says "stopped": call finish with "failed". Never move again after a stop.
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
brings none (its "pictures" are files, and you cannot open them). At the end of the messages, you \
see your last pictures (up to {show}; after a step with more, all of that step). Each has a \
label: how long ago it was, and which camera took it or where the camera looked. That direction is \
from the robot's front at that time, and so is the scale in the picture: after the robot moved, \
they are not from its front as it is now.
The brain keeps your older pictures for 1 hour, also those of earlier tasks. When you need one \
(for example to go back to a thing that you saw), call list_pictures, then get_pictures with up to \
{get_max} numbers in one call."""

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


class TaskLoop:
    def __init__(
        self,
        tools: ChatTools,
        robots: Callable[[], list],
        spend: SpendLog,
        calls: CallLog,
        stops: Callable[[], int],
        sessions: ProgramSessions | None = None,
        settings: Callable[[], dict] = config.ai_tasks,
        setups: Callable[[], dict[str, Setup]] = load_setups,
        memory: RobotMemory | None = None,
        store: PictureStore | None = None,
    ):
        """`tools`: the brain's MCP tools (only the robot's are offered). `robots()`: every robot
        a task may drive. `stops()`: a count that grows with each STOP on any page."""
        self.tools, self.robots, self.spend, self.calls = tools, robots, spend, calls
        self.stops, self.settings, self.setups = stops, settings, setups
        self.sessions = sessions if sessions is not None else ProgramSessions()
        self.memory = memory if memory is not None else RobotMemory()
        self.store = store if store is not None else PictureStore()
        self._task: asyncio.Task | None = None
        self._http: aiohttp.ClientSession | None = None
        self.state: dict = {}  # the running or last task, for the page

    # ---------- what the page shows ----------

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def status(self) -> dict:
        """On or off, the limits, the setups and robots to choose from, and the task now (or the
        last one)."""
        settings = self.settings()
        try:
            setups = self.setups()
        except Exception as e:  # a half-edited models.yaml: the page says so
            log.warning("AI task: models.yaml: %s", e)
            setups = {}
        out = {
            "on": settings["on"],
            "model": settings["model"],
            "time_limit_min": settings["time_limit_min"],
            "cost_limit_usd": settings["cost_limit_usd"],
            "setups": [
                {"name": s.name, "where": s.where, "model": s.model, "usable": s.usable}
                for s in setups.values()
            ],
            "robots": [
                {
                    "name": r.name,
                    "title": r.profile.title,
                    "skills": list(r.profile.skills),
                    "max_speed_api": getattr(r, "max_speed_api", ""),
                }
                for r in self.robots()
            ],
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
    ) -> dict:
        """Start a task in the background (from another screen: inside `asked_by`). Raises
        TaskRefused with the reason. `said`: nothing runs before it is True; False ends the task
        (the assistant says the goal first, issue #659). `ended(state)`: called once at the end,
        not when the brain stops."""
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
        try:
            setup = pick(setup_name or settings["model"], self.setups())
        except NoSetup as e:
            raise TaskRefused(str(e)) from None
        if self.spend.over_budget():
            raise TaskRefused("This month's AI budget is used up, so AI tasks are paused.")
        self.state = {
            "text": text,
            "robot": robot.name,
            "setup": setup.name,
            "model": setup.model,
            "result": "running",
            "message": "",
            "cost_usd": 0.0,
            "rounds": 0,
            "retries": 0,
            "step": "",  # what the AI said last, for "what is the robot doing?"
            "started": time.time(),
            "_t0": time.monotonic(),
        }
        self._task = asyncio.create_task(
            self._run(text, setup, robot, settings, self.stops(), said, ended)
        )
        return self.status()

    async def close(self) -> None:
        """The brain stops: end a running task, and close the connection."""
        if self._task and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        if self._http and not self._http.closed:
            await self._http.close()

    # ---------- the loop ----------

    def _http_(self) -> aiohttp.ClientSession:
        if self._http is None or self._http.closed:
            self._http = aiohttp.ClientSession()
        return self._http

    def _why_end(self, stops0: int, deadline: float, limit_usd: float) -> str | None:
        if self.stops() != stops0:
            return "stopped"
        if drive_taken():
            return TAKEN
        if time.monotonic() >= deadline:
            return "time limit"
        if self.state["cost_usd"] >= limit_usd:
            return "cost limit"
        return None

    async def _run(
        self,
        text: str,
        setup: Setup,
        robot,
        settings: dict,
        stops0: int,
        said: Awaitable[bool] | None,
        ended: Callable[[dict], object] | None,
    ) -> None:
        limit_s = settings["time_limit_min"] * 60
        limit_usd = settings["cost_limit_usd"]
        names = set(robot.ai_tools()) | {"run_program"}
        offered = await self.tools.openai_tools(only=names)
        params = {
            t["function"]["name"]: (t["function"]["parameters"] or {}).get("properties") or {}
            for t in offered
        }
        tools = [*offered, *pictures.TOOLS, recovery.CHECK_TOOL, FINISH_TOOL]
        shown = TaskPictures(self.store, robot.name, text, settings["pictures"])
        look = set(getattr(robot, "look_tools", ()))
        roams = getattr(robot, "roams", False)
        news = getattr(robot, "not_failures", frozenset())
        ideas = recovery.ROAM_IDEAS if roams else recovery.ARM_IDEAS
        program_arg = "robot" if robot.profile.kind == "car" else "arm"
        system = SYSTEM.format(
            name=robot.name,
            title=robot.profile.title,
            skills=", ".join(robot.profile.skills),
            program_arg=program_arg,
            minutes=settings["time_limit_min"],
            dollars=limit_usd,
            notes=self.tools.server.instructions,  # with the robot plug-ins' lines
            goal=ROAM_GOAL if roams else "",
            steps=ROAM_STEPS if roams else STEPS,
            check=(ROAM_CHECK if roams else CHECK).format(retries=recovery.RETRIES),
            pictures=PICTURES.format(show=settings["pictures"], get_max=pictures.GET_MAX),
            memory=self._remembered(robot.name),
        )
        sent: list[dict] = [
            {"role": "system", "content": system},
            {"role": "user", "content": f"The task: {text}"},
        ]
        args = {"task": text, "model": setup.name, "robot": robot.name}
        self.calls.write("ai_task", args, "next", "")
        log.info("AI task started: %r on %s with %s/%s", text, robot.name, setup.name, setup.model)
        result, message, nudges = "", "", 0
        failures, learned = recovery.Failures(in_a_row=roams), {"program": ""}
        try:
            if said is not None:
                result = await self._wait_said(said, stops0)
                self.state["_t0"] = time.monotonic()
            deadline = time.monotonic() + limit_s
            # from here on, a robot that roams stands still and the model ends the task
            last = deadline - min(LAST_S, LAST_PART * limit_s) if roams else deadline
            ending = False
            while not result:
                why = self._why_end(stops0, deadline, limit_usd)
                if why:
                    result = why
                    break
                if not ending and time.monotonic() >= last:
                    ending = True
                    sent.append({"role": "user", "content": TIME_OVER})
                if self.state["rounds"] >= MAX_ROUNDS and not roams:
                    result, message = "failed", f"It took more than {MAX_ROUNDS} steps."
                    break
                self.state["rounds"] += 1
                if self.state["rounds"] == 1 and hasattr(robot, "start_task"):
                    robot.start_task()  # not before: a goal that was not said starts nothing
                reply = Reply()
                offer = [FINISH_TOOL] if ending else tools
                note = self._note(robot, last) if roams and self.state["rounds"] > 1 else ""
                request = [*sent, *_now(note, shown.next_parts())]
                ask = asyncio.create_task(self._ask(setup, request, reply, offer))
                why = await self._wait(ask, stops0, deadline if ending else last)
                self._count(setup, request, reply)
                if why == "time limit" and time.monotonic() < deadline:
                    continue  # a slow answer: the model still gets its chance to end the task
                if why:
                    result = why
                    break
                ask.result()  # an AiError ends the task (below)
                if reply.text.strip():
                    self.calls.write("ai_says", {}, "ok", reply.text.strip())
                    self.state["step"] = reply.text.strip()
                if not reply.tool_calls:
                    nudges += 1
                    if nudges > NUDGES:
                        result, message = "failed", "The AI stopped calling tools."
                        break
                    sent += [
                        {"role": "assistant", "content": reply.text or ""},
                        {"role": "user", "content": "Go on with the tools, or call finish."},
                    ]
                    continue
                sent.append(_assistant(reply))
                for call in reply.tool_calls:
                    if result:  # finish came first, or a limit: the rest doesn't run
                        answer = "Error: not run: the task ended."
                    elif call.name == FINISH and not drive_taken():
                        result, message = _finish(call.arguments)
                        learned |= _lesson(call.arguments)
                        answer = "The task ended."
                    elif why := self._why_end(stops0, deadline, limit_usd):
                        answer = f"Error: not run: {why}."
                        result = result or why
                    elif time.monotonic() >= last:
                        answer = "Error: not run: the time is over."
                    elif call.name in (pictures.LIST, pictures.GET):
                        logged, answer = shown.call(call.name, _object(call.arguments))
                        bad = answer.startswith("Error:")
                        self.calls.write(call.name, logged, "refused" if bad else "ok", answer)
                    else:
                        if call.name == recovery.CHECK:
                            problem = recovery.check_answer(call.arguments)
                            seen = ("error", problem) if problem else ("ok", "It worked.")
                            self.calls.write("ai_check", {}, *seen)
                            answer = "" if problem else "Good. Go on."
                            if not problem:
                                failures.worked(checked=True)
                        else:
                            remaining = last - time.monotonic()
                            arguments = _arguments(call, robot, params, remaining)
                            answer = await self.tools.call(call.name, arguments)
                            if images := self.tools.take_images():
                                shown.add(images)
                                answer = answer or SEEN
                            problem = recovery.problem_in(call.name, answer, look, news)
                            if problem:
                                self.calls.write("ai_check", {}, "error", problem)
                            elif call.name == "run_program":
                                learned["program"] = _program_that_ran(arguments, answer)
                            if not problem and call.name not in look:
                                failures.worked()
                            if roams and self.stops() == stops0 and (stuck := robot.stuck()):
                                result, message, problem = "failed", stuck, None
                        if problem:
                            failures.failed()
                            self.state["retries"] = min(failures.count, recovery.RETRIES)
                            if failures.count > recovery.RETRIES:
                                result, message = "failed", recovery.gave_up(problem)
                                tail = "The task ended: too many failed steps."
                            else:
                                tail = recovery.try_again(problem, failures.count, ideas)
                            answer = f"{answer}\n\n{tail}" if answer else tail
                    sent.append({"role": "tool", "tool_call_id": call.id, "content": answer})
        except AiError as e:
            result, message = "AI error", str(e)
        except asyncio.CancelledError:
            result, message = "stopped", "lab-os stopped."
            raise
        except Exception as e:  # never leave the task "running"
            log.exception("AI task failed")
            result, message = "failed", f"The loop failed: {e!r}"
        finally:
            await self._end(robot, args, result, message, settings)
            self._learn(robot.name, text, result or "failed", message, learned)
        if ended is not None:
            ended(dict(self.state))

    def _note(self, robot, last: float) -> str:
        """What a robot that roams gets after each step: the time and its path."""
        left = max(0.0, last - time.monotonic())
        since = time.monotonic() - self.state["_t0"]
        return (
            f"{NOTE} {_minutes(since)} since the start; the robot can move for {_minutes(left)} "
            f"more. {robot.task_note()}"
        )

    async def _wait_said(self, said: Awaitable[bool], stops0: int) -> str:
        """Wait until the goal was said (""), or why the task ends before the first move."""
        waiting = asyncio.ensure_future(said)
        why = await self._wait(waiting, stops0, math.inf)
        return why or ("" if waiting.result() else NOT_SAID)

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
        if result in ("stopped", TAKEN, NOT_SAID, "AI error"):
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

    async def _wait(self, ask: asyncio.Task, stops0: int, deadline: float) -> str | None:
        """Wait for the model's answer; cut it off at STOP or the time limit (why, or None)."""
        while not ask.done():
            await asyncio.wait({ask}, timeout=TICK_S)
            if ask.done():
                break
            why = (
                "stopped"
                if self.stops() != stops0
                else TAKEN
                if drive_taken()
                else "time limit"
                if time.monotonic() >= deadline
                else None
            )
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
        cost = setup.cost(usage.tokens_in, usage.tokens_out, usage.tokens_cached)
        self.spend.write(setup.name, setup.model, usage, cost, kind="task")
        self.state["cost_usd"] = round(self.state["cost_usd"] + cost, 6)

    async def _end(self, robot, args: dict, result: str, message: str, settings: dict) -> None:
        result = result or "failed"
        if result == "stopped":
            message = message or "STOP ended the task."
            try:  # STOP on another robot's page: this robot holds still too
                await robot.call("stop")
            except Exception as e:
                log.warning("AI task: stopping %s: %r", robot.name, e)
        elif result == TAKEN:  # its move ended by itself; a stop here would end other requests
            result, message = "stopped", DRIVE_TAKEN
        elif result == NOT_SAID:  # nothing moved, and a stop here would end the new question
            result, message = "stopped", NOT_STARTED
        elif result == "time limit":
            message = f"The task reached its time limit ({settings['time_limit_min']:g} min)."
        elif result == "cost limit":
            message = f"The task reached its cost limit (${settings['cost_limit_usd']:.2f})."
        self.sessions.end(SESSION)
        seconds = round(time.monotonic() - self.state["_t0"], 1)
        self.state |= {"result": result, "message": message, "seconds": seconds}
        brief = {
            "result": result,
            "message": message,
            "cost_usd": self.state["cost_usd"],
            "seconds": seconds,
        }
        self.calls.write("ai_task", args, OUTCOMES.get(result, "error"), brief)
        log.info(
            "AI task ended: %s (%s), %d step(s), %.0f s, $%.4f",
            result,
            message,
            self.state["rounds"],
            seconds,
            self.state["cost_usd"],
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
    }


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


def _arguments(call, robot, params: dict, remaining_s: float) -> str:
    """The call's arguments, aimed at the task's robot: its name in the robot argument, and a
    program in the task's own session, within the time left."""
    try:
        args = json.loads(call.arguments or "{}")
    except ValueError:
        return call.arguments  # the tool call says it isn't valid JSON
    if not isinstance(args, dict):
        return call.arguments
    if robot.robot_arg and robot.robot_arg in params.get(call.name, {}):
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
