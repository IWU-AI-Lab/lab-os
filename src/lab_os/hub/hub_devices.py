"""The devices that have the hub open (focus step 8, docs/archive/guides-2026-11-25/hub.md →
"Devices").

A *device* is a computer or screen with the hub open under a name in its address: `/?device=desk`,
`/?device=newline`, `/?device=quest`. Each hub page (a *window*; one per monitor of a device) keeps
a WebSocket to the brain (`/ws/hub-device`, docs/dev/protocol.md → "Devices"), so the brain knows
which devices are there right now and what each window shows. Nothing is remembered about a window
after it closes: when the brain restarts, the pages reconnect and the list fills again.

- **"Open on…"**: a module page opened from one device on another one's hub (inside its hub, like a
  module opened there); Back on that screen closes it. Only windows with the hub
  open are offered, so a device used for something else is never taken over.
- **No name** (quick job 101): a hub page opened without `?device=` is listed too, by its address
  (`addr-192-168-8-167`, shown as "Unnamed device"; quick jobs 153, 167: the address only in its
  card), so "Open on…" can reach it.
  It keeps no settings: those need a name.
- **Monitors**: a device with the hub open on two monitors has two windows. "Open on desk" picks
  the free one (no module open); when two are free, or none, the sender is asked which.
- **Display names** (quick job 132): a name that is easy to read ("Windows desktop 3"), set in
  ⚙ → This device. Open on…, the Devices panel and the assistant show it; the device name stays
  the ID. The assistant may use either.
- **Its name by itself** (quick job 132): the brain remembers the name each address last used (the
  router reserves the addresses), and gives it to a page opened there without `?device=`. The
  browser remembers it too (/web/device.js). Not for the brain's own computer: pages there often
  use several names.
- **May start** (issue #531): a device whose address is in `start_off` (place.yaml, set in the
  Command Center) does not start lab-os from its own start screen: the brain refuses its `start`
  message. It still follows a start from another device and the Command Center's Start All. The
  brain's own computer always may start.
- **The Phone Remote** (issue #542): the phone's remote page (`/remote`) connects like a hub page,
  with `&kind=remote`, so the Command Center lists the phone with its sound and microphone
  buttons. It shows no pages: "Open on…", the assistant's screens, a start and Back leave it out,
  and it is always listed as showing the Phone Remote. A page that a phone opens by its own address
  (`/ai`) connects the same way, with `&kind=page&page=/ai`, and is listed as showing that page.
- **Simulated screens** (issue #564, only in the test mode): the Simulation page's fake devices.
  The brain keeps a window for each of their screens by itself (`simulate`), with the screen's
  size, so they are listed, previewed and sent pages like a real hub. The page's Open button
  shows the hub as that screen in a tab: the tab's page connects with the window's id and takes
  the window over until it closes. With no tab, a started window goes back to its start screen
  after the hub's reset time, as a hub nobody touches does.
- **Screen locks** (issue #782, `hub/screen_locks.py`): a locked device stays on its activity.
  `may_change` answers "may this device change that device's screen?"; each change here asks it.
- **The headset in VR or AR** connects with `&kind=xr`: it is listed as showing the VR Hub or the
  window open there. It sends its own list of the pages that it can show (issue #795), so nobody
  writes such a list here. A page of that list opens on it from the Command Center or by the
  assistant, and the headset answers if it did. Not while a person drives a robot with it
  (`drives`), and "Open on…", the starts and the room's layout leave it out.
- **Each device's settings** ("This device": level of detail, drawing resolution, sound, full
  screen, the way in to voice) are kept by the brain under the name, in the place's
  `local/hub-devices.yaml`, so every window of the device (and the next browser under that
  name) gets them.

Not here (milestone 1, "Connected lab"): robots reporting in, one brain per network.
"""

import asyncio
import contextlib
import hashlib
import json
import logging
import re
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from aiohttp import WSMsgType, web

from lab_os import config
from lab_os.activity import Activity
from lab_os.hub import screen_locks
from lab_os.hub.screen_locks import FULL, UNLOCKED, Lock, ScreenLocks
from lab_os.term import ROUTINE

log = logging.getLogger(__name__)

NAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$")
NAME_IN_LIST = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"
)  # a devices.yaml name (cameras_hidden)
WINDOW_ID = re.compile(r"^[A-Za-z0-9_-]{4,40}$")
STAGES = ("start", "hub")
SAME_START_S = 10.0  # screens that leave their start screen this close together: one start
FILE_NAME = "hub-devices.yaml"
ADDRESS_PREFIX = "addr-"  # the key of a page with no name, from its address (`address_key`)
# a page with no name keeps only its sound, under its address key (quick job 169)
UNNAMED_SETTINGS = ("sound", "plays_on", "mic")
UNNAMED = "Unnamed device"  # a page with no device name, as people see it (quick jobs 153, 167)
REMOTE = "remote"  # the Phone Remote's view id: what a remote window always shows (issue #542)
PAGE = "page"  # the kind of a page that a phone opened by its own address
XR = "xr"  # the kind (and the view id) of the hub in VR or AR
START, HUB, CHAT = "start", "hub", "chat"  # what a hub window shows with no page (issue #782)
HOLD_S = 3.0  # a locked window that shows something else this long is sent back
ANSWER_S = 5.0  # a headset has this long to answer if the page opened
HEADSET_WORDS = ("headset", "the headset")  # a person's words for the headset that is connected
MAX_XR_PAGES = 64  # the most pages that a headset's list may have

# the hub's Cores (issue #755): the assistant's picture; the first one is the default
CORES = tuple(
    c["id"] for c in json.loads((Path(__file__).parent / "web/cores/cores.json").read_text())
)

# "This device" settings: key → allowed values (None = a bool, list = a list of camera names). ""
# means "not set" (the default).
SETTINGS = {
    "quality": ("", "maximal", "full", "reduced", "minimal"),
    "core": ("", *CORES),
    "res": ("", "auto", "1", "0.75", "0.5"),
    "sound": None,  # false = muted (Mute all): nothing plays there, answers too (quick job 166)
    # where its sounds play (issue #457): device names (a page with no name: its address key);
    # [] = nowhere; not set = on the device itself
    "plays_on": "devices",
    "mic": None,  # false = microphone off: no wake word, no spoken question (quick job 174)
    "full": None,
    "startup_video": None,  # the designed hub's startup as a recording (quick job 34); off
    "voice": ("", "push-to-talk", "dictation", "wake word"),
    "wake_sensitivity": ("", *range(1, 10)),  # 1–9 (lab_os.ai.wake.SENSITIVITY); "" = 5
    # the assistant's languages (lab_os.ai.languages). hear_in: "" = the lab's setting (quick job
    # 453), "any" = no hint; answer_in: "" = any
    "hear_in": ("", "en", "any"),
    "answer_in": ("", "en"),
    "cameras_hidden": list,  # the Cameras page: the cameras this device doesn't show (quick job 93)
    "display_name": str,  # the name that is easy to read (quick job 132); "" = the device name
}
MAX_DISPLAY = 40
MAX_LIST = 32  # a list setting: at most this many names


class DeviceError(ValueError):
    """A request the brain can't carry out; the message says why, for the page to show."""


def clean_name(name: str) -> str:
    """A device name as given in the address, checked: lowercase letters, digits and dashes."""
    name = (name or "").strip().lower()
    if not NAME.match(name):
        raise DeviceError(
            f"{name!r} isn't a device name: use lowercase letters, digits and dashes (desk, "
            "newline, quest, pi01), up to 32"
        )
    return name


