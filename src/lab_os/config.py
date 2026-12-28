"""The place's config folder (docs/plan/current-focus.md rule 9: nothing place-specific in code).

A *place* is where a brain runs: the lab, someone's home. Everything about it lives in one folder:

- **place files**, only ever read from the place's own folder: `place.yaml` (the place's name, its
  robot rules, the persona), `devices.yaml` (what's there, what's off limits), `venues/`;
- **shared files**, read from the place's folder if it has them, else from the repo's `config/`:
  `theme.yaml`, `poses.yaml`, `models.yaml`, `personas/`;
- its own **`.env`** with the API keys (the repo's `.env` for the repo's `config/`);
- its **`local/`** folder (not in git): what the place changed itself. The settings page writes only
  the changed values there (`local/theme.yaml`, `local/place.yaml`, `local/venues/<id>.yaml`), and
  they are merged over the files above (`load_yaml`). Each device's settings and the table maps are
  there too.

Those files hold the **normal values**. A **venue** (`venues/<id>.yaml`) is a real place with a name
and only the values that are different there (issue #806). `load_yaml` puts the venue in use on top,
so no reader knows about venues. Making, renaming and checking them: `lab_os.venues`.

The repo's `config/` is the lab's place and also the shared defaults; the lab's own changes are in
`config/local/`. The test mode (`lab-os serve --simulate`, issue #563) keeps its own changes in
`simulation/` beside `local/`: it reads `local/` as its start point and never writes there. Pick
another one with
`lab-os serve --config ~/my-lab-os` (or `$LAB_OS_CONFIG`); `lab-os new-place ~/my-lab-os` writes a
starter. Setup: docs/dev/places.md.
"""

import contextlib
import contextvars
import copy
import functools
import logging
import os
import shutil
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from lab_os import CONFIG_DIR, REPO_ROOT

log = logging.getLogger(__name__)

DEFAULT_DIR = CONFIG_DIR
TEMPLATE_DIR = Path(__file__).parent / "place_template"

_active: Path | None = None


class ConfigError(RuntimeError):
    """The place's config folder is missing something it needs. The message says what to do."""


def use(path: str | Path | None) -> Path:
    """Make `path` the place for this run (None: $LAB_OS_CONFIG, else the repo's config/) and load
    its `.env`. Returns the folder."""
    global _active
    folder = Path(path).expanduser().resolve() if path else None
    if folder and not folder.is_dir():
        raise ConfigError(f"config folder {folder} doesn't exist (lab-os new-place {path})")
    _active = folder
    use_venue(None)
    found = load_env(env_file())
    if found:
        log.info("config %s: read %s from %s", active_dir(), ", ".join(found), env_file())
    elif not env_file().is_file():
        log.warning("no %s: no API keys, so no AI chat (docs/dev/places.md)", env_file())
    return active_dir()


def active_dir() -> Path:
    """The place's folder: set by `use()`, else $LAB_OS_CONFIG, else the repo's config/."""
    if _active:
        return _active
    env = os.environ.get("LAB_OS_CONFIG")
    return Path(env).expanduser().resolve() if env else DEFAULT_DIR


def is_default() -> bool:
    """Is this the repo's own config/ (the lab)?"""
    return active_dir().resolve() == DEFAULT_DIR.resolve()


def place_path(name: str) -> Path:
    """A place file (place.yaml, devices.yaml, venues/...): from the place's own folder only, so a
    home brain never borrows the lab's name, devices or venues."""
    return active_dir() / name


def shared_path(name: str) -> Path:
    """A shared file (theme.yaml, poses.yaml, models.yaml, personas/...): the place's own copy if
    it has one, else the repo's config/."""
    own = active_dir() / name
    return own if own.exists() else DEFAULT_DIR / name


# ---------- the place's own changes: local/ ----------

LOCAL = "local"  # the folder in a place's folder; config/local/ for the lab (not in git)
SIMULATION = (
    "simulation"  # the test mode's own local/ (issue #563); config/simulation/ (not in git)
)
# What the test mode copies from local/ when it has no copy yet (files read only from local_dir).
# The table maps are not copied: they fit a real camera's picture, not the test picture.
# The settings files (theme.yaml, place.yaml, venues/, room.yaml) are not copied: they are read
# through `layers`, which has local/ under simulation/. The logs and the seen devices start empty.
SIMULATION_SEED = ("hub-devices.yaml", "command-center.yaml", "tls", "wake")

