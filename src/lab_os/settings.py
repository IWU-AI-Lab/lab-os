"""The settings page's schema: which config values the hub can show and change, and how.

Each setting is a `Field` (a value in one config file, a kind of input, a label); fields come in
`Section`s. The settings page (`/settings`) draws whatever is listed here, so **adding a setting is
adding a Field**, and a new module adds its own section with `register(Section(...))` when it's
imported. A change goes into the place's `local/` folder (not in git), and only the changed value:
`local/theme.yaml` or `local/place.yaml`. While a venue is in use (issue #806), a change goes only
into that venue's file, `local/venues/<id>.yaml`, and a value that equals the normal one leaves it
(`save_value`). The rows with `every_venue` are always the normal ones.
The brain merges them over the files below (`config.load_yaml`), so a new field in the repo's files
reaches every place. A local file keeps its comments when a value changes (ruamel.yaml).
`applies` says when a change takes effect: `reload` (reload the page), `next` (the next question
or status poll), `restart` (restart `lab-os serve`).
"""

import difflib
import io
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import yaml
from ruamel.yaml import YAML

from lab_os import config

MASTER_MAX_SPEED = "place:master_max_speed"  # one for the lab; only a person changes it
# The rows of `lab_os.motion_rules`: a switch of the venue applies them with no restart (issue #806)
ROBOT_RULES = ("place:motion_allowed", "place:one_to_one", "place:ai_tools.", "place:limits.")
AI_MODE = "place:ai_modes.default"  # the default for each robot; only a person changes it
QUALITY = ("maximal", "full", "reduced", "minimal")


class SettingError(ValueError):
    """A value the field doesn't accept (the message is a full sentence for the page)."""


@dataclass(frozen=True)
class Field:
    file: str  # theme | place
    path: str  # dotted, e.g. "hub.layout"
    label: str
    kind: str  # choice | bool | number | text | color | list (an ordered subset of choices)
    help: str = ""
    choices: tuple | Callable[[], list] = ()
    min: float | None = None
    max: float | None = None
    step: float | None = None
    unit: str = ""
    applies: str = "reload"
    # what the brain uses when the file leaves it out (shown: the current value is always visible)
    default: Any = None
    # a safety limit (bool): the page shows clearly when it's off, and it can't be switched off
    # with `limits_locked: true`
    safety: bool = False
    # one value for every venue: a venue can't differ (the monthly limits: there is one bill)
    every_venue: bool = False
    # the name the page shows for each choice (a module's title, as the hub's button says it;
    # quick job 153: "Monitor So101" was made from the id)
    titles: Callable[[], dict] | None = None

    @property
    def key(self) -> str:
        return f"{self.file}:{self.path}"

    def options(self) -> list:
        return list(self.choices() if callable(self.choices) else self.choices)


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    fields: tuple[Field, ...]
    help: str = ""
    risky: bool = False  # switching off or stopping: the last group (quick jobs 38, 163)


def _personas() -> list[str]:
    from lab_os.personas import persona_ids

    return persona_ids()


def _persona_files() -> list[tuple[str, dict]]:
    """Each persona in the repo's config/personas/: its id and its file."""
    out = []
    for path in sorted((config.DEFAULT_DIR / "personas").glob("*.yaml")):
        try:
            out.append((path.stem, config.parse_yaml(path.read_text()) or {}))
        except (OSError, yaml.YAMLError):
            continue
    return out


def _voice_fields() -> tuple[Field, ...]:
    """One Voice row for each persona (issue #675): its Kokoro voice, the first voice that speaks.
    `only_voices: men` in the persona's file: the brain accepts only men's voices for it. Written to
    place.yaml → assistant_voices."""
    from lab_os.ai.local_voice import Kokoro

    out = []
    for pid, raw in _persona_files():
        name = str(raw.get("display_name") or pid)
        only = str(raw.get("only_voices") or "")
        titles = Kokoro.choices(only)
        speakers = raw.get("speakers")
        own = speakers.get(Kokoro.name) if isinstance(speakers, dict) else None
        out.append(
            Field(
                "place",
                f"assistant_voices.{pid}",
                f"Voice: {name}",
                "choice",
                f"How {name} sounds. The voice runs on the brain's computer. When it cannot "
                "speak, an internet voice speaks. Live mode has its own voices.",
                tuple(titles),
                applies="next",
                default=str(own or Kokoro.default_voice),
                titles=lambda titles=titles: titles,
            )
        )
    return tuple(out)


