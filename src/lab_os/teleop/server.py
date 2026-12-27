"""One Python program serves the WebXR page and receives its input over a WebSocket.

GET /teleop      the XR input page (Quest browser or a desktop browser + WebXR emulator);
                 also at GET / for `lab-os-teleop` (`lab-os serve` puts the hub there)
GET /webcam      webcam teleop (preview 2): a bare hand in front of a webcam, same input as the
                 Quest's bare hands (docs/archive/guides-2026-11-25/webcam-teleop.md)
GET /monitor     the list of the Monitor pages: a card for each kind of robot (quick job 147)
GET /monitor/<kind>  live view of the arms of one kind (so101, xarm), for the onlooker screen
GET /plugins.js  the robot plug-ins that are on (lab_os.plugins, issue #477), for the pages
GET /plugins/<name>/...  a robot plug-in's own scripts and pages (src/lab_os/plugins/<name>/web/)
GET /static/...  the teleop pages' own scripts
GET /web/...     web files every page shares (vendored libraries, theme.js): src/lab_os/web/
GET /models/...  robot models (URDF + meshes) for the 3D view
GET /theme.json  design tokens from config/theme.yaml
WS  /ws          input page connects here; /ws?role=monitor for watchers

Only one input page drives at a time ("has control"): the first page to send input while control is
free. Others are ignored until the driver releases control (session_end or disconnect); it's handed
over, never grabbed. While the AI tools move the arm (lab_os.tools), they have control and all
teleop input is ignored, except A/X: they are STOP from any page, at any time (issue #628).

STOP and Resume (issue #750): any page, monitors included, can send `stop` with its targets: robots'
names, "ai" or "all". `lab_os.stop_desk` does it. `resume` counts only from a screen that may drive
that robot (Resume All and Resume AI: every robot that is connected). Every page of every robot
sends them here, and gets the `stops` message: what is stopped and by which button, what is not
confirmed, and the words near each STOP that lets an arm go limp.

`local_control_only` (the brain sets it for a real arm served to the network): input pages from
other computers are watchers, so another screen can show the hub and the arm but only STOP it.
Control stays with this computer (and the Quest over `adb reverse`, which arrives as localhost),
plus the screens in `drive_from` (`lab-os serve --drive-from pi01`: the builder's own screens), each
for all robots or for some (`lab_os.permissions`, issue #777). A screen that may drive only one of
the two hands' arms drives only that one (`TeleopLoop.barred`).

The arm of each hand (issue #784): `choose_arms` from an input page (`choose_arms()` below). Only
from a screen that may drive each arm whose hand changes, and only while nobody drives and no AI
moves an arm. A borrowed arm that is not open yet (the green arm) opens then.
The rule holds for open pages too (issue #624): when the brain takes a real arm after the start
(`only_listed_drive`), or when the Command Center changes May drive (`check_drivers`), each page
becomes view-only or may drive at once. A page that drove and may not any more lets go: the robot
holds still. No page drives while the venue does not permit motion (`motion_allowed`). An AI
request that the screen started ends too (`asker_of`, issue #653).

Sending (quick job 454): each page has its own queue and its own sender task, so a slow page (a
weak computer, a busy Wi-Fi link) never holds up the other pages, and it never collects a backlog.
A queued `status` or `arm_command` is replaced by a newer one of the same arm; `arm_stop`,
`arm_resume` and the other messages stay in their order. A page that doesn't drive gets
`arm_command` at most WATCH_HZ times a second (the newest one always arrives); the driving page
gets every one.

When the server stops (Ctrl+C, or the hub's "Shut down lab-os"), it closes every page's WebSocket
at once (`close_sockets`), so the program doesn't wait for open pages (quick job 44: ~30 s before).
"""

import asyncio
import contextlib
import json
import logging
import time
from collections import Counter, deque
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from aiohttp import WSCloseCode, WSMsgType, web

from lab_os import REPO_ROOT, config
from lab_os import plugins as robot_plugins
from lab_os.activity import note
from lab_os.asker import Asker
from lab_os.permissions import PERMISSIONS, SCREEN, DriveFrom, View
from lab_os.plugins.base import NO_MOTION
from lab_os.speed_desk import SpeedDesk
from lab_os.stop_desk import StopDesk
from lab_os.stops import AI, ALL, MARKS
from lab_os.teleop.arms import HANDS, Arms, CannotChoose
from lab_os.teleop.loop import TeleopLoop
from lab_os.teleop.messages import XRFrame, parse_frame, parse_joint_frame
from lab_os.teleop.recording import Recorder
from lab_os.term import ROUTINE
from lab_os.theme import load_theme

WEB_DIR = Path(__file__).parent / "web"
SHARED_WEB_DIR = Path(__file__).parents[1] / "web"
MODELS_DIR = REPO_ROOT / "models"
STATUS_HZ = 10
STOPS_S = 0.25  # how often the `stops` message is made; at once after a press
WATCH_HZ = 25  # arm_command to a page that doesn't drive: at most this many a second (454)
MAX_WAITING = 100  # one page's queued messages, at most (a page that reads nothing)
# a queued one is replaced by a newer one of its arm
NEWEST_ONLY = ("status", "arm_command", "stops", "ai_questions")
ARM_MESSAGES = ("arm_command", "arm_stop", "arm_resume")  # a page with `"arm": false` gets none
CLOSE_WAIT_S = 1.0  # at most this long for the pages to answer the close, when the server stops

log = logging.getLogger(__name__)

