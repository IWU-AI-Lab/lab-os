"""The live mode (issue #756, docs/dev/live-mode.md): one open call with a model that hears, sees
and speaks (`lab_os.ai.live`), started with the hub's Live button. The page connects to /ws/live;
the messages are in docs/dev/protocol.md.

The brain owns what counts: one session at a time, the tools it permits (`permitted`: never a move,
an AI task, a setting or a coding agent, whatever the model asks for), the cost, and the end after
3 minutes in which nobody speaks. The tools run in the background, so the voice goes on. When the
person corrects a request, the unfinished one is cancelled and its result is dropped.
"""

import asyncio
import contextlib
import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime

import aiohttp
from aiohttp import web

from lab_os.ai.chat import (
    ANSWER_IN,
    ANY_LANGUAGE,
    OPEN_PAGE,
    SCREENS_RULES,
    Conversation,
    _device_arg,
    _page_arg,
    clean_pages,
    page_tool,
)
from lab_os.ai.languages import LANGUAGES, clean_language
from lab_os.ai.live import (
    Brief,
    LiveError,
    LiveEvent,
    LiveService,
    LiveSetup,
    load_live,
    service_class,
)
from lab_os.ai.tools import DRIVE, SCREEN_TOOLS, ChatTools, _stops_a_robot, locked_result
from lab_os.asker import Asker, asked_by
from lab_os.teleop.server import asker_of, is_local, screen_may_drive

log = logging.getLogger(__name__)

QUIET_END_S = 180.0  # nobody speaks for this long: the session ends
TICK_S = 1.0  # how often the cost, the budget and the quiet are checked
SPEND_EVERY_S = 60.0  # how often the cost so far goes in the AI spend
OPEN_WAIT_S = 6.0  # a page tells that it opened
LATE_WORDS_S = 1.5  # a person's last words can come this long after the answer starts
MAX_PAGES = 60  # every page of the hub, not only the ones with a button
HISTORY, HISTORY_CHARS = 8, 400  # the conversation before the call, for the model
MAX_PICTURE = 3 * 1024 * 1024
# the first byte of a binary message from the page
AUDIO, CAMERA, ADDED = 0, 1, 2

# The tools that change something and are permitted: they only open and close pages on screens
WINDOWS = {"open_on_device", "bring_back", "set_up_the_room"}
NOT_HERE = {"preview_move"}  # it reads only, but it is for a move
CANCEL = "cancel_request"
CANCEL_TOOL = {
    "type": "function",
    "function": {
        "name": CANCEL,
        "description": "Cancel the requests that still run, when the person takes a request back "
        '("no, stop that", "never mind") and asks for nothing else.',
        "parameters": {"type": "object", "properties": {}},
    },
}
REFUSED = (
    "Refused: nothing was done, and nothing moves. In Live you cannot move a robot, start an AI "
    "task, change a setting or a permission, or start a coding agent. Tell the person so."
)
DROPPED = "Cancelled: the person changed the request. Do not talk about this one."

LIVE_RULES = """\
You are in a live voice call with a person at a screen of {place}. It is {now}.
Speak British English naturally and briefly: one or two short sentences, unless asked for more.
Start with the answer. Do not repeat the question, and do not list what you can do.
You hear all the time. Speech that is clearly not for you needs no answer.
When a request needs a tool, call the tool first, then speak. Words do nothing: only the tool call
does it, so never say "opening it" without the call. Never say or suggest that something is done,
open or stopped before its tool's result says so. If the result is an error, say what went wrong.
When the person corrects a request ("no, the Command Center"), also in the same sentence, call the
tool for the new request at once. The old request is cancelled: do not talk about it.
In Live you cannot move a robot, start an AI task, change a setting or a permission, or start a
coding agent. When someone asks for one of these, say clearly that you cannot do it in Live. You may
always stop a robot.
The person's camera is off at the start; a note tells you when it goes on or off. While it is on,
you see its picture: when asked what you see, describe it. While it is off, say that it is off. The
robots' cameras are apart from it: look through them only with their tools, when asked."""
PAGES_LINE = """\
open_page opens a page on this person's screen: {pages}.
"Open", "show" and "go to" a page mean this tool. "hub" closes the open page."""
HISTORY_LINE = "The conversation on the hub before this call:\n{lines}"