def settings_file() -> Path:
    """The place's local/hub-devices.yaml (each place names its own devices; not in git)."""
    return config.local_dir() / FILE_NAME


class DeviceSettings:
    """Each device's "This device" settings, by name, in a small YAML file (written whole on each
    change; the file only holds what pages set)."""

    def __init__(self, path: Callable[[], Path] | None = None):
        self._path = path or (lambda: settings_file())  # looked up each time (tests swap it)
        # one change at a time: each reads the file, changes it and writes it whole, so two at once
        # (the Command Center's Mute all) lost one of them (quick job 166)
        self._lock = threading.RLock()

    def _raw(self) -> dict:
        p = self._path()
        try:
            raw = config.parse_yaml(p.read_text()) if p.is_file() else None
        except (OSError, yaml.YAMLError) as e:
            log.warning("%s: %s; starting from empty settings", p, e)
            raw = None
        return raw if isinstance(raw, dict) else {}

    def _read(self) -> dict:
        devices = self._raw().get("devices")
        if not isinstance(devices, dict):
            return {}
        return {str(k): dict(v) for k, v in devices.items() if isinstance(v, dict)}

    def _addresses(self) -> dict[str, str]:
        known = self._raw().get("addresses")
        if not isinstance(known, dict):
            return {}
        return {str(a): str(n) for a, n in known.items() if isinstance(n, str) and NAME.match(n)}

    def all(self) -> dict[str, dict]:
        """Every device's settings, by device name (one read of the file)."""
        return self._read()

    def display_names(self) -> dict[str, str]:
        """Each device's display name, by device name (only the ones that have one)."""
        return {n: str(v["display_name"]) for n, v in self._read().items() if v.get("display_name")}

    def name_for(self, address: str) -> str:
        """The device name this address last used ("" = none known)."""
        return self._addresses().get(address, "") if address else ""

    def remember(self, address: str, name: str) -> None:
        """Keep the name this address uses (written only when it changed)."""
        name = clean_name(name)
        with self._lock:
            known = self._addresses()
            if not address or known.get(address) == name:
                return
            known[address] = name
            self._write(self._read(), known)

    def rename(self, old: str, new: str) -> dict:
        """Give a device another device name: its settings and its addresses move along (where the
        new name has settings already, those stay). Returns the settings under the new name."""
        old, new = clean_name(old), clean_name(new)
        with self._lock:
            devices, known = self._read(), self._addresses()
            if old != new:
                moved = devices.pop(old, {})
                if new in devices:
                    moved.pop("display_name", None)  # the new name's own stays
                mine = moved | devices.get(new, {})
                if mine:
                    devices[new] = mine
                known = {a: (new if n == old else n) for a, n in known.items()}
                self._write(devices, known)
            return devices.get(new, {})

    def get(self, name: str) -> dict:
        return self._read().get(clean_name(name), {})

    def update(self, name: str, changes: dict) -> dict:
        """Change some of a device's settings ("" or None = back to the default). Returns all of
        them."""
        with self._lock:
            return self._update(name, changes)

    def _update(self, name: str, changes: dict) -> dict:
        name = clean_name(name)
        if not isinstance(changes, dict) or not changes:
            raise DeviceError('send {"setting": value, …}')
        devices = self._read()
        mine = devices.get(name, {})
        for key, value in changes.items():
            if key not in SETTINGS:
                raise DeviceError(f"{key!r} isn't a device setting ({', '.join(SETTINGS)})")
            allowed = SETTINGS[key]
            if allowed is None:
                ok = isinstance(value, bool)
            elif allowed is str:
                value = clean_display(value) if isinstance(value, str) else value
                ok = isinstance(value, str) and 0 < len(value) <= MAX_DISPLAY
                if ok:
                    taken = next(
                        (
                            n
                            for n, v in devices.items()
                            if n != name and str(v.get(key, "")).lower() == value.lower()
                        ),
                        None,
                    )
                    if taken:
                        raise DeviceError(f"{taken} already has the display name {value!r}")
            elif allowed == "devices":  # device keys; an empty list is kept: nowhere
                ok = isinstance(value, list) and len(value) <= MAX_LIST
                ok = ok and all(isinstance(v, str) and NAME.match(v) for v in value)
                if ok:
                    value = list(dict.fromkeys(value))
            elif allowed is list:  # camera names, as devices.yaml has them
                ok = isinstance(value, list) and len(value) <= MAX_LIST
                ok = ok and all(isinstance(v, str) and NAME_IN_LIST.match(v) for v in value)
                if ok:
                    value = sorted(set(value)) or None  # an empty list: back to the default
            else:  # (True == 1 in Python: a bool is never a number setting)
                ok = not isinstance(value, bool) and value in allowed
            if value is None or value == "":
                mine.pop(key, None)
            elif ok:
                mine[key] = value
            else:
                choices = (
                    str(a) for a in (allowed if isinstance(allowed, tuple) else ()) if a != ""
                )
                want = (
                    "true or false"
                    if allowed is None
                    else f"a name of up to {MAX_DISPLAY} characters"
                    if allowed is str
                    else f"a list of up to {MAX_LIST} device names"
                    if allowed in (list, "devices")
                    else ", ".join(choices)
                )
                raise DeviceError(f"{key} can be {want}, not {value!r}")
        if mine:
            devices[name] = mine
        else:
            devices.pop(name, None)
        self._write(devices, self._addresses())
        return mine

    def _write(self, devices: dict, addresses: dict) -> None:
        p = self._path()
        head = (
            "# Each device's own settings (Settings → This device), kept by the brain under the\n"
            "# device's name (the ?device= in its address), and the name each address last used\n"
            "# (addresses). Written by the hub; edit if you like.\n"
            '# docs/archive/guides-2026-11-25/hub.md → "Devices".\n'
        )
        data = {"devices": devices} | ({"addresses": addresses} if addresses else {})
        body = yaml.safe_dump(data, sort_keys=True, allow_unicode=True)
        tmp = p.with_suffix(".tmp")
        p.parent.mkdir(parents=True, exist_ok=True)  # a fresh copy has no local/ folder yet
        tmp.write_text(head + body)
        tmp.replace(p)


MAX_PANELS = 16  # the most hidden panels a page may report (issue #556)
BACK_QUIET_S = 1.5  # the activity list: how long a page shows nothing before "went back to the hub"