def _wake_word_fields() -> tuple[Field, ...]:
    """One Wake Word row for each persona in the repo's config/personas/ (quick job 90): each
    persona listens for its own word only. Written to place.yaml → wake_words."""
    from lab_os.ai.wake import PHRASES

    out = []
    for pid, raw in _persona_files():
        name = str(raw.get("display_name") or pid)
        out.append(
            Field(
                "place",
                f"wake_words.{pid}",
                f"Wake Word: {name}",
                "choice",
                f"What {name} listens for. One word for each persona: more words would wake it "
                "by mistake more often.",
                (*PHRASES, "none"),
                applies="next",
                default=str(raw.get("wake_word") or "none"),
            )
        )
    return tuple(out)


def _modules() -> list[str]:
    return list(_module_titles())


def _module_titles() -> dict[str, str]:
    """The hub's modules: the shared ones and the pages of the robot plug-ins that are on."""
    from lab_os import plugins
    from lab_os.hub.server import modules

    return {mid: title for mid, (title, _page) in modules(plugins.active()).items()}


def _panels() -> list[str]:
    from lab_os.hub.server import PANELS

    return list(PANELS)


def _panel_titles() -> dict[str, str]:
    from lab_os.hub.server import PANELS

    return dict(PANELS)


PANEL_SIDES = ("hub.panels.left", "hub.panels.right")


def _panel_field(side: str) -> Field:
    """Panels Beside the Core (issue #556): one list for each side, like Buttons Around the Core."""
    return Field(
        "theme",
        f"hub.panels.{side}",
        f"Panels Beside the Core: {side.title()}",
        "list",
        "Top to bottom. A panel that does not fit on a screen does not show there, the last first.",
        _panels,
        titles=_panel_titles,
    )