def permitted(tool) -> bool:
    """Whether the live mode has this MCP tool (issue #756): a tool that only reads, one that opens
    or closes a page on a screen, or a robot's stop. Everything else is refused here."""
    if tool.name in NOT_HERE:
        return False
    ann = tool.annotations
    if tool.name in WINDOWS or (ann and ann.read_only_hint):
        return True
    return _stops_a_robot(ann) and (tool.name == "stop" or tool.name.endswith("_stop"))


def kind_of(name: str) -> str:
    """Requests of one kind replace each other when the person corrects them: all the page tools
    are one kind."""
    return "pages" if name in WINDOWS or name == OPEN_PAGE else name


def tidy(text: str) -> str:
    """A turn's words without the space that a service can put before a comma or a full stop."""
    return re.sub(r"\s+([,.?!])", r"\1", text).strip()


class _Request:
    """One tool call that runs."""

    def __init__(self, call: LiveEvent, turn: int):
        self.id, self.name, self.kind, self.turn = call.id, call.name, kind_of(call.name), turn
        self.task: asyncio.Task | None = None


class LiveCall:
    """One live session of one page."""

    def __init__(
        self,
        desk: "LiveDesk",
        ws: web.WebSocketResponse,
        setup: LiveSetup,
        device: str,
        pages: dict[str, str],
        has: Callable[..., bool] = lambda need, robot="": True,
        asker: Asker | None = None,
        address: str = "",
    ):
        self.address = address
        self.desk, self.ws, self.setup, self.device = desk, ws, setup, device
        self.pages, self.has, self.asker = pages, has, asker
        self.tools = ChatTools(desk.server)  # its own list: the chat's ChatTools has its own
        self.service: LiveService | None = None
        self.quiet_since = time.monotonic()
        self.ended = False
        self._tasks: set[asyncio.Task] = set()
        self._requests: dict[str, _Request] = {}
        self._order: dict[str, asyncio.Lock] = {}  # one request of a kind at a time
        self._opened: dict[int, asyncio.Future] = {}
        self._opens = 0
        # the words of the turn now: a turn is what the person says and the answer to it
        self.turn = 0
        self._heard, self._said = "", ""
        self._said_at = 0.0
        self._turn_over = False
        self._kept: list[dict] = []  # turns that wait until the chat's own answer is over
        self._logged_usd = self._logged_s = 0.0
        self._spend_at = time.monotonic()

    async def send(self, message: dict) -> None:
        with contextlib.suppress(ConnectionError, RuntimeError):  # the page went away
            await self.ws.send_str(json.dumps(message))

    def _spawn(self, coro) -> asyncio.Task:
        task = asyncio.get_running_loop().create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    # ---------- start and end

    async def start(self, offer: str, answer_in: str | None) -> None:
        """Open the service and tell the page. Raises LiveError."""
        names = {t.name for t in await self.desk.server.list_tools() if permitted(t)}
        tools = await self.tools.openai_tools(only=names, has=self.has)
        tools = [*tools, CANCEL_TOOL]
        if self.pages:
            tools.append(page_tool(self.pages))
        self.service = service_class(self.setup)(self.setup, self.desk.session())
        brief = Brief(self.desk.instructions(self.device, self.pages, answer_in), tools)
        answer = await self.service.open(brief, offer)
        self.quiet_since = time.monotonic()
        await self.send({"type": "ready", "answer": answer})
        self._spawn(self._listen())
        self._spawn(self._watch())
        log.info("live: on at %s: %s", self.device or "a screen", self.setup.name)

    async def end(self, why: str = "") -> None:
        """End the session, once. `why`: a sentence for the page ("" = the person ended it)."""
        if self.ended:
            return
        self.ended = True
        for request in list(self._requests.values()):
            request.task.cancel()
        self._keep_turn()
        self._write_turns(last=True)
        if self.desk.on is self:
            self.desk.on = None
        log.info("live: off at %s%s", self.device or "a screen", f": {why}" if why else "")
        await self.send({"type": "ended", "why": why})
        me = asyncio.current_task()
        for task in list(self._tasks):
            if task is not me:
                task.cancel()
        self.desk.settle(self)

    async def close_service(self) -> None:
        """Close the service, then write the rest of the cost: its last count comes at the close."""
        if self.service is None:
            return
        try:
            await self.service.close()
        except Exception as e:  # the cost is written in any case
            log.warning("live: closing %s: %r", self.setup.name, e)
        self._write_spend()

    # ---------- the page

    async def on_page(self, data: dict) -> None:
        kind = data.get("type")
        if kind == "stop":
            await self.end()
        elif kind == "opened":
            waits = self._opened.get(data.get("id"))
            if waits and not waits.done():
                waits.set_result("" if data.get("ok") else str(data.get("why") or "It did not."))
        elif kind == "camera" and self.service:
            on = bool(data.get("on"))
            self.service.camera(on)
            await self.service.tell(
                "the person's camera is on now, and you see its picture."
                if on
                else "the person's camera is off now. You see nothing more from it."
            )
        elif kind == "picture" and self.service:  # `webrtc`: the picture itself is in the video
            self.service.camera(bool(data.get("on")))
            if data.get("on"):
                await self.service.tell("the person added a picture: you see it for some seconds.")

    async def on_media(self, data: bytes) -> None:
        if not self.service or len(data) < 2:
            return
        tag, body = data[0], data[1:]
        if tag == AUDIO:
            await self.service.audio(body)
        elif tag in (CAMERA, ADDED) and len(body) <= MAX_PICTURE and body[:2] == b"\xff\xd8":
            await self.service.picture(body)
            if tag == ADDED:
                await self.service.tell("the person added this picture.")

    # ---------- the service

    async def _listen(self) -> None:
        why = f"{self.setup.title} ended the live session."
        try:
            async for event in self.service.events():
                if event.type == "ended":
                    why = event.text or why
                    break
                await self._on_event(event)
        except (aiohttp.ClientError, OSError) as e:
            log.warning("live: %s: %r", self.setup.name, e)
        await self.end(why)

    async def _on_event(self, event: LiveEvent) -> None:
        if event.type == "audio":
            with contextlib.suppress(ConnectionError, RuntimeError):
                await self.ws.send_bytes(event.pcm)
        elif event.type == "heard":
            await self._on_heard(event.text)
        elif event.type == "said":
            self.quiet_since = time.monotonic()
            if self._said or event.text.strip():  # a service can send spaces while the person talks
                self._said_at = self._said_at or time.monotonic()
                self._said += event.text
                await self.send({"type": "said", "turn": self.turn, "text": tidy(self._said)})
        elif event.type == "interrupted":
            self._turn_over = True
            await self.send({"type": "interrupted"})
        elif event.type == "turn_done":
            self._turn_over = bool(self._said)  # a turn with only a tool call goes on
        elif event.type == "call":
            await self._on_call(event)
        elif event.type == "cancel":
            for call_id in event.ids:
                await self._drop(self._requests.get(call_id))

    async def _on_heard(self, text: str) -> None:
        now = time.monotonic()
        self.quiet_since = now
        answered = self._said and now - self._said_at > LATE_WORDS_S
        if self._turn_over or answered or not self.turn:
            self._keep_turn()
            self.turn += 1
        self._heard += text
        await self.send({"type": "heard", "turn": self.turn, "text": tidy(self._heard)})

    # ---------- the hub's conversation

    def _keep_turn(self) -> None:
        for role, text in (("user", self._heard), ("assistant", self._said)):
            if tidy(text):
                self._kept.append({"role": role, "content": tidy(text)})
        self._heard, self._said, self._said_at, self._turn_over = "", "", 0.0, False

    def _write_turns(self, last: bool = False) -> None:
        """Put the kept turns in the hub's conversation. A typed question that is answered now must
        stay the last message, so they wait for its end (the desk, when the session is over)."""
        if not self._kept:
            return
        if self.desk.chat.busy:
            if last:
                self.desk.later(self._kept)
                self._kept = []
            return
        self.desk.write(self._kept)
        self._kept = []

    # ---------- the tools

    async def _on_call(self, call: LiveEvent) -> None:
        request = _Request(call, self.turn)
        for old in list(self._requests.values()):
            if old.kind == request.kind and old.turn != self.turn:
                await self._drop(old)  # the person spoke again: this one corrects it
        if call.name == CANCEL:
            running = list(self._requests.values())
            for old in running:
                await self._drop(old)
            text = "Cancelled." if running else "Nothing was running: it was already done."
            await self.service.result(call.id, call.name, text)
            return
        self._requests[call.id] = request
        with asked_by(self.asker):  # a task keeps the context that it starts in
            request.task = self._spawn(self._run(request, call.arguments))

    async def _drop(self, request: _Request | None) -> None:
        if request is None or self._requests.pop(request.id, None) is None:
            return
        request.task.cancel()
        log.info("live: %s cancelled: the person changed the request", request.name)
        await self.send({"type": "tool", "id": request.id, "name": request.name, "state": "off"})
        await self.service.result(request.id, request.name, DROPPED, dropped=True)

    async def _run(self, request: _Request, arguments: str) -> None:
        name, images = request.name, []
        await self.send({"type": "tool", "id": request.id, "name": name, "state": "on"})
        try:
            async with self._order.setdefault(request.kind, asyncio.Lock()):
                locked = name in SCREEN_TOOLS and self.desk.chat.locked(self.address, self.device)
                if locked:  # a screen lock (issue #782)
                    text = locked_result(locked)
                elif name == OPEN_PAGE and self.pages:
                    text = await self._open_page(arguments)
                elif name in self.tools._names:
                    text = await self.tools.call(name, arguments)
                    images = self.tools.take_images()  # no await in between: only this call's
                else:
                    log.warning("live: refused %s", name)
                    text = REFUSED
        except Exception as e:  # the model must hear that it failed
            log.warning("live: tool %s failed: %r", name, e)
            text = f"Error: {name} failed."
        if self._requests.pop(request.id, None) is None:
            return
        log.info(
            "live: %s: %s", name, "refused" if text == REFUSED else " ".join(text[:120].split())
        )
        await self.send({"type": "tool", "id": request.id, "name": name, "state": "off"})
        await self.service.result(request.id, name, text, images)

    async def _open_page(self, arguments: str) -> str:
        """Open a page on this screen, and wait until the page says that it is open."""
        page = _page_arg(arguments, self.pages)
        if not page:
            return f"Error: not a page here (one of: {', '.join(self.pages)})."
        self._opens += 1
        number, title = self._opens, self.pages[page]
        waits = self._opened[number] = asyncio.get_running_loop().create_future()
        device = _device_arg(arguments) if page == "diagnostics" else ""
        try:
            await self.send(
                {"type": "open", "id": number, "page": page, "title": title, "device": device}
            )
            why = await asyncio.wait_for(waits, OPEN_WAIT_S)
        except TimeoutError:
            why = "the screen did not say that it opened"
        finally:
            self._opened.pop(number, None)
        return f"Error: {title} did not open: {why}." if why else f"{title} is open on this screen."

    # ---------- the cost, the budget and the quiet

    def _write_spend(self) -> None:
        usd, seconds = self.service.cost_usd, self.service.seconds
        if seconds > self._logged_s:
            self.desk.chat.spend.write_live(
                f"live-{self.setup.name}",
                self.setup.model,
                seconds - self._logged_s,
                max(0.0, usd - self._logged_usd),
            )
        self._logged_usd, self._logged_s = max(usd, self._logged_usd), seconds
        self._spend_at = time.monotonic()

    def _over_budget(self) -> bool:
        spend = self.desk.chat.spend
        if not self.setup.costs_money or spend.budget_usd is None:
            return False
        waiting = max(0.0, self.service.cost_usd - self._logged_usd)
        return spend.month()["spent_usd"] + waiting >= spend.budget_usd

    async def _watch(self) -> None:
        shown = None
        while True:
            await asyncio.sleep(TICK_S)
            self._write_turns()
            usd = round(self.service.cost_usd, 3)
            if usd != shown and not self.desk.hides_cost():
                shown = usd
                await self.send({"type": "cost", "usd": usd})
            if time.monotonic() - self._spend_at >= SPEND_EVERY_S:
                self._write_spend()
            if self._over_budget():
                await self.end("This month's AI budget is used up, so Live ended.")
                return
            if time.monotonic() - self.quiet_since >= QUIET_END_S:
                await self.end("Nobody spoke for 3 minutes, so Live ended.")
                return