ARMS = web.AppKey("arms", Arms)  # every open arm, and each hand's (issue #784)
# (name) → opens that arm, or raises CannotChoose (the hub sets it: `lab_os.hub.new_arms`)
OPEN_ARM = web.AppKey("open_arm", Callable[[str], Awaitable[None]])
CHOOSING = web.AppKey("choosing", asyncio.Lock)  # one change of the hands at a time
ROBOT_PLUGINS = web.AppKey("robot_plugins", list)  # the robot plug-ins that are on (issue #477)
RECORDER = web.AppKey("recorder", Recorder | None)
ACCEPT_INPUT = web.AppKey("accept_input", bool)
CLIENTS = web.AppKey("clients", set)
PAGES = web.AppKey("pages", dict)  # page's WebSocket → its PageQueue (quick job 454)
INPUTS = web.AppKey("inputs", set)
OUTBOX = web.AppKey("outbox", asyncio.Queue)
STOP_DESK = web.AppKey("stop_desk", StopDesk)  # the STOP and Resume buttons (issue #750)
SPEED_DESK = web.AppKey("speed_desk", SpeedDesk)  # each robot's Speed and Max Speed (issue #776)
STOP_HELD = web.AppKey("stop_held", dict)  # page → (its hands with A or X down now, their number)
ANSWERS = web.AppKey("stop_answers", set)  # the answers to a STOP that a slow page did not take yet
# The one input WebSocket that currently drives the arm, or None. A dict so handlers can mutate it.
CONTROL = web.AppKey("control", dict)
# Set to stop the server the way Ctrl+C does (the hub's "Shut down lab-os", quick job 6): `serve()`
# returns, and the command's cleanup lets go of the arm.
SHUTDOWN = web.AppKey("shutdown", asyncio.Event)
# The pages were told "lab-os is off" (brain_off). Ctrl+C tells them as it stops (quick job 64).
OFF_TOLD = web.AppKey("off_told", dict)
OFF_TELL_S = 0.2  # time for the broadcaster to send brain_off before the sockets close
# {"on": bool}: a dict, because a real arm plugged in after the start turns it on (issue #624)
LOCAL_CONTROL_ONLY = web.AppKey("local_control_only", dict)
MOTION_ALLOWED = web.AppKey("motion_allowed", Callable[[], bool])  # the venue permits motion now
# each open page that asked to drive the arms → may its screen drive the arm of this name now?
ARM_PAGES = web.AppKey("arm_pages", dict[web.WebSocketResponse, Callable[[str], bool]])
# each open page that shows the questions of an AI → what it is (its `watch` message; issue #777)
VIEWS = web.AppKey("views", dict[web.WebSocketResponse, View])
# each open page of a plug-in's own robot → its check, run when May drive changes: a page that may
# not drive any more lets go of its robot (issue #624)
ROBOT_PAGES = web.AppKey("robot_pages", dict[web.WebSocketResponse, Callable[[], Awaitable[None]]])
# each open page that can drive a robot → the device it is on (issue #795)
SCREENS = web.AppKey("screens", dict[web.WebSocketResponse, "PageScreen"])
VIEW_ONLY = "view only: the arm is driven from the brain's computer"
NAMES = web.AppKey("names", dict)  # page → its device name, from `hello` (quick job 76)
# page → {"remote", "agent", "device"}: every open teleop page, for the live device list (a Quest
# on Wi-Fi without adb shows by its teleop page, quick job 141)
LINKS = web.AppKey("links", dict)
# a page on another computer that may only watch → its address, for the line that says how to let
# it drive (quick job 95)
WATCHERS = web.AppKey("watchers", dict)
# the robots that each other screen may drive, by its address (the Command Center changes it while
# the brain runs): the same as `PERMISSIONS.screens`
DRIVE_FROM = web.AppKey("drive_from", DriveFrom)
# each screen's address that started an AI request → how many times it lost each robot, and with ""
# its last one (issue #653)
DRIVE_LOST = web.AppKey("drive_lost", dict[str, Counter])
LOOPBACK = ("127.0.0.1", "::1")


async def json_object(request: web.Request) -> dict:
    """The request's JSON body, which must be an object (else 400 "send a JSON object")."""
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise web.HTTPBadRequest(text="send a JSON object")
    return body


def is_local(request: web.Request) -> bool:
    """The page runs on this computer (or reaches it through adb reverse)."""
    remote = request.remote or ""
    return remote in LOOPBACK or remote.startswith("::ffff:127.")


def screen_may_drive(request: web.Request, robot: str = "") -> bool:
    """The page's screen has the permission for this robot now: this computer, or a screen that a
    person gave it to in the Command Center. No robot: for at least one."""
    return is_local(request) or request.app[DRIVE_FROM].drives(request.remote or "", robot)


def robot_may_drive(request: web.Request, robot: str, fake: bool | None = None) -> bool:
    """The page's screen may drive this robot now. `fake`: a plug-in's robot is a fake one, which
    every screen may drive; None: an arm, with Arm Control's rule."""
    if fake is None:
        fake = not request.app[LOCAL_CONTROL_ONLY]["on"]
    return fake or screen_may_drive(request, robot)


def may_resume(request: web.Request, target: str) -> bool:
    """The page's screen may press this Resume: a robot's own needs that robot. Resume All and
    Resume AI need every robot that is connected."""
    if target not in (ALL, AI):
        return screen_may_drive(request, target)
    app = request.app
    if is_local(request):
        return True
    # the software arm that stands in while no arm is plugged in is no robot of this lab
    stand_in = not app[LOCAL_CONTROL_ONLY]["on"] and not config.simulating()
    software = app[ARMS].names() if stand_in else []
    needed = [n for n in app[STOP_DESK].connected() if n not in software]
    return screen_may_drive(request) and all(screen_may_drive(request, n) for n in needed)


