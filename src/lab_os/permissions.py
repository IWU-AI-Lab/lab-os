"""Who may move a robot (issue #777): the one place that answers "may this screen, or this AI, move
this robot now?". It stands beside the marks of STOP (`lab_os.stops`), and says them first.

**A screen** (part 1). A person chooses the robots of each screen in the Command Center: All Robots,
or some of them (`DriveFrom`, place.yaml's `drive_from`). The brain's own computer may drive every
robot. Each request of a page carries its screen (`SCREEN`, set by the teleop server), so a robot's
controller can ask with no code in its page.

**An AI** (part 2). Each robot has a mode, for every AI: Auto, Ask or Read-only. A robot without a
mode of its own has the default (place.yaml's `ai_modes`). In Ask, a person says yes once for each
task (`ask`). A request of an AI is an `AiRequest`: a question to the assistant, an AI task, or all
that one MCP client does. It keeps the robots that a person said yes for. Only a person changes a
mode: no AI tool calls `set_mode` or `set_default`.

Every way to move a robot asks `why_not`: the arm tools and the arm loop, each plug-in robot's desk
(`plugins.desk.Desk`), the AI tasks and the Training page's starts. Two places ask the person
(`ask`) before a move, for every robot: the MCP server for each tool that moves a robot, and a
program for each of its calls. A robot plug-in gets all of it with no code of its own.
"""

import asyncio
import contextlib
import contextvars
import itertools
import logging
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace

from lab_os import config
from lab_os.asker import ASKER, DRIVE_TAKEN
from lab_os.plugins.base import NO_MOTION
from lab_os.stops import MARKS, STOP_ENDED, by_ai

log = logging.getLogger(__name__)

ALL_ROBOTS = "all"  # a screen's robots: every one, also one that is added later
AUTO, ASK, READ_ONLY = "auto", "ask", "read-only"
DEFAULT = "default"  # a robot's own mode: none
MODES = {AUTO: "Auto", ASK: "Ask", READ_ONLY: "Read-only"}
SECTION = "ai_modes"  # in place.yaml: `default`, and `robots` (a robot's name → its own mode)

ANSWER_S = 60.0  # a question that nobody answers in this time counts as no
CLIENT_S = 600.0  # an MCP client's yes ends after this long with no move
TICK_S = 0.05
MAX_GOAL = 200  # characters of the goal in a question

VIEW_ONLY = "View only."
MAY_NOT = (
    "this screen does not have the May drive permission for {robot} (the Command Center on the "
    "brain's computer gives it)"
)
CHANGE_MODE = (
    "Only a person can change this: AI Control → Task panel → AI mode, or Settings → Robots → AI "
    "Control of Robots."
)
SAID_NO = "A person did not allow it. Tell the user, and do not ask again for the same request."
NO_ANSWER = (
    "Nobody answered the question in 60 seconds, so it counts as no. Tell the user, and do not ask "
    "again for the same request."
)
VENUE_CHANGED = "The venue changed, so the question ended. If it must still move, ask again."
NOT_ASKED = "{robot} is in Ask mode, and no person said yes for this request."


def read_only(robot: str) -> str:
    return f"{robot} is Read-only for an AI: it can look, but not move the robot. {CHANGE_MODE}"


class DriveFrom:
    """Which robots each screen may drive, by the screen's address: ALL_ROBOTS or names."""

    def __init__(self, screens: "Iterable[str] | Mapping[str, str | Iterable[str]]" = ()) -> None:
        self._robots: dict[str, str | frozenset[str]] = {}
        for address in screens:
            self.add(address, screens[address] if isinstance(screens, Mapping) else ALL_ROBOTS)

    def add(self, address: str, robots: str | Iterable[str] = ALL_ROBOTS) -> None:
        """This screen's robots from now on. No robot: it only watches."""
        robots = ALL_ROBOTS if robots == ALL_ROBOTS else frozenset(robots)
        if robots:
            self._robots[address] = robots
        else:
            self.discard(address)

    def update(self, addresses: Iterable[str]) -> None:
        for address in addresses:
            self.add(address)

    def discard(self, address: str) -> None:
        self._robots.pop(address, None)

    def of(self, address: str) -> str | frozenset[str]:
        return self._robots.get(address, frozenset())

    def drives(self, address: str, robot: str = "") -> bool:
        """May this screen drive the robot? No robot: at least one."""
        mine = self.of(address)
        if mine == ALL_ROBOTS or not robot:
            return bool(mine)
        return MARKS.body(robot) in map(MARKS.body, mine)

    def __contains__(self, address: str) -> bool:
        return address in self._robots

    def __iter__(self) -> Iterator[str]:
        return iter(self._robots)

    def __len__(self) -> int:
        return len(self._robots)

    def listing(self) -> dict[str, str | list[str]]:
        """For the Command Center: address → "all" or the robots' names."""
        return {a: r if r == ALL_ROBOTS else sorted(r) for a, r in sorted(self._robots.items())}


