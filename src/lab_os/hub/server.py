"""The brain's web server (`lab-os serve`): the hub page, with the teleop pages inside it.

GET /                    the hub (docs/design/DESIGN.md): start screen, status strip, modules,
                         assistant, panels. The plain hub is in docs/archive/plain-hub-2026-11-25/
GET /design              goes to / (the address of the designed hub before quick job 131)
GET /ai                  AI Control: the arm and every robot-tool call, live (a module page)
GET /xr                  the hub in VR/AR for the Quest (watch-only)
GET /remote              the phone's remote (quick job 124): talk or type to the assistant; a
                         phone opening / gets it (`?hub=1`: the whole hub)
GET /lab-os-ca.crt       the place's certificate authority, for a phone to trust the https hub
GET /api/remote          {"https_port"}: where the hub is over https (0 = not)
GET /api/screen-lock     the screen lock of the device that asks (issue #782), or null
/api/command-center/...  only on the brain's own computer; with a PIN set, only after the unlock
                         (hub/center_lock.py, issue #785)
GET /api/activity        the newest 20 activity events, for any computer, no addresses (job 173)
GET /plugins.js          the robot plug-ins that are on, for the pages (teleop server; issue #477)
GET /api/shutdown        may this page shut lab-os down, and what to warn about first
POST /api/shutdown       {"from": device}: stop any move, tell every page, stop the brain as Ctrl+C
POST /api/restart        {"from": device}: the same, then the brain starts again with the same
                         options (Settings' "Restart Now", for settings that apply on a restart)
                         does (lets go of the arm). Brain's computer only
GET /api/quest-view      what the Quest sees (scrcpy, quick job 36): installed, running, headsets
POST /api/quest-view/start  {"headset"?}: open its view in a window here (the brain's computer)
POST /api/quest-view/stop   close that window
POST /api/quest-view/wifi   switch the headsets on USB to adb over Wi-Fi (issue #459): lines, ready
POST /api/window-state   {"url", "state": "fullscreen" | "normal"}: a window of lab-os's own browser
                         full screen or back to a window (quick job 74). Brain's computer only
GET /settings            the settings page (also opened from the hub's gear)
GET /hub/...             the hub's own files (src/lab_os/hub/web/)
GET /api/status          venue, internet, AI, assistant state, the brain's clock, what's in use
GET /api/project         the Current Project panel (docs/plan/current-focus.md → Steps)
GET /api/commits?days=N  commits per day for the last N days, and the latest few commits
GET /api/arm             the arm now: name, joints (degrees), held still, who has control
GET /api/pose-view.png   the AI's pose_view picture of the arm now (side + top, grid in cm)
GET /api/devices         the place's devices (devices.yaml): kind, off limits, linked to the brain
GET /api/ai-calls?after=T  the robot tools' calls (after time T), the MCP address, motion allowed,
                         the program sessions
GET /api/ai-pictures/{name}  a move's before or after picture from the AI tool log (issue #566)
POST /api/ai-programs/end    {"session": "main"}: forget a program session (AI Control's Forget)
GET /api/ai-task         AI Control's Task panel (issue #567): on or off, the limits, the setups
                         and robots to choose from, the task now or the last one
POST /api/ai-task/start  {"task", "model", "robot", "continue"}: the brain runs the AI's loop for
                         the task (this computer and drive_from only); Stop AI, Stop All or its
                         robot's STOP end it; "continue" true: a reply to its last task (#694)
GET /api/ai-task/finished  its Finished Tasks list: each task's model, result, time and cost (#707)
GET /api/ai-memory?robot=N  AI Control's Memory list (issue #569): the robot's notes and programs
POST /api/ai-memory/delete  {"robot", "id"}: delete one (this computer and drive_from only)
GET /api/settings        the settings (src/lab_os/settings.py) and their values
POST /api/settings       {"key": "theme:clock", "value": "12h"}: change one (here only)
POST /api/settings/reset {"keys": ["theme:clock", ...]}: back to their defaults (here only)
POST /api/venue          {"to": "visitors" | "normal"}: visitor mode on or off (Settings; here only)
GET /api/hub             the place's name (the title), the module buttons (hub.modules that have
                         a page) and the reset time
GET /api/greeting        "Good evening." + one line of real news, else the persona's line
GET /api/personas        the persona chooser (quick job 151): every persona, its picture, its
                         greeting, and which one is active
GET /api/personas/{id}/preview  that persona's greeting in its own voice (a WAV; kept once spoken)
POST /api/chat/start     start a fresh conversation with the greeting (the start press); joins
                         the start that runs when another screen shows the hub (issue #443)
GET /api/chat            the conversation so far and the chat's status
POST /api/chat           {"text": "..."} → one turn, streamed as JSON lines (docs/dev/protocol.md)
POST /api/chat/clear     put the conversation aside (the hub's reset; kept chat_keep_minutes);
                         {"window": id}: not while another screen shows the hub (issue #498)
POST /api/chat/restore   bring back the conversation put aside
GET /ws/voice            voice: the page's microphone in, spoken answers out (hub/voice.py)
GET /ws/live             the live mode (hub/live.py, issue #756): one open call with a live service
GET /api/voice/timings   the last voice turns' timing: where the time went, step by step
GET /ws/hub-device       one hub page of a device (?device=desk): the brain's list of devices,
                         "open on…" and the device's settings (hub/hub_devices.py)
GET /api/hub-devices     the devices with the hub open now, their windows, what each shows
POST /api/hub-devices/open   {"module", "device", "window"?}: open a module on another device
POST /api/hub-devices/close  {"device", "window"}: close the module on that screen
POST /api/hub-devices/start  {"windows"?}: start every start screen, or those (quick job 139)
POST /api/hub-devices/idle   {"windows"}: those back on their start screen (quick job 168)
POST /api/room/setup     open each page of the room's layout on its device (room.yaml, quick job 71)
GET /simulation          the Simulation page, only in the test mode (issue #564): its endpoints are
                         in hub/simulation_page.py
GET/POST /api/hub-devices/{name}/settings   a device's own settings ("This device")
POST /api/hub-devices/{name}/rename         another device name for a device (quick job 132)
GET /api/spend           this month's AI spend and budget (hidden on a public venue)
GET /api/arm-cameras     the arm's cameras (stand, wrist) for the teleop page's pictures
GET /api/cameras         every camera plugged in now (the live device list), one per USB socket,
                         and each robot plug-in's (the Raspbot's while it is connected)
GET /api/live-devices    the live device list: every device seen here, connected or not
                         (hub/live_devices.py)
POST /api/live-devices/remove  {"id"}: take a device off that list
GET /api/camera-feed/{name}   that camera's newest picture (JPEG); opened while asked for, closed
                         5 s after (lab_os/camera_feed.py); ?board=1: the tic-tac-toe board on it
Everything else is the teleop server's: /arm-control (and /teleop, its old address), /monitor, /ws,
/static, /web, /models, /theme.json.
The robot tools for AI tools run as an MCP server on their own port (lab_os.tools.mcp_server).
The endpoints of each part are in their own module (issue #590): shutdown_api,
ai_control_api, settings_api, quest_view_api, cameras_api, live_devices_api, chat_api and
hub_devices_api; the shared state (the Brain, the app keys) is in app_state. Each robot kind is a
plug-in (lab_os.plugins, issue #477): its pages and endpoints come from its own folder (the
Raspbot's /raspbot, /monitor/raspbot, /ws/raspbot; the SO-101's /training and /api/green, ...).
"""