def asker_of(request: web.Request) -> Asker | None:
    """The screen that starts an AI request, for `asked_by`; None: the brain's own computer. Make it
    before the check of May drive, so that no change between the two is missed."""
    if is_local(request):
        return None
    address, lost = request.remote or "", request.app[DRIVE_LOST]
    lost.setdefault(address, Counter())
    return Asker(address, lambda: lost[address])


@dataclass(frozen=True)
class PageScreen:
    """The device that a page is on, as its connection says it."""

    address: str
    agent: str  # the browser (User-Agent)


def add_robot_page(
    request: web.Request, ws: web.WebSocketResponse, check: Callable[[], Awaitable[None]]
) -> None:
    """A page of a plug-in's own robot opened. `check` runs when May drive changes."""
    request.app[ROBOT_PAGES][ws] = check
    _on_screen(request, ws)


def remove_robot_page(app: web.Application, ws: web.WebSocketResponse) -> None:
    app[ROBOT_PAGES].pop(ws, None)
    app[SCREENS].pop(ws, None)


def _on_screen(request: web.Request, ws: web.WebSocketResponse) -> None:
    app = request.app
    app[SCREENS][ws] = PageScreen(request.remote or "", request.headers.get("User-Agent", ""))


def driven_robots(app: web.Application) -> dict[str, web.WebSocketResponse]:
    """Each robot that a person drives now → the page they drive it from (issue #795). An arm: the
    page that has control, while a hand holds the clutch or a key is down. In a headset, Arm Control
    has control from the moment it opens, so that alone is not driving."""
    arms, ws = app[ARMS], app[CONTROL].get("ws")
    out = {name: page for name, page in app[STOP_DESK].movers().items() if page in app[SCREENS]}
    inputs = arms.inputs
    fresh = time.monotonic() - inputs.received_at <= arms.right.stale_after
    if ws is None or not inputs.connected or not fresh or arms.motion_active:
        return out
    frame = inputs.latest
    if isinstance(frame, XRFrame):
        for each in arms.chosen:
            held = frame.hands.get(each.hand)
            if not each.barred and held and held.grip >= each.mapper.config.grip_off:
                out[each.arm.name] = ws
    elif frame is not None and not arms.right.barred and (frame.held or any(frame.rates.values())):
        out[arms.right.arm.name] = ws
    return out


def driven_from(app: web.Application, address: str, agent: str, device: str = "") -> list[str]:
    """The robots that a person drives now from this device: the same address and browser and, where
    both pages said one, the same device name (two headsets on USB cables have one address)."""

    def here(ws) -> bool:
        said = app[NAMES].get(ws, "")
        same = app[SCREENS].get(ws) == PageScreen(address, agent)
        return same and (not said or not device or said == device)

    return [robot for robot, ws in driven_robots(app).items() if here(ws)]


async def _page(name: str) -> web.FileResponse:
    return web.FileResponse(WEB_DIR / name)


async def index(_request: web.Request) -> web.FileResponse:
    return await _page("index.html")


ARM_CONTROL_PAGE = "/arm-control"  # the Arm Control page's address


async def old_arm_control_address(request: web.Request) -> web.Response:
    """/teleop, the Arm Control page's address until 2026-11-27: old bookmarks and Quest links
    land on /arm-control, with the same query (?xrarm=stick)."""
    query = f"?{request.query_string}" if request.query_string else ""
    raise web.HTTPFound(ARM_CONTROL_PAGE + query)


async def webcam(_request: web.Request) -> web.FileResponse:
    return await _page("webcam.html")


def monitor_kinds(app: web.Application) -> dict[str, str]:
    """The kinds of robot with a Monitor page of their own (quick job 147): kind → its title. Each
    arm plug-in that is on has one (`RobotPlugin.monitor`, issue #477); web/arm/kinds.js gets the
    same list (`kinds_js`)."""
    return {k.id: k.title for k in robot_plugins.monitor_kinds(app[ROBOT_PLUGINS]).values()}


async def monitor_list(_request: web.Request) -> web.FileResponse:
    return await _page("monitor-list.html")


async def monitor(request: web.Request) -> web.FileResponse:
    if request.match_info["kind"] not in monitor_kinds(request.app):
        raise web.HTTPNotFound(text=f"No Monitor page for {request.match_info['kind']!r}.")
    return await _page("monitor.html")


async def plugins_js(request: web.Request) -> web.Response:
    """/plugins.js: the robot plug-ins that are on, for the pages' scripts (issue #477)."""
    return web.Response(
        text=robot_plugins.plugins_js(request.app[ROBOT_PLUGINS]),
        content_type="text/javascript",
        headers={"Cache-Control": "no-cache"},
    )


async def kinds_js(request: web.Request) -> web.Response:
    """/static/arm/kinds.js with the Monitor kinds of the arm plug-ins that are on."""
    template = (WEB_DIR / "arm" / "kinds.js").read_text()
    return web.Response(
        text=robot_plugins.kinds_js(request.app[ROBOT_PLUGINS], template),
        content_type="text/javascript",
        headers={"Cache-Control": "no-cache"},
    )


async def _no_stale_files(request: web.Request, response: web.StreamResponse) -> None:
    """Pages and their scripts must always be the current version: without this, Firefox reuses
    old cached scripts for hours (docs/dev/GOTCHAS.md). `no-cache` still allows a cheap 304."""
    if not request.path.startswith("/ws"):
        response.headers.setdefault("Cache-Control", "no-cache")


async def theme(_request: web.Request) -> web.Response:
    """config/theme.yaml as JSON, re-read on every request (edit the file, reload the page)."""
    return web.json_response(load_theme(), headers={"Cache-Control": "no-store"})