_simulating = False


def simulating() -> bool:
    """Does the brain run in the test mode (`lab-os serve --simulate`)?"""
    return _simulating


def start_simulation(folder: Path | None = None) -> Path:
    """Switch to the test mode: from now on everything this place saves goes to `simulation/`,
    not `local/` (which is still read, below it). Copies what only `local/` holds (the device
    names, the Command Center's layout, ...) once, as the start point. Returns the folder."""
    global _simulating
    _simulating = True
    real, sim = real_local_dir(folder), local_dir(folder)
    sim.mkdir(parents=True, exist_ok=True)
    for name in SIMULATION_SEED:
        src, dest = real / name, sim / name
        if dest.exists() or not src.exists():
            continue
        if src.is_dir():
            shutil.copytree(src, dest)
        else:
            shutil.copyfile(src, dest)
    return sim


def stop_simulation() -> None:
    """Back to the real version (tests)."""
    global _simulating
    _simulating = False


def real_local_dir(folder: Path | None = None) -> Path:
    """The place's `local/` folder, also in the test mode (which only reads it)."""
    return (folder or active_dir()) / LOCAL


def local_dir(folder: Path | None = None) -> Path:
    """Where this place keeps what it changed itself: the settings page's changes (only the values
    that differ from the files below them), each device's settings, the table maps. Never in git:
    a new field in the repo's files reaches every place, and the place's changes stay. In the test
    mode: `simulation/` (issue #563)."""
    if _simulating:
        return (folder or active_dir()) / SIMULATION
    return real_local_dir(folder)


def layers(name: str, folder: Path | None = None, shared: bool = False) -> list[Path]:
    """The files that make up config file `name`, lowest first, the ones that exist: for a shared
    file the repo's config/, then the place's own; then the place's local/ copy; in the test mode
    then its simulation/ copy."""
    folder = folder or active_dir()
    paths = [DEFAULT_DIR / name] if shared and folder.resolve() != DEFAULT_DIR.resolve() else []
    paths += [folder / name, real_local_dir(folder) / name]
    if _simulating:
        paths.append(local_dir(folder) / name)
    return [p for p in paths if p.is_file()]


def merge(base: dict, over: dict) -> dict:
    """`over` on top of `base`: sections merge key by key; a value or a list replaces."""
    out = dict(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = merge(out[key], value)
        else:
            out[key] = value
    return out


@functools.lru_cache(maxsize=128)
def _parsed(text: str):
    return yaml.safe_load(text)


def parse_yaml(text: str):
    """`yaml.safe_load(text)`, remembered by the text itself (issue #454): every screen asks for
    /api/status, and each answer read the same config files again (~30 ms on the event loop,
    which the arm's loop waits for). A changed file is new text, so it's parsed again. The
    caller gets its own copy and may change it."""
    return copy.deepcopy(_parsed(text))


def read_yaml(path: Path) -> dict:
    """One YAML file as a dict ({} when empty). ConfigError names the file when it's broken."""
    try:
        data = parse_yaml(path.read_text())
    except yaml.YAMLError as e:
        raise ConfigError(broken_yaml(path, e)) from None
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"{shown_path(path)} must hold `name: value` lines.")
    return data


def shown_path(path: Path) -> str:
    """The file's name as a person finds it: from the repo's folder when it's in there."""
    try:
        return str(path.resolve().relative_to(REPO_ROOT.resolve()))
    except ValueError:
        return str(path)


def broken_yaml(path: Path, e: Exception) -> str:
    """A sentence for a config file that can't be read: the file, the line and what's wrong
    (quick job 45: an edit by hand gave "500 Internal Server Error" and an empty page)."""
    mark = getattr(e, "problem_mark", None) or getattr(e, "context_mark", None)
    where = f", line {mark.line + 1}" if mark is not None else ""
    what = getattr(e, "problem", None) or str(e).splitlines()[0]
    return (
        f"{shown_path(path)}{where} can't be read ({what}). Fix that line in a text editor, "
        "then restart the brain. A file in config/local/ may also be deleted: the defaults "
        "come back."
    )