import asyncio
import contextlib
import logging
import math
import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

from aiohttp import web

from lab_os import (
    REPO_ROOT,
    camera_feed,
    config,
)
from lab_os import devices as devices_on_usb
from lab_os import plugins as robot_plugins
from lab_os.activity import ACTIVITY, Activity, note
from lab_os.ai.assistant import ASSISTANT_STATES, Assistant  # noqa: F401 (used by tests)
from lab_os.ai.chat import Conversation
from lab_os.ai.history import ChatStore
from lab_os.ai.spend import SpendLog
from lab_os.ai.task_loop import TaskLoop
from lab_os.ai.tools import ChatTools
from lab_os.ai.voices import VoiceSetup, load_voices
from lab_os.asker import DRIVE_TAKEN
from lab_os.devices import load_registry
from lab_os.downloads import Download
from lab_os.downloads import start as start_downloads
from lab_os.hub import (
    ai_control_api,
    cameras_api,
    center_lock,
    chat_api,
    command_center,
    diagnostics,
    hub_devices_api,
    launch,
    live,
    live_devices_api,
    quest_view_api,
    settings_api,
    shutdown_api,
    simulation_page,
    tls,
    wake_clips,
)
from lab_os.hub.app_state import (
    ADB_REVERSE,
    AI_TASK,
    BRAIN,
    FEEDS,
    FIND_ARM,
    HTTPS_PORT,
    LIVE,
    LIVE_SCAN,
    MCP,
    PROGRAMS,
    QUEST_VIEW,
    QUEST_WIFI,
    RESTART,
    ROBOT_PLUGINS,
    ROBOT_TOOLS,
    TOOLS,
    TOOLS_LEFT,
    TOOLS_PROJECT,
    WAVES,
    Brain,
)
from lab_os.hub.arm_desk import Actions, ArmDesk
from lab_os.hub.cameras_api import _camera_feeds_task
from lab_os.hub.chat_api import _opening
from lab_os.hub.commits import commits_per_day, recent_commits
from lab_os.hub.hub_devices import (
    HUB_DEVICES,
    DeviceSettings,
    HubDevices,
    Screen,
    on_this_computer,
    screen_of,
)
from lab_os.hub.internet import InternetCheck
from lab_os.hub.live_devices import (
    LiveDevices,
    SeenStore,
)
from lab_os.hub.live_devices_api import _card_reader_task, _live_devices_task, look_at_devices
from lab_os.hub.project import FOCUS_FILE, project_summary
from lab_os.hub.quest_view_api import _quest_view_task
from lab_os.hub.room import RoomDesk
from lab_os.hub.screens import ScreensDesk
from lab_os.hub.settings_api import _facts, _visitors, switch_venue, visitors_wave
from lab_os.hub.shutdown_api import _close_hub_pages, _tell_off_on_stop
from lab_os.hub.system_tools import add_system_tools
from lab_os.hub.task_desk import TaskDesk
from lab_os.hub.visitors import VisitorDesk
from lab_os.hub.voice import VoiceDesk
from lab_os.new_arm import StartArm
from lab_os.permissions import PERMISSIONS
from lab_os.personas import Persona, current_persona
from lab_os.plugins import Parts, RobotPlugin
from lab_os.plugins.base import devices_of
from lab_os.quest_view import (
    AdbReverse,
    QuestView,
)
from lab_os.quest_view import wifi_results as quest_wifi_results
from lab_os.speeds import LIMITS
from lab_os.stops import MARKS
from lab_os.teleop.loop import TeleopLoop
from lab_os.teleop.recording import Recorder
from lab_os.teleop.server import (
    CONTROL,
    LOOP,
    MOTION_ALLOWED,
    SPEED_DESK,
    STOP_DESK,
    create_app,
    driven_from,
    is_local,
    only_listed_drive,
)
from lab_os.theme import load_theme
from lab_os.tools.calllog import CallLog
from lab_os.tools.mcp_server import McpHttp, add_lab_status, create_mcp_server
from lab_os.tools.program import ProgramSessions
from lab_os.tools.project import ProjectTools
from lab_os.tools.robot import Refused, RobotTools
from lab_os.venues import Venue, visitors_venue_name

HUB_WEB_DIR = Path(__file__).parent / "web"
OLD_ADDRESSES = {"/teleop": "/arm-control"}  # a page's address from before
HUB_PAGE = "design.html"  # the hub at / (the plain hub is archived: quick job 131)

# Every shared module the hub knows: id → (button title, page). The theme's hub.modules picks
# which ones get a button and in what order; ids without a page get no button (only claim what's
# real). The robot plug-ins that are on add their own pages (`modules`, issue #477).
MODULES = {
    "teleop": ("Arm Control", "/arm-control"),
    "monitor": ("Monitor", "/monitor"),  # the list of the Monitor pages (quick job 147)
    "ai": ("AI Control", "/ai"),  # what an AI tool is doing with the arm, live
    "cameras": ("Cameras", "/cameras"),  # every camera's picture (quick job 93)
    "system-map": ("System Map", "/system-map"),
    # issue #556: every page in All Pages may be a button, except the hub itself, Settings and All
    # Pages (their buttons are next to ⚙) and the VR Hub (it opens only in a headset)
    "webcam": ("Webcam Control", "/webcam"),
    "diagnostics": ("Diagnostics", "/diagnostics"),  # quick job 135: every device, or ?show=
    "command": ("Command Center", "/command-center"),  # quick job 134: the brain's own computer
    "wake-word": ("Wake Word", "/wake-word"),
    "remote": ("Phone Remote", "/remote"),
}

# The panels beside the hub's core (issue #556): id (the panel's data-detail) → title. The theme's
# hub.panels.left and .right pick them and their order (⚙ → Panels Beside the Core); a new panel is
# one more entry here and its markup in design.html.
PANELS = {
    "project": "Current Project",
    "spend": "AI Spend",
    "commits": "Commits",
    "devices": "Devices",
}

# Every shared page the brain serves: (address, name, one line). All Pages (`/pages`, a button in
# the hub's strip next to ⚙; quick jobs 67 and 82) lists them and the pages of the robot plug-ins
# that are on (`pages_now`), so each opens from the hub in two taps; a test checks that no page is
# missing. In the hub, each opens as a module (its DEVICE_VIEWS entry, quick job 133); "Open on…"
# moves it to a window of its own.
PAGES = (
    ("/", "The Hub", "The main address: the start screen, the assistant and the modules."),
    ("/arm-control", "Arm Control", "Drive the arm with the Quest or the keyboard."),
    ("/monitor", "Monitor", "A card for each kind of robot; a tap opens its page."),
    ("/ai", "AI Control", "What an AI tool does with the arm, live."),
    (
        "/webcam",
        "Webcam Control",
        "Your bare hand in front of the webcam drives the arm (preview).",
    ),
    (
        "/cameras",
        "Cameras",
        "Every camera's live picture, with a switch for each (kept per device).",
    ),
    (
        "/wake-word",
        "Wake Word",
        "Teach the wake word your voice: say it in many tones, then Train (this computer only).",
    ),
    ("/xr", "VR Hub", "The hub in the headset (opens only in a VR browser)."),
    (
        "/remote",
        "Phone Remote",
        "Talk or type to the assistant and name a screen; a phone opening the hub gets it.",
    ),
    (
        "/command-center",
        "Command Center",
        "Every device and screen in one workspace: see, arrange and control them (the brain only).",
    ),
    (
        "/diagnostics",
        "Diagnostics",
        "Every device's health: the arms' motors, the cameras' picture rate, a robot's power.",
    ),
    ("/system-map", "System Map", "The brain and its live devices and screens in 3D."),
    ("/settings", "Settings", "⚙ on the hub."),
    ("/pages", "All Pages", "This list: the button next to ⚙ on the hub."),
)


