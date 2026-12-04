"""The Simulation page's fake devices (issue #564; the test mode is `lab-os serve --simulate`,
issue #563).

- **Fake screens:** a fake device has a name (its `?device=` name), one or more screens (each with
  its own width and height in CSS pixels), a fake microphone and a fake speaker. Each screen is a
  hub window that the brain keeps by itself (`HubDevices.simulate`), so the Command Center, the
  hub's Devices panel, "Open on…" and "Set Up the Room" see it. The page's Open button shows that
  screen's hub in a new tab, at its size.
- **The start set:** the devices of the room's layout (`room.yaml`), with a size that fits each
  name (the Newline, the Pi touchscreens, a desktop screen).
- **Robots and cameras:** the simulated ones of #563. Each can be unplugged and plugged in again.

Everything is kept in the test mode's folder (`simulation/simulation.yaml`, never `local/`).
Reset clears that folder and starts again from the real config.
"""

import logging
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from lab_os import config

log = logging.getLogger(__name__)

FILE_NAME = "simulation.yaml"
NAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$")  # a device name (hub_devices.NAME)
MAX_DEVICES = 16
MAX_SCREENS = 4
MIN_PX, MAX_PX = 200, 7680
KEEP_ON_RESET = ("logs",)  # the brain's log file is open there: Reset keeps it

# The sizes to choose from (CSS pixels). The builder checks the Pi touchscreen in the lab.
PRESETS = (
    {"id": "newline", "title": "Newline", "width": 1600, "height": 900},
    {"id": "pi-touch", "title": "Pi touchscreen", "width": 800, "height": 480},
    {"id": "desktop", "title": "Desktop screen", "width": 1920, "height": 1080},
    {"id": "phone", "title": "Phone", "width": 412, "height": 915},
    {"id": "quest", "title": "Quest browser", "width": 1280, "height": 720},
)
SIZE_OF = {p["id"]: (p["width"], p["height"]) for p in PRESETS}


class SimulationError(ValueError):
    """A change the page can't make; the message says why."""


@dataclass
class FakeDevice:
    name: str
    screens: list[tuple[int, int]] = field(default_factory=lambda: [SIZE_OF["desktop"]])
    mic: bool = True  # False: its microphone is unplugged
    speaker: bool = True  # False: its speaker is unplugged

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "screens": [{"width": w, "height": h} for w, h in self.screens],
            "mic": self.mic,
            "speaker": self.speaker,
        }


@dataclass
class State:
    devices: list[FakeDevice] = field(default_factory=list)
    unplugged: set[str] = field(default_factory=set)  # robots and cameras that are unplugged

    def device(self, name: str) -> FakeDevice | None:
        return next((d for d in self.devices if d.name == name), None)

    def as_dict(self) -> dict:
        return {
            "devices": [d.as_dict() for d in self.devices],
            "unplugged": sorted(self.unplugged),
        }


def size_for(name: str) -> tuple[int, int]:
    """A screen size that fits a device's name (the start set from room.yaml)."""
    if "newline" in name:
        return SIZE_OF["newline"]
    if name.startswith("pi"):
        return SIZE_OF["pi-touch"]
    if "quest" in name:
        return SIZE_OF["quest"]
    if "phone" in name:
        return SIZE_OF["phone"]
    return SIZE_OF["desktop"]


def start_set() -> State:
    """The devices of the room's layout (room.yaml), each with one screen."""
    from lab_os.hub.room import load_layout

    try:
        names = [n.strip().lower() for n, _ in load_layout()]
    except config.ConfigError as e:
        log.warning("simulation: no start set from the room's layout (%s)", e)
        names = []
    devices, seen = [], set()
    for name in names:
        if NAME.match(name) and name not in seen and len(devices) < MAX_DEVICES:
            seen.add(name)
            devices.append(FakeDevice(name, [size_for(name)]))
    return State(devices)


def _px(v, what: str) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise SimulationError(f"The {what} must be a whole number of pixels.") from None
    if not MIN_PX <= n <= MAX_PX:
        raise SimulationError(f"The {what} must be from {MIN_PX} to {MAX_PX} pixels.")
    return n