class PageQueue:
    """One page's messages waiting to be sent (quick job 454). `put` never waits; `next` gives
    the next message to send, or how long to wait for it."""

    def __init__(self) -> None:
        self.items: deque[tuple[tuple | None, str]] = deque()  # (newest-only key or None, text)
        self.wake = asyncio.Event()
        self.sent_t: dict = {}  # arm → when its last arm_command was sent (monotonic)
        # what the page uses (its `watch` message); everything until it says
        self.wants = {"status": True, "arm": True}

    def wanted(self, kind: str) -> bool:
        """Does the page use this kind of message? `brain_off` and errors: always."""
        if kind == "status":
            return self.wants["status"]
        return self.wants["arm"] if kind in ARM_MESSAGES else True

    def put(self, msg: dict, text: str) -> None:
        if not self.wanted(msg.get("type", "")):
            return
        key = (msg["type"], msg.get("device")) if msg.get("type") in NEWEST_ONLY else None
        if key is not None:
            for i in range(len(self.items) - 1, -1, -1):
                k = self.items[i][0]
                if k is None:
                    break  # an ordered message (arm_stop, …): the older one stays before it
                if k == key:
                    del self.items[i]
                    break
        self.items.append((key, text))
        if len(self.items) > MAX_WAITING:
            self.items.popleft()
        self.wake.set()

    def next(self, drives: bool, now: float) -> tuple[str | None, float]:
        """(the text to send now, 0) or (None, seconds to wait: inf = until a `put`)."""
        if not self.items:
            return None, float("inf")
        key, text = self.items[0]
        if key is not None and key[0] == "arm_command":
            if not drives:  # a page that watches: WATCH_HZ
                wait = self.sent_t.get(key[1], -1e9) + 1 / WATCH_HZ - now
                if wait > 0:
                    return None, wait
            self.sent_t[key[1]] = now
        self.items.popleft()
        return text, 0.0


async def _page_sender(app: web.Application, ws, queue: PageQueue) -> None:
    """Send one page its queued messages, at the page's own pace."""
    while not ws.closed:
        text, wait = queue.next(app[CONTROL].get("ws") is ws, time.monotonic())
        if text is None:
            queue.wake.clear()
            try:
                timeout = None if wait == float("inf") else wait
                await asyncio.wait_for(queue.wake.wait(), timeout)
            except TimeoutError:
                pass
            continue
        try:
            await ws.send_str(text)
        except (ConnectionError, RuntimeError):  # the page went: its handler cleans up
            return


def _release_control(app: web.Application, ws) -> None:
    """The driving page let go (or vanished): freeze (dead-man) and free control for others."""
    if app[CONTROL].get("ws") is ws:
        app[CONTROL]["ws"] = None
        app[ARMS].release()
        for each in app[ARMS]:
            each.barred = False
        log.info("control released")


def _drives_arm(app: web.Application, ws, arm: str) -> bool:
    """This page may drive the arm of this name now. An arm that is not open yet is a real one: its
    screen needs the permission, also while the brain drives only software arms."""
    if ws in app[ARM_PAGES] and arm not in app[ARMS]:
        return app[ARM_PAGES][ws](arm)
    if not app[LOCAL_CONTROL_ONLY]["on"] or ws not in app[ARM_PAGES]:  # no page: the brain itself
        return True
    return app[ARM_PAGES][ws](arm)


def _bar_arms(app: web.Application, ws) -> None:
    """With two arms, this page drives only those that its screen may drive (issue #777)."""
    for each in app[ARMS].chosen:
        each.barred = not _drives_arm(app, ws, each.arm.name)


def check_arm_pages(app: web.Application) -> None:
    """Who may drive the arms, for every open page, by the rule as it is now (issue #624)."""
    for ws in list(app[ARM_PAGES]):
        may = any(_drives_arm(app, ws, x.arm.name) for x in app[ARMS].chosen)
        if app[CONTROL].get("ws") is ws:
            _bar_arms(app, ws)  # one arm was taken away: it holds still in the loop's next tick
        if may == (ws in app[INPUTS]):
            continue
        if may:
            app[INPUTS].add(ws)
            app[WATCHERS].pop(ws, None)
            say = "This device may drive the arm now."  # in place of the page's "view only"
        else:
            app[INPUTS].discard(ws)
            app[WATCHERS][ws] = app[LINKS][ws]["remote"]
            _release_control(app, ws)  # it drove: the arm holds still
            say = VIEW_ONLY
        log.info("Arm Control page from %s: %s", app[LINKS][ws]["remote"], say)
        msg = {"type": "error", "message": say}
        app[PAGES][ws].put(msg, json.dumps(msg))


def only_listed_drive(app: web.Application) -> None:
    """The brain takes a real arm: from now on, only this computer and the screens that may drive
    that arm drive it."""
    app[LOCAL_CONTROL_ONLY]["on"] = True
    check_arm_pages(app)


async def check_drivers(app: web.Application) -> None:
    """`drive_from` changed: every open page of every robot follows it now (issue #624), and the
    AI requests of a screen end for each robot that it may not drive any more (issue #653)."""
    screens = app[DRIVE_FROM]
    for address, lost in app[DRIVE_LOST].items():
        for robot in {MARKS.body(name) for name in app[STOP_DESK].names()}:
            if not screens.drives(address, robot):
                lost[robot] += 1
        if address not in screens:
            lost[""] += 1
    check_arm_pages(app)
    # each robot's desk by itself, so also a plug-in's robot whose page does not follow
    checks = [desk.check_driver() for desk in app[STOP_DESK].desks()]
    checks += [check() for check in list(app[ROBOT_PAGES].values())]
    for e in await asyncio.gather(*checks, return_exceptions=True):  # each robot on its own
        if isinstance(e, Exception):
            log.error("May drive changed, and a robot page's check failed", exc_info=e)