@dataclass
class Window:
    """One hub page of a device (one per monitor)."""

    id: str
    device: str  # "" = the page has no name: it can send, but isn't offered as a place to open
    ws: web.WebSocketResponse
    address: str  # where it connected from
    stage: str = "start"
    showing: str | None = None  # the module open there (a module id), or None
    sent_from: str = ""  # the device that opened it there ("" = opened there)
    sent_from_window: str = ""
    screen: dict = field(default_factory=dict)  # label, left, top, width, height (as the page saw)
    since: float = field(default_factory=time.time)
    here: bool = False  # open on the brain's own computer (the card reader there starts it)
    secure: bool = False  # open at the hub's https address (a card's number comes only so, #785)
    host: str = ""  # the brain's name or address, as this page reached it
    reported: str | None = None  # what the page itself said it shows, for the activity list
    back_timer: asyncio.TimerHandle | None = field(default=None, repr=False)
    hub_since: float = 0.0  # when it last left its start screen (time.monotonic(); issue #443)
    # the hub's panels that have no room on this screen (issue #556: ⚙ warns about them)
    hidden_panels: list[str] = field(default_factory=list)
    # the Phone Remote (issue #542), or a page a phone opened by its address: nothing opens on it
    remote: bool = False
    kind: str = HUB  # hub, remote, page or xr (`remote` is true for all but the hub)
    agent: str = ""  # its browser (User-Agent), as each connection of that device says it
    # a headset (issue #795): the pages it can show in VR or AR (id → title; None: an old page that
    # sent no list), is it in VR or AR now, and the changes that wait for its answer
    pages: dict[str, str] | None = None
    in_xr: bool = False
    answers: dict[str, asyncio.Future] = field(default_factory=dict, repr=False)
    simulated: bool = False  # a screen of the Simulation page (issue #564): kept by the brain
    tab: bool = False  # a simulated screen's tab is open: its page has the window now
    idle_timer: asyncio.TimerHandle | None = field(default=None, repr=False)
    hold_timer: asyncio.TimerHandle | None = field(default=None, repr=False)

    @property
    def view(self) -> str:
        """What it shows, for a screen lock: a page's or a window's id, "hub" or "start"."""
        return self.showing or (START if self.stage == "start" else HUB)

    @property
    def shows_pages(self) -> bool:
        """Can a page open on it: a hub, or a headset that sent its list (issue #795)?"""
        return not self.remote or self.pages is not None

    @property
    def at_hub(self) -> bool:
        """No page is open on it."""
        return not self.showing or (self.kind == XR and self.showing == XR)

    def set_stage(self, stage: str) -> None:
        if stage == "hub" and self.stage != "hub":
            self.hub_since = time.monotonic()
        self.stage = stage

    @property
    def key(self) -> str:
        """The name it is listed and opened under: its device name, else one from its address."""
        return self.device or address_key(self.address)


@dataclass(frozen=True)
class Screen:
    """The device that asks for a change of a screen (issue #782)."""

    address: str = ""
    device: str = ""  # the name that its page gave


class NoPage:
    """A simulated screen with no tab open (issue #564): what the brain sends it goes nowhere,
    and the brain keeps what the window shows (as it does for a real page)."""

    closed = True  # nothing to close when the brain stops

    async def send_str(self, data: str) -> None:
        return None

    async def close(self, **kw) -> bool:
        return False


def sim_window_id(device: str, index: int) -> str:
    """The window id of a simulated screen: its tab connects with it (`?window=`)."""
    return f"sim-{device}-{index + 1}"