def normal_yaml(name: str, folder: Path | None = None, shared: bool = False) -> dict:
    """Config file `name` with every layer merged (see `layers`): the normal values."""
    out: dict = {}
    for path in layers(name, folder, shared):
        out = merge(out, read_yaml(path))
    return out


def load_yaml(name: str, folder: Path | None = None, shared: bool = False) -> dict:
    """Config file `name` as the brain uses it: the normal values, with what is different in the
    venue in use on top. This is the only place that adds the venue."""
    out = normal_yaml(name, folder, shared)
    section = VENUE_SECTIONS.get(name)
    if section and (vid := venue(folder)):
        own = read_venue(vid, folder).get(section) or {}
        out = merge(out, {section: own} if section == MAX_SPEED else own)
    return out


# ---------- the venue in use (issue #806) ----------

MAX_SPEED = "max_speed"
# a config file → the section of a venue's file with what is different in it
VENUE_SECTIONS = {
    "place.yaml": "place",
    "theme.yaml": "theme",
    "room.yaml": "room",
    "speed.yaml": MAX_SPEED,
}
# Held while a settings file is read, changed and written, and during a switch of the venue: a
# value never goes to the wrong venue, and no change gets lost.
FILES = threading.RLock()
_venue: str | None = None  # the venue of this run ("": the normal values); None: not chosen yet
_venue_here: contextvars.ContextVar[str | None] = contextvars.ContextVar("venue", default=None)


def chosen_venue(folder: Path | None = None) -> str:
    """The venue that place.yaml's `venue:` names: a file name in venues/, or "" for none."""
    return str(normal_yaml("place.yaml", folder).get("venue") or "")


def venue(folder: Path | None = None) -> str:
    """The venue in use: its file's name, or "" for the normal values."""
    if folder is not None and folder.resolve() != active_dir().resolve():
        return chosen_venue(folder)
    if (here := _venue_here.get()) is not None:
        return here
    if _venue is not None:
        return _venue
    if given := os.environ.get("LAB_OS_VENUE"):
        from lab_os.venues import find

        return find(given)
    return chosen_venue()


def use_venue(vid: str | None) -> None:
    """This venue's values are valid from now on ("": the normal ones). It checks nothing:
    `lab_os.venues.start` and the switch (`lab_os.hub.venues_api`) do. None: not chosen yet."""
    global _venue
    _venue = vid


@contextlib.contextmanager
def in_venue(vid: str) -> Iterator[None]:
    """This block, and no other thread or task, reads the values of this venue."""
    token = _venue_here.set(vid)
    try:
        yield
    finally:
        _venue_here.reset(token)


def venue_file(vid: str) -> str:
    return f"venues/{vid}.yaml"


def read_venue(vid: str, folder: Path | None = None) -> dict:
    """A venue's file with every layer merged. A value `null` in a layer above says "not different
    here". ConfigError: no file, or one that can't be read. The normal values never take its place
    without a word: they can permit more."""
    name = venue_file(vid)
    paths = layers(name, folder)
    if not paths:
        raise ConfigError(
            f"The venue {vid!r} has no file ({shown_path((folder or active_dir()) / name)}). "
            "Restore it, or change `venue:` in place.yaml."
        )
    out: dict = {}
    for path in paths:
        out = merge(out, read_yaml(path))
    for section in VENUE_SECTIONS.values():
        if out.get(section) is not None and not isinstance(out[section], dict):
            raise ConfigError(f"{shown_path(paths[-1])}: {section} must be a section.")
    return _without_null(out)


def _without_null(data: dict) -> dict:
    return {
        k: _without_null(v) if isinstance(v, dict) else v for k, v in data.items() if v is not None
    }


def save_text(path: Path, text: str) -> None:
    """Write a file in one step: after a power loss there is the old one or the new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp")
    with tmp.open("w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def on_off(value, key: str) -> bool | None:
    """`on` / `off` (YAML may read them as true/false), or left out → None."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in ("on", "true", "yes"):
        return True
    if text in ("off", "false", "no"):
        return False
    raise ConfigError(f"{key} must be on or off, not {value!r}")


def logs_dir() -> Path:
    """Where this place's logs go (AI spend, ...): the repo's logs/ for the repo's config/, else
    <folder>/logs, so a home brain's spend never counts against the lab's budget. The test mode:
    its own folder's logs/."""
    if _simulating:
        return local_dir() / "logs"
    return REPO_ROOT / "logs" if is_default() else active_dir() / "logs"


