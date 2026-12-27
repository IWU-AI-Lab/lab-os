"""The move of the saved files from before issue #806, once, at the first start of the brain.

Before, each venue was a full profile (`venues/lab.yaml`: what is active, the limits, 1:1, the
persona), and `local/speed.yaml` had each robot's Max Speed in a section for each venue. The values
of the venue that the place used (its `venue:`) become the normal values. The other profiles go; the
log names each value. This is the only code that knows the old model.

New values are written before an old file goes, so a power loss loses nothing: the next start does
the same again. A value that can't be read stops the start: no limit may go away without a word. The
test mode never writes in `local/`: it takes the old values of `local/` and `simulation/` together
into `simulation/`.
"""

# HACK: remove after 2027-02-28 (issue #806)

import logging
import os
from pathlib import Path

import yaml

from lab_os import config, motion_rules, settings, venues
from lab_os.config import MAX_SPEED, ConfigError, shown_path
from lab_os.speeds import FILE as SPEED_FILE
from lab_os.speeds import as_limit, percent

log = logging.getLogger(__name__)

RULES = (
    "active_devices",
    "motion_allowed",
    "one_to_one",
    "ai_tools",
    "limits",
    "limits_locked",
)
CHOICES = ("persona", "wake_word")  # `default`: the place's own
# they did nothing since issue #776
NOT_USED = ("max_speed_scale", "one_to_one_max_deg_per_s")
OLD_KEYS = {*RULES, *CHOICES, *NOT_USED, "reset_after_s"}
RASPBOT_FILE = "raspbot.yaml"  # the one car's Max Speed, a fraction (issue #665)


def move() -> None:
    """Move what is there of the old files, and drop an old name in $LAB_OS_VENUE. Nothing when
    there is none."""
    _move_files()
    given = os.environ.get("LAB_OS_VENUE")
    if given and _was_old(given):  # .env.example had `LAB_OS_VENUE=lab`, so many a .env has it
        del os.environ["LAB_OS_VENUE"]
        log.warning("LAB_OS_VENUE=%s is an old venue: not used. Delete it from .env.", given)


def _move_files() -> None:
    place, local, real = config.active_dir(), config.local_dir(), config.real_local_dir()
    sim, old = config.simulating(), _old_venue()
    mine = [p for p in _files(local) if _is_old(p, old)]  # what this start may delete
    own = place / config.venue_file(old)  # a place's own file: it gets the ending .old
    own_is_old = bool(old) and own.is_file() and _is_old(own, old)
    from_real = sim and (
        any(_is_old(p, old) for p in _files(real)) or _sections(real / SPEED_FILE) is not None
    )
    raspbot = local / RASPBOT_FILE
    if sim and _moved_already():  # `local/` keeps its old files until a start without --simulate
        for path in mine:
            path.unlink()
        return
    old_speeds = _sections(local / SPEED_FILE) is not None
    if mine or own_is_old or from_real or old_speeds or raspbot.is_file():
        _move(old, mine, own if own_is_old else None)
    if _names_no_file(old):  # the place uses its normal values now
        venues.choose("")


def _move(old: str, mine: list[Path], own: Path | None) -> None:
    sim, local = config.simulating(), config.local_dir()
    data: dict = {}
    if old:
        name = config.venue_file(old)
        for path in dict.fromkeys(
            [config.active_dir() / name, config.real_local_dir() / name, local / name]
        ):
            if path.is_file() and _is_old(path, old):
                data = config.merge(data, config.read_yaml(path))
    values, reset_after = _values(data, old)
    speeds = _speeds(old, sim)

    # 1. The new values. Nothing was written so far: a wrong value stopped it above
    if reset_after is not None:
        settings.write_value("theme", "hub.reset_after_s", reset_after)
    if speeds is not None:
        head = settings.LOCAL_HEAD.format(name=SPEED_FILE)
        text = yaml.safe_dump({MAX_SPEED: speeds}, allow_unicode=True)
        config.save_text(local / SPEED_FILE, head + text)
    for key, value in values:
        settings.write_value("place", key, value, flow=isinstance(value, list))
        log.info("the normal value of %s is %r now (from the venue %s)", key, value, old)
    if sim and not _is_new(config.chosen_venue()):  # `_moved_already` reads it
        settings.write_value("place", "venue", None)

    # 2. The old files. The place's own one first: a start that finds it without the changes of
    # `local/` would take its values again, and they can permit more
    if own and not sim:
        own.rename(own.with_name(f"{own.name}.old"))
    raspbot = local / RASPBOT_FILE
    if raspbot.is_file() and speeds is not None:
        raspbot.unlink()
    for path in mine:
        if path.stem != old:
            for key, value in _leaves(config.read_yaml(path)):
                log.warning("dropped: venue %s: %s = %r (issue #806)", path.stem, key, value)
        path.unlink()


def _old_venue() -> str:
    """The venue that the place used. The lab: "lab". Another place: its `venue:`, else its only
    one."""
    if config.is_default():
        return "lab"
    if name := config.chosen_venue():
        return name
    files = _files(config.active_dir())
    return files[0].stem if len(files) == 1 else ""


def _moved_already() -> bool:
    """The test mode did the move: `simulation/place.yaml` says which venue of the new model."""
    said = settings.local_values("place")
    return "venue" in said and (said["venue"] is None or _is_new(str(said["venue"])))