def _targets(raw: dict) -> list[str]:
    targets = raw.get("targets")
    return [str(t) for t in targets] if isinstance(targets, list) else []


def _device(app: web.Application, raw: dict, ws) -> str:
    """The device that sent this message: as the message says, else as its page's `hello` said."""
    return str(raw.get("device") or (app[NAMES].get(ws) if ws is not None else "") or "")[:32]


def _arms_of_page(app: web.Application) -> list[str]:
    """The arms that Arm Control drives, one for each hand: one press stops both."""
    return [x.arm.name for x in app[ARMS].chosen]


# ---------- the arm of each hand (issue #784) ----------
AI_MOVES = "An AI moves an arm now. Wait for its end, then choose."
SOMEBODY_DRIVES = "Somebody drives an arm now. Let go first, then choose."
MAY_NOT_CHOOSE = "Only a screen that may drive {arms} can make this choice."


def _why_no_choice(app: web.Application, ws, right: str, left: str) -> str:
    """Why this page can't change the arms of the hands now, or ""."""
    if ws not in app[ARM_PAGES]:  # a page that only watches never chooses
        return MAY_NOT_CHOOSE.format(arms="the arms")
    changed = app[ARMS].changed(right, left)
    # a real arm that opens now: from then on each arm needs the permission, so ask for all before
    opens = any(n not in app[ARMS] for n in changed)
    may = app[ARM_PAGES][ws] if opens else lambda n: _drives_arm(app, ws, n)
    if held := sorted(n for n in changed if not may(n)):
        return MAY_NOT_CHOOSE.format(arms=" and ".join(held))
    if app[ARMS].motion_active:
        return AI_MOVES
    driver = app[CONTROL].get("ws")
    if driver is not None and driver is not ws:
        who = app[NAMES].get(driver, "")
        return f"{f'The page on {who}' if who else 'Another page'} has control. It must stop first."
    names = set(app[ARMS].names())
    return SOMEBODY_DRIVES if names & set(driven_robots(app)) else ""


async def choose_arms(app: web.Application, ws, right: str, left: str) -> str:
    """The Right Hand and Left Hand lists: this page chooses the arm of each hand. Returns "", or
    why nothing changed. An arm that is not open yet opens first; the rules are looked at again
    after that. No arm closes."""
    arms = app[ARMS]
    async with app[CHOOSING]:
        try:
            for name in ("", *filter(None, (right, left))):  # first the rules, then each arm
                if name and name not in arms:
                    await app[OPEN_ARM](name)
                arms.check_choice(right, left)
                if why := _why_no_choice(app, ws, right, left):
                    return why
            changed = arms.changed(right, left)
            arms.choose(right, left)
        except CannotChoose as e:
            return str(e)
    if changed:
        check_arm_pages(app)  # a screen that may drive only some arms: it drives or it watches now
        if app[CONTROL].get("ws") is ws:
            _bar_arms(app, ws)
        who = app[NAMES].get(ws, "")
        hands = f"Right Hand {right}, Left Hand {left or 'None'}"
        note(app, f"Arm Control: {hands}" + (f" (from {who})" if who else ""))
    return ""


async def _not_open(name: str) -> None:
    raise CannotChoose(f"{name} is not open.")


async def _answer_choice(app: web.Application, ws, raw: dict) -> None:
    right, left = (str(raw.get(hand) or "") for hand in HANDS)
    try:
        why = await choose_arms(app, ws, right, left)
    except Exception:
        log.exception("the choice of the arms failed")
        why = "The choice failed. The brain's log says why."
    if ws in app[PAGES]:
        msg = {"type": "arms_chosen", "ok": not why, "message": why}
        app[PAGES][ws].put(msg, json.dumps(msg))


async def _say_received(ws, number: str) -> None:
    with contextlib.suppress(ConnectionError, RuntimeError):  # the page went: it asks again
        await ws.send_str(json.dumps({"type": "stop_received", "number": number}))


def _press_stop(app: web.Application, ws, targets: list[str], by: str, number: str) -> bool:
    """A page's STOP. One with a number gets its answer first (issue #772): "received", not
    "stopped". The answer waits for no robot, and the stop command does not wait for the answer:
    the eager task writes to the connection at once, and it waits for a slow page by itself.
    False: this number came before, and nothing was pressed."""
    if number:
        task = asyncio.Task(
            _say_received(ws, number), loop=asyncio.get_running_loop(), eager_start=True
        )
        if not task.done():
            app[ANSWERS].add(task)
            task.add_done_callback(app[ANSWERS].discard)
    return app[STOP_DESK].stop_once(targets, by, number)


def _stop_number(raw: dict, key: str, ws) -> str:
    """The number of a page's STOP; "" for a message with none, or not from a page."""
    return str(raw.get(key) or "")[:64] if ws is not None else ""


def _stop_buttons(app: web.Application, frame: XRFrame, ws, number: str) -> None:
    """A or X in the headset, on Arm Control: Stop of its arms. A and X together: Stop All (issue
    #750). Whoever drives, and also during an AI move. One press is one STOP: the first button acts
    at once, and the second one adds Stop All. `number`: the press's own, in each of its frames."""
    down = {hand for hand, c in frame.hands.items() if c.buttons.get("a")}
    before, last = app[STOP_HELD].get(ws, (set(), ""))
    app[STOP_HELD][ws] = (down, number)
    if not down or (down <= before and number in ("", last)):
        return
    who = app[NAMES].get(ws, "") if ws is not None else ""
    _press_stop(app, ws, [ALL] if len(down) > 1 else _arms_of_page(app), who, number)