def recordings_dir() -> Path:
    """Where this place's recordings go (the spoken greetings, ...): like `logs_dir()`, not in
    git. The test mode: its own folder's recordings/."""
    if _simulating:
        return local_dir() / "recordings"
    return REPO_ROOT / "recordings" if is_default() else active_dir() / "recordings"


def env_file() -> Path:
    """The place's .env: next to its config files, or the repo's .env for the repo's config/."""
    return REPO_ROOT / ".env" if is_default() else active_dir() / ".env"


def load_env(path: Path) -> list[str]:
    """Read KEY=value lines into os.environ (variables already set win). Returns the names read.
    Blank lines, `# comments` and an `export ` prefix are fine; quotes around a value go."""
    if not path.is_file():
        return []
    names = []
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.removeprefix("export ").split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value
            names.append(key)
    return names


def save_env(name: str, value: str) -> None:
    """Write `name=value` to the place's .env (made when missing). The other lines stay."""
    path = env_file()
    lines = path.read_text().splitlines() if path.is_file() else []
    keep = [x for x in lines if x.strip().removeprefix("export ").split("=")[0].strip() != name]
    path.touch(mode=0o600)
    path.write_text("\n".join([*keep, f"{name}={value}"]) + "\n")


@dataclass(frozen=True)
class Place:
    """place.yaml: what makes this place this place."""

    name: str  # shown as the hub's title and the startup title (the same for every persona)
    domain: str | None = None  # the brain's address name; not used yet (the secure address is
    # deferred: docs/archive/guides-2026-11-25/voice.md → "Secure pages")
    ai_budget_usd_month: float | None = None  # the hub's chat pauses when this month's AI spend
    # reaches it; None = no cap (fine for a local model, not for a paid key)
    calendar: tuple = ()  # dates the greeting may mention: ({"date": "2026-12-15", "what": ...},)
    persona: str | None = None  # who the assistant is (personas/<id>.yaml); None = the plain one
    chat_keep_minutes: float = 30  # the hub keeps a reset or interrupted conversation this long
    about: str = ""  # what the place is, in a few words: the welcome for visitors (quick job 35)
    # each persona's wake word, chosen in ⚙ → Assistant (quick job 90): persona id → word; wins
    # over the persona file's `wake_word:`
    wake_words: dict = field(default_factory=dict)
    # each persona's Kokoro voice, chosen there too (issue #675): persona id → voice name; wins
    # over the persona file's `speakers:`
    assistant_voices: dict = field(default_factory=dict)
    # other devices that may drive a real arm, by computer name or address (quick job 95): the
    # same as `lab-os serve --drive-from`, read at start. Each one → "all", or its robots' names
    # (issue #777; the Command Center changes it)
    drive_from: dict[str, str | tuple[str, ...]] = field(default_factory=dict)
    # devices that may not start lab-os from their own start screen, by address (issue #531):
    # set in the Command Center; every other device may
    start_off: tuple[str, ...] = ()
    extra: dict = field(default_factory=dict)  # fields this version doesn't know (kept, warned)


PLACE_FIELDS = {
    "version",
    "name",
    "venue",  # read by chosen_venue(): the venue in use, also after a restart (issue #806)
    # read by lab_os.motion_rules: how cautious to be with the robots
    "active_devices",
    "motion_allowed",
    "one_to_one",
    "ai_tools",
    "limits",
    "limits_locked",
    "wake_word",  # read by wake_word_on()
    "domain",
    "ai_budget_usd_month",
    "claude_code_usd_month",  # read by claude_code_limit() (issue #711)
    "calendar",
    "persona",
    "chat_keep_minutes",
    "about",
    "assistant_full_access",
    "wake_words",
    "assistant_voices",
    "drive_from",
    "start_off",
    "trained_policy",  # read by lab_os.trained_policy (quick job 172)
    "hear_in",  # read by lab_os.hub.voice: what every device expects (issue #453)
    "master_max_speed",  # read by lab_os.speeds (issue #776)
    "ai_tasks",  # read by ai_tasks(): the AI Control page's tasks (issue #567)
    "ai_modes",  # read by lab_os.permissions: what an AI may do with each robot (issue #777)
    "visitor_mode",  # read by visitor_mode(): what the hub shows visitors (issue #805)
}
# Fields of an older version → what decides now. The log says it once.
OLD_PLACE_FIELDS = {
    "assistant_moves_arm": "each robot's AI mode decides (Settings → Robots)",
}
_old_said: set[str] = set()