def _is_new(vid: str) -> bool:
    """This venue has a file of the new model."""
    return any(not _is_old(p, vid) for p in config.layers(config.venue_file(vid))) if vid else False


def _names_no_file(old: str) -> bool:
    """`venue:` names the old venue, and its file is moved (also by a start that a power loss
    ended)."""
    return bool(old) and config.chosen_venue() == old and _was_old(old)


def _was_old(vid: str) -> bool:
    """This name is of an old venue, and its file is moved (the test mode leaves it in place)."""
    name = config.venue_file(vid)
    if config.layers(name):
        return config.simulating() and not _is_new(vid)
    return (config.is_default() and vid == "lab") or (config.active_dir() / f"{name}.old").is_file()


def _files(folder: Path) -> list[Path]:
    return sorted((folder / "venues").glob("*.yaml"))


def _is_old(path: Path, old: str) -> bool:
    """A profile. An empty file is one too: every value in it was reset. A file that can't be read
    stops the start only when it is the place's old venue."""
    try:
        data = config.read_yaml(path)
    except ConfigError:
        if path.stem == old:
            raise
        return False
    return bool(OLD_KEYS & data.keys()) if data else True


def _values(data: dict, old: str) -> tuple[list[tuple[str, object]], float | None]:
    """The old venue's values as (path in place.yaml, value), and its time for the start screen."""
    where = f"the old venue file {config.venue_file(old)}"
    limits = data.get("limits")
    if isinstance(limits, dict):  # the speed limit did nothing since issue #776
        data = data | {"limits": {k: v for k, v in limits.items() if k != "speed_cap"}}
    keep = {k: data[k] for k in RULES if data.get(k) is not None}
    for key in CHOICES:
        if str(data.get(key) if data.get(key) is not None else "default").lower() != "default":
            keep[key] = data[key]
    try:
        motion_rules.parse(config.merge(config.normal_yaml("place.yaml"), keep))
        config.on_off(keep.get("wake_word"), "wake_word")
        reset_after = data.get("reset_after_s")
        reset_after = float(reset_after) if reset_after else None
    except ConfigError as e:
        raise ConfigError(f"{where}: {e}") from None
    except (TypeError, ValueError):
        wrong = data["reset_after_s"]
        raise ConfigError(f"{where}: reset_after_s must be a number, not {wrong!r}") from None
    for key in data.keys() - keep.keys() - {"name", *CHOICES, "limits", "reset_after_s"}:
        log.warning("dropped: venue %s: %s = %r (not used)", old, key, data[key])
    if "wake_word" in keep:
        keep["wake_word"] = config.on_off(keep["wake_word"], "wake_word")
    return _leaves(keep), reset_after


def _leaves(data: dict, before: str = "") -> list[tuple[str, object]]:
    out = []
    for key, value in data.items():
        path = f"{before}{key}"
        out += _leaves(value, f"{path}.") if isinstance(value, dict) else [(path, value)]
    return out


def _sections(path: Path) -> dict | None:
    """speed.yaml's sections, one for each venue; None when it is a flat list (or not there)."""
    kept = (config.read_yaml(path) if path.is_file() else {}).get(MAX_SPEED)
    if isinstance(kept, dict) and any(isinstance(v, dict) for v in kept.values()):
        for venue, robots in kept.items():
            if not isinstance(robots, dict | None):
                where = f"{shown_path(path)}: {MAX_SPEED}.{venue}"
                raise ConfigError(f"{where} must have a robot and its Max Speed, not {robots!r}")
        return kept
    return None


def _speeds(old: str, sim: bool) -> dict | None:
    """Each robot's Max Speed as one flat list, or None when nothing of it is old."""
    local = config.local_dir()
    out: dict[str, object] = {}
    found = False
    for path in dict.fromkeys([config.real_local_dir() / SPEED_FILE, local / SPEED_FILE]):
        kept = _sections(path)
        if kept is None:
            if path.is_file() and path.parent == local:  # flat already
                out |= config.read_yaml(path).get(MAX_SPEED) or {}
            continue
        found = True
        for venue, robots in kept.items():
            if sim and path.parent != local:  # `local/` keeps its section: hide it
                out.setdefault(venue, None)
            for robot, value in (robots or {}).items():
                where = f"{shown_path(path)}: {MAX_SPEED}.{venue}.{robot}"
                pct = _percent(value, where)
                if venue == old:
                    out[robot] = pct
                else:
                    log.warning("dropped: %s = %g %% (issue #806)", where, pct)
    return _with_raspbot(out, found)


def _percent(value: object, where: str) -> float:
    try:
        return percent(as_limit(float(value) / 100 if not isinstance(value, bool) else "x"))
    except (TypeError, ValueError):
        raise ConfigError(f"{where} must be a number from 1 to 100, not {value!r}") from None


def _with_raspbot(out: dict, found: bool) -> dict | None:
    """The first car's Max Speed of issue #665, when no newer value replaced it."""
    from lab_os.devices import load_registry
    from lab_os.plugins.base import devices_of

    path = config.local_dir() / RASPBOT_FILE
    if path.is_file() and (cars := devices_of(load_registry(), "raspbot")):
        value = config.read_yaml(path).get("max_speed")
        try:
            out.setdefault(cars[0].name, percent(as_limit(value)))
        except (TypeError, ValueError):
            where = f"{shown_path(path)}: max_speed"
            raise ConfigError(f"{where} must be a number from 0.01 to 1, not {value!r}") from None
        found = True
    return out if found else None
