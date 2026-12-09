"""Recovery for the AI task loop (issue #569): after each step, check the result, and try again in
another way a limited number of times, then stop and say why.

Two checks, and nothing here names a robot or a model:
- **The robot's own readings:** each move tool's answer says what happened (`result`: "missed" when
  the gripper closed on nothing, "stopped_short", "obstacle", ...; `short`; a refusal). Every
  robot's tools answer this way, so one check fits every robot. A robot's "look" tools (its
  `look_tools`: status, camera, previews) are not steps.
- **The camera:** the model takes a picture when it needs one, and calls `check_step` (for example
  "the cube did not move").

A robot that roams (a car, issue #658) meets an obstacle every few moves. Its `not_failures` are the
results that are only news for the model, and `Failures` counts its failed steps in a row. The robot
itself says when it is stuck.
"""

import json
import re
from dataclasses import dataclass

RETRIES = 3  # tries again after a failed step; the next failure ends the task
CHECK = "check_step"
CHECK_TOOL = {
    "type": "function",
    "function": {
        "name": CHECK,
        "description": "Say whether the last step worked. Call it after each move: read the "
        "robot's numbers, and when you need a picture, call the camera first. ok: true when it "
        "worked. ok: false, and the problem in one sentence (for example 'the cube did not "
        "move'), when it didn't.",
        "parameters": {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}, "problem": {"type": "string"}},
            "required": ["ok"],
        },
    },
}

# A move's result that means the step failed → the sentence when the answer has no message
FAILED = {
    "missed": "the gripper closed on nothing: the grip missed",
    "not_placed": "the arm did not reach the place, so the object is still in the gripper",
    "stopped_short": "the move stopped short of its target",
    "obstacle": "something was in the way",
    "refused": "the move was refused",
    "error": "the program failed",
    "time limit": "the program reached its time limit",
    "time_limit": "the move ended before it reached its target",
    "disconnected": "the robot is disconnected",
}
_RESULT = re.compile(r'"result":\s*"([^"]+)"')


def _parse(answer: str) -> dict | None:
    try:
        d = json.loads(answer)
    except ValueError:  # a long answer is cut off: read the first result in it
        m = _RESULT.search(answer)
        return {"result": m.group(1)} if m else None
    return d if isinstance(d, dict) else None


def _why(d: dict, news: frozenset[str]) -> str | None:
    result = d.get("result")
    if result in FAILED and result not in news:
        said = d.get("message") or d.get("error") or d.get("problem") or d.get("why")
        return str(said or FAILED[result])
    if d.get("short") is True:
        return str(d.get("message") or FAILED["stopped_short"])
    return None


def problem_in(
    tool: str, answer: str, look_tools: set[str], news: frozenset[str] = frozenset()
) -> str | None:
    """The problem a step's answer shows (a sentence), or None when it shows none. A look tool
    and a stop are never a failed step: STOP ends the task by itself. `news`: the robot's
    `not_failures`."""
    if tool in look_tools:
        return None
    if answer.startswith("Error:"):
        return answer[len("Error:") :].strip() or "the tool failed"
    d = _parse(answer)
    if not d or d.get("result") == "stopped":
        return None
    why = _why(d, news)
    if why or tool != "run_program":
        return why
    for c in reversed(d.get("calls") or []):  # a program that ran, but one of its moves failed
        r = c.get("result") if isinstance(c, dict) else None
        if isinstance(r, dict) and (why := _why(r, news)):
            return f"{c.get('call')}: {why}"
    return None


def check_answer(arguments: str) -> str | None:
    """The model's camera check: the problem it saw, or None when the step worked."""
    try:
        a = json.loads(arguments or "{}")
    except ValueError:
        a = {}
    a = a if isinstance(a, dict) else {}
    if a.get("ok") is True:
        return None
    return " ".join(str(a.get("problem") or "").split()) or "the step did not work"


@dataclass
class Failures:
    """The failed steps of a task. `in_a_row` (a robot that roams): a step that worked starts the
    count again, as soon as the model checked it or went on without a problem."""

    in_a_row: bool = False
    count: int = 0
    _worked: bool = False

    def failed(self) -> None:
        self.count += 1
        self._worked = False

    def worked(self, checked: bool = False) -> None:
        if self.in_a_row and (checked or self._worked):
            self.count = 0
        self._worked = True


ARM_IDEAS = "look again, change the height, the angle or the place"
ROAM_IDEAS = "look around, choose another direction or another speed"


def try_again(problem: str, failures: int, ideas: str = ARM_IDEAS) -> str:
    """What the loop tells the model after a failed step."""
    return (
        f"The check found a problem: {problem}. Try again in another way (try {failures} of "
        f"{RETRIES}): for example {ideas}. Don't repeat the same step."
    )


def gave_up(problem: str) -> str:
    """The task's end after too many failed steps: a sentence for the page."""
    return f"It tried again {RETRIES} times and stopped. The last problem: {problem}."
