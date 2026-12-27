"""The Command Center's lock (issue #785): it opens with a PIN or a card.

The Command Center works only on the brain's own computer, and it gives the permissions, so with a
PIN set `/command-center` shows an unlock view first. With no PIN, nothing is locked.

- **The brain checks it.** `middleware` refuses every `/api/command-center…` address without the
  unlock, new ones too. An unlock is a random key in the browser's cookie; the brain keeps the
  valid ones only in memory, so a new start locks. No AI tool can unlock, set a PIN or add a card.
- **Tries**: 5 wrong ones (PIN and card together) make a wait of 30 s; each next one doubles it, up
  to 5 minutes. One try at a time. The count is kept in the file: a restart does not end a wait.
- **Cards**: a swipe counts only while an unlock view or Add a Card waits for it (they ask the
  brain every second). It comes from the brain's own reader (`card_reader.py`), from the keys of
  the page that waits, or from the hub's page on another computer: only a permitted one
  (`readers`), only over https, and that page sends a number only while something waits.
- **Private data**: a card's number and a PIN go only into the check. Never log them, and never put
  them in an answer. `local/command-center-lock.yaml` (owner only) keeps a salted `scrypt` hash of
  each, made with a random key from .env, because a student number is short.

What it is not: a person who can use the terminal or the files of this computer goes around it
(SAFETY.md)."""

import asyncio
import copy
import hashlib
import hmac
import logging
import os
import re
import secrets
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml
from aiohttp import web

from lab_os import config
from lab_os.hub import command_center
from lab_os.hub.app_state import HTTPS_PORT
from lab_os.hub.card_reader import Readers
from lab_os.hub.hub_devices import HUB_DEVICES, HubDevices, Window, clean_display
from lab_os.teleop.server import json_object

log = logging.getLogger(__name__)

FILE_NAME = "command-center-lock.yaml"
KEY_NAME = "LAB_OS_COMMAND_CENTER_KEY"  # in .env: a part of every hash
COOKIE = "lab_os_command_center"
COOKIE_S = 400 * 24 * 3600  # a closed browser stays unlocked; the brain's own list decides
PIN = re.compile(r"[0-9]{4,8}")
NUMBER = re.compile(r";?([0-9]{4,32})\??")  # a plain number, as card_reader.PLAIN
LOCK_AFTER = (0, 5, 10, 30, 60)  # minutes with no input; 0 = never
FREE_TRIES = 5
FIRST_WAIT_S, LONGEST_WAIT_S = 30, 300
WAITS_S = 3.5  # a view that asked this long ago still waits for a swipe (it asks every second)
OPENED_S = 15.0  # a card opened a view: it has this long to fetch its cookie
NAMING_S = 600.0  # Add a Card: a swiped card waits this long for its name
MAX_CARDS = 40
MAX_NAME = 40
MAX_OPEN = 50  # browsers with the unlock
SCRYPT = {"n": 2**14, "r": 8, "p": 1}

PREFIX = "/api/command-center"
UNLOCK, WAIT = f"{PREFIX}/unlock", f"{PREFIX}/unlock/wait"
RESET = "uv run lab-os command-center reset-pin"
WRONG_PIN = "Wrong PIN."
WRONG_CARD = "This card cannot open the Command Center."
LOCKED = "The Command Center is locked. Unlock it first."


class LockError(ValueError):
    """A request that the lock refuses; the message is a sentence for the page."""


# ---------- the hashes ----------
def lock_key(make: bool = False) -> str:
    """The random key from .env that every hash needs. `make`: make it the first time, as the
    Raspbot's `brain_key` does; "" when there is none."""
    if not os.environ.get(KEY_NAME) and make:
        key = secrets.token_urlsafe(32)
        try:
            config.save_env(KEY_NAME, key)
        except OSError as e:  # without the key, no PIN would work after a restart
            raise LockError(f"Not saved: the key cannot be written to .env ({e}).") from None
        os.environ[KEY_NAME] = key
        log.info("made the Command Center's key (%s in %s)", KEY_NAME, config.env_file())
    return os.environ.get(KEY_NAME, "")


