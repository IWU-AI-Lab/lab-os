"""The settings page's schema: which config values the hub can show and change, and how.

Each setting is a `Field` (a value in one config file, a kind of input, a label); fields come in
`Section`s. The settings page (`/settings`) draws whatever is listed here, so **adding a setting is
adding a Field**, and a new module adds its own section with `register(Section(...))` when it's
imported. A change goes into the place's `local/` folder (not in git), and only the changed value:
`local/theme.yaml`, `local/place.yaml` or `local/venues/<name>.yaml` (the venue this brain runs).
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
AI_MODE = "place:ai_modes.default"  # the default for each robot; only a person changes it
QUALITY = ("maximal", "full", "reduced", "minimal")


class SettingError(ValueError):
    """A value the field doesn't accept (the message is a full sentence for the page)."""


@dataclass(frozen=True)
class Field:
    file: str  # theme | place | venue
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
    # in a venue with `limits_locked: true`
    safety: bool = False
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
                "venue",
                "persona",
                "Persona in This Venue",
                "choice",
                "Default: the same as above.",
                lambda: ["default", *_personas()],
                applies="next",
            ),
            Field(
                "place",
                "ai_budget_usd_month",
                "Monthly AI Budget",
                "number",
                "The chat pauses when this month's spend reaches it.",
                min=0,
                max=1000,
                step=1,
                unit="$",
                applies="next",
            ),
            Field(
                "place",
                "claude_code_usd_month",
                "Monthly Claude Code Limit",
                "number",
                "An API equivalent, not money: what Claude Code's AI tasks would cost with the "
                "Claude API. At this limit, the next AI takes over.",
                min=0,
                max=1000,
                step=1,
                unit="$",
                default=50,
                applies="next",
            ),
            Field(
                "venue",
                "wake_word",
                "Wake Word in This Venue",
                "choice",
                "Devices that chose the wake word listen for the persona's word. Default: on.",
                choices=("default", "on", "off"),
                applies="restart",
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
                "venue",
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
                "yes once for each task. Read-only: it only looks. In every venue, at once.",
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
                "No robot goes faster than this share of its top speed. In every venue, at once. "
                "Each robot also has its own Max Speed, on its page.",
                default=100,
                min=1,
                max=100,
                step=1,
                unit="%",
                applies="next",
            ),
            Field(
                "venue",
                "one_to_one",
                "Arm Control 1:1",
                "bool",
                "On: the arm can follow the hand 1:1. Off: relative only, and slower.",
                default=False,
                applies="restart",
            ),
            Field(
                "venue",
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
                "venue",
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
        help="In this venue. Most of these apply when the brain restarts.",
    ),
    Section(
        "limits",
        "Safety Limits and Shut Down",
        (
            Field(
                "venue",
                "limits.per_move",
                "AI: Limit Each Move",
                "bool",
                "Off: an AI tool may move any distance in one call.",
                applies="restart",
                safety=True,
            ),
            Field(
                "venue",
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


def file_name(file: str, venue: str | None = None) -> str:
    """The config file a settings file stands for, as `config.load_yaml` names it."""
    if file == "theme":
        return "theme.yaml"
    if file == "place":
        return "place.yaml"
    if file == "venue":
        from lab_os.venues import default_venue_name

        return f"venues/{venue or default_venue_name()}.yaml"
    raise SettingError(f"Unknown settings file {file!r}.")


def file_path(file: str, venue: str | None = None) -> Path:
    """Where a change to `file` goes: the place's local/ copy (made on the first change)."""
    return config.local_dir() / file_name(file, venue)


def values(file: str, venue: str | None = None) -> dict:
    """What the brain uses: every layer of the file merged."""
    return config.load_yaml(file_name(file, venue), shared=file == "theme")


def base_values(file: str, venue: str | None = None) -> dict:
    """The file without this place's changes (its local/ copy): what "Reset to default" goes back
    to (quick job 161)."""
    name = file_name(file, venue)
    local = file_path(file, venue)
    out: dict = {}
    for path in config.layers(name, shared=file == "theme"):
        if path != local:
            out = config.merge(out, config.read_yaml(path))
    return out


def local_values(file: str, venue: str | None = None) -> dict:
    """Only this place's changes to the file (its local/ copy; {} when there is none)."""
    path = file_path(file, venue)
    return config.read_yaml(path) if path.is_file() else {}


LOCAL_HEAD = (
    "# This place's own settings: the settings page writes the values that changed here, and they\n"
    "# win over {name} in the folder above. Not in git. Delete a line to go back to that value.\n"
)


def _get(data: Any, path: str) -> Any:
    for part in path.split("."):
        if not isinstance(data, dict) or part not in data:
            return None
        data = data[part]
    return data


def problems(venue: str | None = None) -> list[str]:
    """A sentence for each settings file that can't be read (the file and the line), for the top
    of the settings page (quick job 45)."""
    out = []
    for file in ("theme", "place", "venue"):
        try:
            values(file, venue)
        except config.ConfigError as e:
            out.append(str(e))
        except (OSError, SettingError) as e:
            out.append(f"{file_name(file, venue)} can't be read: {e}")
    return out


def read(venue: str | None = None) -> list[dict]:
    """Every section with its fields' current values (what /api/settings sends)."""
    cache: dict[tuple[str, str], Any] = {}
    readers = {"all": values, "base": base_values, "local": local_values}

    def data(file: str, which: str = "all"):
        if (file, which) not in cache:
            try:
                cache[file, which] = readers[which](file, venue)
            except (OSError, yaml.YAMLError, config.ConfigError):
                cache[file, which] = {}
        return cache[file, which]

    def shown(f: Field, value: Any) -> Any:
        if value is None:
            value = f.default
        if f.safety:
            value = value is not False and str(value).lower() not in ("off", "false", "no")
        return value

    locked = limits_locked_why(data("venue"))
    out = []
    for s in sections():
        fields = []
        for f in s.fields:
            value = shown(f, _get(data(f.file), f.path))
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
                    "value": value,
                    # what "Reset to default" gives; changed: this place changed it (quick job 161)
                    "default": shown(f, _get(data(f.file, "base"), f.path)),
                    "changed": _get(data(f.file, "local"), f.path) is not None,
                    "safety": f.safety,
                    "locked": locked if f.safety else "",
                }
            )
        out.append(
            {"id": s.id, "title": s.title, "help": s.help, "risky": s.risky, "fields": fields}
        )
    return out


def limits_locked_why(venue_data: dict) -> str:
    """Why the safety limits can't be switched off in this venue ("" = they can)."""
    if venue_data.get("limits_locked"):
        return "this venue has limits_locked: true: the limits always stay on"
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


def write(key: str, value: Any, venue: str | None = None) -> Any:
    """Change one setting in the place's local/ copy of its file (made on the first change),
    keeping that file's comments and layout."""
    f = find(key)
    value = check(f, value)
    if f.path in PANEL_SIDES:  # a panel shows on one side only (issue #556)
        other = PANEL_SIDES[1 - PANEL_SIDES.index(f.path)]
        there = _get(values(f.file, venue), other) or []
        titles = _panel_titles()
        both = [titles.get(p, p) for p in value if p in there]
        if both:
            side = other.rsplit(".", 1)[1]
            raise SettingError(
                f"{', '.join(both)}: already on the {side}. Turn it off there first."
            )
    if f.safety and value is False:
        why = limits_locked_why(values("venue", venue))
        if why:
            raise SettingError(f"{f.label} can't be switched off here: {why}.")
    return write_value(f.file, f.path, value, venue, flow=f.kind == "list")


def reset(key: str, venue: str | None = None) -> Any:
    """Take one setting back to its default: its line leaves the place's local/ copy, so the files
    below it decide again (quick job 161). Returns the value the brain uses now."""
    f = find(key)
    remove_value(f.file, f.path, venue)
    value = _get(values(f.file, venue), f.path)
    if value is None:
        value = f.default
    if f.safety:
        value = value is not False and str(value).lower() not in ("off", "false", "no")
    return value


def remove_value(file: str, dotted: str, venue: str | None = None) -> None:
    """Remove the value at `dotted` from the place's local/ copy of `file` (and a section left
    empty by it), keeping the file's comments. Nothing to do when it isn't there."""
    values(file, venue)  # a layer that can't be read: ConfigError with the file and the line
    path = file_path(file, venue)
    if not path.is_file():
        return
    rt = YAML()
    rt.preserve_quotes = True
    rt.width = 4096
    before = path.read_text()
    try:
        data = rt.load(before)
    except Exception as e:
        raise config.ConfigError(config.broken_yaml(path, e)) from None
    *parents, last = dotted.split(".")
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
    out = io.StringIO()
    if data:
        rt.dump(data, out)
    text = out.getvalue()
    if not data:  # nothing left but the head comment
        head = []
        for line in before.splitlines():  # the file's head comment
            if not line.startswith("#"):
                break
            head.append(line + "\n")
        path.write_text("".join(head))
        return
    path.write_text(_keep_untouched_lines(before, text))


def write_value(
    file: str, dotted: str, value: Any, venue: str | None = None, flow: bool = False
) -> Any:
    """Write one value at `dotted` into the place's local/ copy of `file` (made on the first
    change), keeping that file's comments and layout. `flow`: a list in the one-line [a, b]
    style. For values with no Field too (the Command Center's `drive_from`, quick job 134)."""
    values(file, venue)  # a layer that can't be read: ConfigError with the file and the line
    path = file_path(file, venue)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(LOCAL_HEAD.format(name=file_name(file, venue)))
    rt = YAML()
    rt.preserve_quotes = True
    rt.width = 4096  # never re-wrap long comment lines
    before = path.read_text()
    try:
        loaded = rt.load(before)
    except Exception as e:  # ruamel's own errors: the same sentence as a broken layer
        raise config.ConfigError(config.broken_yaml(path, e)) from None
    data = loaded if loaded is not None else {}
    *parents, last = dotted.split(".")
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
    elif isinstance(value, str) and not isinstance(yaml.safe_load(f"v: {value}")["v"], str):
        # ruamel writes `on`, `off`, `yes`, `no` plain, and the brain's YAML reads them back as
        # True/False (a choice like "Wake Word in This Venue: on" came back as true): quote them.
        from ruamel.yaml.scalarstring import DoubleQuotedScalarString

        value_out = DoubleQuotedScalarString(value)
    else:
        value_out = value
    node[last] = value_out
    out = io.StringIO()
    rt.dump(data, out)
    if loaded is None:  # a new local file: its head comment, then the first value
        path.write_text(before + out.getvalue())
    else:
        path.write_text(_keep_untouched_lines(before, out.getvalue()))
    return value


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