# Grouped by what a setting affects, most-used first (quick job 38): the assistant, the lab (its hub
# and its name), the robots, then the risky ones apart (`risky`: switching a safety limit off; the
# page adds "Shut down" there). "This device" is the page's own (settings.js). Labels in Title Case;
# a help line only where a setting isn't obvious.
SECTIONS: list[Section] = [
    Section(
        "assistant",
        "Assistant",
        (
            Field(
                "place",
                "persona",
                "Persona",
                "choice",
                "Its name, how it talks and which AI it uses.",
                _personas,
                applies="next",
            ),
            Field(
                "place",
                "ai_budget_usd_month",
                "Monthly AI Budget",
                "number",
                "The chat pauses when this month's spend reaches it. In every venue.",
                min=0,
                max=1000,
                step=1,
                unit="$",
                applies="next",
                every_venue=True,
            ),
            Field(
                "place",
                "claude_code_usd_month",
                "Monthly Claude Code Limit",
                "number",
                "An API equivalent, not money: what Claude Code's AI tasks would cost with the "
                "Claude API. At this limit, the next AI takes over. In every venue.",
                min=0,
                max=1000,
                step=1,
                unit="$",
                default=50,
                applies="next",
                every_venue=True,
            ),
            Field(
                "place",
                "wake_word",
                "Wake Word",
                "bool",
                "On: devices that chose the wake word listen for the persona's word.",
                default=True,
                applies="next",
            ),
            *_voice_fields(),
            *_wake_word_fields(),
            Field(
                "place",
                "hear_in",
                "Assistant Language: Expects",
                "choice",
                "Every device: a hint to speech-to-text (OpenAI's voice only). It still hears "
                "other languages. A device may choose its own in This Device.",
                ("any", "en"),
                default="en",
                applies="next",
            ),
            Field(
                "place",
                "assistant_full_access",
                "Full Access",
                "bool",
                "On: the assistant gets every tool of the brain: it looks through the cameras, "
                "changes settings and more. It moves a robot only as that robot's AI mode "
                "permits. On another screen, it does only what that screen may do. The robot "
                "safety limits stay. Off by default.",
                default=False,
                applies="next",
            ),
            Field(
                "place",
                "ai_tasks.enabled",
                "AI Tasks",
                "bool",
                "On: AI Control's Task panel starts a task, and so does a goal that you say or "
                "type to the assistant. The AI then looks and moves a robot by itself until the "
                "task is done, a limit is reached, or STOP. Off by default.",
                default=False,
                applies="next",
            ),
            Field(
                "place",
                "ai_tasks.time_limit_min",
                "AI Task Time Limit",
                "number",
                "",
                min=1,
                max=30,
                step=1,
                unit="min",
                default=5,
                applies="next",
            ),
            Field(
                "place",
                "ai_tasks.cost_limit_usd",
                "AI Task Cost Limit",
                "number",
                "One task stops when it has cost this much. For Claude Code, the API equivalent "
                "counts.",
                min=0.05,
                max=20,
                step=0.05,
                unit="$",
                default=1.0,
                applies="next",
            ),
            Field(
                "place",
                "ai_tasks.pictures",
                "AI Task Pictures",
                "number",
                "How many of its last pictures the AI sees in each step of a task. More pictures "
                "cost more for each step. A model with its own number in models.yaml "
                "(last_pictures: Sol and Astra see all) and Claude Code do not use this.",
                min=1,
                max=8,
                step=1,
                default=3,
                applies="next",
            ),
            Field(
                "place",
                "chat_keep_minutes",
                "Keep a Conversation For",
                "number",
                "So a reset by mistake can be undone. 0 keeps nothing.",
                min=0,
                max=1440,
                step=5,
                unit="min",
                applies="restart",
            ),
        ),
    ),
    Section(
        "lab",
        "The Lab",
        (
            Field("place", "name", "Name", "text", "The hub's title and the startup's."),
            Field(
                "theme",
                "quality.default",
                "Level of Detail",
                "choice",
                "For devices that don't pick their own.",
                QUALITY,
            ),
            Field(
                "theme",
                "hub.modules",
                "Buttons Around the Core",
                "list",
                "In this order, left and right of the core.",
                _modules,
                titles=_module_titles,
            ),
            _panel_field("left"),
            _panel_field("right"),
            Field("theme", "startup.style", "Startup", "choice", "", ("hyperspace", "assemble")),
            Field(
                "theme",
                "startup.hyperspace.impact_frame",
                "Impact Frame Before the Flash",
                "bool",
                "Black lines on white for a moment.",
            ),
            Field("theme", "clock", "Clock", "choice", "", ("24h", "12h")),
            Field(
                "theme",
                "hub.reset_after_s",
                "Back to the Start Screen After",
                "number",
                "With nobody using it. Never during Arm Control, a move or a voice turn.",
                min=60,
                max=7200,
                step=60,
                unit="s",
            ),
            Field(
                "theme",
                "motion.idle.sleep_after_s",
                "Dim After",
                "number",
                "Only if shorter than the time above.",
                min=60,
                max=7200,
                step=60,
                unit="s",
            ),
            Field("theme", "hub.type_to_chat", "Typing Anywhere Goes to the Ask Line", "bool"),
            Field(
                "theme",
                "colors.primary",
                "Main Color",
                "color",
                "Lines, rings and the assistant; the rest is tinted to match.",
            ),
        ),
    ),
    Section(
        "robots",
        "Robots",
        (
            Field(
                "place",
                "motion_allowed",
                "Robots May Move",
                "bool",
                "Off: Arm Control and the AI tools refuse every move.",
                applies="restart",
            ),
            Field(
                "place",
                "ai_modes.default",
                "AI Control of Robots",
                "choice",
                "What each AI may do with a robot that has no AI mode of its own (AI Control's "
                "Task panel sets one). Auto: it moves the robot without a question. Ask: you say "
                "yes once for each task. Read-only: it only looks.",
                ("auto", "ask", "read-only"),
                default="ask",
                applies="next",
                titles=lambda: {"auto": "Auto", "ask": "Ask", "read-only": "Read-only"},
            ),
            Field(
                "place",
                "trained_policy.duration",
                "Trained Policy: Run For",
                "number",
                "Seconds. 0: until Stop. Also on the Training page.",
                default=60,
                min=0,
                max=3600,
                step=5,
                unit="s",
                applies="next",
            ),
            Field(
                "place",
                "master_max_speed",
                "Master Max Speed",
                "number",
                "No robot goes faster than this share of its top speed. Each robot also has its "
                "own Max Speed, on its page.",
                default=100,
                min=1,
                max=100,
                step=1,
                unit="%",
                applies="next",
            ),
            Field(
                "place",
                "one_to_one",
                "Arm Control 1:1",
                "bool",
                "On: the arm can follow the hand 1:1. Off: relative only, and slower.",
                default=False,
                applies="restart",
            ),
            Field(
                "place",
                "ai_tools.max_joint_change_deg",
                "AI: Largest Joint Turn per Move",
                "number",
                "",
                default=30,
                min=1,
                max=90,
                step=1,
                unit="°",
                applies="restart",
            ),
            Field(
                "place",
                "ai_tools.max_move_cm",
                "AI: Largest Gripper Move",
                "number",
                "",
                default=10,
                min=1,
                max=30,
                step=1,
                unit="cm",
                applies="restart",
            ),
        ),
        help="Most of these apply when the brain restarts.",
    ),
    Section(
        "limits",
        "Safety Limits and Shut Down",
        (
            Field(
                "place",
                "limits.per_move",
                "AI: Limit Each Move",
                "bool",
                "Off: an AI tool may move any distance in one call.",
                applies="restart",
                safety=True,
            ),
            Field(
                "place",
                "limits.floor",
                "Floor (Stay Above the Table)",
                "bool",
                "Off: Arm Control and the AI tools may take the gripper below the table line.",
                applies="restart",
                safety=True,
            ),
        ),
        help="Always kept, whatever is set here: STOP on every screen, the soft joint limits "
        "and one controller at a time.",
        risky=True,
    ),
]