class LiveDesk:
    """The brain's live mode: which services it has, and the one session that is on."""

    def __init__(
        self,
        server,
        chat: Conversation,
        internet: Callable[[], bool | None] = lambda: None,
        hides_cost: Callable[[], bool] = lambda: False,
        shown: Callable[[str], str] = lambda device: device,
        services: Callable[[], dict[str, LiveSetup]] = load_live,
    ):
        """`hides_cost`: visitor mode hides the AI spend now. `shown`: a device's name as people
        read it."""
        self.server, self.chat, self.internet = server, chat, internet
        self.hides_cost, self.shown, self.services = hides_cost, shown, services
        self.on: LiveCall | None = None
        self.sockets: set[web.WebSocketResponse] = set()  # closed when the brain stops
        self._session: aiohttp.ClientSession | None = None
        self._closing: set[asyncio.Task] = set()

    def session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    # ---------- what the pages show

    def _why_not(self, setup: LiveSetup) -> str:
        """Why this service cannot start now, or ""."""
        if self.internet() is False:
            return "Live needs the internet, and there is none now."
        if not setup.usable:
            return f"{setup.title} needs a key: add {setup.key_env} to .env, then restart."
        if setup.costs_money and self.chat.spend.over_budget():
            return "This month's AI budget is used up."
        return ""

    def status(self) -> dict:
        """For /api/status: the services, why Live cannot start ("" = it can), and where it is
        on."""
        try:
            setups = [(s, service_class(s).transport) for s in self.services().values()]
        except Exception as e:  # a half-edited models.yaml must not stop the hub's status
            log.warning("live: %s", e)
            setups = []
        services = [
            {
                "id": s.name,
                "title": s.title,
                "transport": transport,
                "note": s.note,
                "why": self._why_not(s),
            }
            for s, transport in setups
        ]
        whys = [s["why"] for s in services]
        why = "" if "" in whys else whys[0] if whys else "No live service is set up."
        on = {"device": self.on.device, "title": self.title(self.on.device)} if self.on else None
        return {"services": services, "why": why, "on": on}

    def title(self, device: str) -> str:
        return self.shown(device) if device else "another screen"

    def with_voice(self, setup: LiveSetup) -> LiveSetup:
        """The service with the assistant's own voice for it (the persona's `live_speakers:`)."""
        persona = self.chat.persona()
        voice = persona.live_speakers.get(setup.service) if persona else None
        return replace(setup, voice=voice) if voice else setup

    # ---------- what the model is told

    def instructions(self, device: str, pages: dict[str, str], answer_in: str | None) -> str:
        chat = self.chat
        chat._refresh()  # the persona now
        now = datetime.now().strftime("%A %Y-%m-%d, %H:%M")
        parts = [chat.personality] if chat.personality else []
        if chat.display_name:
            parts.append(f"Your name is {chat.display_name}.")
        parts.append(LIVE_RULES.format(place=chat.place_name or "this place", now=now))
        if pages:
            listed = "; ".join(f"{title} ({pid})" for pid, title in pages.items())
            parts.append(PAGES_LINE.format(pages=listed))
        if chat.screens:
            with contextlib.suppress(Exception):  # never stops a start
                parts.append(SCREENS_RULES.format(screens=chat.screens(device)))
        language = clean_language(answer_in)
        parts.append(ANSWER_IN.format(name=LANGUAGES[language]) if language else ANY_LANGUAGE)
        before = [f"{m['role']}: {str(m['content'])[:HISTORY_CHARS]}" for m in chat.messages]
        if before:
            parts.append(HISTORY_LINE.format(lines="\n".join(before[-HISTORY:])))
        return "\n\n".join(parts)

    # ---------- the hub's conversation

    def write(self, turns: list[dict]) -> None:
        self.chat.messages.extend(turns)
        if self.chat.store:
            self.chat.store.save(self.chat.messages)

    def later(self, turns: list[dict]) -> None:
        """Write these when the chat's own answer is over."""

        async def wait() -> None:
            while self.chat.busy:
                await asyncio.sleep(0.2)
            self.write(turns)

        self._keep(wait())

    # ---------- a session

    def _keep(self, coro) -> asyncio.Task:
        task = asyncio.get_running_loop().create_task(coro)
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)
        return task

    def settle(self, call: LiveCall) -> None:
        """Close the call's service in its own task: a page that goes away cancels its handler, and
        a cancelled close would leave the service open (and, for a paid one, its cost running)."""
        self._keep(call.close_service())

    async def begin(
        self,
        ws,
        data: dict,
        device: str,
        has: Callable[..., bool],
        asker: Asker | None,
        address: str = "",
    ) -> LiveCall | None:
        """The page's `start`. None + a `refused` message when Live cannot start."""

        async def refuse(why: str) -> None:
            await ws.send_str(json.dumps({"type": "refused", "why": why}))

        for _ in range(10):  # the other service was chosen: the call before this one ends now
            if self.on:
                await asyncio.sleep(0.1)
        if self.on:
            await refuse(f"Live is on at {self.title(self.on.device)}.")
            return None
        setups = self.services()
        setup = setups.get(str(data.get("service") or "")) or next(iter(setups.values()), None)
        why = self._why_not(setup) if setup else "No live service is set up."
        if setup:
            setup = self.with_voice(setup)
        if why:
            await refuse(why)
            return None
        pages = clean_pages(data.get("pages"), MAX_PAGES)
        call = self.on = LiveCall(self, ws, setup, device, pages, has, asker, address)
        try:
            await call.start(str(data.get("offer") or ""), (data.get("lang") or {}).get("answer"))
        except BaseException as e:  # also the page that went away during the start
            self.on = None
            call.ended = True
            self.settle(call)
            if not isinstance(e, Exception):
                raise
            if not isinstance(e, LiveError):
                log.exception("live: %s did not start", setup.name)
            await refuse(str(e) if isinstance(e, LiveError) else "Live did not start. Try again.")
            return None
        return call

    async def close(self) -> None:
        """The brain stops."""
        if self.on:
            await self.on.end("lab-os stopped.")
        while self._closing:
            await asyncio.wait(set(self._closing))
        if self._session:
            await self._session.close()