class HubDevices:
    """The windows connected right now, by id. `modules()` gives the module ids and titles that may
    be opened (the hub's buttons)."""

    def __init__(
        self,
        modules: Callable[[], dict[str, str]],
        store: DeviceSettings | None = None,
        activity: Activity | None = None,
        start_off: set[str] | None = None,
        idle_after_s: Callable[[], float] | None = None,
        page_ids: Callable[[], dict[str, str]] | None = None,
        locks: ScreenLocks | None = None,
        drives: Callable[[Window], list[str]] | None = None,
    ):
        self.windows: dict[str, Window] = {}
        # a simulated screen with no tab: back to its start screen after this (the hub's reset)
        self.idle_after_s = idle_after_s or (lambda: 1800.0)
        # the addresses that may not start lab-os from their own start screen (issue #531)
        self.start_off: set[str] = start_off if start_off is not None else set()
        self.modules = modules
        self.page_ids = page_ids or dict  # a page's address → its view id (a phone's own page)
        self.settings = store or DeviceSettings()
        self.locks = locks or ScreenLocks()  # the screen locks (issue #782)
        # the robots that a person drives from this window's device now (issue #795)
        self.drives = drives or (lambda w: [])
        self.activity = activity  # the Command Center's activity list (quick job 149)
        # the Command Center's lock (issue #785, `CenterLock`): a card swiped on another computer
        self.center_lock = None

    def _note(self, w: Window, text: str) -> None:
        if self.activity is not None:
            self.activity.add(f"{self.shown(w.key) if w.device else w.address} {text}", "page")

    def _opened(self, w: Window) -> str:
        """What opened with the window, for the activity list."""
        if not w.remote:
            return "the hub"
        if w.showing == REMOTE:
            return "the Phone Remote"
        return self.modules().get(w.showing, w.showing)

    # ---------- the screen locks (issue #782) ----------
    def lock_of(self, w: Window) -> Lock | None:
        """The window's lock. The brain's own computer has none."""
        return None if w.here else self.locks.find(w.key, w.address)

    def lock_at(self, asker: Screen) -> Lock | None:
        """The lock of the device that asks: by its address, so another name does not help; else
        by its name (a simulated screen has no address)."""
        lock = self.locks.find("", asker.address)
        if lock or not any(not w.here for w in self.of(asker.device)):
            return lock
        return self.locks.find(asker.device)

    def activity_title(self, view: str) -> str:
        if view in (START, HUB):
            return "the hub"
        return "the Phone Remote" if view == REMOTE else self.modules().get(view, view)

    def locked_to(self, lock: Lock) -> str:
        """What the device is locked to, in words: each window's activity, once."""
        names = [self.activity_title(a.view) for a in lock.shown] or ["the hub"]
        return " and ".join(dict.fromkeys(names))

    def may_change(self, asker: Screen | None, target: Window | None = None) -> str:
        """May the device `asker` (None: the brain itself, an AI tool) change what `target` shows?
        "" when it may, else the sentence that says why not. No `target`: may it change screens
        at all? Every change of a screen asks here."""
        mine = self.lock_at(asker) if asker else None
        if mine:
            return f"This screen is locked to {self.locked_to(mine)}."
        lock = self.lock_of(target) if target else None
        if lock and lock.mode == FULL:
            return (
                f"{self.shown(target.key)} is Fully Locked to {self.locked_to(lock)}. "
                "Unlock it in the Command Center first."
            )
        return ""

    def _check(self, asker: Screen | None, target: Window | None = None) -> None:
        why = self.may_change(asker, target)
        if why:
            raise DeviceError(why)

    def left_out(self, stage: str, windows: list[str] | None = None) -> str:
        """The sentence that names the devices which `start` ("start") or `to_start` ("hub") leaves
        out, for the windows with this stage; "" when there is none."""
        out = {
            self.shown(w.key)
            for w in self.windows.values()
            if w.stage == stage
            and not w.remote
            and (windows is None or w.id in windows)
            and self.may_change(None, w)
        }
        return f" Left out, because they are Fully Locked: {', '.join(sorted(out))}." if out else ""

    def _activity(self, w: Window, lock: Lock) -> screen_locks.Activity:
        """The window's activity. A window with a new id (the browser started again) takes the one
        of a window that is gone: the one on the same monitor first. One more window gets the
        device's activity."""
        found = next((a for a in lock.shown if a.window == w.id), None)
        if found:
            return found
        at = (w.screen.get("left", 0.0), w.screen.get("top", 0.0))
        free = [a for a in lock.shown if a.kind == w.kind and a.window not in self.windows]
        found = next((a for a in free if (a.left, a.top) == at), free[0] if free else None)
        if found is None:
            like = next((a for a in lock.shown if a.kind == w.kind), None)
            found = screen_locks.Activity(w.id, w.kind, like.view if like else w.view, *at)
            lock.shown = [*lock.shown, found][-screen_locks.MAX_SHOWN :]
        found.window, found.left, found.top = w.id, *at
        self.locks.keep()
        return found

    def _moved_to(self, w: Window, view: str) -> dict:
        """A permitted change of a window: a locked one is locked to `view` from now on. Returns
        what the message to its page says about the lock."""
        lock = self.lock_of(w)
        if lock is None:
            return {}
        activity = self._activity(w, lock)
        if activity.view != view:
            activity.view = view
            self.locks.keep()
        return {"lock": self.lock_message(w)}

    def lock_message(self, w: Window) -> dict | None:
        """The window's lock as its page gets it; None: not locked."""
        lock = self.lock_of(w)
        if lock is None:
            return None
        return self._lock_to(lock, self._activity(w, lock).view)

    def _lock_to(self, lock: Lock, view: str) -> dict:
        return {"mode": lock.mode, "id": view, "title": self.activity_title(view)}

    def _on_its_activity(self, w: Window, lock: Lock) -> bool:
        if w.kind in (REMOTE, PAGE):  # its address is its activity (`sent_back`)
            return True
        view = self._activity(w, lock).view
        return w.view == view or (view == HUB and w.view == CHAT)  # the conversation is on the hub

    async def _hold(self, w: Window, at_once: bool = False) -> None:
        """A locked window tells what it shows: when that is not its activity, send it back. A page
        that changes shows nothing for a moment, so this waits HOLD_S (not at its hello)."""
        if w.hold_timer is not None:
            w.hold_timer.cancel()
            w.hold_timer = None
        lock = self.lock_of(w)
        if lock is None:
            return
        if at_once:
            activity = self._activity(w, lock)
            if activity.view == START and w.view in (HUB, CHAT):  # a person started the hub there
                activity.view = HUB
                self.locks.keep()
            await self._send(w, {"type": "lock", "lock": self.lock_message(w)})
        elif not self._on_its_activity(w, lock):

            def back() -> None:
                w.hold_timer = None
                asyncio.get_running_loop().create_task(self._hold(w, at_once=True))

            w.hold_timer = asyncio.get_running_loop().call_later(HOLD_S, back)

    async def set_lock(self, device: str, mode: str) -> None:
        """Lock a device to what each of its windows shows now, or unlock it. Only the Command
        Center calls this (`command_center.api_lock`): no page, voice or AI tool does. DeviceError:
        it has no screen lock; OSError: not saved, so nothing changed."""
        wins = self.of(device)
        if any(w.here for w in wins):
            raise DeviceError("The brain's own computer has no screen lock.")
        address = next((w.address for w in wins if w.address), "")
        old = self.locks.find(device, address)
        if not wins and not old:
            raise DeviceError(f"{self.shown(device)} isn't connected.")

        def do(locks: dict[str, Lock]) -> None:
            if mode == UNLOCKED:
                if old:
                    locks.pop(old.key)
            elif old:
                old.mode = mode
            else:
                shown = [
                    screen_locks.Activity(
                        w.id, w.kind, w.view, w.screen.get("left", 0.0), w.screen.get("top", 0.0)
                    )
                    for w in wins
                ]
                locks[device] = Lock(device, mode, address, shown)

        self.locks.change(do)
        name = screen_locks.MODES[mode]
        log.info("screen lock: %s: %s", device, name)
        if self.activity is not None:
            self.activity.add(f"{self.shown(device)}: {name}", "page")
        await asyncio.gather(
            *(
                self._send(w, {"type": "lock", "lock": self.lock_message(w)})
                for w in list(self.windows.values())
                if w.key == device or (address and w.address == address)
            )
        )
        await self.broadcast()

    def sent_back(self, path: str, address: str, root: str, home_query: str = "") -> str:
        """A device asks for the page at `path`: "" when it may have it, else the address of its
        activity (a locked device, and another page's address typed in its browser). `root`: the
        kind of page that "/" is on this device, with its query; `home_query`: what makes "/" the
        hub there (a phone, a headset)."""
        lock = self.locks.find("", address)
        if lock is None or not lock.shown:
            return ""
        path_of = {view: p for p, view in self.page_ids().items()}

        def home(a: screen_locks.Activity) -> str:
            if a.kind == HUB:
                return f"/{home_query}"
            return path_of.get(a.view, a.view) if a.kind == PAGE else path_of.get(a.kind, "/")

        for a in lock.shown:
            # the hub opens its activity's page in a frame, so that address is open too
            own = path_of.get(a.view) if a.kind == HUB else home(a)
            if path == own or (path == "/" and root == a.kind):
                return ""
        return home(lock.shown[0])

    # ---------- the list ----------
    def of(self, device: str) -> list[Window]:
        wins = [w for w in self.windows.values() if w.key == device]
        return sorted(wins, key=_place)  # left to right, so the labels stay put

    def pages_of(self, device: str) -> list[Window]:
        """The windows of a device that can show a page: not the Phone Remote (issue #542)."""
        return [w for w in self.of(device) if not w.remote]

    def screens_of(self, device: str, besides: str = "") -> list[Window]:
        """The windows of a device that a named screen means: a headset in VR or AR (issue #795),
        else its hub windows, else a headset that is not in VR or AR now."""
        wins = [w for w in self.of(device) if w.shows_pages and w.id != besides]
        worn = [w for w in wins if w.kind == XR and w.in_xr]
        return worn or [w for w in wins if not w.remote] or wins

    def headset(self, said: str) -> str:
        """The device that "the headset" means; "" for other words. DeviceError: there is none, or
        there are two (the assistant then asks which one)."""
        words = said.strip().lower()
        if words not in HEADSET_WORDS or any(w.key == words for w in self.windows.values()):
            return ""
        names = sorted({w.key for w in self.windows.values() if w.kind == XR})
        if not names:
            raise DeviceError("No headset has the VR hub open.")
        if len(names) > 1:
            listed = " and ".join(self.shown(n) for n in names)
            raise DeviceError(f"{len(names)} headsets are connected: {listed}. Which one?")
        return names[0]

    def labels(self, device: str) -> dict[str, str]:
        """A short name for each window of a device: "" when it has one; else the monitor's own
        label (where the browser told it), else left / right / monitor 2, else window 2."""
        wins = self.of(device)
        if len(wins) < 2:
            return {w.id: "" for w in wins}
        lefts = sorted({w.screen.get("left", 0) for w in wins})
        out, seen = {}, {}
        for i, w in enumerate(wins):
            label = str(w.screen.get("label") or "").strip()[:40]
            if not label and len(lefts) == 2:
                label = "left monitor" if w.screen.get("left", 0) == lefts[0] else "right monitor"
            elif not label and len(lefts) > 2:
                label = f"monitor {lefts.index(w.screen.get('left', 0)) + 1}"
            elif not label:
                label = f"window {i + 1}"
            seen[label] = seen.get(label, 0) + 1
            out[w.id] = label if seen[label] == 1 else f"{label} {seen[label]}"
        return out

    def _display_names(self) -> dict[str, str]:
        try:
            return self.settings.display_names()
        except OSError:
            return {}

    def shown(self, device: str) -> str:
        """A device as people read it: its display name, else its device name."""
        return self._display_names().get(device, device)

    def resolve(self, device: str) -> str:
        """The device name for what someone gave: a device name, or a display name ("Windows
        desktop 3", any case)."""
        given = (device or "").strip()
        if any(w.key == given for w in self.windows.values()):
            return given
        for name, display in self._display_names().items():
            if display.lower() == clean_display(given).lower():
                return name
        return self.headset(given) or clean_name(given)

    def listing(self) -> list[dict]:
        """The devices with the hub open, each with its windows (what they show). A page with no
        device name is listed by its address (`title` says so)."""
        titles = self.modules()
        shown = self._display_names()
        try:
            sounds = self.settings.all()
        except OSError:
            sounds = {}
        out = []
        for name in sorted({w.key for w in self.windows.values()}):
            labels = self.labels(name)
            wins = self.of(name)
            named = bool(wins[0].device)
            display = shown.get(name, "") if named else ""
            lock = self.lock_of(wins[0])
            out.append(
                {
                    "name": name,
                    "title": (display or name) if named else UNNAMED,
                    "display_name": display,
                    "named": named,
                    "address": wins[0].address,
                    "here": wins[0].here,  # on the brain's own computer
                    # muted (false, quick job 166) and where its sounds play (issue #457; None =
                    # on itself); a page with no name too, under its address key (quick job 169)
                    "sound": sounds.get(name, {}).get("sound"),
                    "plays_on": sounds.get(name, {}).get("plays_on"),
                    "mic": sounds.get(name, {}).get("mic") is not False,  # quick job 174
                    "remote": all(w.remote for w in wins),  # only the Phone Remote (issue #542)
                    "simulated": all(w.simulated for w in wins),  # the Simulation page (#564)
                    # its screen lock (issue #782), or None: the mode, and what it is locked to
                    "lock": {"mode": lock.mode, "title": self.locked_to(lock)} if lock else None,
                    "windows": [
                        {
                            "id": w.id,
                            "label": labels[w.id],
                            "remote": w.remote,
                            "stage": w.stage,
                            "showing": (
                                {"id": w.showing, "title": titles.get(w.showing, w.showing)}
                                if w.showing
                                else None
                            ),
                            "from": w.sent_from,
                            "from_window": w.sent_from_window,
                            "screen": w.screen,  # its monitor's size (CSS px) and pixel ratio
                            "hidden_panels": w.hidden_panels,  # no room for them there (#556)
                        }
                        # a headset (issue #795): what it can show (None: an old page)
                        | ({"pages": w.pages, "in_xr": w.in_xr} if w.kind == XR else {})
                        for w in wins
                    ],
                }
            )
        return out

    def summary(self, asking: str = "") -> str:
        """What each screen shows now, in lines for the assistant's instructions (issue #542: the
        assistant did not know that `rp-09` showed Diagnostics). `asking`: the device that asks."""
        lines, headsets = [], 0
        for d in self.listing():
            name = d["name"]
            if d["display_name"]:
                name = f'{name} ("{d["display_name"]}")'
            elif not d["named"]:
                name = f"{name} (an {UNNAMED.lower()} at {d['address'] or 'an unknown address'})"
            if d["lock"]:  # issue #782: the assistant can say it, and cannot change it
                mode = screen_locks.MODES[d["lock"]["mode"]]
                name += f" [{mode}, to {d['lock']['title']}]"
            headset = next((w for w in self.of(d["name"]) if w.kind == XR), None)
            headsets += headset is not None
            can = "no page can be opened on it"
            if headset and headset.pages is not None:
                listed = ", ".join(f"{t} ({p})" for p, t in headset.pages.items() if p != HUB)
                can = f"it can show only the hub and these pages: {listed}"
                if not headset.in_xr:
                    can += ". It is not in VR or AR now, so nothing opens on it"
            if d["remote"]:
                what = " and ".join(
                    "the Phone Remote" if w["showing"]["id"] == REMOTE else w["showing"]["title"]
                    for w in d["windows"]
                )
                kind = "a headset" if headset else "a phone"
                lines.append(f"- {name}: {what} ({kind}; {can})")
                continue
            shows = []
            for w in d["windows"]:
                what = (
                    w["showing"]["title"]
                    if w["showing"]
                    else "the start screen"
                    if w["stage"] == "start"
                    else "the hub (no page open)"
                )
                if w["showing"] and w["from"]:
                    what += f" (opened from {w['from']})"
                shows.append(f"{w['label']}: {what}" if w["label"] else what)
            worn = f" (a headset; {can})" if headset and headset.in_xr else ""
            lines.append(f"- {name}: {'; '.join(shows)}{worn}")
        out = "\n".join(lines) or "- none"
        if headsets > 1:
            out += '\nFor "the headset" with no name, ask which of the headsets.'
        asked = self.shown(asking) if asking else ""
        if asking and asking in {w.key for w in self.windows.values()}:
            out += f"\nThe person asks from {asking}" + (f' ("{asked}")' if asked != asking else "")
            out += "."
        return out

    def sent(self) -> list[dict]:
        """Modules that another device opened on these screens."""
        return [
            {
                "device": d["name"],
                "window": w["id"],
                "label": w["label"],
                "showing": w["showing"],
                "from": w["from"],
                "from_window": w["from_window"],
            }
            for d in self.listing()
            for w in d["windows"]
            if w["showing"] and (w["from"] or w["from_window"])
        ]

    # ---------- telling the pages ----------
    async def _send(self, w: Window, msg: dict) -> bool:
        try:
            await w.ws.send_str(json.dumps(msg))
            return True
        except (ConnectionError, RuntimeError) as e:  # closing: it drops out of the list itself
            log.info("device %s: couldn't send (%s)", w.device or w.id, e)
            return False

    async def broadcast(self) -> None:
        msg = {"type": "devices", "devices": self.listing()}
        await asyncio.gather(*(self._send(w, msg) for w in list(self.windows.values())))

    async def tell_all(self, msg: dict) -> None:
        """One message to every hub page (e.g. lab-os is off)."""
        await asyncio.gather(*(self._send(w, msg) for w in list(self.windows.values())))

    async def tell_here(self, msg: dict) -> None:
        """One message to every hub page on the brain's own computer (a swipe, quick job 113)."""
        await asyncio.gather(*(self._send(w, msg) for w in list(self.windows.values()) if w.here))

    def may_start(self, w: Window) -> bool:
        """May a tap or a card swipe on this window's start screen start lab-os (issue #531)?"""
        return w.here or w.address not in self.start_off

    async def tell_address(self, address: str, msg: dict) -> None:
        """One message to every hub page from this address (not on the brain's own computer)."""
        targets = [w for w in list(self.windows.values()) if w.address == address and not w.here]
        await asyncio.gather(*(self._send(w, msg) for w in targets))

    # ---------- one start for every start screen (quick job 139) ----------
    async def start(
        self,
        how: str = "tap",
        sender: str = "",
        sender_window: str = "",
        windows: list[str] | None = None,
        skip_here: bool = False,
        asker: Screen | None = None,
    ) -> int:
        """Start the start screen on every window that shows it (only `windows`, when given),
        except the sender's own window. A window that has already started does not change, and a
        Fully Locked device is left out (`left_out`). Returns how many windows got the start."""
        self._check(asker)
        how = how if how in ("tap", "card") else "tap"
        msg = {"type": "start", "how": how, "from": sender}
        targets = [
            w
            for w in list(self.windows.values())
            if w.stage == "start"
            and not w.remote
            and w.id != sender_window
            and (windows is None or w.id in windows)
            and not (skip_here and w.here)
            and not self.may_change(asker, w)
        ]
        sent = await asyncio.gather(*(self._send(w, msg | self._moved_to(w, HUB)) for w in targets))
        for w, ok in zip(targets, sent, strict=True):
            if ok:  # the page confirms when its startup ends; set here too, so the list is right
                w.set_stage("hub")
                self._idle_later(w)
        if targets:
            log.info("start: %d screen(s) from %s (%s)", sum(sent), sender or "the brain", how)
            await self.broadcast()
        return sum(sent)

    def running(self) -> bool:
        """A start is already running (issue #443): a hub page left its start screen more than
        SAME_START_S ago and still shows the hub. A start press now joins it: the same
        conversation, no second greeting. The screens of one start leave within that time."""
        now = time.monotonic()
        return any(
            w.stage == "hub" and not w.remote and now - w.hub_since >= SAME_START_S
            for w in self.windows.values()
        )

    def on_hub(self, besides: str = "") -> bool:
        """Another window (not `besides`) shows the hub (issue #498): Back on one screen then
        keeps the room's conversation."""
        return any(
            w.stage == "hub" and not w.remote and w.id != besides for w in self.windows.values()
        )

    async def to_start(
        self,
        windows: list[str],
        sender: str = "the Command Center",
        asker: Screen | None = None,
    ) -> int:
        """Put these windows back on their start screen (quick job 168): a window that has
        started gets `idle`; one on its start screen already does not change, and a Fully Locked
        device is left out (`left_out`). Returns how many."""
        self._check(asker)
        targets = [
            w
            for w in self.windows.values()
            if w.id in windows
            and w.stage != "start"
            and not w.remote
            and not self.may_change(asker, w)
        ]
        msg = {"type": "idle", "from": sender}
        # set before the message goes (issue #498): each page asks to clear the conversation at
        # once, and the others of this Back must not count as showing the hub. A page that can't
        # follow sends what it shows.
        for w in targets:
            w.set_stage("start")
            w.showing, w.sent_from, w.sent_from_window = None, "", ""
        sent = await asyncio.gather(
            *(self._send(w, msg | self._moved_to(w, START)) for w in targets)
        )
        if targets:
            log.info("to the start screen: %d screen(s) from %s", sum(sent), sender)
            await self.broadcast()
        return sum(sent)

    async def swipe(self) -> None:
        """The brain read a card swipe (quick job 113): its own computer's hub pages start as if
        the card was read there (with the greeting), and every other start screen starts too."""
        await self.tell_here({"type": "card"})
        await self.start("card", sender="the card reader", skip_here=True)

    async def rename(self, old: str, new: str) -> dict:
        """Give a device another device name (⚙ → This device): its settings move along, and
        every window of it opens again under the new name."""
        values = self.settings.rename(old, new)
        old, new = clean_name(old), clean_name(new)
        lock = self.locks.locks.pop(old, None)
        held = self.locks.locks.get(new)
        if lock and held and held.mode == FULL:  # a new name takes no Fully Locked off (#785)
            self.locks.keep()
        elif lock:  # the lock moves along (issue #782)
            lock.key = new
            self.locks.locks[new] = lock
            self.locks.keep()
        msg = {"type": "renamed", "device": new}
        await asyncio.gather(*(self._send(w, msg) for w in self.of(old)))
        return values

    async def push_settings(self, device: str, values: dict) -> None:
        msg = {"type": "settings", "settings": values}
        await asyncio.gather(*(self._send(w, msg) for w in self.of(device)))

    # ---------- open or close a module ----------
    def _choices(self, device: str) -> list[dict]:
        return next((d["windows"] for d in self.listing() if d["name"] == device), [])

    async def open_on(
        self,
        module: str,
        device: str,
        window: str = "",
        sender: str = "",
        sender_window: str = "",
        asker: Screen | None = None,
    ) -> dict:
        """Open a module on a device's hub. Returns {"ok": True, …}, or {"ok": False, "ask": […]}
        when the sender has to pick a monitor; raises DeviceError when it can't (also when
        `may_change` says no to `asker`)."""
        self._check(asker)
        titles = self.modules()
        if module not in titles:
            raise DeviceError(
                f"{module!r} isn't a page that opens on a device ({', '.join(titles)})"
            )
        device = self.resolve(device)
        others = [w for w in self.of(device) if w.id != sender_window]
        if others and not any(w.shows_pages for w in others):
            raise DeviceError(self.no_pages(others[0]))
        if window:
            wins = [w for w in others if w.shows_pages]
        else:
            wins = self.screens_of(device, besides=sender_window)
        if not wins:
            raise DeviceError(
                f"{self.shown(device)} doesn't have the hub open (only devices with the hub "
                "open can show a page: open it there first)"
            )
        self._check(asker, wins[0])  # a lock is for the whole device
        if window:
            target = next((w for w in wins if w.id == window), None)
            if target is None:
                raise DeviceError(f"that window of {device} closed in the meantime")
        else:
            if wins[0].kind == XR:  # before the question "replace it?"
                self._check_headset(wins[0], module)
            free = [w for w in wins if w.at_hub]
            if len(free) != 1:
                if free:
                    why = f"{device} has {len(free)} monitors free: which one?"
                elif len(wins) == 1:
                    shown = titles.get(wins[0].showing, wins[0].showing)
                    why = f"{device} is showing {shown}: replace it?"
                else:
                    why = f"{device} is showing something on every monitor: replace which one?"
                ask = [c for c in self._choices(device) if c["id"] != sender_window]
                for c in ask:
                    c["label"] = c["label"] or device
                return {"ok": False, "ask": ask, "message": why, "device": device}
            target = free[0]
        msg = {"type": "open", "module": module, "from": sender, "from_window": sender_window}
        if target.kind == XR:
            await self._ask_headset(target, msg, module)
        elif not await self._send(target, msg | self._moved_to(target, module)):
            raise DeviceError(f"{device} didn't answer: it may have just closed")
        # what it shows now (the page confirms with a state message; set here too, so the list
        # is right at once)
        target.showing, target.sent_from, target.sent_from_window = module, sender, sender_window
        target.set_stage("hub")
        self._idle_later(target)
        await self.broadcast()
        label = self.labels(device).get(target.id, "")
        shown = self.shown(device) if target.device else f"the {UNNAMED.lower()}"
        where = f"{shown} ({label})" if label else shown
        return {
            "ok": True,
            "device": device,
            "window": target.id,
            "label": label,
            "message": f"{titles[module]} is open on {where}.",
        }

    def no_pages(self, w: Window) -> str:
        what = "a headset in the VR hub" if w.kind == XR else "a phone (Phone Remote)"
        return f"{self.shown(w.key)} is {what}: no page opens on it"

    def _check_headset(self, w: Window, view: str) -> None:
        """May `view` (XR: the VR hub) come on this headset now (issue #795)? DeviceError: why
        not."""
        name = self.shown(w.key)
        if view != XR and view not in w.pages:
            can = ", ".join(title for page, title in w.pages.items() if page != HUB)
            title = self.modules().get(view, view)
            raise DeviceError(f"{title} has no VR version. {name} can show: {can}.")
        if not w.in_xr:
            raise DeviceError(
                f"{name} is not in VR or AR now. Put on the headset and press Enter VR or Enter AR."
            )
        if robots := self.drives(w):
            raise DeviceError(self._driven(name, robots))

    @staticmethod
    def _driven(name: str, robots: list[str]) -> str:
        what = " and ".join(robots) or "a robot"
        return f"Somebody drives {what} with {name}. Try again when they stop."

    async def _ask_headset(self, w: Window, msg: dict, view: str) -> None:
        """Send a headset a change to `view`, and wait until it says that it did it. Until then,
        nothing here changes. DeviceError: it did not. The check and the send have no wait between
        them; a robot that a person takes after it is refused by the headset itself."""
        self._check_headset(w, view)
        name, number = self.shown(w.key), secrets.token_urlsafe(6)
        lock = self.lock_of(w)
        if lock:
            msg = msg | {"lock": self._lock_to(lock, view)}
        answer = w.answers[number] = asyncio.get_running_loop().create_future()
        try:
            async with asyncio.timeout(ANSWER_S):
                sent = await self._send(w, msg | {"number": number})
                said = await answer if sent else None
        except TimeoutError:
            raise DeviceError(f"{name} did not answer. Put on the headset and try again.") from None
        finally:
            w.answers.pop(number, None)
        if said is None:
            raise DeviceError(f"{name} disconnected before it answered.")
        if said.get("ok") is not True:
            if said.get("why") == "drives":
                raise DeviceError(self._driven(name, self.drives(w)))
            if said.get("why") == "not_in_xr":
                w.in_xr = False
                self._check_headset(w, view)
            raise DeviceError(f"{name} could not show it.")
        self._moved_to(w, view)

    async def close_on(self, device: str, window: str, asker: Screen | None = None) -> dict:
        """Close the module on a device's window."""
        self._check(asker)
        device = self.resolve(device)
        target = next((w for w in self.of(device) if w.id == window), None)
        if target is None:
            raise DeviceError(f"that window of {device} isn't open any more")
        if not target.shows_pages:
            raise DeviceError(self.no_pages(target))
        self._check(asker, target)
        module, hub = target.showing, None
        if target.kind == XR:
            await self._ask_headset(target, {"type": "close"}, XR)
            hub = XR
        else:
            await self._send(target, {"type": "close"} | self._moved_to(target, HUB))
        target.showing, target.sent_from, target.sent_from_window = hub, "", ""
        await self.broadcast()
        return {"ok": True, "device": device, "module": module}

    # ---------- the Simulation page's screens (issue #564) ----------
    def simulate(self, devices: list) -> None:
        """Keep a window for each screen of the fake devices (`simulation.FakeDevice`): add the
        new ones, change the sizes, remove the ones that are gone (a tab open on one closes)."""
        want: dict[str, tuple[str, int, int, int]] = {}
        for d in devices:
            left = 0  # side by side, left to right, like a real device's monitors
            for i, (width, height) in enumerate(d.screens):
                want[sim_window_id(d.name, i)] = (d.name, width, height, left)
                left += width
        for wid, w in list(self.windows.items()):
            if w.simulated and wid not in want:
                self.windows.pop(wid)
                if w.idle_timer is not None:
                    w.idle_timer.cancel()
                if w.tab:  # its tab closes (no event loop in a plain test)
                    with contextlib.suppress(RuntimeError):
                        asyncio.get_running_loop().create_task(w.ws.close())
        for wid, (name, width, height, left) in want.items():
            w = self.windows.get(wid)
            if w is None or not w.simulated:
                w = Window(wid, name, NoPage(), "", simulated=True)
                self.windows[wid] = w
                lock = self.lock_of(w)
                if lock:  # the brain started again: it comes back to its activity (issue #782)
                    view = self._activity(w, lock).view
                    w.set_stage("start" if view == START else "hub")
                    w.showing = None if view in (START, HUB) else view
            w.screen = {"label": "", "left": float(left), "top": 0.0, "width": float(width)}
            w.screen |= {"height": float(height), "ratio": 1.0}

    def _idle_later(self, w: Window) -> None:
        """A simulated screen with no tab goes back to its start screen after the hub's reset
        time, as a real hub that nobody touches does."""
        if not w.simulated or w.tab:
            return
        if w.idle_timer is not None:
            w.idle_timer.cancel()
            w.idle_timer = None

        def back() -> None:
            w.idle_timer = None
            if w.tab or self.windows.get(w.id) is not w or self.lock_of(w):
                return
            w.set_stage("start")
            w.showing, w.sent_from, w.sent_from_window = None, "", ""
            asyncio.get_running_loop().create_task(self.broadcast())

        with contextlib.suppress(RuntimeError):  # no event loop (a plain test): it stays
            w.idle_timer = asyncio.get_running_loop().call_later(self.idle_after_s(), back)

    async def _show_again(
        self, w: Window, showing: str | None, sent_from: str, sent_window: str, stage: str
    ) -> None:
        """A simulated screen's tab opened: it shows what the screen showed before (issue #564)."""
        if showing:
            msg = {"type": "open", "module": showing, "from": sent_from, "from_window": sent_window}
            await self._send(w, msg)
        elif stage == "hub":
            await self._send(w, {"type": "start", "how": "tap", "from": ""})

    # ---------- the page's connection ----------
    def apply_state(self, w: Window, msg: dict) -> None:
        if w.kind == XR:  # the VR hub, or the window open in it (issue #782)
            if "pages" in msg:
                w.pages = clean_xr_pages(msg["pages"])
            if "in_xr" in msg:
                w.in_xr = msg["in_xr"] is True
            keep = ("screen", "showing", "from", "from_window")
            msg = {k: v for k, v in msg.items() if k in keep}
            if "showing" in msg:
                msg["showing"] = msg["showing"] or XR
        elif w.remote:  # it always shows its one page (issue #542): only its monitor's size changes
            msg = {k: v for k, v in msg.items() if k == "screen"}
        if msg.get("stage") in STAGES:
            w.set_stage(msg["stage"])
        if "showing" in msg:
            showing = msg.get("showing")
            w.showing = str(showing)[:40] if showing else None
            w.sent_from = str(msg.get("from") or "")[:32] if w.showing else ""
            w.sent_from_window = str(msg.get("from_window") or "")[:40] if w.showing else ""
            self._track(w)
        if isinstance(msg.get("hidden_panels"), list):
            w.hidden_panels = [str(p)[:40] for p in msg["hidden_panels"][:MAX_PANELS]]
        if isinstance(msg.get("screen"), dict) and not w.simulated:  # it keeps its size (#564)
            s = msg["screen"]
            w.screen = {
                "label": str(s.get("label") or "")[:40],
                **{k: _num(s.get(k)) for k in ("left", "top", "width", "height", "ratio")},
            }

    def _track(self, w: Window) -> None:
        """The activity list's "opened …" and "went back to the hub", from what the page itself
        reports. A page that wakes or changes pages reports nothing for a moment: "went back"
        waits BACK_QUIET_S, and a new page in that time cancels it."""
        if self.activity is None:
            return
        if w.back_timer is not None:
            w.back_timer.cancel()
            w.back_timer = None
        if w.showing:
            if w.showing != w.reported:
                title = self.modules().get(w.showing, w.showing)
                self._note(w, f"opened {title}" + (f" (from {w.sent_from})" if w.sent_from else ""))
            w.reported = w.showing
        elif w.reported:

            def back() -> None:
                w.reported, w.back_timer = None, None
                self._note(w, "went back to the hub")

            try:
                w.back_timer = asyncio.get_running_loop().call_later(BACK_QUIET_S, back)
            except RuntimeError:  # no event loop (a plain test): at once
                back()

    async def connection(self, request: web.Request) -> web.WebSocketResponse:
        """`/ws/hub-device?device=<name>&window=<id>`: one hub page, for as long as it's open."""
        raw_name = request.query.get("device", "")
        try:
            name = clean_name(raw_name) if raw_name else ""
        except DeviceError:
            name = ""
        here = on_this_computer(request)
        address = request.remote or ""
        found = ""  # the name the brain remembered for this address (quick job 132)
        try:
            if not here and not raw_name:
                name = found = self.settings.name_for(address)
            elif not here and name:
                self.settings.remember(address, name)
        except (OSError, DeviceError) as e:
            log.warning("device names by address: %s", e)
        wid = request.query.get("window", "")
        sim = self.windows.get(wid)  # a simulated screen's tab (issue #564): it takes it over
        if sim is not None and not (sim.simulated and not sim.tab and sim.device == name):
            sim = None
        if sim is None and (not WINDOW_ID.match(wid) or wid in self.windows):
            wid = "w-" + secrets.token_urlsafe(6)  # a copied tab keeps the same id
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        shown_before = None  # what the simulated screen showed: its tab shows it again
        if sim is not None:
            w, first = sim, False
            w.ws, w.tab = ws, True
            if w.idle_timer is not None:
                w.idle_timer.cancel()
                w.idle_timer = None
            shown_before = (w.showing, w.sent_from, w.sent_from_window, w.stage)
        else:
            w = Window(wid, name, ws, address, here=here, secure=request.secure)
            w.host = request.url.host or ""
            w.agent = request.headers.get("User-Agent", "")
            if request.query.get("kind") in (REMOTE, XR):  # the Phone Remote (issue #542), VR
                w.kind = w.showing = request.query["kind"]
                w.remote, w.stage = True, "hub"
            elif request.query.get("kind") == PAGE:  # a page a phone opened by its address
                path = request.query.get("page", "")[:80]
                w.remote, w.stage, w.kind = True, "hub", PAGE
                w.showing = self.page_ids().get(path) or path or PAGE
            first = not self.of(w.key)
        self.windows[wid] = w
        lock = None if here else self.locks.locks.get(w.key)
        if lock and address and lock.address != address:  # the router gave it another address
            lock.address = address
            self.locks.keep()
        log.info(  # a page connecting: the log file only (issue #593)
            "device %s connected (%s, window %s)",
            name or "(no name)",
            w.address,
            wid,
            extra=ROUTINE,
        )
        if first:
            self._note(w, f"opened {self._opened(w)}")
        try:
            settings = self.settings.get(w.key)
        except DeviceError:
            settings = {}
        if not name:  # only its sound, kept under its address key (quick job 169)
            settings = {k: v for k, v in settings.items() if k in UNNAMED_SETTINGS}
        await self._send(
            w,
            {
                "type": "welcome",
                "device": name,
                "key": w.key,  # its name, else its address key (its sound, quick job 169)
                "found": bool(found),  # the name came from the brain, not the address
                "display_name": self.shown(name) if name else "",
                "window": wid,
                "may_start": self.may_start(w),  # issue #531
                # issue #782; what it is locked to comes after its hello, which says its monitor
                "locked": self.lock_of(w) is not None,
                "settings": settings,
                "devices": self.listing(),
                "why_no_name": "" if name or not raw_name else clean_name_error(raw_name),
            },
        )
        if self.center_lock is not None and self.center_lock.waiting:
            await self.center_lock.greet(w)
        try:
            async for m in ws:
                if m.type != WSMsgType.TEXT:
                    continue
                try:
                    msg = json.loads(m.data)
                except ValueError:
                    continue
                if isinstance(msg, dict) and msg.get("type") in ("hello", "state"):
                    self.apply_state(w, msg)
                    hello = msg.get("type") == "hello"
                    await self._hold(w, at_once=hello)
                    await self.broadcast()
                    if shown_before is not None and hello:
                        if not self.lock_of(w):  # a locked one goes to its activity by itself
                            await self._show_again(w, *shown_before)
                        shown_before = None
                elif isinstance(msg, dict) and msg.get("type") == "start":
                    if not self.may_start(w):  # issue #531: a page cannot get around it
                        log.info("start refused: %s may not start lab-os", w.address)
                        await self._send(w, {"type": "may_start", "on": False})
                        continue
                    if self.may_change(Screen(w.address, w.key)):
                        continue  # a locked screen starts itself, and no other (issue #782)
                    # a person started this window: every other start screen starts too
                    who = self.shown(w.key) if w.device else w.address or "another device"
                    await self.start(str(msg.get("how", "tap")), sender=who, sender_window=wid)
                elif isinstance(msg, dict) and msg.get("type") == "opened":  # a headset's answer
                    answer = w.answers.get(str(msg.get("number")))
                    if answer is not None and not answer.done():
                        answer.set_result(msg)
                elif isinstance(msg, dict) and msg.get("type") == "card":
                    if self.center_lock is not None:  # it refuses a page that is not permitted
                        await self.center_lock.from_page(w, msg.get("number"))
        finally:
            for answer in w.answers.values():
                if not answer.done():
                    answer.set_result(None)
            if not w.simulated:
                self.windows.pop(wid, None)
            elif w.ws is ws:  # its tab closed: the brain keeps the screen (issue #564)
                w.ws, w.tab = NoPage(), False
                if w.stage == "hub":
                    self._idle_later(w)
            if w.back_timer is not None:
                w.back_timer.cancel()
            if w.hold_timer is not None:
                w.hold_timer.cancel()
                w.hold_timer = None
            log.info("device %s left (window %s)", name or "(no name)", wid, extra=ROUTINE)
            if not self.of(w.key):
                self._note(w, f"closed {self._opened(w)}")
            await self.broadcast()
        return ws


