"""Robot kinds as plug-ins (issue #477): remove one, and the brain still works; add one, and it
looks like it belongs.

Each kind is a folder here (raspbot/, so101/, xarm/) whose `__init__.py` makes one `PLUGIN`, a
`lab_os.plugins.base.RobotPlugin`. A plug-in from another package registers itself through the
Python entry point group `lab_os.plugins` (`[project.entry-points."lab_os.plugins"]` in its
pyproject.toml, the value a `RobotPlugin`). A plug-in is *on* when devices.yaml has a device of
one of its kinds (`active`); `lab-os serve --fake <name>` turns one on with its fake robot.

The shared code asks only this module: `active(...)` for the plug-ins of this run, and the small
helpers below for the parts every page and tool needs (pages, models, Monitor kinds). How to add a
kind: docs/dev/add-a-robot.md.
"""

from __future__ import annotations

import importlib
import json
import logging
import pkgutil
from collections.abc import Iterable
from importlib import metadata

from lab_os.plugins.base import MonitorKind, Page, Parts, Requirements, RobotPlugin

__all__ = [
    "MonitorKind",
    "Page",
    "Parts",
    "Requirements",
    "RobotPlugin",
    "active",
    "discover",
    "register",
]

log = logging.getLogger(__name__)

ENTRY_POINTS = "lab_os.plugins"
_extra: dict[str, RobotPlugin] = {}  # registered while running (the tests' sample plug-in)
_found: dict[str, RobotPlugin] | None = None


def register(plugin: RobotPlugin) -> None:
    """Add a plug-in while running (tests; a script). `unregister` takes it away again."""
    _extra[plugin.name] = plugin


def unregister(name: str) -> None:
    _extra.pop(name, None)


def _built_in() -> dict[str, RobotPlugin]:
    out = {}
    for info in pkgutil.iter_modules(__path__):
        if not info.ispkg:
            continue
        module = importlib.import_module(f"{__name__}.{info.name}")
        plugin = getattr(module, "PLUGIN", None)
        if isinstance(plugin, RobotPlugin):
            out[plugin.name] = plugin
    return out


def _from_entry_points() -> dict[str, RobotPlugin]:
    out = {}
    for ep in metadata.entry_points(group=ENTRY_POINTS):
        try:
            plugin = ep.load()
        except Exception as e:  # noqa: BLE001 (one broken plug-in must not stop the brain)
            log.warning("The robot plug-in %s did not load: %s", ep.name, e)
            continue
        if isinstance(plugin, RobotPlugin):
            out[plugin.name] = plugin
    return out


def discover() -> dict[str, RobotPlugin]:
    """Every plug-in this computer has, on or not: name → plug-in."""
    global _found
    if _found is None:
        _found = _built_in() | _from_entry_points()
    return _found | _extra


def for_kind(kind: str) -> RobotPlugin | None:
    """The plug-in of a devices.yaml kind ("so101-leader" → the SO-101's), or None."""
    return next((p for p in discover().values() if kind in p.kinds), None)


def active(registry=None, fakes: Iterable[str] = ()) -> list[RobotPlugin]:
    """The plug-ins that devices.yaml turns on (a device of one of their kinds), and the ones that
    `fakes` names (`lab-os serve --fake raspbot`). No registry: the place's devices.yaml."""
    if registry is None:
        from lab_os import config
        from lab_os.devices import Registry, load_registry

        try:
            registry = load_registry()
        except (config.ConfigError, OSError, ValueError) as e:
            log.warning("No robot plug-ins: %s", e)
            registry = Registry()
    kinds = {d.kind for d in registry.devices.values() if not d.off_limits}
    fakes = set(fakes)
    unknown = fakes - set(discover())
    if unknown:
        raise ValueError(
            f"No robot plug-in called {', '.join(sorted(unknown))}. "
            f"There are: {', '.join(sorted(discover()))}."
        )
    return [p for p in discover().values() if p.name in fakes or any(k in kinds for k in p.kinds)]


def pages(plugins: Iterable[RobotPlugin]) -> list[Page]:
    """Every page of these plug-ins, in their order."""
    return [page for p in plugins for page in p.all_pages()]


