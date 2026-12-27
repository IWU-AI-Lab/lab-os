"""The conversation manager: owns the hub chat's turn and sets the assistant's state.

One turn at a time: `ask()` sets `thinking`, streams the answer (`speaking` from the first words),
logs what it cost, and goes back to `idle`. It refuses with a full sentence when no AI setup is
usable or this month's budget is used up. With `tools` (the brain's MCP read tools: the docs,
git, devices; lab_os.ai.tools) the model may look things up first, up to MAX_TOOL_ROUNDS times.
The hub's chat reads and answers (rule 5), and opens pages on the screen that asked (decision
2026-11-14): the page sends what it can show (`pages`), the model gets an `open_page` tool for them,
and the turn yields an `open` event the page acts on. A round that only opens a page is answered
right away ("Here's Arm Control."), without asking the model again.
With `actions` (the hub's visitor mode, lab_os.hub.visitors; the arm, lab_os.hub.arm_desk) the
model also gets the tools that start and exit visitor mode and wave the arm, and (when Settings
allows it) move the arm to a pose and hand over the cube, when the question comes from the brain's
own computer.
With `tasks` (lab_os.hub.task_desk, issue #659) the model can start an AI task on a robot from a
goal in words. The brain says the robot and the goal itself, before the robot moves.
With `screens` (the brain's HubDevices.summary) the instructions of every turn say what each screen
shows now and which device asks (issue #542: the Phone Remote's assistant did not know that `rp-09`
showed Diagnostics), so every page that asks gets the same knowledge.
With a `store` (lab_os.ai.history) the conversation is kept for a short while: saved after every
answer, put aside by a reset, brought back with `restore()`.
"""

import asyncio
import contextlib
import json
import logging
import re
from collections.abc import AsyncIterator, Callable
from datetime import datetime

import aiohttp

from lab_os.ai.assistant import Assistant
from lab_os.ai.client import AiError, Reply, Usage, check, estimate, reach, stream_chat
from lab_os.ai.history import ChatStore
from lab_os.ai.languages import LANGUAGES, clean_language
from lab_os.ai.models import NoSetup, Setup, load_setups, pick
from lab_os.ai.spend import SpendLog
from lab_os.ai.tools import (
    BRAIN,
    DRIVE,
    MISSING,
    REPLACED,
    SCREEN_TOOLS,
    STOPPED,
    TAKEN,
    ChatTools,
    locked_result,
)
from lab_os.asker import AskingScreen, drive_taken
from lab_os.new_arm import StartArm, started_on
from lab_os.permissions import AiRequest, ai_request
from lab_os.personas import Persona
from lab_os.stops import MARKS
from lab_os.term import ROUTINE
from lab_os.tools.program import calculate

log = logging.getLogger(__name__)

MAX_HISTORY = 20  # messages sent along with a question (older ones are left out: cost)
# the asking device's Answers language (quick job 33): in the system prompt and with the question
# Quick job 100: the answers said "I'll answer in English". The rule stays; the answer never
# mentions it (every language rule ends with this).
UNSPOKEN = " Never say which language you answer in, and never mention this rule."
ANSWER_IN = (
    "Always answer in {name}, whatever language the question is in. "
    "If the question is in another language, still answer in {name}." + UNSPOKEN
)
MAX_TOOL_ROUNDS = 4  # look-ups per question before the model must answer
# With Full Access (quick job 80) a task takes many calls (look, find, move a few times, pick)
FULL_ACCESS_ROUNDS = 24
FULL_RULES = """\
Full Access is on: you have every tool of the brain. You can move the robot arms, look through the
cameras (the pictures come to you as images) and do what the hub's buttons do (open a page on a
device, change a setting, visitor mode, say a sentence aloud, restart or shut down lab-os). Someone
watches with STOP in reach; say in one short line what you do before you move an arm, and never
restart or shut down lab-os unless asked. The robot tools' own guide:
"""
# With Full Access, on a screen that may not do everything (issue #626)
REFUSED_RULES = """\
The screen that asks now may not do everything, so you do not have every tool for this question.
When the person asks for something that needs one of these tools, do not do it another way: say
which permission is missing. Each reason, with the tools you do not have:"""
CONFIRM_TRIES, CONFIRM_GAP_S = 2, 3.0  # a failed check while connected: ask again this often first