def ai_budget() -> float | None:
    """place.yaml's `ai_budget_usd_month` as it is now (the Settings page changes it while the
    brain runs); None = no cap."""
    budget = load_yaml("place.yaml").get("ai_budget_usd_month")
    return float(budget) if budget is not None else None


CLAUDE_CODE_USD_MONTH = 50.0


def claude_code_limit() -> float:
    """place.yaml's `claude_code_usd_month` as it is now: the monthly limit for Claude Code in AI
    tasks, as an API equivalent (no money; issue #711)."""
    try:
        return max(0.0, float(load_yaml("place.yaml")["claude_code_usd_month"]))
    except Exception:  # not there, or a half-edited file: the limit stays
        return CLAUDE_CODE_USD_MONTH


def assistant_full_access() -> bool:
    """place.yaml's `assistant_full_access` as it is now (⚙ → Assistant → Full Access, quick job
    80): the hub's assistant gets every tool of the brain. Off when left out."""
    return load_yaml("place.yaml").get("assistant_full_access") is True


AI_TASKS_DEFAULTS = {
    "on": False,
    "model": "sol",
    "time_limit_min": 5.0,
    "cost_limit_usd": 1.0,
    "pictures": 3,
}
AI_TASK_PICTURES = (1, 8)  # the fewest and the most


def ai_tasks() -> dict:
    """place.yaml's `ai_tasks` as it is now (⚙ → Assistant → AI Tasks, issue #567): whether the
    AI Control page may start a task, the setup it offers first, each task's limits (minutes and
    US dollars), and how many of its last pictures the model sees. Off when left out."""
    raw = load_yaml("place.yaml").get("ai_tasks")
    raw = raw if isinstance(raw, dict) else {}
    out = dict(AI_TASKS_DEFAULTS)
    # `enabled`, not `on`: YAML reads the key `on:` as True, so a saved `on: true` was never
    # found. A file written before the rename has the key True (or "on" if quoted).
    out["on"] = (raw.get("enabled", raw.get(True, raw.get("on")))) is True
    if raw.get("model"):
        out["model"] = str(raw["model"])
    for key in ("time_limit_min", "cost_limit_usd"):
        try:
            value = float(raw[key])
        except (KeyError, TypeError, ValueError):
            continue
        if value > 0:
            out[key] = value
    with contextlib.suppress(KeyError, TypeError, ValueError, OverflowError):
        low, high = AI_TASK_PICTURES
        out["pictures"] = min(high, max(low, int(raw["pictures"])))
    return out


def visitor_mode() -> dict:
    """place.yaml's `visitor_mode` as it is now (⚙ → Visitor Mode, issue #805): what visitor mode
    hides (`hide_settings`, `hide_ai_spend`: on when left out), and its cards: id → {"show", "say":
    the words on the card, "ask": what a tap asks (without it, the card is only read), "line": a
    short line under it}. It never says if visitor mode is on: the running brain knows that."""
    try:
        raw = load_yaml("place.yaml").get("visitor_mode")
    except (ConfigError, OSError):  # a half-edited file: visitors still see nothing private
        raw = None
    raw = raw if isinstance(raw, dict) else {}
    given = raw.get("cards")
    cards = {}
    for cid, card in given.items() if isinstance(given, dict) else ():
        if _is_card(cid, card):
            words = {k: str(card[k]) for k in ("say", "ask", "line") if card.get(k)}
            cards[cid] = {"show": card.get("show") is not False} | words
    return {
        "hide_settings": raw.get("hide_settings") is not False,
        "hide_ai_spend": raw.get("hide_ai_spend") is not False,
        "cards": cards,
    }


def _is_card(cid, card) -> bool:
    """A card has an id without a dot (⚙ names its switch by it) and its words (`say`)."""
    return (
        isinstance(cid, str) and "." not in cid and isinstance(card, dict) and bool(card.get("say"))
    )