def register(section: Section) -> None:
    """A module adds its own settings (replacing a section with the same id)."""
    SECTIONS[:] = [s for s in SECTIONS if s.id != section.id] + [section]


VISITOR_FIELDS = (
    Field(
        "place",
        "visitor_mode.hide_settings",
        "Hide Settings",
        "bool",
        "On: in visitor mode, Settings shows only the way out, and every change is refused.",
        default=True,
        applies="next",
    ),
    Field(
        "place",
        "visitor_mode.hide_ai_spend",
        "Hide AI Spend",
        "bool",
        "On: in visitor mode, the hub does not say what the AI costs.",
        default=True,
        applies="next",
    ),
)


def _visitor_fields() -> tuple[Field, ...]:
    """⚙ → Visitor Mode (issue #805): what it hides, and one switch for each card in place.yaml
    (`visitor_mode.cards`), with the card's words as its label. A new card there gets its switch."""
    cards = tuple(
        Field(
            "place",
            f"visitor_mode.cards.{cid}.show",
            card["say"],
            "bool",
            "On: the hub shows this card in visitor mode.",
            default=True,
            applies="next",
        )
        for cid, card in config.visitor_mode()["cards"].items()
    )
    return VISITOR_FIELDS + cards


def sections() -> list[Section]:
    """Every section as it is now: The Lab starts with visitor mode's switches."""
    return [
        replace(s, fields=(*_visitor_fields(), *s.fields)) if s.id == "lab" else s for s in SECTIONS
    ]


def find(key: str) -> Field:
    for s in sections():
        for f in s.fields:
            if f.key == key:
                return f
    raise SettingError(f"There's no setting {key!r}.")


# ---------- files ----------