@dataclass(frozen=True)
class Yes:
    """A person said yes: the AI may move the robot until the task ends."""

    began: dict[str, int]  # the STOPs so far: a new one ends it
    used: float  # the last move (monotonic)
    venue: int  # `Permissions.venue_changes` then: a switch of the venue ends it (issue #806)


@dataclass(eq=False)
class AiRequest:
    """What one AI does for one request of a person: a question to the assistant, an AI task, or
    everything that one MCP client does (`client`)."""

    ai: str = "The assistant"  # its name in the question
    goal: str = ""
    device: str = ""  # the screen that asked: its device name (its address: `ASKER`)
    client: bool = False
    say: Callable[[str], object] | None = None  # says the question aloud too
    address: str = ""  # that screen's address, "" for the brain's own computer
    yes: dict[str, Yes] = field(default_factory=dict)  # a robot's name in STOP → a person's yes
    no: dict[tuple, float] = field(default_factory=dict)  # what a person did not allow, and when

    def __post_init__(self) -> None:
        if not self.address and (asker := ASKER.get()) is not None:
            self.address = asker.address

    def allow(self, robot: str) -> None:
        now = PERMISSIONS.venue_changes
        self.yes[MARKS.body(robot)] = Yes(MARKS.snapshot(), time.monotonic(), now)

    def allowed(self, robot: str) -> bool:
        yes = self.yes.get(MARKS.body(robot))
        if yes is None or yes.venue != PERMISSIONS.venue_changes:
            return False
        if MARKS.ended(robot, yes.began):
            return False
        return not self.client or time.monotonic() - yes.used <= CLIENT_S

    def refused(self, key: tuple) -> bool:
        """A person said no to this. An MCP client's requests have no end, so its no has one too."""
        at = self.no.get(key)
        return at is not None and (not self.client or time.monotonic() - at <= CLIENT_S)

    def moves(self, robot: str) -> None:
        """A move starts: an MCP client's 10 minutes begin again."""
        if (yes := self.yes.get(MARKS.body(robot))) is not None:
            self.yes[MARKS.body(robot)] = replace(yes, used=time.monotonic())


@dataclass(eq=False)
class Question:
    """A question that waits for a person's answer."""

    id: int
    request: AiRequest
    robot: str
    text: str
    key: tuple
    allowed: bool | None = None
    why: str = ""  # why it ended with no answer


@dataclass(frozen=True)
class View:
    """A page that shows questions: AI Control ("ai"), the hub ("hub") or another page ("page")."""

    kind: str
    device: str
    address: str
    local: bool  # on the brain's own computer


# The screen that this request of a page came from; None: the brain's own computer, or no page
SCREEN: contextvars.ContextVar[str | None] = contextvars.ContextVar("screen", default=None)
REQUEST: contextvars.ContextVar[AiRequest | None] = contextvars.ContextVar(
    "ai_request", default=None
)
# A robot that this code may move with no question, also in Ask: the wave for the visitors
NO_QUESTION: contextvars.ContextVar[str] = contextvars.ContextVar("no_question", default="")


@contextlib.contextmanager
def ai_request(request: AiRequest | None) -> Iterator[AiRequest | None]:
    """Everything in this block, and every task started in it, belongs to this AI's request."""
    token = REQUEST.set(request)
    try:
        yield request
    finally:
        REQUEST.reset(token)


@contextlib.contextmanager
def no_question(robot: str) -> Iterator[None]:
    """The code in this block moves the robot with no question in Ask. Read-only still refuses."""
    token = NO_QUESTION.set(robot)
    try:
        yield
    finally:
        NO_QUESTION.reset(token)