def handle_message(
    app: web.Application,
    raw: dict,
    ws=None,
    is_input: bool = True,
    resumes: Callable[[str], bool] = lambda target: True,
    changes: Callable[[str], bool] | None = None,
) -> bool:
    """Apply one message from a client. Returns False if it was ignored because another page has
    control (so the caller can tell that page). `resumes(target)`: its screen may press this
    Resume. `changes(arm)`: who asks may change this arm's Speed and mode (default: as for driving
    it from this page)."""
    changes = changes or (lambda arm: _drives_arm(app, ws, arm))
    arms = app[ARMS]
    kind = raw.get("type")
    if kind == "stop":  # from any page, monitors included
        number = _stop_number(raw, "number", ws)
        new = _press_stop(app, ws, _targets(raw), _device(app, raw, ws), number)
        if new and app[RECORDER]:
            app[RECORDER].write(raw)
        return True
    if kind == "resume":
        if targets := [t for t in _targets(raw) if resumes(t)]:
            app[STOP_DESK].resume(targets, _device(app, raw, ws))
        return True
    if kind == "hello":  # input pages and view-only ones (another screen's Quest) alike
        log.info("input page connected: %s", raw.get("agent", "?"), extra=ROUTINE)
        if ws is not None:  # its device name: the other pages say who has control (quick job 76)
            app[NAMES][ws] = str(raw.get("device") or "")[:32]
            if ws in app[LINKS]:
                app[LINKS][ws] |= {
                    "agent": str(raw.get("agent") or "")[:300],
                    "device": app[NAMES][ws],
                }
        return True
    if kind == "watch":  # what this page uses (issue #454): a page that shows no arm gets none
        queue = app[PAGES].get(ws) if ws is not None else None
        if queue is not None:
            queue.wants = {
                "status": bool(raw.get("status", True)),
                "arm": bool(raw.get("arm", True)),
            }
        if ws in app[LINKS]:
            _keep_view(app, ws, raw)
        return True
    frame = None
    if kind == "xr_input":
        frame = parse_frame(raw)
        # before the rules on who may drive, as `stop`
        _stop_buttons(app, frame, ws, _stop_number(raw, "stop", ws))
    if not is_input:
        return True  # monitors can only stop
    if kind in ("xr_input", "joint_input"):
        if frame is None:
            frame = parse_joint_frame(raw)
        control = app[CONTROL]
        if not app[MOTION_ALLOWED]():
            _release_control(app, ws)  # the venue changed while it drove: the arm holds still
            return False
        if arms.motion_active:
            return False  # the AI tools have control until their move ends
        if control.get("ws") is None:
            control["ws"] = ws
            log.info("control taken by an input page")
        elif control["ws"] is not ws:
            return False
        _bar_arms(app, ws)
        arms.inputs.update(frame)
        if app[RECORDER]:
            app[RECORDER].write(raw)
    elif kind == "session_end":
        if app[CONTROL].get("ws") is not ws:
            return True  # another page's session ending must not freeze the driver
        _release_control(app, ws)
        if app[RECORDER]:
            app[RECORDER].write(raw)
    elif kind == "set_speed":  # the speed control; any input page on this computer
        speed = arms.set_speed(float(raw["speed_scale"]), changes)
        log.info("speed scale set to %s", speed)
        if app[RECORDER]:
            app[RECORDER].write(raw)
    elif kind == "set_mode":  # hand → arm: relative or 1:1; any input page on this computer
        mode = arms.set_mode(str(raw.get("mode")), changes)
        log.info("teleop mode set to %s", mode)
        if app[RECORDER]:
            app[RECORDER].write(raw)
    else:
        raise ValueError(f"unknown message type {kind!r}")
    return True


def _keep_view(app: web.Application, ws, raw: dict) -> None:
    """The page shows the questions of an AI (`"questions": "ai" | "hub" | "page"`)."""
    kind = raw.get("questions")
    if kind not in ("ai", "hub", "page"):
        app[VIEWS].pop(ws, None)
        return
    link = app[LINKS][ws]
    device = str(raw.get("device") or "")[:32]
    app[VIEWS][ws] = View(kind, device, link["remote"], link["local"])
    app[STOP_DESK].tell()


async def _tell_stops(request: web.Request, ws, queue: PageQueue) -> None:
    """Send this page the `stops` message each time it changed, at once after a press, and the
    questions of an AI that it shows (`ai_questions`, issue #777)."""
    app = request.app
    desk, last, asked = app[STOP_DESK], None, []
    while True:
        changed = desk.changed
        try:
            msg = desk.state()
            msg["may_resume"] = {t: may_resume(request, t) for t in (ALL, AI, *msg["robots"])}
        except Exception:  # one bad answer must not end it
            log.exception("the STOP state failed")
        else:
            if msg != last:
                last = msg
                queue.put(msg, json.dumps(msg))
        questions = PERMISSIONS.shown_on(app[VIEWS][ws]) if ws in app[VIEWS] else []
        if questions != asked:
            asked = questions
            msg = {"type": "ai_questions", "questions": questions}
            queue.put(msg, json.dumps(msg))
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(changed.wait(), STOPS_S)