FILES = {"theme": "theme.yaml", "place": "place.yaml", "speed": "speed.yaml"}  # speed: no rows


def file_name(file: str) -> str:
    """The config file a settings file stands for, as `config.load_yaml` names it."""
    if file not in FILES:
        raise SettingError(f"Unknown settings file {file!r}.")
    return FILES[file]


def file_path(file: str) -> Path:
    """Where a change of a normal value goes: the place's local/ copy (made on the first change)."""
    return config.local_dir() / file_name(file)


def venue_path(vid: str) -> Path:
    """Where a change goes in this venue."""
    return config.local_dir() / config.venue_file(vid)


def values(file: str) -> dict:
    """What the brain uses: every layer of the file merged, with the venue in use on top."""
    return config.load_yaml(file_name(file), shared=file == "theme")


def normal_values(file: str) -> dict:
    """The same without the venue."""
    return config.normal_yaml(file_name(file), shared=file == "theme")


def base_values(file: str) -> dict:
    """The file without this place's changes (its local/ copy): what "Reset to default" of a normal
    value goes back to (quick job 161)."""
    local = file_path(file)
    out: dict = {}
    for path in config.layers(file_name(file), shared=file == "theme"):
        if path != local:
            out = config.merge(out, config.read_yaml(path))
    return out


def local_values(file: str) -> dict:
    """Only this place's changes to the normal values (its local/ copy; {} when there is none)."""
    path = file_path(file)
    return config.read_yaml(path) if path.is_file() else {}


def venue_values(file: str) -> dict:
    """Only what the venue in use has of its own ({} for the normal values)."""
    vid = config.venue()
    own = config.read_venue(vid).get(config.VENUE_SECTIONS[file_name(file)]) if vid else None
    return {config.MAX_SPEED: own} if own and file == "speed" else own or {}


LOCAL_HEAD = (
    "# This place's own settings: the settings page writes the values that changed here, and they\n"
    "# win over {name} in the folder above. Not in git. Delete a line to go back to that value.\n"
)
VENUE_HEAD = (
    "# A venue: its name, and only the values that are different there (docs/dev/places.md).\n"
    "# The settings page writes this file while the venue is in use. Not in git.\n"
)

KeyPath = str | tuple[str, ...]  # "hub.layout", or its parts (a robot's name may have a dot)


def _parts(path: KeyPath) -> tuple[str, ...]:
    return tuple(path.split(".")) if isinstance(path, str) else path


def _get(data: Any, path: KeyPath) -> Any:
    for part in _parts(path):
        if not isinstance(data, dict) or part not in data:
            return None
        data = data[part]
    return data


def _shown(f: Field, value: Any) -> Any:
    """A value of the files as the page shows it and the brain uses it."""
    if value is None:
        value = f.default
    if f.safety:
        value = value is not False and str(value).lower() not in ("off", "false", "no")
    return value


def problems() -> list[str]:
    """A sentence for each settings file that can't be read (the file and the line), for the top
    of the settings page (quick job 45)."""
    from lab_os import venues

    out = []
    reads = {FILES[file]: lambda file=file: normal_values(file) for file in ("theme", "place")}
    reads["The venue's file"] = lambda: venues.check(config.venue())
    for name, read_it in reads.items():
        try:
            read_it()
        except config.ConfigError as e:
            out.append(str(e))
        except (OSError, SettingError) as e:
            out.append(f"{name} can't be read: {e}")
    return list(dict.fromkeys(out))