def pages_now(plugins: list[RobotPlugin] | None = None) -> tuple:
    """PAGES, with the pages of the robot plug-ins that are on (after Monitor; issue #477), and
    the Simulation page while the brain runs in the test mode (issue #564)."""
    own = tuple((pg.path, pg.title, pg.line) for pg in robot_plugins.pages(plugins or ()))
    at = next(i for i, page in enumerate(PAGES) if page[0] == "/monitor") + 1
    out = (*PAGES[:at], *own, *PAGES[at:])
    return (*out, simulation_page.PAGE) if config.simulating() else out


def modules(plugins: list[RobotPlugin] | None = None) -> dict[str, tuple[str, str]]:
    """MODULES, with the pages of the robot plug-ins that are on (issue #477)."""
    return MODULES | {pg.id: (pg.title, pg.path) for pg in robot_plugins.pages(plugins or ())}


def device_views(plugins: list[RobotPlugin] | None = None) -> dict[str, tuple[str, str]]:
    """DEVICE_VIEWS, with the pages of the robot plug-ins that are on (issue #477)."""
    return modules(plugins) | DEVICE_VIEWS


# Every view that "Open on…" and the room's layout can show on a device (the builder, 2026-11-21:
# "all the pages should be able to open on a device"): id → (title, its page's address, or "" for a
# view of the designed hub itself: a details page, the system diagram, the conversation)
DEVICE_VIEWS = {
    **{mid: (title, page) for mid, (title, page) in MODULES.items()},
    "settings": ("Settings", "/settings"),
    "pages": ("All Pages", "/pages"),
    "project": ("Current Project", ""),
    "spend": ("AI Spend", ""),
    "commits": ("Commits", ""),
    "devices": ("Devices", ""),
    "system": ("System Diagram", ""),
    "chat": ("The Conversation", ""),
    # quick job 133: every page in All Pages opens as a module of the hub (more in MODULES)
    "xr": ("VR Hub", "/xr"),  # only on a headset's browser
}

DEFAULT_RESET_AFTER_S = 1800.0
MAX_COMMIT_DAYS = 90
AI_CHECK_EVERY_S = (60.0, 20.0)  # while connected / while not
OLD_PICTURES_EVERY_S = 60.0
# quick job 73: started on the fake arm with no --arm, the brain looks this often for an SO-101
# plugged in since, and takes it once the fake arm has been still this long
NEW_ARM_EVERY_S = 2.0
NEW_ARM_QUIET_S = 5.0
ADB_EVERY_S = 3.0  # quick job 73: how often the brain looks for a newly connected Quest

log = logging.getLogger(__name__)


def _icon(view: str, plugins: list[RobotPlugin] | None) -> dict:
    """{"icon": ...} for a robot plug-in's page (its icon on every page), else {}."""
    page = next((pg for pg in robot_plugins.pages(plugins or ()) if pg.id == view), None)
    return {"icon": page.icon} if page else {}


def hub_modules(theme: dict, plugins: list[RobotPlugin] | None = None) -> list[dict]:
    """The buttons, in hub.modules order. Unknown ids (and the pages of robot plug-ins that are
    off) are skipped (and logged)."""
    known = modules(plugins)
    out = []
    for mid in (theme.get("hub") or {}).get("modules") or []:
        if mid in known:
            title, page = known[mid]
            out.append({"id": mid, "title": title, "page": page} | _icon(mid, plugins))
        else:
            log.info("hub.modules: %r has no page yet, so no button", mid)
    return out


def reset_after_s(theme: dict, venue: Venue) -> float:
    """The venue's value wins, then the theme's hub.reset_after_s, then 30 minutes."""
    if venue.reset_after_s:
        return venue.reset_after_s
    return float((theme.get("hub") or {}).get("reset_after_s") or DEFAULT_RESET_AFTER_S)


def in_use(app: web.Application) -> list[str]:
    """What's in use right now; the hub never goes back to the start screen while this isn't
    empty: teleop has the arm, the AI tools are moving it, an answer streams, a voice turn runs
    (from the press until the last spoken word), the live mode is on."""
    used = []
    if app[CONTROL].get("ws") is not None:
        used.append("teleop")
    if app[LOOP].motion_active:
        used.append("ai")
    if app[BRAIN].chat.busy:
        used.append("chat")
    if app[BRAIN].voice.active():
        used.append("voice")
    if app[live.LIVE_MODE].on:
        used.append("live")
    return used


async def _file(request: web.Request, name: str, **headers: str) -> web.FileResponse:
    return web.FileResponse(HUB_WEB_DIR / name, headers=headers or None)


def _headset_start(request: web.Request) -> bool:
    """A Quest opening the hub gets the start page first (Enter VR, Enter AR, or the hub in the
    browser: the builder, 2026-11-21). `?flat=1` is the hub in the browser, chosen there."""
    return "OculusBrowser" in request.headers.get("User-Agent", "") and "flat" not in request.query


def _phone(request: web.Request) -> bool:
    """A phone opening the hub gets the remote (quick job 124: a phone screen is best as a
    remote). An iPhone, or Android with "Mobile" (a tablet has none); `?hub=1`: the whole hub."""
    agent = request.headers.get("User-Agent", "")
    phone = "iPhone" in agent or ("Android" in agent and "Mobile" in agent)
    return phone and "OculusBrowser" not in agent and "hub" not in request.query


async def hub_page(request: web.Request) -> web.FileResponse:
    if _headset_start(request):
        return await _file(request, "xr.html")
    if _phone(request):
        return await _file(request, "remote.html")
    return await _file(request, HUB_PAGE)


def _root(request: web.Request) -> str:
    """The kind of page that "/" is for this request, as `hub_page` gives it."""
    return "xr" if _headset_start(request) else "remote" if _phone(request) else "hub"


def _sent_back(request: web.Request, path: str) -> str:
    """The address of the activity that this device is locked to, when `path` is another page
    (issue #782); "" when it may have the page."""
    if on_this_computer(request):
        return ""
    agent = request.headers.get("User-Agent", "")
    # what makes "/" the hub there, not the start page of VR or the Phone Remote
    query = "?flat=1" if "OculusBrowser" in agent else "?hub=1" if "Mobile" in agent else ""
    path = OLD_ADDRESSES.get(path, path)
    return request.app[HUB_DEVICES].sent_back(path, request.remote or "", _root(request), query)


@web.middleware
async def _stay_on_activity(request: web.Request, handler):
    """Another page's address, typed on a locked device: back to its activity (issue #782)."""
    pages = {p for p, _, _ in pages_now(request.app[ROBOT_PLUGINS])} | set(OLD_ADDRESSES)
    if request.method == "GET" and request.path in pages:
        to = _sent_back(request, request.path)
        if to:
            log.info("screen lock: %s asked for %s: back to %s", request.remote, request.path, to)
            raise web.HTTPFound(to)
    return await handler(request)