def monitor_kinds(plugins: Iterable[RobotPlugin]) -> dict[str, MonitorKind]:
    """The Monitor kinds of these plug-ins: id → kind (the arms' /monitor/<id> pages)."""
    return {p.monitor.id: p.monitor for p in plugins if p.monitor}


def for_pages(plugins: Iterable[RobotPlugin]) -> list[dict]:
    """What the pages' scripts need of each plug-in (/plugins.js): no Python, only data."""
    out = []
    for p in plugins:
        out.append(
            {
                "name": p.name,
                "title": p.title,
                "kinds": list(p.kinds),
                "live_kind": p.live_kind,
                "pages": [
                    {
                        "id": pg.id,
                        "path": pg.path,
                        "title": pg.title,
                        "icon": pg.icon,
                        "keep_open": pg.keep_open,
                        "vr": pg.vr,
                        "vr_icon": pg.vr_icon or pg.icon,
                        "monitor_card": pg.monitor_card,
                    }
                    for pg in p.all_pages()
                ],
                "monitor": (
                    {
                        "id": p.monitor.id,
                        "title": p.monitor.title,
                        "robot": p.monitor.robot,
                        "models": list(p.monitor.models),
                    }
                    if p.monitor
                    else None
                ),
                "modules": list(p.modules),
                "models": dict(p.models),
                "tool_titles": dict(p.tool_titles),
            }
        )
    return out


def plugins_js(plugins: Iterable[RobotPlugin]) -> str:
    """/plugins.js: the plug-ins that are on, for the pages' scripts (no imports). MODELS and
    MODEL_CHOICES are every plug-in's: the shared fake arm is a software SO-101, and a model draws
    nothing that is not there."""
    data = json.dumps(for_pages(plugins), indent=1, ensure_ascii=False)
    every = discover().values()
    models = {m: url for p in every for m, url in p.models.items()}
    choices = [
        {"kind": k, "style": st, "label": label} for p in every for k, st, label in p.model_choices
    ]
    return (
        "// The robot plug-ins that are on (issue #477), made by the brain: lab_os.plugins.\n"
        f"export const PLUGINS = {data};\n"
        f"export const MODELS = {json.dumps(models)};\n"
        f"export const MODEL_CHOICES = {json.dumps(choices, ensure_ascii=False)};\n"
    )


def arm_kinds() -> dict[str, str]:
    """Every devices.yaml kind that a plug-in drives as an arm → how one is said aloud."""
    return {k: said for p in discover().values() for k, said in p.arm_kinds.items()}


def leader_kinds() -> tuple[str, ...]:
    """Every devices.yaml kind of a leader arm (it drives nothing)."""
    return tuple(k for p in discover().values() for k in p.leader_kinds)


def live_kinds() -> dict[str, str]:
    """Every plug-in's devices.yaml kinds → what the live device list calls them: "arm" (also the
    leaders) or "robot"."""
    return {k: p.live_kind for p in discover().values() for k in p.kinds}


async def stop_every_robot(app, plugins: Iterable[RobotPlugin]) -> None:
    """STOP for each plug-in's robots (the brain's end): the shared layer calls each one's own
    stop; one that fails does not keep the next one from stopping."""
    for p in plugins:
        try:
            await p.stop(app, "")
        except Exception as e:  # noqa: BLE001 (the others must still stop)
            log.warning("%s: STOP failed: %s", p.title, e)


def kinds_js(plugins: Iterable[RobotPlugin], template: str) -> str:
    """/static/arm/kinds.js with the Monitor kinds of these plug-ins in place of its KINDS."""
    kinds = {
        k.id: {"title": k.title, "robot": k.robot, "models": list(k.models)}
        for k in monitor_kinds(plugins).values()
    }
    head, sep, rest = template.partition("export const KINDS = ")
    if not sep:
        return template
    _, end, tail = rest.partition("};\n")
    return f"{head}{sep}{json.dumps(kinds, ensure_ascii=False)};\n{tail}" if end else template