def read() -> list[dict]:
    """Every section with its fields' current values (what /api/settings sends)."""
    from lab_os import venues

    cache: dict[tuple[str, str], Any] = {}
    readers = {
        "all": values,
        "normal": normal_values,
        "base": base_values,
        "local": local_values,
        "venue": venue_values,
    }

    def data(file: str, which: str):
        if (file, which) not in cache:
            try:
                cache[file, which] = readers[which](file)
            except (OSError, yaml.YAMLError, config.ConfigError):
                cache[file, which] = {}
        return cache[file, which]

    def value(f: Field, which: str) -> Any:
        return _get(data(f.file, which), f.path)

    venue = venues.name_in_use()
    locked = limits_locked_why(data("place", "all"))
    out = []
    for s in sections():
        fields = []
        for f in s.fields:
            here = bool(venue) and not f.every_venue  # a change goes into the venue
            changed = value(f, "venue" if here else "local") is not None
            fields.append(
                {
                    "key": f.key,
                    "file": f.file,
                    "label": f.label,
                    "kind": f.kind,
                    "help": f.help,
                    "choices": f.options(),
                    "titles": f.titles() if f.titles else {},
                    "min": f.min,
                    "max": f.max,
                    "step": f.step,
                    "unit": f.unit,
                    "applies": f.applies,
                    "value": _shown(f, value(f, "normal" if f.every_venue else "all")),
                    # what "Reset" gives (quick job 161): in a venue, the normal value. changed:
                    # this place (or the venue in use, `only_in`) has a value of its own
                    "default": _shown(f, value(f, "normal" if here else "base")),
                    "changed": changed,
                    "only_in": venue if here and changed else "",
                    "every_venue": f.every_venue,
                    "safety": f.safety,
                    "locked": locked if f.safety else "",
                }
            )
        out.append(
            {"id": s.id, "title": s.title, "help": s.help, "risky": s.risky, "fields": fields}
        )
    return out


def limits_locked_why(place_data: dict) -> str:
    """Why the safety limits can't be switched off here ("" = they can)."""
    if place_data.get("limits_locked"):
        return "limits_locked: true is set here, so the limits always stay on"
    return ""


def check(f: Field, value: Any) -> Any:
    """The value as it will be written, or SettingError with a sentence why not."""
    if f.kind == "bool":
        if not isinstance(value, bool):
            raise SettingError(f"{f.label}: on or off.")
        return value
    if f.kind == "number":
        try:
            n = float(value)
        except (TypeError, ValueError):
            raise SettingError(f"{f.label}: a number, please.") from None
        if (f.min is not None and n < f.min) or (f.max is not None and n > f.max):
            raise SettingError(f"{f.label}: between {f.min:g} and {f.max:g}{f.unit}.")
        return int(n) if n.is_integer() and (f.step or 1) >= 1 else round(n, 4)
    if f.kind == "choice":
        if value not in f.options():
            raise SettingError(f"{f.label}: one of {', '.join(map(str, f.options()))}.")
        return value
    if f.kind == "list":
        options = f.options()
        if not isinstance(value, list) or any(v not in options for v in value):
            raise SettingError(f"{f.label}: pick from {', '.join(options)}.")
        return list(dict.fromkeys(value))
    if f.kind == "color":
        if not (isinstance(value, str) and len(value) == 7 and value.startswith("#")):
            raise SettingError(f"{f.label}: a color like #29d4ff.")
        try:
            int(value[1:], 16)
        except ValueError:
            raise SettingError(f"{f.label}: a color like #29d4ff.") from None
        return value.lower()
    if f.kind == "text":
        text = str(value).strip()
        if not text or len(text) > 60:
            raise SettingError(f"{f.label}: 1 to 60 characters.")
        return text
    raise SettingError(f"{f.label}: can't be changed here.")


def write(key: str, value: Any) -> Any:
    """Change one setting: the normal value in the place's local/ copy of its file, or, while a
    venue is in use, only that venue's (`save_value`)."""
    f = find(key)
    value = check(f, value)
    with config.FILES, config.in_venue(config.venue()):
        if f.path in PANEL_SIDES:  # a panel shows on one side only (issue #556)
            other = PANEL_SIDES[1 - PANEL_SIDES.index(f.path)]
            there = _get(values(f.file), other) or []
            titles = _panel_titles()
            both = [titles.get(p, p) for p in value if p in there]
            if both:
                side = other.rsplit(".", 1)[1]
                raise SettingError(
                    f"{', '.join(both)}: already on the {side}. Turn it off there first."
                )
        if f.safety and value is False:
            _check_not_locked(f)
        flow = f.kind == "list"
        if f.every_venue:
            return write_value(f.file, f.path, value, flow=flow)
        return save_value(f.file, f.path, value, default=f.default, flow=flow)