def parse_devices(raw) -> list[FakeDevice]:
    """The page's list of fake devices, checked. SimulationError says what is wrong."""
    if not isinstance(raw, list):
        raise SimulationError("Send the devices as a list.")
    if len(raw) > MAX_DEVICES:
        raise SimulationError(f"At most {MAX_DEVICES} fake devices.")
    out, seen = [], set()
    for d in raw:
        if not isinstance(d, dict):
            raise SimulationError("Each device must have a name and screens.")
        name = str(d.get("name") or "").strip().lower()
        if not NAME.match(name):
            raise SimulationError(
                f"{name or 'An empty name'} is not a device name: use lowercase letters, digits "
                "and dashes (newline, pi-1), up to 32."
            )
        if name in seen:
            raise SimulationError(f"Two devices have the name {name}.")
        seen.add(name)
        screens = d.get("screens")
        if not isinstance(screens, list) or not 1 <= len(screens) <= MAX_SCREENS:
            raise SimulationError(f"{name}: a device has 1 to {MAX_SCREENS} screens.")
        sizes = []
        for s in screens:
            s = s if isinstance(s, dict) else {}
            sizes.append((_px(s.get("width"), "width"), _px(s.get("height"), "height")))
        out.append(
            FakeDevice(name, sizes, d.get("mic") is not False, d.get("speaker") is not False)
        )
    return out


def path() -> Path:
    return config.local_dir() / FILE_NAME


_cache: tuple[Path, State] | None = None


def state() -> State:
    """The fake devices now: from the test mode's file, else the start set."""
    global _cache
    p = path()
    if _cache is not None and _cache[0] == p:
        return _cache[1]
    st = None
    if p.is_file():
        try:
            raw = config.parse_yaml(p.read_text()) or {}
            st = State(
                parse_devices(raw.get("devices") or []),
                {str(n) for n in raw.get("unplugged") or []},
            )
        except (OSError, yaml.YAMLError, SimulationError, AttributeError) as e:
            log.warning("%s: %s; starting from the room's devices", p, e)
    st = st or start_set()
    _cache = (p, st)
    return st


def save(st: State) -> None:
    """Keep the fake devices in the test mode's folder (never in local/)."""
    global _cache
    if not config.simulating():
        raise SimulationError("Only the test mode (lab-os serve --simulate) has fake devices.")
    p = path()
    head = (
        "# The Simulation page's fake devices (lab-os serve --simulate, issue #564): each one's\n"
        "# screens (CSS pixels), microphone and speaker, and the robots and cameras unplugged.\n"
        "# Written by the page; Reset on the page deletes it.\n"
    )
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(head + yaml.safe_dump(st.as_dict(), sort_keys=False, allow_unicode=True))
    tmp.replace(p)
    _cache = (p, st)


def set_devices(raw) -> State:
    st = state()
    new = State(parse_devices(raw), set(st.unplugged))
    save(new)
    return new


def plug(name: str, plugged: bool) -> State:
    """Plug a simulated robot or camera in, or unplug it."""
    st = state()
    new = State(list(st.devices), set(st.unplugged))
    if plugged:
        new.unplugged.discard(name)
    else:
        new.unplugged.add(name)
    save(new)
    return new


def unplugged() -> set[str]:
    """The robots and cameras unplugged on the Simulation page (none outside the test mode)."""
    return state().unplugged if config.simulating() else set()


def mic_of(device: str) -> bool:
    """Has this fake device its microphone (True for a device that is not a fake one)?"""
    d = state().device(device) if config.simulating() else None
    return d is None or d.mic


def reset() -> Path:
    """Clear the test mode's folder (its log stays) and start again from the real config."""
    global _cache
    folder = config.local_dir()
    if not config.simulating() or folder.name != config.SIMULATION:
        raise SimulationError("Reset clears only the test mode's folder.")
    if folder.is_dir():
        for child in folder.iterdir():
            if child.name in KEEP_ON_RESET:
                continue
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
    _cache = None
    config.start_simulation()
    log.info("simulation: reset (%s cleared; the start point copied again)", folder)
    return folder
