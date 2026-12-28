"""Venues (issue #806): real places with a name, for example "Doe Hall Atrium".

Each setting has one normal value: place.yaml, theme.yaml, room.yaml and speed.yaml with their
layers. A venue is a file, `venues/<id>.yaml`, that holds its name and only what is different there:

    name: "Doe Hall Atrium"
    place: {persona: jarvis, ai_modes: {robots: {so101-white: read-only}}}
    theme: {hub: {panels: {left: [project]}}}
    room: {layout: {newline: core}}
    max_speed: {raspbot1: 40}

"" is the id of the normal values. `config.load_yaml` puts the venue in use on top of each file, so
nothing else asks for the venue. This module lists, finds, checks, makes, renames and deletes them;
the switch while the brain runs is `lab_os.hub.venues_api`. ⚙ writes to `local/venues/` (in the test
mode: `simulation/venues/`). Each sentence that a person can get here is a `VenueError`.
"""

import logging
import os
import re
from pathlib import Path

from lab_os import config, settings
from lab_os.config import VENUE_SECTIONS, ConfigError, shown_path

log = logging.getLogger(__name__)

NAME_MAX = 60
# What a venue's `place:` may hold, besides the rows of ⚙ (settings.py) that can differ
PLACE_KEYS = {
    "active_devices",
    "limits_locked",
    "ai_tools.min_z_cm",
    "ai_tools.deg_per_s",
}
# ... and these sections: a robot, a persona or a card that is not there any more is no mistake
PLACE_SECTIONS = ("ai_modes.robots.", "wake_words.", "assistant_voices.", "visitor_mode.cards.")

_next_start: str | None = None  # --venue or $LAB_OS_VENUE of this run: a restart uses it again


class VenueError(ConfigError):
    """The venues stay as they are. The message is a sentence for the page."""


# ---------- which ones there are ----------


def _files(vid: str) -> list[Path]:
    return config.layers(config.venue_file(vid))


def _own_file(vid: str) -> Path:
    """Where ⚙ writes this venue."""
    return config.local_dir() / config.venue_file(vid)


def ids() -> list[str]:
    """The file names in the venues/ folders of the place, local/ and (in the test mode)
    simulation/."""
    folders = {config.active_dir(), config.real_local_dir(), config.local_dir()}
    return sorted({p.stem for f in folders for p in (f / "venues").glob("*.yaml")})


def name_of(vid: str) -> str:
    """A venue's name; its file name when it has none or its file can't be read."""
    try:
        return str(config.read_venue(vid).get("name") or vid)
    except (ConfigError, OSError):
        return vid


def place_name() -> str:
    """The place's own name: what the normal values are called."""
    return str(config.normal_yaml("place.yaml").get("name") or "")


def name_in_use() -> str:
    """The name of the venue in use, or "" for the normal values."""
    vid = config.venue()
    return name_of(vid) if vid else ""


def listing() -> list[dict]:
    """⚙ → Venues: the normal values first, then each venue by its name. `delete_why_not`: why
    Delete is not active. A file without a name is not listed: it is no venue."""
    now, out = config.venue(), []
    for vid in ids():
        problem = ""
        try:
            if not config.read_venue(vid).get("name"):
                continue
            check(vid)
        except (ConfigError, OSError) as e:
            problem = str(e)
        entry = {"id": vid, "name": name_of(vid), "in_use": vid == now, "problem": problem}
        out.append(entry | {"delete_why_not": delete_why_not(vid)})
    out.sort(key=lambda v: v["name"].casefold())
    return [{"id": "", "name": place_name(), "in_use": not now, "problem": ""}, *out]


def find(text: str) -> str:
    """The venue with this name or file name (capital letters do not matter); the place's own name
    is the normal values."""
    want = _clean(text).casefold()
    known = ids()
    for vid in known:
        if vid.casefold() == want:
            return vid
    for vid in known:
        if name_of(vid).casefold() == want:
            return vid
    if want == place_name().casefold():
        return ""
    names = ", ".join(repr(name_of(v)) for v in known) or "none"
    raise VenueError(f"There is no venue {text!r}. The venues: {names}.")


# ---------- is its file right? ----------


def _leaves(data: dict, before: str = "") -> list[tuple[str, object]]:
    out = []
    for key, value in data.items():
        path = f"{before}{key}"
        out += _leaves(value, f"{path}.") if isinstance(value, dict) else [(path, value)]
    return out


def _has(data: object, path: str) -> bool:
    for part in path.split("."):
        if not isinstance(data, dict) or part not in data:
            return False
        data = data[part]
    return True