async def websocket(request: web.Request) -> web.WebSocketResponse:
    app = request.app
    ws = web.WebSocketResponse(heartbeat=5.0)
    await ws.prepare(request)
    is_input = request.query.get("role", "input") == "input"
    if is_input and not app[ACCEPT_INPUT]:
        await ws.send_json({"type": "error", "message": "replay running; live input disabled"})
        await ws.close()
        return ws

    app[CLIENTS].add(ws)
    queue = app[PAGES][ws] = PageQueue()
    sender = asyncio.create_task(_page_sender(app, ws, queue))
    app[LINKS][ws] = {
        "remote": request.remote or "",
        "agent": "",
        "device": "",
        "local": is_local(request),
    }
    _on_screen(request, ws)
    stops = asyncio.create_task(_tell_stops(request, ws, queue))
    if is_input:
        app[INPUTS].add(ws)
        app[ARM_PAGES][ws] = lambda arm: screen_may_drive(request, arm)
        check_arm_pages(app)  # another screen: it watches (and can STOP), it never drives
    bad = 0
    told_busy = False
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                raw = json.loads(msg.data)
                if isinstance(raw, dict) and raw.get("type") == "choose_arms":
                    # its own task: an arm that opens must not hold up this page's STOP
                    task = asyncio.create_task(_answer_choice(app, ws, raw))
                    app[ANSWERS].add(task)
                    task.add_done_callback(app[ANSWERS].discard)
                    continue
                accepted = handle_message(
                    app,
                    raw,
                    ws,
                    ws in app[INPUTS],
                    lambda target: may_resume(request, target),
                )
            except (ValueError, TypeError, KeyError) as e:
                bad += 1
                if bad == 1 or bad % 100 == 0:
                    log.warning("ignored bad message (%d so far): %s", bad, e)
                continue
            if not accepted and not told_busy:
                told_busy = True  # once per page; the `control` field in status keeps it current
                who = "the AI tools have" if app[ARMS].motion_active else "another page has"
                why = f"{who} control" if app[MOTION_ALLOWED]() else NO_MOTION
                await ws.send_json({"type": "error", "message": why})
            elif accepted:
                told_busy = False
    finally:
        sender.cancel()
        stops.cancel()
        app[CLIENTS].discard(ws)
        app[STOP_HELD].pop(ws, None)
        app[PAGES].pop(ws, None)
        app[NAMES].pop(ws, None)
        app[LINKS].pop(ws, None)
        app[SCREENS].pop(ws, None)
        app[WATCHERS].pop(ws, None)
        app[VIEWS].pop(ws, None)
        if is_input:
            app[ARM_PAGES].pop(ws, None)
            app[INPUTS].discard(ws)
            _release_control(app, ws)  # dead-man: the driver's connection is gone → freeze
    return ws


async def close_sockets(sockets) -> None:
    """Close these WebSockets now, all together, waiting at most CLOSE_WAIT_S for the pages to
    answer: a stopping server would otherwise wait for every open page (quick job 44). The pages
    were told first (`brain_off`) and reconnect by themselves once the brain is back."""
    closing = [
        asyncio.ensure_future(ws.close(code=WSCloseCode.GOING_AWAY, message=b"lab-os is off"))
        for ws in list(sockets)
        if not ws.closed
    ]
    if closing:
        await asyncio.wait(closing, timeout=CLOSE_WAIT_S)


def brain_off_message(by: str = "", restart: bool = False) -> dict:
    """{"type": "brain_off"}: lab-os is off (or restarting); `by` is the device that asked."""
    msg = {"type": "brain_off", "from": by, "time_ms": round(time.time() * 1000)}
    if restart:
        msg["restart"] = True
    return msg


async def _close_pages(app: web.Application) -> None:
    if not app[OFF_TOLD]["told"]:  # Ctrl+C: the pages say "lab-os is off", not "not reachable"
        app[OFF_TOLD]["told"] = True
        app[OUTBOX].put_nowait(brain_off_message())
        await asyncio.sleep(OFF_TELL_S)
    await close_sockets(app[CLIENTS])


async def _broadcaster(app: web.Application) -> None:
    """Puts each driver command as it happens + status at 10 Hz into every page's queue; each
    page's own sender sends them (quick job 454: before, one slow page held up every page)."""
    period = 1 / STATUS_HZ
    next_status = time.monotonic()
    while True:
        try:
            msg = await asyncio.wait_for(
                app[OUTBOX].get(), timeout=max(0.0, next_status - time.monotonic())
            )
        except TimeoutError:
            next_status = time.monotonic() + period
            try:
                msg = app[ARMS].status() | {"speeds": app[SPEED_DESK].arms()}
            except Exception:  # a failing arm read must not end status for every page
                log.exception("status failed")
                continue
        if not app[CLIENTS]:
            continue
        text = json.dumps(msg)
        driver = app[CONTROL].get("ws")
        for ws, queue in list(app[PAGES].items()):
            if ws.closed or not queue.wanted(msg["type"]):
                continue
            if msg["type"] == "status":  # each page learns whether it is the one driving
                if app[ARMS].motion_active:
                    control = "ai"
                else:
                    control = "free" if driver is None else "you" if driver is ws else "other"
                # quick job 76: who drives (its device name), and may this page drive at all
                who = app[NAMES].get(driver, "") if control == "other" else ""
                mine = {"control": control, "driver": who, "may_drive": ws in app[INPUTS]}
                mine["motion_allowed"] = app[MOTION_ALLOWED]()
                # a screen can have only some of the arms (issue #777)
                names = [c["name"] for c in msg["choices"]]
                mine["may_drive_arms"] = [n for n in names if _drives_arm(app, ws, n)]
                if ws in app[WATCHERS]:  # view-only as another computer: its address
                    mine["address"] = app[WATCHERS][ws]
                queue.put(msg, json.dumps(msg | mine))
            else:
                queue.put(msg, text)