HUB_DEVICES = web.AppKey("hub_devices", HubDevices)


def screen_of(request: web.Request, device: str = "") -> Screen:
    """The device that sent this request. `device`: the name that its page gave."""
    return Screen(request.remote or "", device)


def on_this_computer(request: web.Request) -> bool:
    """Is the page on the brain's own computer: from a loopback address, or from the address it
    reached the brain at (`http://192.168.8.130:8080/` opened on the brain itself)."""
    remote = request.remote or ""
    if remote in ("127.0.0.1", "::1") or remote.startswith("127."):
        return True
    sock = request.transport.get_extra_info("sockname") if request.transport else None
    return bool(remote and sock and sock[0] == remote)


def address_key(address: str) -> str:
    """A device name for a page with none, from its address: `addr-192-168-8-167` (a device name's
    rules: lower case, digits and dashes, at most 32 characters; a long IPv6 address is hashed)."""
    plain = re.sub(r"[^a-z0-9]+", "-", (address or "unknown").lower()).strip("-")
    key = f"{ADDRESS_PREFIX}{plain}"
    if len(key) > 32:
        key = ADDRESS_PREFIX + hashlib.sha256(address.encode()).hexdigest()[:12]
    return key


def clean_display(text: str) -> str:
    """A display name as typed: one line, single spaces, no control characters."""
    return " ".join("".join(c if c.isprintable() else " " for c in str(text)).split())


def clean_xr_pages(pages) -> dict[str, str] | None:
    """A headset's own list of pages ([{"id", "title"}, …]) as id → title; None: not a list."""
    if not isinstance(pages, list):
        return None
    out = {}
    for page in pages[:MAX_XR_PAGES]:
        if isinstance(page, dict) and page.get("id"):
            out[str(page["id"])[:40]] = clean_display(page.get("title") or page["id"])[:60]
    return out


def clean_name_error(raw: str) -> str:
    try:
        clean_name(raw)
        return ""
    except DeviceError as e:
        return str(e)


def _place(w: Window) -> tuple:
    return (w.screen.get("left", 0), w.screen.get("top", 0), w.since)


def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0