def wake_word_on() -> bool:
    """place.yaml's `wake_word` as it is now (⚙ → Assistant → Wake Word): may a device listen for
    the persona's word? On when left out."""
    try:
        return on_off(load_yaml("place.yaml").get("wake_word"), "wake_word") is not False
    except (ConfigError, OSError):  # a half-edited file: nothing listens
        return False


def lab_hear_in() -> str:
    """place.yaml's `hear_in` as it is now (⚙ → Assistant → Assistant Expects, quick job 453): the
    language every device's speech-to-text expects, unless the device chose its own. "en" when
    left out; "any" = no hint."""
    return str(load_yaml("place.yaml").get("hear_in") or "en").strip().lower()


def load_place(folder: Path | None = None) -> Place:
    """The place's place.yaml with its local/ changes (default: the active place)."""
    folder = folder or active_dir()
    path = folder / "place.yaml"
    if not path.is_file():
        raise ConfigError(f"{folder} has no place.yaml: start one with `lab-os new-place {folder}`")
    raw = load_yaml("place.yaml", folder)
    for key in OLD_PLACE_FIELDS.keys() & raw.keys():
        del raw[key]
        if key not in _old_said:
            _old_said.add(key)
            log.warning("place.yaml: %s is not used any more: %s", key, OLD_PLACE_FIELDS[key])
    extra = {k: v for k, v in raw.items() if k not in PLACE_FIELDS}
    for key in extra:
        log.warning("%s: unknown field %r (kept, not used)", path, key)
    if not raw.get("name"):
        raise ConfigError(f'{path}: `name` is missing (the place\'s name, e.g. "My lab")')
    budget = raw.get("ai_budget_usd_month")
    return Place(
        name=str(raw["name"]),
        domain=raw.get("domain"),
        ai_budget_usd_month=float(budget) if budget is not None else None,
        calendar=tuple(c for c in (raw.get("calendar") or []) if isinstance(c, dict)),
        persona=str(raw["persona"]) if raw.get("persona") else None,
        chat_keep_minutes=float(raw.get("chat_keep_minutes", 30)),
        about=" ".join(str(raw.get("about") or "").split()),
        wake_words=_by_name(raw.get("wake_words")),
        assistant_voices=_by_name(raw.get("assistant_voices")),
        drive_from=_drive_from(raw.get("drive_from")),
        start_off=_names(raw.get("start_off")),
        extra=extra,
    )


def _by_name(value) -> dict[str, str]:
    """A section of place.yaml (name: value) as strings; {} when it is something else."""
    return {str(k): str(v) for k, v in value.items() if v} if isinstance(value, dict) else {}


def _drive_from(value) -> dict[str, str | tuple[str, ...]]:
    """place.yaml's `drive_from`: a list of names or addresses (each may drive every robot), and
    `{address: [robots]}` for one that may drive only these."""
    out: dict[str, str | tuple[str, ...]] = {}
    for item in value if isinstance(value, list) else [value] if value else []:
        for name, robots in item.items() if isinstance(item, dict) else [(item, "all")]:
            if name := str(name).strip():
                out[name] = "all" if robots == "all" else _names(robots)
    return out


def _names(value) -> tuple[str, ...]:
    """A list of names in place.yaml (or one name), as clean strings."""
    items = value if isinstance(value, list) else [value] if value else []
    return tuple(str(v).strip() for v in items if str(v).strip())


def _secret(path: Path) -> bool:
    """A .env (not .env.example): someone's real keys, never copied into a new place."""
    return path.name.startswith(".env") and path.name != ".env.example"


def new_place(folder: str | Path) -> Path:
    """Write the starter files (place.yaml, devices.yaml with the fake arm, .env.example) into
    `folder`. Never overwrites: refuses if the folder has a place.yaml."""
    folder = Path(folder).expanduser().resolve()
    if (folder / "place.yaml").exists():
        raise ConfigError(f"{folder} already has a place.yaml; nothing written")
    folder.mkdir(parents=True, exist_ok=True)
    for src in TEMPLATE_DIR.rglob("*"):
        if src.is_file() and "__pycache__" not in src.parts and not _secret(src):
            dest = folder / src.relative_to(TEMPLATE_DIR)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                shutil.copyfile(src, dest)
    return folder