def _scrypt(secret: str, salt: bytes) -> bytes:
    keyed = hmac.digest(lock_key().encode(), secret.encode(), "sha256")
    return hashlib.scrypt(keyed, salt=salt, dklen=32, **SCRYPT)


def make_hash(secret: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(secret, salt).hex()}"


def fits(secret: str, kept: str) -> bool:
    try:
        salt, want = (bytes.fromhex(p) for p in kept.split("$"))
    except ValueError:
        return False
    return hmac.compare_digest(_scrypt(secret, salt), want)


# ---------- the file ----------
@dataclass
class Card:
    id: str
    name: str
    opens: bool
    hash: str


@dataclass
class Kept:
    """What the file holds."""

    pin: str = ""  # its hash; "" = no PIN, so no lock
    lock_after: int = 0
    cards: list[Card] = field(default_factory=list)
    readers: list[str] = field(default_factory=list)  # addresses whose card reader may open it
    wrong: int = 0  # wrong tries since the last right one
    until: float = 0.0  # no try before this time (time.time())
    broken: bool = False  # the file is there, but it cannot be read: locked


def _clean(raw: dict) -> Kept:
    cards = [
        Card(str(c["id"]), str(c["name"]), c.get("opens") is True, str(c["hash"]))
        for c in raw.get("cards") or []
    ]
    after = raw.get("lock_after")
    return Kept(
        pin=str(raw.get("pin") or ""),
        lock_after=after if after in LOCK_AFTER else 0,
        cards=cards,
        readers=[str(a) for a in raw.get("readers") or []],
        wrong=int(raw.get("wrong") or 0),
        until=float(raw.get("until") or 0),
    )


class LockFile:
    """`local/command-center-lock.yaml`. Read again when it changed: `reset-pin` writes it from
    another process while the brain runs."""

    def __init__(self, path: Callable[[], Path] | None = None):
        self._path = path or (lambda: config.local_dir() / FILE_NAME)
        self._seen: tuple | None = None
        self._kept = Kept()

    def read(self) -> Kept:
        """A copy of what the file holds. A file that cannot be read keeps the lock on."""
        p = self._path()
        try:
            st = p.stat()
        except FileNotFoundError:
            return Kept()
        except OSError as e:
            log.warning("%s: %s; the Command Center stays locked", p, e)
            return Kept(broken=True)
        seen = (str(p), st.st_mtime_ns, st.st_size, st.st_ino)
        if seen != self._seen:
            try:
                self._kept = _clean(config.parse_yaml(p.read_text()) or {})
            except (OSError, yaml.YAMLError, AttributeError, KeyError, TypeError, ValueError) as e:
                # the kind of the error only: a parser's message can quote the file
                log.warning(
                    "%s cannot be read (%s); the Command Center stays locked", p, type(e).__name__
                )
                self._kept = Kept(broken=True)
            self._seen = seen
        return copy.deepcopy(self._kept)

    def change(self, do: Callable[[Kept], None]) -> Kept:
        """Read, change and write the file. LockError: nothing changed."""
        kept = self.read()
        if kept.broken:
            raise LockError(f"The lock's file cannot be read. Run: {RESET}")
        do(kept)
        self._write(kept)
        return kept

    def _write(self, kept: Kept) -> None:
        p = self._path()
        head = (
            "# The Command Center's lock (issue #785): hashes of its PIN and its cards.\n"
            f"# Written by the brain. The PIN is forgotten: {RESET}\n"
        )
        data = {k: v for k, v in asdict(kept).items() if k != "broken"}
        tmp = p.with_suffix(".tmp")
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp.unlink(missing_ok=True)  # an old one keeps its own permissions
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                f.write(head + yaml.safe_dump(data, sort_keys=True, allow_unicode=True))
            tmp.replace(p)
        except OSError as e:
            raise LockError(f"Not saved: {e.strerror or e}.") from None

    def reset_pin(self) -> str:
        """`lab-os command-center reset-pin`: the PIN goes, the cards stay. A sentence."""
        p = self._path()
        kept = self.read()
        if kept.broken:
            aside = p.with_suffix(".broken")
            try:
                p.replace(aside)
            except OSError as e:
                raise LockError(f"{p} cannot be moved: {e.strerror or e}.") from None
            return f"The PIN is removed. The file was damaged, so the cards are gone too ({aside})."
        if not kept.pin:
            return "There is no PIN."

        def do(k: Kept) -> None:
            k.pin, k.wrong, k.until = "", 0, 0.0

        self.change(do)
        return (
            "The PIN is removed. The Command Center opens without a lock until you set a new PIN."
        )