async def _background(app: web.Application):
    tasks = [asyncio.create_task(_broadcaster(app))]

    def start(loop: TeleopLoop) -> None:  # each arm's arm_* messages: pages tell them by `device`
        loop.on_command = app[OUTBOX].put_nowait
        tasks.append(asyncio.create_task(loop.run()))

    for loop in app[ARMS]:
        start(loop)
    app[ARMS].on_open.append(start)  # an arm that opens later
    yield
    for t in tasks:
        t.cancel()
    if app[RECORDER]:
        app[RECORDER].close()


@web.middleware
async def _no_links_once_off(request: web.Request, handler):
    """After "lab-os is off" (brain_off), refuse every new WebSocket (issue #589). A page reloads
    when a link opens (/web/off.js `backOn`): a link that opened in the half second before the
    brain stopped reloaded the page, and its "lab-os is off" was gone. A new brain accepts them."""
    if request.app[OFF_TOLD]["told"] and request.headers.get("Upgrade", "").lower() == "websocket":
        raise web.HTTPServiceUnavailable(text="lab-os is off")
    return await handler(request)


@web.middleware
async def _screen_of(request: web.Request, handler):
    """Every request of a page carries its screen, for `lab_os.permissions` (issue #777)."""
    token = SCREEN.set(None if is_local(request) else request.remote or "")
    try:
        return await handler(request)
    finally:
        SCREEN.reset(token)


async def api_ai_answer(request: web.Request) -> web.Response:
    """{"allow": true | false}: Allow or Don't Allow of a question of an AI (issue #777). Only from
    a screen that may drive that robot."""
    body = await json_object(request)
    if not isinstance(body.get("allow"), bool):
        raise web.HTTPBadRequest(text='send {"allow": true or false}')
    address = None if is_local(request) else request.remote or ""
    why = PERMISSIONS.answer(int(request.match_info["id"]), body["allow"], address)
    return web.json_response({"ok": not why, "message": why}, status=409 if why else 200)


def create_app(
    arms: Arms | TeleopLoop,
    recorder: Recorder | None = None,
    accept_input: bool = True,
    root_page: bool = True,
    local_control_only: bool = False,
    drive_from: Iterable[str] | Mapping[str, str | Iterable[str]] = (),
    plugins: list | None = None,
    motion_allowed: Callable[[], bool] = lambda: True,
) -> web.Application:
    """The teleop server. `arms`: every open arm (one loop alone: one arm).
    `root_page=False` leaves `/` free (the brain serves the hub there).
    `local_control_only`: only pages on this computer (and on the screens in `drive_from`:
    addresses, or address → "all" or its robots) may drive (see the module docstring).
    `plugins`: the robot plug-ins that are on (default:
    devices.yaml's; issue #477). `motion_allowed`: does the venue permit motion now?"""
    app = web.Application(middlewares=[_no_links_once_off, _screen_of])
    app[ARMS] = arms = Arms.of(arms)
    app[OPEN_ARM] = _not_open
    app[CHOOSING] = asyncio.Lock()
    app[RECORDER] = recorder
    app[ACCEPT_INPUT] = accept_input
    app[CLIENTS] = set()
    app[PAGES] = {}
    app[INPUTS] = set()
    app[STOP_HELD] = {}
    app[ANSWERS] = set()
    app[OUTBOX] = asyncio.Queue()
    app[CONTROL] = {"ws": None}
    app[NAMES] = {}
    app[LINKS] = {}
    app[WATCHERS] = {}
    app[SHUTDOWN] = asyncio.Event()
    app[OFF_TOLD] = {"told": False}
    app[LOCAL_CONTROL_ONLY] = {"on": local_control_only}
    app[MOTION_ALLOWED] = motion_allowed
    app[ARM_PAGES] = {}
    app[ROBOT_PAGES] = {}
    app[VIEWS] = {}
    app[DRIVE_FROM] = DriveFrom(drive_from)
    app[SCREENS] = {}
    app[DRIVE_LOST] = {}
    app[ROBOT_PLUGINS] = list(robot_plugins.active() if plugins is None else plugins)
    app[STOP_DESK] = StopDesk(app, arms)
    PERMISSIONS.new_brain(app[DRIVE_FROM], motion_allowed, app[STOP_DESK].tell)
    app[SPEED_DESK] = SpeedDesk(arms, robot_may_drive)
    app[SPEED_DESK].add_routes(app)
    app.router.add_post(r"/api/ai-questions/{id:\d+}", api_ai_answer)
    if root_page:
        app.router.add_get("/", index)
    app.router.add_get(ARM_CONTROL_PAGE, index)
    app.router.add_get("/teleop", old_arm_control_address)
    app.router.add_get("/monitor", monitor_list)
    app.router.add_get("/monitor/{kind}", monitor)
    app.router.add_get("/webcam", webcam)
    app.router.add_get("/theme.json", theme)
    app.router.add_get("/ws", websocket)
    app.router.add_get("/plugins.js", plugins_js)
    app.router.add_get("/static/arm/kinds.js", kinds_js)  # before /static: made from the plug-ins
    app.router.add_static("/static", WEB_DIR)
    for p in robot_plugins.discover().values():  # each plug-in's scripts and models (its 3D model)
        if p.web is not None and p.web.is_dir():
            app.router.add_static(f"/plugins/{p.name}", p.web)
    app.router.add_static("/web", SHARED_WEB_DIR)
    app.router.add_static("/models", MODELS_DIR)
    app.cleanup_ctx.append(_background)
    app.on_shutdown.append(_close_pages)
    app.on_response_prepare.append(_no_stale_files)
    return app