RULES = """\
You are the assistant on the hub screen of {place}. It is {now}.
You answer questions. Your tools are what you can do now: you can't move the robot arms from here
except with a tool made for it.
Answer in plain text without markdown, in one to four short sentences unless asked for more."""

# Harder questions to a stronger model (quick job 69): the quick model calls this tool, the brain
# asks the `strong` setup of models.yaml, and the quick model says the result
THINK = "think_hard"
STRONG_SETUP = "strong"
THINK_QUIET_S = 120.0  # the strong model thinks before it writes: no data for this long is fine
THINK_TOOL = {
    "type": "function",
    "function": {
        "name": THINK,
        "description": (
            "Ask a stronger, slower model. Use it for a hard question only: a plan with several "
            "steps, or a hard question not about the lab. Never for a simple or lab question, "
            "and not for arithmetic (use calculate). Give the whole problem, with every number. "
            "Then say its answer in your own words, briefly, for speaking aloud."
        ),
        "parameters": {
            "type": "object",
            "properties": {"problem": {"type": "string", "description": "the whole problem"}},
            "required": ["problem"],
        },
    },
}
# Real calculations (quick job 86): Python math run on the brain, so a number is computed, not
# guessed. Not quick job 69's stronger model.
CALC = "calculate"
CALC_TOOL = {
    "type": "function",
    "function": {
        "name": CALC,
        "description": (
            "Compute with Python on the brain: for any arithmetic beyond the trivial, a unit "
            "change with several steps, distances, times, angles, statistics. Write a short "
            "program that sets `result` (math.* and statistics.* functions, round, sum, min, max, "
            "range, lists and loops; no imports). Example: result = round(37 * 48 + 199, 2). "
            "Then say the result with its steps, briefly, in words."
        ),
        "parameters": {
            "type": "object",
            "properties": {"code": {"type": "string", "description": "Python that sets result"}},
            "required": ["code"],
        },
    },
}
THINK_SYSTEM = (
    "Solve the problem carefully. Then give the answer first, in at most 4 short sentences "
    "that can be spoken aloud: no tables, no markdown, no LaTeX; numbers written plainly."
)
THINK_SAY = "Let me think about that. "
# Answers: Any (quick job 55): the plain persona's prompt names no language, and short or misheard
# spoken questions (speech-to-text guesses, sometimes in another language) got answers in German,
# Turkish or Portuguese; JARVIS's English-sounding prompt kept it in English. One rule for every
# persona now:
ANY_LANGUAGE = (
    "Answer in English. Answer in another language only when the whole question is clearly "
    "in that language. A short, unclear or mixed question gets an English answer: spoken "
    "questions come from speech-to-text, which sometimes guesses words in another language."
    + UNSPOKEN
)
# Answers: Any, and a question of one or two words ("Hi"): it still got answers in other languages
# (quick job 83). The rule goes with the question: the conversation's language so far, else English.
SHORT_WORDS = 2
SHORT_FIRST = "Answer in English." + UNSPOKEN
SHORT_LATER = "Answer in the language of this conversation so far." + UNSPOKEN


def short_question_rule(text: str, earlier_questions: int) -> str | None:
    """The language rule for a very short question with Answers: Any, or None for a longer one."""
    if len(text.split()) > SHORT_WORDS:
        return None
    return SHORT_LATER if earlier_questions else SHORT_FIRST


OPEN_PAGE = "open_page"
PAGE_RULES = """\
You can open pages on this screen, the one the person is talking to (open_page): {pages}.
When someone wants to see, open, pull up, show or go to one ("show me the AI spend", "go back to
the hub"), open it instead of describing it. "hub" closes whatever is open. For one device's
diagnostics ("run the diagnostics for the Raspbot"), open diagnostics with that device's name."""
PAGE_ID = re.compile(r"^[a-z][a-z0-9_-]{0,23}$")
MAX_PAGES = 24


def clean_pages(pages, most: int = MAX_PAGES) -> dict[str, str]:
    """What the asking page says it can show: {id: title}, checked (anything odd is left out)."""
    if not isinstance(pages, dict):
        return {}
    out = {}
    for pid, title in list(pages.items())[:most]:
        if isinstance(pid, str) and PAGE_ID.match(pid) and isinstance(title, str) and title.strip():
            out[pid] = title.strip()[:40]
    return out