def reset_pin() -> str:
    """The PIN of this place's brain, and of its test mode (each has its own file)."""
    folder = config.active_dir()
    said = LockFile(lambda: config.real_local_dir(folder) / FILE_NAME).reset_pin()
    test = folder / config.SIMULATION / FILE_NAME
    if test.exists():
        said += f" The test mode: {LockFile(lambda: test).reset_pin()}"
    return said


# ---------- the lock ----------
@dataclass
class View:
    """An unlock view that waits for a card."""

    until: float
    opened: bool = False
    said: dict | None = None  # the answer to a card that did not open it


@dataclass
class Adding:
    """Add a Card: it waits for a swipe, then for a name."""

    id: str
    until: float
    hash: str = ""
    said: str = ""


class CenterLock:
    def __init__(
        self,
        hub: HubDevices,
        file: LockFile | None = None,
        now: Callable[[], float] = time.time,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.hub, self.file = hub, file or LockFile()
        self.now, self.clock = now, clock
        self.open: dict[str, float] = {}  # each unlocked browser's key → its last input
        self.views: dict[str, View] = {}
        self.adding: Adding | None = None
        self.readers = Readers()  # the brain's own card readers (card_reader.run fills it)
        self._one = asyncio.Lock()  # one check at a time: two tries together count as two
        self._told = False  # the other computers know that something waits
        self._timer: asyncio.TimerHandle | None = None
        self._again: asyncio.Task | None = None
        # the tries again, for a file that cannot be written (a full disk): the wait holds
        self._wrong, self._until = 0, 0.0

    # ---------- who has the unlock
    def locked(self, key: str) -> bool:
        """Is the Command Center locked for the browser with this key?"""
        kept = self.file.read()
        if kept.broken:  # nobody knows its PIN or its Lock After: locked, also an open browser
            return True
        if not kept.pin:
            return False
        last = self.open.get(key)
        if last is None:
            return True
        if kept.lock_after and self.clock() - last >= kept.lock_after * 60:
            del self.open[key]
            log.info("command center: locked after %d minutes with no input", kept.lock_after)
            return True
        return False

    def give(self) -> str:
        key = secrets.token_urlsafe(32)
        self.open[key] = self.clock()
        while len(self.open) > MAX_OPEN:
            del self.open[min(self.open, key=self.open.get)]
        return key

    def touch(self, key: str) -> None:
        if key in self.open:
            self.open[key] = self.clock()

    def lock_now(self) -> None:
        self.open.clear()
        self.views.clear()
        self.adding = None
        log.info("command center: locked")

    # ---------- the tries
    def wait_s(self, kept: Kept) -> int:
        """The seconds until the next try (a clock that was set back makes no longer wait)."""
        left = min(max(kept.until, self._until) - self.now(), LONGEST_WAIT_S)
        return max(0, -int(-left // 1))

    async def attempt(self, pin: str = "", card: str = "") -> dict:
        """One try with a PIN or a card: {"ok", "message", "left": seconds to wait}."""
        async with self._one:
            kept = self.file.read()
            if kept.broken:
                raise LockError(f"The lock's file cannot be read. Run: {RESET}")
            if not kept.pin:
                return {"ok": True, "message": "", "left": 0}
            if not lock_key():
                raise LockError(f"{KEY_NAME} is not in .env, so no PIN works. Run: {RESET}")
            if left := self.wait_s(kept):
                return {"ok": False, "message": "Too many wrong tries.", "left": left}
            if card:
                right = await asyncio.to_thread(self._opens, card, kept.cards)
            else:
                right = await asyncio.to_thread(fits, f"pin:{pin}", kept.pin)
            if right:
                if kept.wrong or self._wrong:
                    self._count(0, 0.0)
                log.info("command center: unlocked with %s", "a card" if card else "the PIN")
                return {"ok": True, "message": "", "left": 0}
            wrong = max(kept.wrong, self._wrong) + 1
            wait = 0
            if wrong >= FREE_TRIES:
                wait = min(FIRST_WAIT_S * 2 ** min(wrong - FREE_TRIES, 10), LONGEST_WAIT_S)
            self._count(wrong, self.now() + wait if wait else 0.0)
            log.info("command center: a wrong try (%d)", wrong)
            message = WRONG_CARD if card else WRONG_PIN
            return {"ok": False, "message": message, "left": wait}

    def _count(self, wrong: int, until: float) -> None:
        self._wrong, self._until = wrong, until

        def do(k: Kept) -> None:
            k.wrong, k.until = wrong, until

        try:
            self.file.change(do)
        except LockError as e:
            log.warning("command center: the count of the wrong tries: %s", e)

    @staticmethod
    def _opens(number: str, cards: list[Card]) -> bool:
        return any([fits(f"card:{number}", c.hash) for c in cards if c.opens])

    # ---------- the swipes
    def _alive(self) -> None:
        now = self.clock()
        self.views = {i: v for i, v in self.views.items() if v.until > now}
        if self.adding and self.adding.until <= now:
            self.adding = None

    @property
    def waiting(self) -> bool:
        """Does an unlock view or Add a Card wait for a swipe now?"""
        self._alive()
        if self.adding and not self.adding.hash:
            return True
        return any(not v.opened for v in self.views.values())

    async def swipe(self, data: str) -> bool:
        """A card was swiped on a reader. False: nothing waits, so the swipe is not for the lock."""
        if not self.waiting:
            return False
        got = NUMBER.fullmatch(data)
        if not got:
            return True
        number = got.group(1)
        if self.adding and not self.adding.hash:
            await self.add_swipe(self.adding, number)
        else:
            views = [v for v in self.views.values() if not v.opened]
            try:
                r = await self.attempt(card=number)
            except LockError as e:
                r = {"ok": False, "message": str(e), "left": 0}
            for v in views:
                if r["ok"]:
                    v.opened, v.until = True, self.clock() + OPENED_S
                else:
                    v.said = r
        await self.tell()
        return True

    async def add_swipe(self, adding: Adding, number: str) -> None:
        cards = self.file.read().cards
        same = await asyncio.to_thread(
            lambda: next((c for c in cards if fits(f"card:{number}", c.hash)), None)
        )
        if same:
            adding.said = f"This card is already in the list: {same.name}."
            return
        adding.hash = await asyncio.to_thread(make_hash, f"card:{number}")
        adding.until, adding.said = self.clock() + NAMING_S, ""

    def may_read(self, w: Window) -> bool:
        """May the hub page `w`, on another computer, send a card's number?"""
        return (
            w.secure
            and not w.here
            and not w.remote
            and bool(w.address)
            and w.address in self.file.read().readers
        )

    async def from_page(self, w: Window, data) -> None:
        """A number from the hub page of another computer."""
        if not self.may_read(w):
            log.info("a card's number from %s refused: its card reader is not permitted", w.address)
        elif not (isinstance(data, str) and await self.swipe(data)):
            log.info("a card's number from %s refused: nothing waits for a card", w.address)

    async def tell(self) -> None:
        """Tell the permitted pages when something starts or stops waiting for a card."""
        waits = self.waiting
        if self._timer:
            self._timer.cancel()
            self._timer = None
        if waits:  # a view that closed says nothing: look again when it is too old
            loop = asyncio.get_running_loop()

            def again() -> None:
                self._again = loop.create_task(self.tell())

            self._timer = loop.call_later(WAITS_S, again)
        if waits != self._told:
            self._told = waits
            await asyncio.gather(*(self.greet(w, waits) for w in list(self.hub.windows.values())))

    def close(self) -> None:
        if self._timer:
            self._timer.cancel()

    async def greet(self, w: Window, waits: bool | None = None) -> None:
        """One page: does something wait for a card? A new page, or a changed switch, asks too."""
        if self.may_read(w):
            on = self.waiting if waits is None else waits
            await self.hub._send(w, {"type": "card_wait", "on": on})

    def card_ready(self) -> dict:
        """Is there a reader for "or swipe your card"? `ready`: the brain or another computer's
        page reads it. `keys`: the view itself must take the keys, so it needs the focus (a
        browser cannot see if a reader is there: a card in the list says that the place has one).
        """
        ready = bool(self.readers.reading) or any(
            self.may_read(w) for w in list(self.hub.windows.values())
        )
        here = sys.platform != "linux" or bool(self.readers.refused)
        return {"ready": ready, "keys": here and any(c.opens for c in self.file.read().cards)}


CENTER_LOCK = web.AppKey("center_lock", CenterLock)


# ---------- the endpoints ----------
def _key(request: web.Request) -> str:
    return request.cookies.get(COOKIE, "")


def _no(message: str, status: int = 400, **more) -> web.Response:
    return web.json_response({"ok": False, "message": message, **more}, status=status)


def _opened(lock: CenterLock, body: dict) -> web.Response:
    """The answer that unlocks this browser."""
    r = web.json_response(body)
    r.set_cookie(COOKIE, lock.give(), max_age=COOKIE_S, httponly=True, samesite="Lax", path="/")
    return r


@web.middleware
async def middleware(request: web.Request, handler):
    """Every address of the Command Center: only on the brain's own computer, and unlocked."""
    path = request.path
    if path != PREFIX and not path.startswith(f"{PREFIX}/"):
        return await handler(request)
    if (no := command_center._brain_only(request)) is not None:
        return no
    if path not in (UNLOCK, WAIT) and request.app[CENTER_LOCK].locked(_key(request)):
        return _no(LOCKED, 403, locked=True)
    try:
        return await handler(request)
    except LockError as e:
        return _no(str(e))


def is_locked(request: web.Request) -> bool:
    return request.app[CENTER_LOCK].locked(_key(request))


async def api_unlock(request: web.Request) -> web.Response:
    """{"pin"} or {"card"} (the keys that the unlock view took)."""
    lock, body = request.app[CENTER_LOCK], await json_object(request)
    pin, card = str(body.get("pin") or "")[:64], str(body.get("card") or "")[:64]
    if card:
        got = NUMBER.fullmatch(card)
        card = got.group(1) if got else ""
    if not pin and not card:
        return _no("Type the PIN.")
    r = await lock.attempt(pin, card)
    return _opened(lock, r) if r["ok"] else web.json_response(r, status=403)


async def api_wait(request: web.Request) -> web.Response:
    """The unlock view asks every second: {"id", "on"}. On: it waits for a card. The answer says
    if it is open now, what the last card did, and how long to wait."""
    lock, body = request.app[CENTER_LOCK], await json_object(request)
    vid = str(body.get("id") or "")[:40]
    if not is_locked(request):
        lock.views.pop(vid, None)
        await lock.tell()
        return web.json_response({"open": True})
    lock._alive()
    view = lock.views.get(vid)
    if view and view.opened:
        del lock.views[vid]
        return _opened(lock, {"open": True})
    said = view.said if view else None
    if vid and body.get("on") is True:
        # the same view goes on: a card that is checked at this moment answers in it
        view = lock.views.setdefault(vid, View(0.0))
        view.until, view.said = lock.clock() + WAITS_S, None
    else:
        lock.views.pop(vid, None)
    await lock.tell()
    kept = lock.file.read()
    broken = f"The lock's file cannot be read. Run: {RESET}" if kept.broken else ""
    return web.json_response(
        {
            "open": False,
            "said": (said or {}).get("message", "") or broken,
            "left": lock.wait_s(kept),
            "card": lock.card_ready(),
        }
    )


def _state(request: web.Request) -> dict:
    """What the Access window and the devices' switches show. No hash."""
    lock = request.app[CENTER_LOCK]
    kept, port = lock.file.read(), request.app.get(HTTPS_PORT, 0)
    plain: dict[str, str] = {}  # each address that shows the hub over http → its secure address
    secure = set()
    for w in list(lock.hub.windows.values()):
        if w.here or w.remote or not w.address:
            continue
        if w.secure:
            secure.add(w.address)
        elif port and w.host:
            name = f"?device={w.device}" if w.device else ""
            plain[w.address] = f"https://{w.host}:{port}/{name}"
        else:
            plain[w.address] = ""
    return {
        "ok": True,
        "pin": bool(kept.pin),
        "lock_after": kept.lock_after,
        "cards": [{"id": c.id, "name": c.name, "opens": c.opens} for c in kept.cards],
        "readers": kept.readers,
        "plain": {a: url for a, url in plain.items() if a not in secure},
    }


async def api_access(request: web.Request) -> web.Response:
    return web.json_response(_state(request))


async def api_input(request: web.Request) -> web.Response:
    """A person uses the Command Center: Lock After counts from now."""
    request.app[CENTER_LOCK].touch(_key(request))
    return web.json_response({"ok": True})


async def api_lock_now(request: web.Request) -> web.Response:
    lock = request.app[CENTER_LOCK]
    if not lock.file.read().pin:
        return _no("Set a PIN first.")
    lock.lock_now()
    await lock.tell()
    return web.json_response({"ok": True})


async def api_pin(request: web.Request) -> web.Response:
    """{"pin": "1234"} sets or changes it; {"pin": ""} removes it (the cards stay)."""
    lock, body = request.app[CENTER_LOCK], await json_object(request)
    pin = body.get("pin")
    if not isinstance(pin, str) or (pin and not PIN.fullmatch(pin)):
        return _no("A PIN has 4 to 8 digits.")
    async with lock._one:
        if pin:
            lock_key(make=True)
        made = await asyncio.to_thread(make_hash, f"pin:{pin}") if pin else ""
        if is_locked(request):  # Lock Now in another window, in the meantime
            return _no(LOCKED, 403, locked=True)
        first = not lock.file.read().pin

        def do(k: Kept) -> None:
            k.pin, k.wrong, k.until = made, 0, 0.0

        lock.file.change(do)
        lock._wrong, lock._until = 0, 0.0
    log.info("command center: the PIN is %s", "set" if pin else "removed")
    if not pin or first:
        lock.open.clear()
    # the browser that sets the first PIN stays open; every other one is locked
    return _opened(lock, _state(request)) if pin and first else web.json_response(_state(request))


async def api_lock_after(request: web.Request) -> web.Response:
    lock, body = request.app[CENTER_LOCK], await json_object(request)
    minutes = body.get("minutes")
    if isinstance(minutes, bool) or minutes not in LOCK_AFTER:
        return _no("Lock After can be Never, 5, 10, 30 or 60 minutes.")
    lock.touch(_key(request))
    lock.file.change(lambda k: setattr(k, "lock_after", int(minutes)))
    return web.json_response(_state(request))


async def api_add(request: web.Request) -> web.Response:
    """Add a Card: {"id", "on"} every second (the answer: `swiped`, `message`); with "card", the
    keys that the window took; with "name" and "opens", the swiped card goes in the list."""
    lock, body = request.app[CENTER_LOCK], await json_object(request)
    aid = str(body.get("id") or "")[:40]
    kept = lock.file.read()
    if not aid:
        return _no("Press Add a Card first.")
    if not kept.pin:
        return _no("Set a PIN first.")
    lock._alive()
    mine = lock.adding if lock.adding and lock.adding.id == aid else None
    if body.get("on") is False:
        if mine:
            lock.adding = None
        await lock.tell()
        return web.json_response({"ok": True})
    if "name" in body:
        if not mine or not mine.hash:
            return _no("Swipe the card again.")
        name, opens, made = _card_name(body["name"]), body.get("opens") is not False, mine.hash
        lock.file.change(
            lambda k: k.cards.append(Card(secrets.token_urlsafe(6), name, opens, made))
        )
        lock.adding = None
        return web.json_response(_state(request))
    if lock.adding and not mine:
        return _no("Another window adds a card now.")
    if len(kept.cards) >= MAX_CARDS:
        return _no(f"The list has {MAX_CARDS} cards. Remove one first.")
    if mine is None:
        mine = lock.adding = Adding(aid, 0.0)
    if not mine.hash:
        mine.until = lock.clock() + WAITS_S
    if "card" in body and not mine.hash:
        await lock.swipe(str(body["card"])[:64])
    await lock.tell()
    return web.json_response({"ok": True, "swiped": bool(mine.hash), "message": mine.said})


def _card_name(raw) -> str:
    name = clean_display(raw if isinstance(raw, str) else "")
    if not 0 < len(name) <= MAX_NAME:
        raise LockError(f"Type a name of up to {MAX_NAME} characters.")
    return name


async def api_card(request: web.Request) -> web.Response:
    """{"id"} with "name", "opens" or "remove": change a card of the list."""
    lock, body = request.app[CENTER_LOCK], await json_object(request)
    cid = str(body.get("id") or "")
    if not any(c.id == cid for c in lock.file.read().cards):
        return _no("That card is not in the list.")
    name = _card_name(body["name"]) if "name" in body else None

    def do(k: Kept) -> None:
        if body.get("remove") is True:
            k.cards = [c for c in k.cards if c.id != cid]
        for c in k.cards:
            if c.id == cid:
                c.name = name or c.name
                if isinstance(body.get("opens"), bool):
                    c.opens = body["opens"]

    lock.file.change(do)
    return web.json_response(_state(request))


async def api_reader(request: web.Request) -> web.Response:
    """{"addresses", "allowed"}: may the card reader of those devices open the Command Center?"""
    got = await command_center._addresses_body(request)
    if isinstance(got, web.Response):
        return got
    lock, (addresses, allowed) = request.app[CENTER_LOCK], got
    pages = [w for w in lock.hub.windows.values() if w.address in addresses]
    if not allowed:  # before the change: afterwards they hear nothing
        await asyncio.gather(*(lock.greet(w, False) for w in pages))

    def do(k: Kept) -> None:
        k.readers = [a for a in k.readers if a not in addresses]
        if allowed:
            k.readers += list(dict.fromkeys(addresses))

    lock.file.change(do)
    if allowed:
        await asyncio.gather(*(lock.greet(w) for w in pages))
    return web.json_response(_state(request))


def add_to(app: web.Application) -> None:
    """The lock, its middleware and its addresses. After HUB_DEVICES."""
    hub = app[HUB_DEVICES]
    lock = app[CENTER_LOCK] = CenterLock(hub)
    hub.center_lock = lock
    app.middlewares.append(middleware)

    async def close(_app: web.Application) -> None:
        lock.close()

    app.on_cleanup.append(close)
    post, access = app.router.add_post, f"{PREFIX}/access"
    post(UNLOCK, api_unlock)
    post(WAIT, api_wait)
    app.router.add_get(access, api_access)
    post(f"{access}/input", api_input)
    post(f"{access}/lock-now", api_lock_now)
    post(f"{access}/pin", api_pin)
    post(f"{access}/lock-after", api_lock_after)
    post(f"{access}/add", api_add)
    post(f"{access}/card", api_card)
    post(f"{access}/reader", api_reader)