def check(vid: str) -> None:
    """ConfigError, with the file and what is wrong, when this venue's file is missing, can't be
    read, or has a key that is not known. A misspelled limit must not go away without a word."""
    if not vid:
        return
    data = config.read_venue(vid)
    where = shown_path(_files(vid)[-1])
    if not str(data.get("name") or "").strip():
        raise VenueError(f"{where}: `name` is missing (the venue's name).")
    wrong = [str(k) for k in data if k not in ("name", "version", *VENUE_SECTIONS.values())]
    fields = {f.key: f for s in settings.sections() for f in s.fields if not f.every_venue}
    for path, value in _leaves(data.get("place") or {}):
        f = fields.get(f"place:{path}")
        if f is None and path not in PLACE_KEYS and not path.startswith(PLACE_SECTIONS):
            wrong.append(f"place.{path}")
        elif f is not None:
            _readable(f, value, f"{where}: place.{path}")
    theme = config.normal_yaml("theme.yaml", shared=True)
    for path, value in _leaves(data.get("theme") or {}):
        f = fields.get(f"theme:{path}")
        if f is not None:
            _readable(f, value, f"{where}: theme.{path}")
        elif not _has(theme, path):
            wrong.append(f"theme.{path}")
    wrong += [f"room.{k}" for k in data.get("room") or {} if k != "layout"]
    if wrong:
        raise VenueError(
            f"{where}: a venue can't have {', '.join(wrong)} (docs/dev/places.md → Venues)."
        )


def _readable(f: "settings.Field", value: object, where: str) -> None:
    """The value is of the row's kind. A number that a person wrote by hand may be outside the
    range of the row, as in place.yaml."""
    if f.kind == "bool":
        config.on_off(value, where)
    elif f.kind == "number" and (isinstance(value, bool) or not isinstance(value, int | float)):
        raise VenueError(f"{where} must be a number, not {value!r}.")
    elif f.kind == "list" and not isinstance(value, list):
        raise VenueError(f"{where} must be a list, not {value!r}.")


# ---------- the venue of this run ----------


def start(option: str | None = None) -> str:
    """The brain's start: `--venue`, else $LAB_OS_VENUE, else the venue in use at the last stop.
    ConfigError: it is not there, or its file is wrong. Then the brain does not start."""
    global _next_start
    env = os.environ.get("LAB_OS_VENUE")
    given = option or env
    vid = find(given) if given else config.chosen_venue()
    check(vid)
    config.use_venue(vid)
    _next_start = vid if given else None
    if env and not option and vid:
        os.environ["LAB_OS_VENUE"] = vid  # a restart finds it also after a rename
    return vid


def next_start() -> str | None:
    """The venue that --venue or $LAB_OS_VENUE gave this run, and gives a restart; else None."""
    return _next_start


def forget_start() -> None:
    """No start yet (tests)."""
    global _next_start
    _next_start = None


def choose(vid: str) -> None:
    """Keep this venue for the next start: `venue:` in the place's local/place.yaml."""
    if vid:
        settings.write_value("place", "venue", vid)
        return
    settings.remove_value("place", "venue")
    # a file below names one: say "none" on top of it (in the test mode always: `old_venues`)
    if config.chosen_venue() or config.simulating():
        settings.write_value("place", "venue", None)


# ---------- make, rename and delete ----------


def _clean(name: object) -> str:
    return " ".join(str(name or "").split())


def _new_name(name: object, but: str = "") -> str:
    """The name as it is kept. `but`: the venue that is renamed."""
    name = _clean(name)
    if not name:
        raise VenueError("Type a name for the venue.")
    if len(name) > NAME_MAX or not name.isprintable():
        raise VenueError(f"A venue's name has 1 to {NAME_MAX} letters.")
    taken = {place_name().casefold()}
    for vid in ids():
        if vid != but:
            taken |= {vid.casefold(), name_of(vid).casefold()}
    if name.casefold() in taken:
        raise VenueError(f"The name {name} is taken. Choose another name.")
    return name


def _new_id(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "venue"
    known, vid, n = {v.casefold() for v in ids()}, base, 2
    while vid in known:
        vid, n = f"{base}-{n}", n + 1
    return vid


def save_as(name: object) -> str:
    """Make a venue with the differences of the venue in use (none from the normal values).
    Returns its id. The caller switches to it."""
    with config.FILES:
        name, now = _new_name(name), config.venue()
        data = config.read_venue(now) if now else {}
        own = {s: data[s] for s in VENUE_SECTIONS.values() if data.get(s)}
        vid = _new_id(name)
        settings.write_new_venue(_own_file(vid), {"name": name} | own)
    log.info("venue %r is new (%s)", name, vid)
    return vid


def rename(vid: str, name: object) -> str:
    """Change the name that people see. The file's name, the settings and the venue in use stay."""
    with config.FILES:
        _known(vid, "The normal values have the place's name: change it in The Lab → Name.")
        name = _new_name(name, but=vid)
        settings.write_venue_name(vid, name)
    log.info("venue %s: its name is %r now", vid, name)
    return name


def delete_why_not(vid: str) -> str:
    """Why this venue can't be deleted now, or ""."""
    if vid == config.venue():
        return "Switch to another venue first."
    if vid in (_next_start, config.chosen_venue()):
        return "The next start of lab-os uses this venue."
    if other := [p for p in _files(vid) if p != _own_file(vid)]:
        return f"It has a file that Settings does not change: {shown_path(other[0])}."
    return ""


def delete(vid: str) -> None:
    """Delete a venue: its file with everything in it."""
    with config.FILES:
        _known(vid, "The normal values cannot be deleted.")
        if why := delete_why_not(vid):
            raise VenueError(why)
        name = name_of(vid)
        _own_file(vid).unlink()
    log.info("venue %r is deleted (%s)", name, vid)


def _known(vid: str, normal: str) -> None:
    if not vid:
        raise VenueError(normal)
    if vid not in ids():
        raise VenueError("This venue is not there any more.")