async def api_screen_lock(request: web.Request) -> web.Response:
    """The screen lock of the device that asks (issue #782), for a page with no link to the
    brain's device list: {"lock": null, or {"mode", "id", "title"}, "back": the address to go to
    when `?path=` is not its activity (a page from the browser's own copy), else ""}."""
    hub = request.app[HUB_DEVICES]
    lock = None if on_this_computer(request) else hub.lock_at(screen_of(request))
    path = request.query.get("path", "")
    view = hub.page_ids().get(path, "")
    here = lock and any(a.view == view for a in lock.shown)
    title = lock and (hub.activity_title(view) if here else hub.locked_to(lock))
    return web.json_response(
        {
            "lock": {"mode": lock.mode, "id": view, "title": title} if lock else None,
            "back": _sent_back(request, path) if lock and path else "",
        }
    )


async def web_manifest(request: web.Request) -> web.Response:
    """The hub as an app (the builder, 2026-11-21): the Quest's browser (and Chrome) can install
    it with its own icon, so nobody types the address in the headset. It opens the hub (in a
    Quest: the start page). The theme's colours."""
    colors = load_theme().get("colors") or {}
    bg = colors.get("background", "#05080b")
    body = {
        "name": "Lab hub",
        "short_name": "Lab hub",
        "description": "The lab's hub: VR, AR, arm control and the assistant.",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": bg,
        "theme_color": bg,
        "icons": [
            {"src": f"/hub/media/icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png"}
            for n in (192, 512)
        ],
    }
    return web.json_response(body, content_type="application/manifest+json")


async def design_page(request: web.Request) -> web.Response:
    """The old address of the designed hub: go to / with the same query (?device=…)."""
    raise web.HTTPFound(request.rel_url.with_path("/").with_query(request.query))


async def ai_page(request: web.Request) -> web.FileResponse:
    return await _file(request, "ai.html")


async def settings_page(request: web.Request) -> web.FileResponse:
    return await _file(request, "settings.html")


async def pages_page(request: web.Request) -> web.FileResponse:
    return await _file(request, "pages.html")


async def system_map_page(request: web.Request) -> web.FileResponse:
    return await _file(request, "system-map.html")


async def diagnostics_page(request: web.Request) -> web.FileResponse:
    return await _file(request, "diagnostics.html")


async def api_diagnostics(request: web.Request) -> web.Response:
    """Every device with its diagnostics panel (quick job 135). Only reads."""
    keys = {
        "loop": LOOP,
        "plugins": ROBOT_PLUGINS,
        "hub_devices": HUB_DEVICES,
        "feeds": FEEDS,
        "live": LIVE,
    }
    return web.json_response({"devices": diagnostics.collect(request.app, keys)})


async def command_center_page(request: web.Request) -> web.StreamResponse:
    """The Command Center (quick job 134): only on the brain's own computer for now. Locked
    (issue #785): the unlock view, at the same address."""
    if not on_this_computer(request):
        return web.Response(
            text=OTHER_COMPUTER.format(address=request.host), content_type="text/html", status=403
        )
    page = "command-center-unlock" if center_lock.is_locked(request) else "command-center"
    # the browser's own copy could be the other one of the two
    return await _file(request, f"{page}.html", **{"Cache-Control": "no-store"})