def _check_not_locked(f: Field) -> None:
    if why := limits_locked_why(values("place")):
        raise SettingError(f"{f.label} can't be switched off here: {why}.")


def value_now(key: str) -> Any:
    """The value of a setting that the brain uses now."""
    f = find(key)
    return _shown(f, _get((normal_values if f.every_venue else values)(f.file), f.path))


def own_value(key: str) -> dict:
    """If the place has a value of its own for this setting now ("changed"), and the name of the
    venue when that value is only there ("only_in"), as `read` says it."""
    from lab_os import venues

    f = find(key)
    here = bool(config.venue()) and not f.every_venue
    changed = _get((venue_values if here else local_values)(f.file), f.path) is not None
    return {"changed": changed, "only_in": venues.name_in_use() if here and changed else ""}


def reset(key: str) -> Any:
    """Take one setting back: in a venue, its own value goes and the normal value is valid; else its
    line leaves the place's local/ copy, so the files below it decide again (quick job 161).
    Returns the value the brain uses now."""
    f = find(key)
    with config.FILES, config.in_venue(config.venue()):
        in_venue = bool(config.venue()) and not f.every_venue
        after = _shown(f, _get((normal_values if in_venue else base_values)(f.file), f.path))
        if f.safety and after is False:
            _check_not_locked(f)
        if in_venue:
            _leave_venue(f.file, f.path)
        else:
            remove_value(f.file, f.path)
        return value_now(key)


# ---------- the values in the files ----------


def save_value(
    file: str, path: KeyPath, value: Any, default: Any = None, flow: bool = False
) -> Any:
    """Keep a value where the change belongs (issue #806). No venue in use: the normal value. In a
    venue: only that venue's, and a value that equals the normal one leaves the venue. `default`:
    what the brain uses when no file has it."""
    with config.FILES:
        vid = config.venue()
        if not vid:
            return write_value(file, path, value, flow=flow)
        normal = _get(normal_values(file), path)
        normal = default if normal is None else normal
        if isinstance(value, bool) and isinstance(normal, str):
            normal = config.on_off(normal, str(path))
        if value == normal:
            _leave_venue(file, path)
        else:
            _write(venue_path(vid), _in_venue(file, path), value, VENUE_HEAD, flow)
        return value


def _in_venue(file: str, path: KeyPath) -> tuple[str, ...]:
    """Where a value is in a venue's file. The file `speed` is its section max_speed already."""
    section = config.VENUE_SECTIONS[file_name(file)]
    parts = _parts(path)
    return parts if file == "speed" else (section, *parts)


def _leave_venue(file: str, path: KeyPath) -> None:
    """The venue in use has no value of its own here any more."""
    vid, parts = config.venue(), _in_venue(file, path)
    mine, below = venue_path(vid), {}
    for layer in config.layers(config.venue_file(vid)):
        if layer != mine:
            below = config.merge(below, config.read_yaml(layer))
    if _get(below, parts) is not None:  # a file that ⚙ does not change has one: null on top of it
        _write(mine, parts, None, VENUE_HEAD)
    else:
        _remove(mine, parts)


def write_value(file: str, path: KeyPath, value: Any, flow: bool = False) -> Any:
    """Write one normal value into the place's local/ copy of `file` (made on the first change).
    `flow`: a list in the one-line [a, b] style. For values that are the same in every venue too:
    the Command Center's `drive_from` (quick job 134)."""
    with config.FILES:
        normal_values(file)  # a layer that can't be read: ConfigError with the file and the line
        head = LOCAL_HEAD.format(name=file_name(file))
        return _write(file_path(file), _parts(path), value, head, flow)


def remove_value(file: str, path: KeyPath) -> None:
    """Remove a normal value from the place's local/ copy of `file` (and a section left empty by
    it), keeping the file's comments. Nothing to do when it isn't there."""
    with config.FILES:
        normal_values(file)
        _remove(file_path(file), _parts(path))