def page_tool(pages: dict[str, str]) -> dict:
    listed = "; ".join(f"{pid} = {title}" for pid, title in pages.items())
    return {
        "type": "function",
        "function": {
            "name": OPEN_PAGE,
            "description": f"Open a page on this screen (the one being talked to): {listed}.",
            "parameters": {
                "type": "object",
                "properties": {
                    "page": {"type": "string", "enum": list(pages)},
                    # quick job 135: one device's diagnostics; the page finds it from the words
                    "device": {
                        "type": "string",
                        "description": "Only for diagnostics: the device the person named "
                        "(for example raspbot1, so101-white, the Quest). Leave out for all.",
                    },
                },
                "required": ["page"],
            },
        },
    }


def opened_line(page: str, title: str) -> str:
    """The short answer after opening a page (spoken on a voice turn)."""
    return "Back to the hub." if page == "hub" else f"Here's {title}."


TOOL_RULES = """\
You can look things up with read tools: the project's docs (start with project_status for "what's
next?"; ideas has what's on hold), its git history, and the device list. Use them instead of
guessing, and say where an answer came from in a few words.
When someone wants to work on something, draft a prompt they can paste into a Claude Code or Codex
session in the lab-os repository: what to read first (AGENTS.md, docs/plan/current-focus.md), the
goal, the step and its "done when", anything to watch out for. Put it after a line "Prompt:" in
plain text; it may be longer than your usual answers."""


# what each screen shows now (issue #542), in the instructions of every turn
SCREENS_RULES = """\
The screens with the hub open now, and what each shows (a device name, its display name in quotes):
{screens}
For "what does a screen show?", answer from this list; hub_screens has the details."""


def _page_arg(arguments: str, pages: dict[str, str]) -> str | None:
    try:
        page = json.loads(arguments or "{}").get("page")
    except (ValueError, AttributeError):
        return None
    return page if isinstance(page, str) and page in pages else None


def _device_arg(arguments: str) -> str:
    """open_page's device (quick job 135: one device's diagnostics), short and plain."""
    try:
        device = json.loads(arguments or "{}").get("device")
    except (ValueError, AttributeError):
        return ""
    return " ".join(device.split())[:60] if isinstance(device, str) else ""


def calc_answer(arguments: str) -> str:
    """The calculate tool's answer for the model: the result (and printed lines), or why not."""
    try:
        code = str(json.loads(arguments or "{}").get("code") or "")
    except (ValueError, AttributeError):
        return "Error: the arguments aren't valid JSON."
    out = calculate(code)
    if out["result"] != "done":
        where = f" (line {out['line']})" if out.get("line") else ""
        return f"Error{where}: {out.get('error')}"
    answer = {k: out[k] for k in ("value", "printed") if out.get(k) not in (None, [])}
    if not answer:
        return "Error: the program set no `result` and printed nothing."
    log.info("chat: calculate: %s", str(answer)[:200])
    return json.dumps(answer, ensure_ascii=False)


def refused_rules(refused: dict[str, str]) -> str:
    """What the asking screen may not do (ChatTools.refused), for the instructions."""
    lines = [REFUSED_RULES]
    for need in (DRIVE, BRAIN):
        names = sorted(name for name, what in refused.items() if what == need)
        if names:
            lines.append(f"- {MISSING[need]}: {', '.join(names)}")
    return "\n".join(lines)


async def _said_while(running: asyncio.Future, words: asyncio.Queue) -> AsyncIterator[str]:
    """What must be said while this call runs (the question of the AI mode Ask, issue #777). It ends
    with the call; closed before (the page went away), it cancels the call."""
    get = None
    try:
        while not running.done():
            get = asyncio.ensure_future(words.get())
            await asyncio.wait({running, get}, return_when=asyncio.FIRST_COMPLETED)
            if get.done():
                yield get.result()
    finally:
        if get is not None:
            get.cancel()
        if not running.done():
            running.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await running