OTHER_COMPUTER = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Command Center</title>
<link rel="stylesheet" href="/web/design/kit.css"></head><body><div class="page">
<header class="bar"><div class="title"><span>Command Center</span></div></header>
<main><p class="hint">The Command
Center opens only on the brain's own computer. Open http://localhost:8080/command-center there.
</p></main></div><script type="module" src="/web/design/kit.js"></script></body></html>"""


async def xr_page(request: web.Request) -> web.FileResponse:
    return await _file(request, "xr.html")


async def remote_page(request: web.Request) -> web.FileResponse:
    return await _file(request, "remote.html")


async def ca_certificate(request: web.Request) -> web.FileResponse:
    """The place's certificate authority (no key): an iPhone installs it as a profile, then
    trusts it, so the https hub and its WebSockets work (lab_os.hub.tls)."""
    path = await asyncio.to_thread(tls.authority_file)
    return web.FileResponse(path, headers={"Content-Type": "application/x-x509-ca-cert"})


async def api_remote(request: web.Request) -> web.Response:
    return web.json_response({"https_port": request.app.get(HTTPS_PORT, 0)})


async def cameras_page(request: web.Request) -> web.FileResponse:
    return await _file(request, "cameras.html")


async def wake_word_page(request: web.Request) -> web.FileResponse:
    return await _file(request, "wake-word.html")


async def api_window_state(request: web.Request) -> web.Response:
    """Full screen without a press, for lab-os's own browser windows on the brain's computer: a page
    sent to another monitor, and the hub that sent it (quick job 74); with "bounds", the page sent
    to another monitor moves there first (quick job 138). Elsewhere `ok` is false with
    the reason, and the page asks for a press as before."""
    if not is_local(request):
        return web.json_response({"ok": False, "why": "Only on the brain's computer."})
    try:
        body = await request.json()
        url, state = str(body["url"]), str(body.get("state", "fullscreen"))
        bounds = body.get("bounds")  # another monitor (quick job 138)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise web.HTTPBadRequest(text='Send {"url": the page\'s address, "state"}.') from None
    why = await launch.set_window_state(url, state, bounds=bounds)
    if why:
        log.info("window state %s for %s: %s", state, url, why)
    return web.json_response({"ok": not why, "why": why})


async def api_status(request: web.Request) -> web.Response:
    app = request.app
    brain = app[BRAIN]
    loop: TeleopLoop = app[LOOP]
    return web.json_response(
        {
            "venue": brain.venue.name,
            # the hub hides the venue while it is the one the brain started with (quick job 154)
            "venue_default": brain.venue.name == brain.started_in,
            "visitors": _visitors(brain.venue),  # visitor mode: the cards (quick job 35)
            "persona": brain.persona().public(),
            "internet": brain.internet.online if brain.internet else None,  # None = not known
            "ai": brain.chat.status(),
            "voice": brain.voice.status(),
            "live": app[live.LIVE_MODE].status(),  # the live mode (issue #756)
            "assistant": {  # device: the screen that has the conversation (quick job 58)
                "state": brain.assistant.state,
                "loudness": brain.assistant.loudness,
                "device": brain.assistant.device,
            },
            "arm": {
                "name": loop.arm.name,
                "connected": loop.arm_connected,  # False: its USB was unplugged (quick job 27)
                "control": "ai"
                if loop.motion_active
                else "taken"
                if app[CONTROL].get("ws") is not None
                else "free",
            },
            # two arms at once (teleop only): the left controller's arm, or None
            "left_arm": None
            if loop.left is None
            else {"name": loop.left.arm.name, "connected": loop.left.arm_connected},
            "in_use": in_use(app),
            "simulated": config.simulating(),  # the test mode: the Status Strip says so (#563)
            "time_ms": int(time.time() * 1000),
        }
    )


def lab_status(app: web.Application) -> dict:
    """The lab in one report (quick job 16): only what the brain knows right now; nothing is
    guessed, and what isn't known is left out. For the hub's assistant ("give me a status report")
    and any AI tool (the `lab_status` MCP tool)."""
    brain, loop = app[BRAIN], app[LOOP]
    control = (
        "ai" if loop.motion_active else "teleop" if app[CONTROL].get("ws") is not None else "free"
    )
    arm = {
        "name": loop.arm.name,
        "connected": loop.arm_connected,
        "driven_by": control,
        "held_still": loop.frozen and not loop.stop_failed,
        "motion_allowed": brain.venue.motion_allowed,
    }
    warnings = []
    if not loop.arm_connected:
        warnings.append(
            f"{loop.arm.name} is disconnected ({loop.arm_problem}); the brain reconnects when "
            "it's back"
        )
    if loop.left:  # two arms at once: the left controller's arm, teleop only
        left = loop.left
        out_left = {"name": left.arm.name, "connected": left.arm_connected}
        out_left["held_still"] = left.frozen and not left.stop_failed
        arm["left_arm"] = out_left
        if not left.arm_connected:
            warnings.append(
                f"{left.arm.name} is disconnected ({left.arm_problem}); the brain reconnects "
                "when it's back"
            )
    for each in (loop, loop.left):
        if each and each.arm_connected and each.stop_failed:
            warnings.append(f"STOP not confirmed on {each.arm.name}: press STOP again")
    if loop.health:
        hottest = max(h["temp_c"] for h in loop.health.values())
        arm["hottest_servo_c"] = hottest
        if loop.servos_hot:
            warnings.append(f"servos warm ({hottest:.0f} °C): 1:1 Arm Control is slowed")
    voice = brain.voice.status()
    ai = brain.chat.status()
    out = {
        "venue": brain.venue.name,
        "arm": arm,
        "hub_open_on": [d["display_name"] or d["name"] for d in app[HUB_DEVICES].listing()],
        # the live device list (quick job 109): plugged in or on the network now
        "devices_connected": [d["name"] for d in app[LIVE].connected() if d["kind"] != "screen"],
        "voice": {
            "available": voice["available"],
            "service": voice.get("service"),
            "wake_word": voice["wake"]["available"],
        }
        | ({"why_not": voice["why"]} if voice.get("why") else {}),
        "ai": {"connected": ai["connected"], "setup": ai["setup"], "paused": ai["paused"]},
        "internet": brain.internet.online if brain.internet else None,
    }
    if not brain.venue.hides_spend:  # a public screen or visitors: not what's spent
        m = brain.chat.spend.month()
        out["ai_spend"] = {
            "month": m["month"],
            "spent_usd": round(m["spent_usd"], 2),
            "estimated": True,  # say "about" / "estimated" (quick job 41)
            "counts": "this computer's brain only, not other brains that use the same key",
        } | ({"budget_usd": m["budget_usd"]} if m["budget_usd"] is not None else {})
    nxt = app[TOOLS_PROJECT].project_status().get("next") if TOOLS_PROJECT in app else None
    if nxt:
        out["next_step"] = nxt
    for name in brain.venue.limits_off:
        warnings.append(f"safety limit switched off in this venue: {name}")
    if ai["paused"]:
        warnings.append("the AI chat is paused (the monthly budget)")
    if ai.get("problem"):
        warnings.append(f"AI: {ai['problem']}")
    if out["internet"] is False:
        warnings.append("no internet")
    if config.simulating():  # the test mode (issue #563): say it, so no one thinks it is real
        out["simulated"] = "the test mode: every robot and camera is simulated"
    out["warnings"] = warnings
    return out


def side_view_cm(kin, joints: dict[str, float]) -> list[dict] | None:
    """The arm seen from its side: each joint's distance forward from the base and height (cm),
    base first, the gripper's tip last. None when the arm has no joint-by-joint kinematics."""
    frames = getattr(kin, "frames", None)
    if frames is None:
        return None
    pan = math.radians(joints.get("shoulder_pan", 0.0))
    all_frames = frames(joints)
    # measured along the way the arm faces, from its pan axis (which isn't at the base's origin), so
    # the drawing stays the same shape when the arm turns; +pan turns toward -y (as in fk)
    ax, ay, _ = all_frames.get("shoulder_pan", ((0.0, 0.0, 0.0), None))[0]
    # the bottom of the base: above the table when the arm stands on a plate (quick job 28)
    points = [{"name": "base", "r": 0.0, "z": round(-getattr(kin, "table_z_m", 0.0) * 100, 1)}]
    for name, (p, _rot) in all_frames.items():
        if name == "gripper_frame_joint":
            continue  # the same point as "tip"
        forward = ax + (p[0] - ax) * math.cos(pan) - (p[1] - ay) * math.sin(pan)
        points.append({"name": name, "r": round(forward * 100, 1), "z": round(p[2] * 100, 1)})
    return points


async def api_pose_view(request: web.Request) -> web.Response:
    """The same picture the AI tool pose_view returns (no marks), for people to check it."""
    try:
        r = await request.app[TOOLS].pose_view()
    except Refused as e:
        return web.Response(status=404, text=str(e))
    except Exception as e:  # the arm stopped answering
        return web.Response(status=503, text=f"can't read the arm: {e}")
    return web.Response(
        body=r["image_png"], content_type="image/png", headers={"Cache-Control": "no-store"}
    )


async def api_arm(request: web.Request) -> web.Response:
    """The arm's joints for the hub's readouts (the driver rate-limits real reads)."""
    app = request.app
    loop: TeleopLoop = app[LOOP]
    out = {"name": loop.arm.name, "model": getattr(loop.arm, "model", "unknown")}
    if not loop.arm_connected:  # its USB was unplugged (quick job 27)
        return web.json_response(out | {"connected": False, "problem": loop.arm_problem})
    try:
        joints = {j: round(v, 1) for j, v in loop.arm.read_joints().items()}
        where = app[TOOLS].position()  # the gripper point (cm) where the arm has kinematics
    except Exception as e:  # the arm stopped answering: say so, don't fail the page
        return web.json_response(out | {"connected": False, "problem": str(e)})
    out |= {k: where[k] for k in ("gripper_point_cm", "gripper_open_pct") if k in where}
    side = side_view_cm(app[TOOLS].kin, joints)
    if side:
        out["side_cm"] = side
    control = (
        "ai" if loop.motion_active else "teleop" if app[CONTROL].get("ws") is not None else "free"
    )
    return web.json_response(
        out
        | {
            "connected": True,
            "joints": joints,
            "held": loop.frozen,
            "stopped": MARKS.stopped(loop.arm.name),  # a STOP is on (issue #750)
            # issue #623: this arm's STOP, or the left arm's (two arms), is not confirmed
            "stop_failed": loop.stop_failed or bool(loop.left and loop.left.stop_failed),
            "control": control,
        }
    )


async def api_devices(request: web.Request) -> web.Response:
    """The place's devices, from config only: whether one is switched on isn't known until the
    roll call (lab router). `linked` = the arm this brain drives. Off-limits ones are listed,
    never opened."""
    brain = request.app[BRAIN]
    arm = request.app[LOOP].arm.name
    try:
        devices = brain.project.list_devices()["devices"]
    except (config.ConfigError, OSError) as e:
        log.warning("devices: %s", e)
        devices = []
    for d in devices:
        d["linked"] = d["name"] == arm
    if not any(d["linked"] for d in devices):
        devices.append(
            {"name": arm, "kind": "arm", "off_limits": False, "linked": True, "notes": ""}
        )
    return web.json_response({"devices": devices, "arm": arm})


async def api_project(request: web.Request) -> web.Response:
    return web.json_response(project_summary(request.app[BRAIN].focus_file))