class Permissions:
    def __init__(self) -> None:
        self.screens = DriveFrom()
        self.motion_allowed: Callable[[], bool] = lambda: True  # Robots May Move
        self.changed: Callable[[], object] = lambda: None  # tells the pages about the questions
        self.questions: list[Question] = []
        self._numbers = itertools.count(1)
        self._default, self._own = ASK, {}
        self._loaded = False
        self.venue_changes = 0  # how many times the venue changed

    def new_brain(
        self, screens: DriveFrom, motion_allowed: Callable[[], bool], changed: Callable[[], object]
    ) -> None:
        """A new start of the brain: no question waits, and the modes come from place.yaml."""
        self.screens, self.motion_allowed, self.changed = screens, motion_allowed, changed
        self.questions = []
        self._loaded = False

    # ---------- the modes ----------

    def read(self) -> tuple[str, dict[str, str]]:
        """The default mode and each robot's own in place.yaml. ConfigError names a wrong mode: a
        mode that a person set must not go away without a word."""
        raw = config.load_yaml("place.yaml").get(SECTION) or {}
        own = (raw.get("robots") or {}) if isinstance(raw, dict) else None
        if not isinstance(own, dict):
            raise config.ConfigError(f"place.yaml: {SECTION} must have `default` and `robots`")
        default = raw.get("default", ASK)
        for name, mode in {DEFAULT: default, **own}.items():
            if mode not in MODES and (name == DEFAULT or mode != DEFAULT):
                raise config.ConfigError(
                    f"place.yaml: {SECTION}: {name} must be one of {', '.join(MODES)}, not {mode!r}"
                )
        return default, {str(name): mode for name, mode in own.items() if mode != DEFAULT}

    def use(self, modes: tuple[str, dict[str, str]]) -> None:
        """These modes (of `read`) are valid from now on."""
        (self._default, own), self._loaded = modes, True
        self._own = dict(own)

    def load(self) -> None:
        self.use(self.read())

    def _load_once(self) -> None:
        if not self._loaded:
            self.load()

    @property
    def default(self) -> str:
        self._load_once()
        return self._default

    def own(self, robot: str) -> str:
        """The robot's own mode, or DEFAULT."""
        self._load_once()
        return self._own.get(MARKS.body(robot), DEFAULT)

    def mode(self, robot: str) -> str:
        own = self.own(robot)
        return self.default if own == DEFAULT else own

    def set_mode(self, robot: str, mode: str) -> None:
        """A person changes a robot's own mode: valid at once, and kept."""
        from lab_os import settings

        if mode not in (*MODES, DEFAULT):
            raise ValueError(f"The AI mode is one of {', '.join((DEFAULT, *MODES))}.")
        self._load_once()
        robot = MARKS.body(robot)
        if mode == DEFAULT:
            self._own.pop(robot, None)
        else:
            self._own[robot] = mode
        log.info("%s: AI mode is %s", robot, mode)
        settings.save_value("place", (SECTION, "robots", robot), mode, default=DEFAULT)

    def set_default(self, mode: str) -> None:
        """The default for each robot without its own mode. The settings page keeps it."""
        self._load_once()
        self._default = mode
        log.info("the default AI mode is %s", mode)

    def venue_changed(self) -> None:
        """Another venue is in use: each question and each person's yes ends. The AI must ask again
        there."""
        self.venue_changes += 1
        for q in self.questions:
            q.allowed, q.why = None, VENUE_CHANGED

    # ---------- may it move now? ----------

    def why_not(
        self, robot: str, ai: bool | None = None, fake: bool = False, asked: bool = True
    ) -> str:
        """Why nothing may move this robot now, for who asks: a STOP, the screen's permission, or
        the AI's mode; "" when it may move. `ai`: an AI will move it (None: `by_ai`). `fake`: every
        screen may drive this fake robot. `asked=False`: before the question of Ask mode."""
        if why := MARKS.why_not(robot, ai):
            return why
        if by_ai() if ai is None else ai:
            return self.why_no_ai(robot, asked)
        address = SCREEN.get()
        may = fake or address is None or self.screens.drives(address, robot)
        return "" if may else VIEW_ONLY

    def why_no_ai(self, robot: str, asked: bool = True) -> str:
        """The same for an AI's request, without the STOPs."""
        asker = ASKER.get()
        if asker is not None:
            if asker.lost(robot):
                return DRIVE_TAKEN
            if not self.screens.drives(asker.address, robot):
                why = MAY_NOT.format(robot=robot)
                return f"{why[0].upper()}{why[1:]}."
        mode = self.mode(robot)
        if mode == READ_ONLY:
            return read_only(robot)
        if mode == ASK and asked and not self._allowed(robot):
            return NOT_ASKED.format(robot=robot)
        return ""

    def why_ended(self, robot: str) -> str:
        """Why an AI's request does not move this robot any more, when it was no STOP; or ""."""
        if not by_ai():
            return ""
        asker = ASKER.get()
        if asker is not None and asker.lost(robot):
            return DRIVE_TAKEN
        return read_only(robot) if self.mode(robot) == READ_ONLY else ""

    def _allowed(self, robot: str) -> bool:
        if (free := NO_QUESTION.get()) and MARKS.body(free) == MARKS.body(robot):
            return True
        request = REQUEST.get()
        return request is not None and request.allowed(robot)

    # ---------- the question ----------

    async def ask(self, robot: str, goal: str = "") -> str:
        """Before an AI's move: in Ask, ask a person once for this request and robot, and wait.
        Returns "" when the AI may move it, else why not. Nothing is reserved meanwhile."""
        if why := self.why_not(robot, ai=True, asked=False):
            return why
        request = REQUEST.get() or AiRequest()
        if self.mode(robot) == ASK and not self._allowed(robot):
            if not self.motion_allowed():  # Robots May Move wins: no question
                return NO_MOTION
            goal = " ".join((goal or request.goal).split())
            if len(goal) > MAX_GOAL:
                goal = f"{goal[:MAX_GOAL].rstrip()}…"
            words = f"{request.ai} wants to move {robot}" + (f": {goal}" if goal else "")
            key = ("move", MARKS.body(robot), *([goal] if request.client else []))
            if why := await self._question(request, robot, _sentence(words), key):
                return why
            request.allow(robot)
        request.moves(robot)
        return ""

    async def ask_max_speed(self, robot: str, before: float, after: float) -> str:
        """An AI wants to raise Max Speed (in percent): in every mode, one yes for this one change.
        Returns "" for yes, else why not."""
        if why := self.why_no_ai(robot, asked=False):
            return why
        request = REQUEST.get() or AiRequest()
        words = f"{request.ai} wants to raise {robot}'s Max Speed from {before:g} % to {after:g} %."
        key = ("max speed", MARKS.body(robot), *([after] if request.client else []))
        return await self._question(request, robot, words, key)

    async def _question(self, request: AiRequest, robot: str, text: str, key: tuple) -> str:
        """Show the question and wait for the answer: "" for yes, else why not."""
        if request.refused(key):
            return SAID_NO
        venue = self.venue_changes
        # two calls at the same time wait for one answer (one client's requests share their `yes`)
        same = (q for q in self.questions if q.request.yes is request.yes and q.key == key)
        if (q := next(same, None)) is not None:
            while q.allowed is None and not q.why:
                await asyncio.sleep(TICK_S)
            if venue != self.venue_changes:
                return VENUE_CHANGED
            return "" if q.allowed else q.why or SAID_NO
        q = Question(next(self._numbers), request, robot, text, key)
        self.questions.append(q)
        self.changed()
        log.info("question %d: %s", q.id, text)
        if request.say is not None:
            request.say(text)
        until = time.monotonic() + ANSWER_S
        try:
            while q.allowed is None and not q.why:
                await asyncio.sleep(TICK_S)
                if q.allowed is None and not q.why:  # `venue_changed` says why
                    if MARKS.ended(robot):
                        q.why = STOP_ENDED
                    elif time.monotonic() >= until:
                        q.why = NO_ANSWER
                        request.no[key] = time.monotonic()
                    else:
                        q.why = self.why_no_ai(robot, asked=False)
            if q.allowed is False:
                request.no[key] = time.monotonic()
        finally:
            if not q.allowed:  # None: the AI's call was cut off, for example at a STOP
                q.why = q.why or (SAID_NO if q.allowed is False else "The question ended.")
            self.questions.remove(q)
            self.changed()
            log.info("question %d: %s", q.id, "allowed" if q.allowed else q.why)
        return "" if q.allowed else q.why

    def answer(self, number: int, allow: bool, address: str | None) -> str:
        """A person pressed a button, on the screen at `address` (None: the brain's own computer).
        Returns "" or why it does not count."""
        q = next((q for q in self.questions if q.id == number), None)
        if q is None or q.allowed is not None or q.why:
            return "This question is over."
        if address is not None and not self.screens.drives(address, q.robot):
            return f"Only a screen that may drive {q.robot} can answer."
        q.allowed = allow
        return ""

    def shown_on(self, view: View) -> list[dict]:
        """The questions that this page shows now, the oldest first."""
        return [{"id": q.id, "text": q.text} for q in self.questions if self._shows(q, view)]

    def _shows(self, q: Question, view: View) -> bool:
        if not view.local and not self.screens.drives(view.address, q.robot):
            return False
        if q.request.client:  # no screen asked: AI Control, and the hub of the brain's computer
            return view.kind == "ai" or (view.kind == "hub" and view.local)
        here = view.local if not q.request.address else view.address == q.request.address
        device = q.request.device
        return here and (not device or not view.device or device == view.device)


def _sentence(words: str) -> str:
    return words if words.endswith((".", "!", "?", "…")) else f"{words}."


PERMISSIONS = Permissions()