class Conversation:
    def __init__(
        self,
        assistant: Assistant,
        spend: SpendLog,
        setup_name: str = "main",
        personality: str = "",
        place_name: str = "",
        setups: Callable[[], dict[str, Setup]] = load_setups,
        persona: Callable[[], Persona] | None = None,
        tools: ChatTools | None = None,
        store: ChatStore | None = None,
        actions=None,
    ):
        """`actions`: more tools for this turn, `.tools(local)` → OpenAI-style tools and
        `await .call(name, local, arguments)` → (the result for the model, events for the page).
        `persona`: read before every turn, so a venue or persona edit applies without a restart;
        it then sets the setup (`model`) and the personality instead of the two arguments."""
        self.assistant = assistant
        self._persona = persona
        self.tools = tools
        self.display_name = ""
        self.spend = spend
        self.setup_name = setup_name
        self.personality = personality.strip()
        self.place_name = place_name
        self._setups = setups
        self.store = store
        self.actions = actions
        # the arm at a question's start: another one ends the question's moves (issue #728)
        self.arm_now: Callable[[], StartArm | None] = lambda: None
        # a tool that did not run because the asking screen lost May drive (its name): for the AI
        # tool log (issue #653)
        self.on_drive_taken: Callable[[str], object] = lambda tool: None
        # what each screen shows, for the device that asks (issue #542); None = not known here
        self.screens: Callable[[str], str] | None = None
        # why the screen at (address, device) may not change a screen (a screen lock, issue #782)
        self.locked: Callable[[str, str], str] = lambda address, device: ""
        self.tasks = None  # a goal in words starts an AI task (hub.task_desk.TaskDesk, issue #659)
        self.say_next: str | None = None  # a welcome a typed turn's page asks to hear (`say`)
        # what's on screen: {"role": "user"|"assistant", ...}; after a restart, the one kept last
        self.messages: list[dict] = store.load() if store else []
        self.busy = False
        self.connected: bool | None = None  # None = not checked yet
        self.problem: str | None = None  # the last failure, as a sentence
        self._session: aiohttp.ClientSession | None = None

    # ---------- setup and status ----------

    def persona(self) -> Persona | None:
        """The persona now (None: this conversation has none)."""
        return self._persona() if self._persona else None

    def _refresh(self) -> None:
        if self._persona:
            p = self._persona()
            self.setup_name, self.personality, self.display_name = (
                p.model,
                p.personality,
                p.display_name,
            )

    def setup(self) -> Setup:
        """The setup that would answer now (follows `fallback` when a key is missing)."""
        self._refresh()
        return pick(self.setup_name, self._setups())

    def strong_setup(self) -> Setup | None:
        """The stronger model for hard questions (models.yaml → `strong`), if it's set up here and
        isn't the setup that answers anyway."""
        try:
            strong = pick(STRONG_SETUP, self._setups())
            quick = self.setup()
        except NoSetup:
            return None
        same = (strong.base_url, strong.model, strong.options)
        return None if same == (quick.base_url, quick.model, quick.options) else strong

    async def _think_hard(self, strong: Setup, arguments: str) -> str:
        """Ask the stronger model; its answer for the quick model to say. Its cost goes in the
        spend log under its own setup (quick job 69)."""
        try:
            problem = str(json.loads(arguments or "{}").get("problem") or "").strip()
        except (ValueError, AttributeError):
            problem = ""
        if not problem:
            return "Error: give the whole problem in `problem`."
        sent = [{"role": "system", "content": THINK_SYSTEM}, {"role": "user", "content": problem}]
        reply, text = Reply(), ""
        try:
            async for piece in stream_chat(
                self._session_(), strong, sent, reply, None, quiet_s=THINK_QUIET_S
            ):
                text += piece
        except AiError as e:
            return f"Error: the stronger model didn't answer ({e}). Answer as well as you can."
        finally:
            usage = reply.usage if reply.usage.tokens_in else estimate(sent, text)
            cost = strong.cost(usage.tokens_in, usage.tokens_out, usage.tokens_cached)
            self.spend.write(strong.name, strong.model, usage, cost)
            log.info("chat: think_hard by %s/%s = $%.5f", strong.name, strong.model, cost)
        return f"The stronger model's answer: {text.strip()}\nSay it in your own words, briefly."

    def paused(self, detail: bool = False) -> str | None:
        """Why the chat can't answer right now (a short sentence; `detail`: with the key names and
        the file), or None."""
        try:
            self.setup()
        except NoSetup as e:
            return e.detail if detail else str(e)
        if self.spend.over_budget():
            budget = self.spend.budget_usd
            return (
                f"This month's AI budget (${budget:.2f}) is used up, so the chat is paused until "
                "the 1st. Everything else on the hub still works."
            )
        return None

    def status(self) -> dict:
        try:
            s = self.setup()
            setup = {"setup": s.name, "where": s.where, "model": s.model}
        except NoSetup:
            setup = {"setup": None, "where": None, "model": None}
        return setup | {
            "connected": self.connected,
            "paused": self.paused(),
            "paused_detail": self.paused(detail=True),  # the keys and the file: for the tooltip
            "problem": self.problem,
            "busy": self.busy,
        }

    def _session_(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    async def warm(self) -> None:
        """Open the connection to the service ahead of a question (the wake word was heard):
        lists the models, free, nothing generated. Failures don't matter here."""
        with contextlib.suppress(NoSetup):
            await check(self._session_(), self.setup())

    async def close(self) -> None:
        if self._session:
            await self._session.close()

    def settle(self) -> None:
        """Back to rest (also after a voice turn's last spoken word)."""
        self._settle()

    def _settle(self) -> None:
        """Back to rest: idle when the AI is reachable, else offline (error stays until it is)."""
        if self.busy:
            return
        if self.paused() or self.connected is False:
            self.assistant.set("error" if self.problem else "offline")
        else:
            self.assistant.set("idle")

    async def check(self, internet: bool | None = None) -> bool:
        """Is the AI reachable? (Lists the service's models: costs nothing.) Sets the state."""
        if self.busy:
            return bool(self.connected)
        try:
            setup = self.setup()
        except NoSetup:
            self.connected = False
            self._settle()
            return False
        was = self.connected
        if internet is False and not setup.local:
            why = "no internet"
        else:
            why = await reach(self._session_(), setup)
            # one failed check isn't "not connected" yet: a single slow name lookup or a hiccup on
            # the network used to grey the hub for 20 s while idle (quick job 32). Ask again first.
            for _ in range(CONFIRM_TRIES if why and was else 0):
                log.info("AI: %s didn't answer the check (%s); asking again", setup.name, why)
                await asyncio.sleep(CONFIRM_GAP_S)
                why = await reach(self._session_(), setup)
                if not why:
                    break
        self.connected = why is None
        if self.connected:
            self.problem = None
        if self.connected != was and was is not None:
            if self.connected:
                log.info("AI: %s answers again", setup.name)
            else:
                log.warning("AI: %s not reachable (%s): shown as not connected", setup.name, why)
        self._settle()
        return self.connected

    # ---------- a turn ----------

    def system_prompt(
        self, pages: dict[str, str] | None = None, answer_in: str | None = None, device: str = ""
    ) -> str:
        self._refresh()
        now = datetime.now().strftime("%A %Y-%m-%d, %H:%M")
        rules = RULES.format(place=self.place_name or "this place", now=now)
        if self.display_name:
            rules = f"Your name on the screen is {self.display_name}.\n{rules}"
        if self.tools:
            rules = f"{rules}\n\n{TOOL_RULES}"
            if self.tools.full_access():
                # the MCP server's own: with the robot plug-ins' lines (issue #477)
                rules = f"{rules}\n\n{FULL_RULES}{self.tools.server.instructions}"
        if self.screens:
            try:
                rules = f"{rules}\n\n{SCREENS_RULES.format(screens=self.screens(device))}"
            except Exception as e:  # never stops a turn
                log.warning("chat: no list of the screens (%r)", e)
        if self.tasks:
            rules = f"{rules}\n\n{self.tasks.about()}"
        if pages:
            listed = ", ".join(f"{title} ({pid})" for pid, title in pages.items())
            rules = f"{rules}\n\n{PAGE_RULES.format(pages=listed)}"
        if clean_language(answer_in):
            # the asking device's "Output language" (quick job 33)
            name = LANGUAGES[clean_language(answer_in)]
            rules = f"{rules}\n\n{ANSWER_IN.format(name=name)}"
        else:
            rules = f"{rules}\n\n{ANY_LANGUAGE}"
        return f"{self.personality}\n\n{rules}" if self.personality else rules

    def clear(self, opening: str | None = None) -> None:
        """Forget the conversation (the hub's reset: the next visitor starts fresh). `opening`:
        the assistant's first message (the greeting), sent along with later questions."""
        if self.busy:
            return
        if self.store:
            self.store.put_aside(self.messages)  # an accidental reset can be undone for a while
        self.messages = [{"role": "assistant", "content": opening}] if opening else []
        if self.store:
            self.store.save(self.messages)

    def previous(self) -> dict | None:
        """The conversation a reset put aside: {"questions", "saved_at"}, or None."""
        return self.store.previous() if self.store else None

    def restore(self) -> bool:
        """Bring back the conversation a reset put aside. The current one is put aside in its
        place (if it has a question), so pressing it twice changes nothing."""
        if self.busy or not self.store:
            return False
        kept = self.store.take_previous()
        if kept is None:
            return False
        self.store.put_aside(self.messages)
        self.messages = kept
        self.store.save(self.messages)
        return True

    def note(self, text: str) -> None:
        """A sentence of the assistant outside a turn (a task's result, issue #659). Not during a
        turn: its question must stay the last message."""
        self.messages.append({"role": "assistant", "content": text})
        if self.store:
            self.store.save(self.messages)

    def take_say(self) -> str | None:
        """The last welcome (the turn that started visitor mode), once: a typed turn's page asks
        for it to be spoken."""
        text, self.say_next = self.say_next, None
        return text

    async def ask(
        self,
        text: str,
        pages: dict | None = None,
        answer_in: str | None = None,
        local: bool = False,
        device: str = "",
        may_drive: Callable[..., bool] = lambda robot="": False,
        address: str = "",
        link=None,
    ) -> AsyncIterator[dict]:
        """One turn. Yields events for the page: state, text (pieces of the answer), open (show
        this page), done or error. Never raises for AI trouble: an error event carries the
        sentence to show. `pages`: what the asking page can show ({id: title}); none = no
        open_page tool. `local`: asked on the brain's own computer (visitor mode's tools). `device`:
        the screen that asked: only it shows thinking and speaking (quick job 58).
        `may_drive(robot)`: whether that screen may drive the robot now ("": at least one); Full
        Access gives no more than that (issue #626). A question from another screen runs inside
        `asked_by` (issue #653). `address` and `link` (its voice connection, for a spoken question):
        where an AI task's result goes (issue #659)."""
        text = text.strip()
        pages = clean_pages(pages)
        if not text:
            return
        if self.busy:
            yield {"type": "error", "message": "I'm still answering the last question."}
            return
        why = self.paused()
        if why:
            yield {"type": "error", "message": why, "detail": self.paused(detail=True)}
            return
        setup = self.setup()
        self.busy = True
        # after a new STOP, no tool of this question moves the stopped robot (issue #625), also not
        # after Resume; everything that moves no robot goes on (issue #750)
        began, arm = MARKS.snapshot(), self.arm_now()
        self.messages.append({"role": "user", "content": text})
        system = self.system_prompt(pages, answer_in, device)
        sent = [{"role": "system", "content": system}, *self.messages[-MAX_HISTORY:]]
        if clean_language(answer_in):
            # the system prompt alone wasn't enough: a typed Spanish question got a Spanish answer
            # (lab check 9.13). The rule also goes with the question itself (only in what's sent).
            name = LANGUAGES[clean_language(answer_in)]
            sent[-1] = {"role": "user", "content": f"{text}\n\n({ANSWER_IN.format(name=name)})"}
        else:
            earlier = sum(m.get("role") == "user" for m in self.messages[:-1])
            rule = short_question_rule(text, earlier)
            if rule:
                sent[-1] = {"role": "user", "content": f"{text}\n\n({rule})"}
        answer, usage = "", Usage()
        actions = self.actions.tools(local) if self.actions else []
        action_names = {t["function"]["name"] for t in actions}
        full = bool(self.tools and self.tools.full_access())
        max_rounds = FULL_ACCESS_ROUNDS if full else MAX_TOOL_ROUNDS

        def has(need: str, robot: str = "") -> bool:
            return local or (need == DRIVE and may_drive(robot))

        # one yes of a person is for this question (issue #777). A spoken question's screen also
        # hears what the AI wants to do
        aloud: asyncio.Queue[str] = asyncio.Queue()
        name = self.display_name or "The assistant"
        say = aloud.put_nowait if link is not None else None
        wants = AiRequest(name, text, device, say=say)

        tools = await self.tools.openai_tools(skip=action_names, has=has) if self.tools else []
        if self.tools and self.tools.refused:
            sent[0]["content"] += f"\n\n{refused_rules(self.tools.refused)}"
        strong = self.strong_setup()
        tools = [*tools, CALC_TOOL]
        if strong:
            tools = [*tools, THINK_TOOL]
        if pages:
            tools = [*tools, page_tool(pages)]
        tools = [*tools, *actions]
        moves = (self.tools.moves if self.tools else set()) | getattr(self.actions, "moves", set())
        task_tool, task_name = (self.tasks.tool() if self.tasks else None), None
        if task_tool:
            task_name = task_tool["function"]["name"]
            tools, moves = [*tools, task_tool], moves | {task_name}
        screen = AskingScreen(lambda robot: has(DRIVE, robot), device, address, link)
        over = asyncio.get_running_loop().create_future()  # this turn's end: was it all sent?
        welcomed = False  # visitor mode started this turn: its answer is the welcome
        error, completed, rounds = None, False, 0
        try:
            self.assistant.set("thinking", device=device)
            yield {"type": "state", "state": "thinking"}
            while True:
                reply = Reply()
                offer = tools if tools and rounds < max_rounds else None
                try:
                    async for piece in stream_chat(self._session_(), setup, sent, reply, offer):
                        if self.assistant.state != "speaking":
                            self.assistant.set("speaking", 1.0)
                            yield {"type": "state", "state": "speaking"}
                        answer += piece
                        yield {"type": "text", "text": piece}
                finally:
                    usage = usage + reply.usage if reply.usage.tokens_in else usage
                if not reply.tool_calls or not offer:
                    break
                # the model wants to look something up: run the read tools, then ask again
                rounds += 1
                if self.assistant.state != "thinking":
                    self.assistant.set("thinking")
                    yield {"type": "state", "state": "thinking"}
                sent.append(
                    {
                        "role": "assistant",
                        "content": reply.text or None,
                        "tool_calls": [
                            {
                                "id": c.id,
                                "type": "function",
                                "function": {"name": c.name, "arguments": c.arguments or "{}"},
                            }
                            # Gemini refuses the next request without its thought_signature back
                            | ({"extra_content": c.extra} if c.extra else {})
                            for c in reply.tool_calls
                        ],
                    }
                )
                opened = None  # the last page this round opened, if it only opened pages
                only_pages = True
                started = False  # this round started an AI task
                for call in reply.tool_calls:
                    yield {"type": "tool", "name": call.name}
                    running = None  # a call that can wait for a person's answer
                    robot = self.tools.robot_of(call.name, call.arguments) if self.tools else ""
                    if call.name in moves and MARKS.ended(began=began):
                        only_pages = False
                        with MARKS.request(began):
                            why = MARKS.why_not()
                        result = f"Error: Refused: {why}" if why else STOPPED
                    elif call.name in moves and arm is not None and arm.replaced:
                        only_pages = False
                        result = REPLACED
                    elif drive_taken(robot) and (
                        call.name == task_name or (self.tools and self.tools.needs_drive(call.name))
                    ):
                        only_pages = False
                        self.on_drive_taken(call.name)
                        result = TAKEN
                    elif call.name in SCREEN_TOOLS and (
                        locked := self.locked(address, screen.device)
                    ):
                        only_pages = False
                        result = locked_result(locked)
                    elif call.name == THINK and strong:
                        only_pages = False
                        if not answer:  # said at once, while the stronger model thinks
                            answer += THINK_SAY
                            yield {"type": "text", "text": THINK_SAY}
                        result = await self._think_hard(strong, call.arguments)
                    elif call.name == task_name:
                        only_pages = False
                        with ai_request(wants), MARKS.request(began):
                            work = self.tasks.call(call.arguments, screen, over)
                            running = asyncio.ensure_future(work)
                    elif call.name == CALC:
                        only_pages = False
                        result = await asyncio.to_thread(calc_answer, call.arguments)
                    elif call.name == OPEN_PAGE and pages:
                        page = _page_arg(call.arguments, pages)
                        if page:
                            device = _device_arg(call.arguments) if page == "diagnostics" else ""
                            yield {"type": "open", "page": page, "title": pages[page]} | (
                                {"device": device} if device else {}
                            )
                            opened = page
                            result = f"Opened {pages[page]} on this screen."
                        else:
                            only_pages = False
                            result = f"Error: not a page here (one of: {', '.join(pages)})."
                    elif call.name in action_names:
                        only_pages = False
                        with ai_request(wants), MARKS.request(began):
                            work = self.actions.call(
                                call.name, local, call.arguments, screen=screen
                            )
                            running = asyncio.ensure_future(work)
                    elif self.tools:
                        only_pages = False
                        with started_on(arm), ai_request(wants), MARKS.request(began):
                            work = self.tools.call(call.name, call.arguments)
                            running = asyncio.ensure_future(work)
                    else:
                        only_pages = False
                        result = f"Error: {call.name!r} isn't a tool you have."
                    lines = []  # what the brain itself says now
                    if running is not None:
                        async with contextlib.aclosing(_said_while(running, aloud)) as asked:
                            async for question in asked:
                                line = f"{question} Press Allow or Don't Allow. "
                                line = f" {line}" if answer and not answer[-1].isspace() else line
                                answer += line
                                if self.assistant.state != "speaking":
                                    self.assistant.set("speaking", 1.0)
                                    yield {"type": "state", "state": "speaking"}
                                yield {"type": "text", "text": line}
                        result = running.result()
                        if call.name == task_name:
                            result, line = result
                            lines = [line] if line else []
                        elif call.name in action_names:
                            result, events = result
                            for ev in events:
                                welcomed = welcomed or (
                                    ev["type"] == "venue" and ev.get("visitors")
                                )
                                yield ev
                    for line in lines:  # always said, before the robot moves
                        started = True
                        line = f" {line}" if answer and not answer[-1].isspace() else line
                        answer += line
                        if self.assistant.state != "speaking":
                            self.assistant.set("speaking", 1.0)
                            yield {"type": "state", "state": "speaking"}
                        yield {"type": "text", "text": line}
                    sent.append({"role": "tool", "tool_call_id": call.id, "content": result})
                if started and len(reply.tool_calls) == 1:
                    break  # nothing more to say
                images = self.tools.take_images() if self.tools else []
                if images:  # tool messages take text only: the pictures follow as the user's
                    parts = [{"type": "text", "text": "The pictures from those tool calls:"}]
                    for im in images:
                        parts.append({"type": "text", "text": f"From {im['tool']}:"})
                        parts.append({"type": "image_url", "image_url": {"url": im["url"]}})
                    sent.append({"role": "user", "content": parts})
                if answer and not answer.endswith(("\n", " ")):
                    answer += "\n"
                    yield {"type": "text", "text": "\n"}
                if opened and only_pages:
                    # nothing left to look up: say so at once instead of asking the model again
                    line = opened_line(opened, pages[opened])
                    answer += line
                    if self.assistant.state != "speaking":
                        self.assistant.set("speaking", 1.0)
                        yield {"type": "state", "state": "speaking"}
                    yield {"type": "text", "text": line}
                    break
            completed = True
        except AiError as e:
            error = str(e)
            self.connected, self.problem = False, error
        finally:
            self.busy = False
            if not over.done():  # (an AI task that STOP ended does not wait for it any more)
                over.set_result(completed)
            if not completed:
                # unanswered (an error, or the page went away first): don't send it along next time
                if self.messages and self.messages[-1]["role"] == "user":
                    self.messages.pop()
                if (answer or usage.tokens_in) and not error:  # cut off: it still cost money
                    usage = usage if usage.tokens_in else estimate(sent, answer)
                    cost = setup.cost(usage.tokens_in, usage.tokens_out, usage.tokens_cached)
                    self.spend.write(setup.name, setup.model, usage, cost)
                self._settle()
        if error:
            if usage.tokens_in:  # earlier rounds of this turn were answered and billed
                cost = setup.cost(usage.tokens_in, usage.tokens_out, usage.tokens_cached)
                self.spend.write(setup.name, setup.model, usage, cost)
            yield {"type": "error", "message": error}
            yield {"type": "state", "state": self.assistant.state}
            return
        cost = setup.cost(usage.tokens_in, usage.tokens_out, usage.tokens_cached)
        self.spend.write(setup.name, setup.model, usage, cost)
        log.info(
            "chat: %s/%s, %d tool round(s), %d in (%d cached) + %d out tokens%s = $%.5f",
            setup.name,
            setup.model,
            rounds,
            usage.tokens_in,
            usage.tokens_cached,
            usage.tokens_out,
            " (estimated)" if usage.estimated else "",
            cost,
            extra=ROUTINE,
        )
        self.messages.append({"role": "assistant", "content": answer.strip()})
        if welcomed:
            self.say_next = answer.strip()
        if self.store:
            self.store.save(self.messages)
        self.connected, self.problem = True, None
        self._settle()
        yield {"type": "state", "state": self.assistant.state}
        yield {"type": "done", "setup": setup.name, "cost_usd": round(cost, 6), "tools": rounds}