async def api_commits(request: web.Request) -> web.Response:
    try:
        days = int(request.query.get("days", 14))
    except ValueError:
        raise web.HTTPBadRequest(text="days must be a whole number") from None
    days = max(1, min(MAX_COMMIT_DAYS, days))
    repo = request.app[BRAIN].repo
    result = await asyncio.to_thread(commits_per_day, days, repo)
    return web.json_response(result | {"recent": await asyncio.to_thread(recent_commits, 8, repo)})


async def api_hub(request: web.Request) -> web.Response:
    theme = load_theme()  # re-read each time, like /theme.json: edit, then reload the page
    plugins = request.app[ROBOT_PLUGINS]
    try:
        title = config.load_place().name  # re-read: the settings page can rename the place
    except (config.ConfigError, OSError):
        title = request.app[BRAIN].place.name
    return web.json_response(
        {
            "title": title,
            "modules": hub_modules(theme, plugins),
            "reset_after_s": reset_after_s(theme, request.app[BRAIN].venue),
            "pages": [{"path": p, "title": t, "line": line} for p, t, line in pages_now(plugins)],
            "views": [
                {"id": v, "title": t, "page": pg} | _icon(v, plugins)
                for v, (t, pg) in device_views(plugins).items()
            ],
            "here": on_this_computer(
                request
            ),  # the brain's own computer (the Command Center's way in)
        }
    )


async def api_spend(request: web.Request) -> web.Response:
    brain = request.app[BRAIN]
    if brain.venue.hides_spend:
        return web.json_response({"available": False})  # a public screen or visitors: hidden
    return web.json_response({"available": True} | brain.chat.spend.month())


async def _ai_task(app: web.Application):
    brain = app[BRAIN]

    async def run():
        while True:
            internet = brain.internet.online if brain.internet else None
            ok = await brain.chat.check(internet)
            await asyncio.sleep(AI_CHECK_EVERY_S[0] if ok else AI_CHECK_EVERY_S[1])

    task = asyncio.create_task(run()) if brain.check_ai else None
    yield
    if task:
        task.cancel()
    await brain.chat.close()
    await brain.voice.close()


def _downloads_task(entries: Callable[[], list[Download]]):
    """Download the missing files in a thread of its own (issue #771): the brain never waits."""

    async def task(app: web.Application):
        loop = asyncio.get_running_loop()

        def say(text: str) -> None:
            with contextlib.suppress(RuntimeError):  # the brain ended: its loop is closed
                loop.call_soon_threadsafe(note, app, text, "download")

        stop = start_downloads(say, entries)
        yield
        stop.set()

    return task


async def _old_pictures_task(app: web.Application):
    """Delete the AI tasks' pictures after 1 hour, also when no task runs (issue #674)."""

    async def run():
        while True:
            app[AI_TASK].store.clean()
            await asyncio.sleep(OLD_PICTURES_EVERY_S)

    task = asyncio.create_task(run())
    yield
    task.cancel()


def _fake_arm_in_use(app: web.Application) -> bool:
    """Someone drives the fake arm, or did a moment ago (a wave between two steps)."""
    loop = app[LOOP]
    return (
        app[CONTROL].get("ws") is not None
        or loop.motion_active
        or loop.inputs.connected
        or time.monotonic() - loop.last_command_t < NEW_ARM_QUIET_S
    )


def _ai_on(app: web.Application, arm: str) -> str:
    """What an AI does on this arm now, for the sentence that it ended; or ""."""
    task = app[AI_TASK]
    if task.running and task.state["robot"] == arm:
        return "the AI task"
    if app[PROGRAMS].running_on(arm):
        return "the AI's program"
    return "the AI's move" if app[TOOLS].moving else ""


async def take_new_arm(app: web.Application) -> bool:
    """One look for an SO-101 plugged in since the start (quick job 73). Taken only while
    nobody drives the fake arm; the pages show the new arm by its status. True: taken. What an
    AI does on the fake arm (a task, a program, a pick between two moves) ends then, and never
    moves the real arm (lab_os.new_arm, issue #728)."""
    loop, find = app[LOOP], app[FIND_ARM]
    if loop.shutting_down or _fake_arm_in_use(app):
        return False
    new = await asyncio.to_thread(find, loop, app[BRAIN].venue)
    if new is None:
        return False
    if loop.shutting_down or _fake_arm_in_use(app):  # someone started driving meanwhile
        await asyncio.to_thread(new.arm.close)
        return False
    only_listed_drive(app)  # before the real arm: every screen may drive the fake one
    ended = _ai_on(app, loop.arm.name)
    old = loop.adopt(new)
    app[TOOLS].use_arm()
    old.close()
    print(f"\n{loop.arm.name} was plugged in: lab-os drives it now, instead of {old.name}.")
    if ended:
        why = f"{loop.arm.name} was plugged in, so {ended} on {old.name} ended"
        print(f"{why}. Start it again to use the real arm.")
        note(app, why)
    return True


async def _new_arm_task(app: web.Application):
    async def run():
        while True:
            await asyncio.sleep(NEW_ARM_EVERY_S)  # first: the start has just looked
            try:
                if await take_new_arm(app):
                    return
            except Exception:  # a failed look must not end the looking
                log.exception("looking for an arm plugged in since the start")

    task = asyncio.create_task(run()) if app[FIND_ARM] else None
    yield
    if task:
        task.cancel()


async def _adb_reverse_task(app: web.Application):
    rev = app[ADB_REVERSE]

    async def run():
        while True:
            try:
                await asyncio.to_thread(rev.check)
            except Exception:  # a failed look must not end the looking
                log.exception("adb reverse")
            await asyncio.sleep(ADB_EVERY_S)

    task = asyncio.create_task(run()) if rev else None
    yield
    if task:
        task.cancel()


async def _internet_task(app: web.Application):
    check = app[BRAIN].internet
    task = asyncio.create_task(check.run()) if check else None
    yield
    if task:
        task.cancel()


async def _mcp_task(app: web.Application):
    mcp = app[MCP]
    task = asyncio.create_task(mcp.serve()) if mcp else None
    yield
    if task:
        await mcp.shutdown()
        try:
            await asyncio.wait_for(task, 3)
        except (TimeoutError, asyncio.CancelledError):
            task.cancel()


def _plugin_page(path: Path) -> Callable:
    """A robot plug-in's page file at its address (`Page.file`)."""

    async def page(_request: web.Request) -> web.FileResponse:
        return web.FileResponse(path)

    return page


def _chat_store(place: config.Place) -> ChatStore | None:
    if place.chat_keep_minutes > 0:
        return ChatStore(keep_minutes=place.chat_keep_minutes)
    ChatStore().forget()  # keeping is off: nothing from before stays on disk either
    return None


def _tool_names(server) -> set[str]:
    return {t.name for t in server._tool_manager.list_tools()}


def _robot_names(app: web.Application, plugin: RobotPlugin, tools: list) -> list[str]:
    """The names of a plug-in's robots that have a STOP (`RobotPlugin.robots`)."""
    if plugin.robots is not None:
        return list(plugin.robots(app))
    if tools:
        return [t.name for t in tools]
    if plugin.live_kind == "arm":
        return []  # the teleop loop's arms have theirs
    registry = load_registry()
    names = [d.name for kind in plugin.kinds for d in devices_of(registry, kind)]
    return names or [plugin.name]  # `--fake`: no device, and it must have a STOP too


