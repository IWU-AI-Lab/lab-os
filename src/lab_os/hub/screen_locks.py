"""Screen locks (issue #782): a person keeps a device on one activity.

A lock is only about where a screen can go. It never changes what a person can do there: driving,
the assistant and every permission stay as they are. The Command Center sets it for a whole device,
with all its windows:

- **Visitor Lock**: the person at the device cannot leave the activity, and cannot change another
  screen. Another device can put another activity on it; it stays locked, on the new one.
- **Fully Locked**: the same, and nobody changes what it shows before a person unlocks it.

Here: the modes, and what each window shows, kept in the place's `local/screen-locks.yaml`, so a
restart keeps them. The rules are in `HubDevices` (`may_change`, the one function that every change
of a screen asks), and each page keeps itself on its activity (/web/lock.js)."""

import copy
import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

from lab_os import config

log = logging.getLogger(__name__)

FILE_NAME = "screen-locks.yaml"
UNLOCKED, VISITOR, FULL = "unlocked", "visitor", "full"
MODES = {UNLOCKED: "Unlocked", VISITOR: "Visitor Lock", FULL: "Fully Locked"}
MAX_SHOWN = 8  # the windows of one device that a lock remembers


@dataclass
class Activity:
    """What one window of a locked device shows."""

    window: str  # its window id (a new one after the browser starts again)
    kind: str  # hub, remote (the Phone Remote), page (a phone's page) or xr (a headset)
    view: str  # a page's or a hub window's id, "hub", or "start" (the hub's start screen)
    left: float = 0.0  # its monitor's place: which window is which after a restart
    top: float = 0.0


@dataclass
class Lock:
    key: str  # the device's name, else its address key, as the Command Center lists it
    mode: str
    address: str = ""  # another name in the page's address does not take the lock off
    shown: list[Activity] = field(default_factory=list)


def _read_lock(key: str, raw: dict) -> Lock | None:
    if not isinstance(raw, dict) or raw.get("mode") not in (VISITOR, FULL):
        return None
    shown = []
    for a in raw.get("shown") or []:
        if isinstance(a, dict) and a.get("view"):
            shown.append(
                Activity(
                    str(a.get("window") or ""),
                    str(a.get("kind") or "hub"),
                    str(a["view"]),
                    float(a.get("left") or 0),
                    float(a.get("top") or 0),
                )
            )
    return Lock(key, raw["mode"], str(raw.get("address") or ""), shown[:MAX_SHOWN])


class ScreenLocks:
    """The locked devices, from the file; every change is written at once."""

    def __init__(self, path: Callable[[], Path] | None = None):
        self._path = path or (lambda: config.local_dir() / FILE_NAME)
        self._locks: dict[str, Lock] | None = None  # read at the first look

    @property
    def locks(self) -> dict[str, Lock]:
        if self._locks is None:
            self._locks = self._read()
        return self._locks

    def _read(self) -> dict[str, Lock]:
        p = self._path()
        try:
            raw = config.parse_yaml(p.read_text()) if p.is_file() else None
            devices = raw.get("devices") if isinstance(raw, dict) else None
            found = [_read_lock(str(k), v) for k, v in (devices or {}).items()]
        except (OSError, yaml.YAMLError, AttributeError, TypeError, ValueError) as e:
            log.warning("%s: %s; no screen is locked", p, e)
            return {}
        return {lock.key: lock for lock in found if lock}

    def _write(self) -> None:
        p = self._path()
        head = (
            "# The screen locks (issue #782): each locked device and what its windows show.\n"
            "# Written by the brain; set them in the Command Center.\n"
        )
        data = {
            k: {n: v for n, v in asdict(lock).items() if n != "key"}
            for k, lock in self.locks.items()
        }
        tmp = p.with_suffix(".tmp")
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(head + yaml.safe_dump({"devices": data}, sort_keys=True, allow_unicode=True))
        tmp.replace(p)

    def find(self, key: str = "", address: str = "") -> Lock | None:
        """The lock of the device with this name (or address key), or at this address."""
        if key and key in self.locks:
            return self.locks[key]
        if not address:
            return None
        return next((lock for lock in self.locks.values() if lock.address == address), None)

    def change(self, do: Callable[[dict[str, Lock]], None]) -> None:
        """Change the locks and keep them. OSError: not kept, so nothing changed."""
        before = copy.deepcopy(self.locks)
        do(self.locks)
        try:
            self._write()
        except OSError:
            self._locks = before
            raise

    def keep(self) -> None:
        """Write what a locked window shows now; a problem is only logged (the lock itself is
        on)."""
        try:
            self._write()
        except OSError as e:
            log.warning("screen locks: not saved (%s)", e)