LIVE_MODE = web.AppKey("live_mode", LiveDesk)


async def live_ws(request: web.Request) -> web.WebSocketResponse:
    desk = request.app[LIVE_MODE]
    ws = web.WebSocketResponse(heartbeat=20, max_msg_size=MAX_PICTURE + 1024)
    await ws.prepare(request)
    device = re.sub(r"[^a-z0-9-]", "", request.query.get("device", "").lower())[:32]
    local = is_local(request)

    def has(need: str, robot: str = "") -> bool:
        return local or (need == DRIVE and screen_may_drive(request, robot))

    call: LiveCall | None = None
    desk.sockets.add(ws)
    try:
        async for msg in ws:
            if msg.type == aiohttp.WSMsgType.BINARY:
                if call and not call.ended:
                    await call.on_media(msg.data)
            elif msg.type == aiohttp.WSMsgType.TEXT:
                try:
                    data = msg.json()
                except ValueError:
                    continue
                if not isinstance(data, dict):
                    continue
                if data.get("type") == "start":
                    if call is None or call.ended:
                        call = await desk.begin(
                            ws, data, device, has, asker_of(request), request.remote or ""
                        )
                elif call and not call.ended:
                    await call.on_page(data)
    finally:
        desk.sockets.discard(ws)
        if call and not call.ended:
            await asyncio.shield(desk._keep(call.end("The page closed.")))
    return ws


def add_routes(app: web.Application) -> None:
    app.router.add_get("/ws/live", live_ws)