def _port_there(ports: dict[str, tuple[str, ...]]) -> Callable[[str], bool]:
    """For a plug-in's robot that the brain has no connection to (the green arm, which LeRobot's
    own programs drive): is its USB port there? One with no port counts as connected."""

    def there(name: str) -> bool:
        mine = ports.get(name, ())
        return not mine or any(devices_on_usb.port_exists(p) for p in mine)

    return there


def create_brain_app(
    loop: TeleopLoop,
    venue: Venue,
    internet: InternetCheck | None = None,
    focus_file: Path = FOCUS_FILE,
    repo: Path = REPO_ROOT,
    mcp_port: int | None = None,
    place: config.Place | None = None,
    chat: Conversation | None = None,
    check_ai: bool = False,
    persona: Callable[[], Persona] | None = None,
    local_control_only: bool = False,
    recorder: Recorder | None = None,
    drive_from: Iterable[str] | Mapping[str, str | Iterable[str]] = (),
    voices: Callable[[], dict[str, VoiceSetup]] | None = None,
    device_settings: DeviceSettings | None = None,
    quest_view: QuestView | None = None,
    find_arm: Callable | None = None,
    adb_reverse: AdbReverse | None = None,
    downloads: Callable[[], list[Download]] | None = None,
    robots: dict | None = None,
    live_scan: Callable | None = None,
    seen_devices: SeenStore | None = None,
    plugins: list[RobotPlugin] | None = None,
) -> web.Application:
    """The teleop server with the hub on top. Pass an `InternetCheck` to check in the background,
    and `mcp_port` to offer the robot tools over MCP (calls logged to logs/ai-tools/). `place`:
    default = the active config folder's place.yaml. `local_control_only`: only pages on this
    computer may drive the arm (a real arm served to the network). `recorder`: save the teleop
    input (`lab-os serve --record`). `voices`: the voice setups (default: models.yaml's).
    `device_settings`: where each device's own settings are kept (default: the place's
    local/hub-devices.yaml). `find_arm`: started on the fake arm with no --arm, take an SO-101
    plugged in later (`lab_os.teleop.cli.arm_finder`, quick job 73). `adb_reverse`: run `adb
    reverse` for each Quest connected by USB, also after the cable is plugged in again.
    `downloads`: the files that this computer needs (`lab_os.downloads.needed`); the missing ones
    come in the background (default: none). `plugins`: the robot plug-ins that are on (default:
    devices.yaml's; issue #477). `robots`:
    each plug-in's robots by the plug-in's name (`lab-os serve` gives every car of devices.yaml
    as "raspbot"; default: the plug-in's fake one). `live_scan`: what the computer sees, for the
    live device list (default: `scan_system`); `seen_devices`: where its seen devices are
    kept (default: the place's local/seen-devices.yaml)."""
    app = create_app(
        loop,
        recorder,
        root_page=False,
        local_control_only=local_control_only,
        drive_from=drive_from,
        plugins=plugins,
        motion_allowed=lambda: app[BRAIN].venue.motion_allowed,
    )
    LIMITS.use_venue(venue.name)
    PERMISSIONS.load()  # a wrong AI mode in place.yaml stops the start, with a sentence
    plugins = app[ROBOT_PLUGINS]
    robots = robots or {}
    calls = CallLog.for_this_run() if mcp_port else CallLog()
    app[TOOLS] = RobotTools(loop, venue, app[CONTROL], calls=calls)
    app[TOOLS_LEFT] = RobotTools(loop.left, venue, app[CONTROL], calls=calls) if loop.left else None
    for tools in filter(None, (app[TOOLS], app[TOOLS_LEFT])):
        tools.end_programs = lambda name: app[STOP_DESK].end_programs(name)
    # one MCP server: offered to AI tools over HTTP (with mcp_port), and its read tools to the
    # hub's own chat (always, in-process; every tool with Full Access, quick job 80)
    project = ProjectTools(repo, venue)
    app[TOOLS_PROJECT] = project
    app[PROGRAMS] = ProgramSessions()
    server = create_mcp_server(
        app[TOOLS],
        project,
        other_arms=lambda: [t for t in (app[TOOLS_LEFT],) if t],
        more_robots=lambda: app[ROBOT_TOOLS],  # the plug-ins' robots (a program's car)
        sessions=app[PROGRAMS],
        more_instructions=[p.instructions for p in plugins if p.instructions],
    )
    add_lab_status(server, lambda: lab_status(app), app[TOOLS].calls)
    add_system_tools(server, app)
    app[MCP] = McpHttp(server, mcp_port) if mcp_port else None
    own_place = place is None  # the active place's files: the budget is re-read as it changes
    place = place or config.load_place()
    # the venue now (visitor mode switches it while running), not the one it started with
    persona = persona or (lambda: current_persona(venue=app[BRAIN].venue.name))
    assistant = chat.assistant if chat else Assistant()
    chat = chat or Conversation(
        assistant,
        SpendLog(
            budget_usd=place.ai_budget_usd_month,
            budget_from=config.ai_budget if own_place else None,
        ),
        place_name=place.name,
        persona=persona,
        tools=ChatTools(server, full_access=config.assistant_full_access),
        store=_chat_store(place),
    )
    visitors = VisitorDesk(
        venue=lambda: app[BRAIN].venue,
        visitors_venue=visitors_venue_name,
        switch=lambda name: switch_venue(app, name),
        facts=lambda v: _facts(app, v),
        wave=lambda: visitors_wave(app),
    )
    if chat.tools is None:  # a conversation made elsewhere (tests): the brain's tools too
        chat.tools = ChatTools(server, full_access=config.assistant_full_access)
    # the arm's: preview 4; the room's layout: quick job 71
    chat.actions = Actions(
        visitors,
        ArmDesk(
            app[TOOLS],
            say=lambda text: app[BRAIN].voice.say_text(text),
            tell=lambda text, screen: app[BRAIN].voice.tell(text, screen),
        ),
        RoomDesk(lambda: app[HUB_DEVICES]),
        ScreensDesk(lambda: app[HUB_DEVICES]),
    )
    chat.arm_now = lambda: StartArm(app[TOOLS])  # a real arm in its place too (issue #728)
    # AI Control says it too when a question's move does not run (issue #653)
    chat.on_drive_taken = lambda tool: calls.write(tool, {}, "stopped", DRIVE_TAKEN)
    # a goal in words starts an AI task (issue #659)
    chat.tasks = TaskDesk(
        lambda: app[AI_TASK],
        lambda: app[BRAIN].voice,
        motion_allowed=lambda: app[BRAIN].venue.motion_allowed,
        public=lambda: app[BRAIN].venue.public,
    )
    # what each screen shows, in every turn's instructions (issue #542)
    chat.screens = lambda device: app[HUB_DEVICES].summary(device)
    # a question from a locked screen changes no screen (issue #782)
    chat.locked = lambda address, device: app[HUB_DEVICES].may_change(Screen(address, device))
    voice = VoiceDesk(
        chat,
        assistant,
        persona,
        internet=lambda: internet.online if internet else None,
        voices=voices or load_voices,
        greeting=lambda: _opening(chat),
        recordings=lambda: config.recordings_dir() / "greetings",
        venue_wake=lambda: app[BRAIN].venue.wake_word_on,
        say=chat.take_say,
        # where each device's sounds play (issue #457)
        sound_settings=lambda: app[HUB_DEVICES].settings.all(),
    )
    app[BRAIN] = Brain(
        place,
        venue,
        internet,
        assistant,
        focus_file,
        repo,
        chat,
        persona,
        project,
        voice,
        check_ai,
        visitors=visitors,
        started_in=venue.name,
    )
    app[live.LIVE_MODE] = live.LiveDesk(  # the hub's Live button (issue #756)
        server,
        chat,
        internet=lambda: internet.online if internet else None,
        hides_cost=lambda: app[BRAIN].venue.hides_spend,
        shown=lambda device: app[HUB_DEVICES].shown(device),
    )
    app.on_cleanup.append(lambda a: a[live.LIVE_MODE].close())
    app[WAVES] = set()
    app[ACTIVITY] = Activity()  # the Command Center's activity list (quick job 149)
    app[HUB_DEVICES] = HubDevices(
        lambda: {vid: title for vid, (title, _) in device_views(plugins).items()},
        device_settings,
        activity=app[ACTIVITY],
        start_off=set(place.start_off),  # issue #531: the Command Center changes it
        # a simulated screen with no tab goes back to its start screen like a hub (issue #564)
        idle_after_s=lambda: reset_after_s(load_theme(), app[BRAIN].venue),
        page_ids=lambda: {page: vid for vid, (_, page) in device_views(plugins).items() if page},
        drives=lambda w: driven_from(app, w.address, w.agent, w.device),  # issue #795
    )
    center_lock.add_to(app)  # the Command Center's PIN and cards (issue #785)
    app[QUEST_VIEW] = quest_view or QuestView()
    app[QUEST_WIFI] = quest_wifi_results
    app[RESTART] = {"asked": False}
    app[FIND_ARM] = find_arm
    app[FEEDS] = camera_feed.FEEDS
    app[ADB_REVERSE] = adb_reverse
    app[LIVE] = LiveDevices(seen_devices or SeenStore(), activity=app[ACTIVITY])
    project.live = app[LIVE].listing  # the assistant's list_devices: what is connected now
    # looked up each time (tests); the test mode looks at nothing on the computer (issue #563)
    app[LIVE_SCAN] = live_scan or (
        (lambda: ([], [], [])) if config.simulating() else (lambda: live_devices_api.scan_system())
    )
    app.middlewares.append(_stay_on_activity)
    app.router.add_get("/api/screen-lock", api_screen_lock)
    app.router.add_get("/", hub_page)
    app.router.add_get("/design", design_page)
    app.router.add_get("/ai", ai_page)
    app.router.add_get("/cameras", cameras_page)
    app.router.add_get("/wake-word", wake_word_page)
    wake_clips.add_routes(
        app, lambda a: a[BRAIN].voice.wake_models, lambda a: a[BRAIN].voice.wake_word()
    )
    app.router.add_get("/xr", xr_page)
    app.router.add_get("/remote", remote_page)
    app.router.add_get("/lab-os-ca.crt", ca_certificate)
    app.router.add_get("/api/remote", api_remote)
    app.router.add_get("/manifest.webmanifest", web_manifest)
    shutdown_api.add_routes(app)
    quest_view_api.add_routes(app)
    app.router.add_post("/api/window-state", api_window_state)
    app.router.add_get("/settings", settings_page)
    app.router.add_get("/pages", pages_page)
    app.router.add_get("/system-map", system_map_page)
    app.router.add_get("/command-center", command_center_page)
    app.router.add_get("/diagnostics", diagnostics_page)
    app.router.add_get("/api/diagnostics", api_diagnostics)
    command_center.add_routes(app)
    app.router.add_get("/api/status", api_status)
    app.router.add_get("/api/project", api_project)
    app.router.add_get("/api/commits", api_commits)
    app.router.add_get("/api/arm", api_arm)
    cameras_api.add_routes(app)
    app.router.add_get("/api/pose-view.png", api_pose_view)
    app.router.add_get("/api/devices", api_devices)
    live_devices_api.add_routes(app)
    ai_control_api.add_routes(app)
    settings_api.add_routes(app)
    app.router.add_get("/api/hub", api_hub)
    chat_api.add_routes(app)
    live.add_routes(app)
    app.router.add_get("/api/spend", api_spend)
    hub_devices_api.add_routes(app)
    # each robot plug-in that is on: its pages, endpoints, tasks and AI tools (issue #477)
    app[ROBOT_TOOLS] = []
    devices = load_registry().devices.values()
    hosts = {d.name: d.host for d in devices if d.host}
    speeds = {d.name: d.speed for d in devices}
    ports = {d.name: tuple(d.ports) for d in devices}
    for p in plugins:
        for page in p.pages:
            if page.file and p.web is not None:
                app.router.add_get(page.path, _plugin_page(p.web / page.file))
        if p.start is None:
            app[SPEED_DESK].add_robots(p, _robot_names(app, p, []), None, speeds)
            continue
        parts = Parts(server, calls, app[MOTION_ALLOWED], robots.get(p.name) or [])
        had = _tool_names(server)
        tools = p.start(app, parts) or []  # one for each robot (issue #781)
        app[ROBOT_TOOLS] += tools
        names, by_name = _robot_names(app, p, tools), {t.name: t for t in tools}
        for name in names:
            mine = by_name.get(name)
            there, desk = _port_there(ports), getattr(mine, "desk", None)
            if hasattr(mine, "connected"):
                there = lambda _name, t=mine: t.connected  # noqa: E731
            app[STOP_DESK].add_robots(p, [name], desk, hosts, there)
            app[SPEED_DESK].add_robots(p, [name], desk, speeds)
        if names:  # a STOP of the robot that a call names refuses the tool (issue #750)
            new = _tool_names(server) - had
            server.plugin_tools |= dict.fromkeys(new, (p.title, names))
    if config.simulating():  # the Simulation page: only in the test mode (issue #564)
        simulation_page.add_routes(app, HUB_WEB_DIR, lambda: look_at_devices(app))
    # AI Control's Task panel (issue #567): its own tool list (the chat's ChatTools has its own)
    app[AI_TASK] = TaskLoop(
        ChatTools(server),
        robots=lambda: [t for t in (app[TOOLS], app[TOOLS_LEFT], *app[ROBOT_TOOLS]) if t],
        spend=chat.spend,
        calls=calls,
        sessions=app[PROGRAMS],
    )
    app.on_cleanup.append(lambda a: a[AI_TASK].close())
    app.on_cleanup.append(lambda a: chat.tasks.close())
    app.router.add_static("/hub", HUB_WEB_DIR)
    app.cleanup_ctx.append(_internet_task)
    app.cleanup_ctx.append(_mcp_task)
    app.cleanup_ctx.append(_ai_task)
    app.cleanup_ctx.append(_old_pictures_task)
    app.cleanup_ctx.append(_quest_view_task)
    app.cleanup_ctx.append(_new_arm_task)
    app.cleanup_ctx.append(_adb_reverse_task)
    if downloads:
        app.cleanup_ctx.append(_downloads_task(downloads))
    app.cleanup_ctx.append(_live_devices_task)
    app.cleanup_ctx.append(_card_reader_task)
    app.cleanup_ctx.append(_camera_feeds_task)
    app.on_shutdown.insert(0, _tell_off_on_stop)  # before the teleop server closes its pages
    app.on_shutdown.append(_close_hub_pages)
    # the shared STOP: each robot plug-in's own stop when the brain ends (issue #477)
    app.on_shutdown.append(lambda a: robot_plugins.stop_every_robot(a, a[ROBOT_PLUGINS]))
    return app