def write_venue_name(vid: str, name: str) -> None:
    _write(venue_path(vid), ("name",), name, VENUE_HEAD)


def write_new_venue(path: Path, data: dict) -> None:
    config.save_text(path, VENUE_HEAD + yaml.safe_dump(data, sort_keys=False, allow_unicode=True))


def _round_trip() -> YAML:
    rt = YAML()
    rt.preserve_quotes = True
    rt.width = 4096  # never re-wrap long comment lines
    return rt


def _load(rt: YAML, path: Path, text: str) -> Any:
    try:
        return rt.load(text)
    except Exception as e:  # ruamel's own errors: the same sentence as a broken layer
        raise config.ConfigError(config.broken_yaml(path, e)) from None


def _remove(path: Path, parts: tuple[str, ...]) -> None:
    if not path.is_file():
        return
    rt = _round_trip()
    before = path.read_text()
    data = _load(rt, path, before)
    *parents, last = parts
    chain, node = [], data
    for part in parents:
        if not isinstance(node, dict) or not isinstance(node.get(part), dict):
            return
        chain.append((node, part))
        node = node[part]
    if not isinstance(node, dict) or last not in node:
        return
    del node[last]
    for holder, part in reversed(chain):  # sections left empty go too
        if holder[part]:
            break
        del holder[part]
    if not data:  # nothing left but the head comment
        head = []
        for line in before.splitlines():  # the file's head comment
            if not line.startswith("#"):
                break
            head.append(line + "\n")
        config.save_text(path, "".join(head))
        return
    out = io.StringIO()
    rt.dump(data, out)
    config.save_text(path, _keep_untouched_lines(before, out.getvalue()))


def _write(path: Path, parts: tuple[str, ...], value: Any, head: str, flow: bool = False) -> Any:
    """Write one value into a file, keeping its comments and layout. A new file starts with
    `head`."""
    rt = _round_trip()
    before = path.read_text() if path.exists() else head
    loaded = _load(rt, path, before)
    data = loaded if loaded is not None else {}
    *parents, last = parts
    node = data
    for part in parents:
        if part not in node or not isinstance(node[part], dict):
            node[part] = {}
        node = node[part]
    if flow:  # keep the one-line [a, b] style
        from ruamel.yaml.comments import CommentedSeq

        seq = CommentedSeq(value)
        seq.fa.set_flow_style()
        value_out = seq
    elif isinstance(value, str) and not _reads_as_text(value):
        # ruamel writes `on`, `off`, `yes`, `no` plain, and the brain's YAML reads them back as
        # True/False: quote them.
        from ruamel.yaml.scalarstring import DoubleQuotedScalarString

        value_out = DoubleQuotedScalarString(value)
    else:
        value_out = value
    node[last] = value_out
    out = io.StringIO()
    rt.dump(data, out)
    if loaded is None:  # a new local file: its head comment, then the first value
        config.save_text(path, before + out.getvalue())
    else:
        config.save_text(path, _keep_untouched_lines(before, out.getvalue()))
    return value


def _reads_as_text(value: str) -> bool:
    """Does the brain's YAML read this back as text without quotes?"""
    try:
        return isinstance(yaml.safe_load(f"v: {value}")["v"], str)
    except (yaml.YAMLError, KeyError, TypeError):
        return False


def _same(line: str) -> str:
    """A line's meaning, ignoring the spacing ruamel changes (`{ a: 1 }` → `{a: 1}`)."""
    return re.sub(r"\s+", " ", line).replace("{ ", "{").replace(" }", "}").strip()


def _keep_untouched_lines(before: str, after: str) -> str:
    """Every line that didn't change in meaning stays exactly as it was written."""
    old, new = before.splitlines(), after.splitlines()
    out: list[str] = []
    matcher = difflib.SequenceMatcher(None, [_same(x) for x in old], [_same(x) for x in new])
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        out += old[i1:i2] if op == "equal" else new[j1:j2]
    return "\n".join(out) + ("\n" if after.endswith("\n") else "")
