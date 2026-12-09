"""AI setups (models.yaml): where an AI service is, which model, which key, what it costs.

Almost every setup speaks the OpenAI-style chat interface, so they differ only by address, model
name and key name. `pick()` follows `fallback` when a setup's key isn't in the environment (.env).
A setup with `program` (Claude Code, issue #711) has no address: an outside program on this computer
does the AI tasks with its own login. Only AI tasks use it; the chat never does.

A setup with `task_api: responses` (issue #707) is a model that thinks and uses tools in an AI task:
the task asks it through OpenAI's Responses API (`lab_os.ai.responses`). The chat never does.

AI tasks have an order of their own for when a service does not work: `task_order`.
"""

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from lab_os import config

log = logging.getLogger(__name__)

SETUP_FIELDS = {
    "where",
    "base_url",
    "program",
    "model",
    "key_env",
    "price_per_mtok",
    "options",
    "fallback",
    "pictures",
    "tools",
    "task_api",
    "last_pictures",
}
# models.yaml's `task_order` when the file has none (a place's own file): names it lacks are skipped
TASK_ORDER = ("sol", "arm", "claude-code", "backup", "local")


@dataclass(frozen=True)
class Setup:
    name: str
    base_url: str
    model: str
    key_env: str | None = None  # None = no key needed (a local server)
    where: str = ""  # a few words for people: "OpenAI", "On this computer"
    price_in: float = 0.0  # US dollars per 1M input tokens
    price_cached: float = 0.0  # ... per 1M cached input tokens
    price_out: float = 0.0  # ... per 1M output tokens (including reasoning)
    options: dict = field(default_factory=dict)  # added to every request
    fallback: str | None = None
    program: str = ""  # an outside program instead of an address (lab_os.ai.outside)
    # ... per 1M input tokens written to a cache (Claude: 5 minutes, OpenAI: 30 minutes)
    price_write_5m: float = 0.0
    price_write_1h: float = 0.0  # ... to a 1-hour cache
    pictures: bool = True  # the model sees pictures (an AI task needs it)
    tools: bool = True  # the model calls tools (an AI task needs it)
    responses: bool = False  # an AI task uses OpenAI's Responses API (`task_api: responses`)
    # How many of its last pictures the model sees in an AI task: "0", "3", ..., or "all". "": the
    # place's AI Task Pictures setting (lab_os.ai.pictures.how_many). Claude Code sees all.
    last_pictures: str = ""

    @property
    def title(self) -> str:
        """The service in a sentence: "OpenAI", "Claude Code"."""
        return self.where.split(",")[0].strip() or self.name

    @property
    def service(self) -> str:
        """Setups of one service get one turn together in an AI task."""
        return self.program or urlparse(self.base_url).netloc

    @property
    def keeps(self) -> bool:
        """In an AI task, every message and picture stays in the conversation. A model that thinks
        loses its thoughts, and the cache, when an earlier message changes."""
        return bool(self.program) or self.responses

    @property
    def costs_money(self) -> bool:
        """Each call costs real money, so the monthly AI budget counts."""
        return not self.program and max(self.price_in, self.price_cached, self.price_out) > 0

    @property
    def key(self) -> str | None:
        return os.environ.get(self.key_env) or None if self.key_env else None

    @property
    def usable(self) -> bool:
        """Has what it needs to try: a key, or no key needed."""
        return self.key_env is None or bool(self.key)

    @property
    def local(self) -> bool:
        """Runs on this computer or the lab network (no internet needed)."""
        host = urlparse(self.base_url).hostname or ""
        return host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local")

    def cost(
        self,
        tokens_in: int,
        tokens_out: int,
        tokens_cached: int = 0,
        written_5m: int = 0,
        written_1h: int = 0,
    ) -> float:
        """`tokens_in`: all input tokens, with the cached and the written ones."""
        fresh = max(0, tokens_in - tokens_cached - written_5m - written_1h)
        return (
            fresh * self.price_in
            + tokens_cached * self.price_cached
            + written_5m * self.price_write_5m
            + written_1h * self.price_write_1h
            + tokens_out * self.price_out
        ) / 1_000_000


class NoSetup(LookupError):
    """No usable AI setup. The message is a short sentence for the screen (and for visitors);
    `detail` names the keys and the file, for the tooltip and the log (quick job 153)."""

    def __init__(self, message: str, detail: str = ""):
        super().__init__(message)
        self.detail = detail or message


def load_setups(path: Path | None = None) -> dict[str, Setup]:
    path = path or config.shared_path("models.yaml")
    raw = config.parse_yaml(path.read_text()) or {}
    setups = {}
    for name, spec in (raw.get("setups") or {}).items():
        for key in set(spec) - SETUP_FIELDS:
            log.warning("%s: setup %s: unknown field %r (ignored)", path, name, key)
        price = spec.get("price_per_mtok") or {}
        key_env = spec.get("key_env")
        setups[name] = Setup(
            name=name,
            # an outside program has no address; every other setup needs one
            base_url="" if spec.get("program") else str(spec["base_url"]).rstrip("/"),
            model=str(spec["model"]),
            key_env=None if key_env in (None, "none", "") else str(key_env),
            where=str(spec.get("where", "")),
            price_in=float(price.get("input", 0)),
            price_cached=float(price.get("cached_input", price.get("input", 0))),
            price_out=float(price.get("output", 0)),
            options=dict(spec.get("options") or {}),
            fallback=spec.get("fallback"),
            program=str(spec.get("program") or ""),
            price_write_5m=float(
                price.get("cache_write_5m", price.get("cache_write", price.get("input", 0)))
            ),
            price_write_1h=float(price.get("cache_write_1h", price.get("input", 0))),
            pictures=spec.get("pictures") is not False,
            tools=spec.get("tools") is not False,
            responses=spec.get("task_api") == "responses",
            last_pictures=_last_pictures(path, name, spec),
        )
    return setups


def _last_pictures(path: Path, name: str, spec: dict) -> str:
    """A setup's `last_pictures`: a number from 0, or `all`; "" when it has none or a wrong one."""
    value = spec.get("last_pictures")
    if value is None:
        return ""
    if spec.get("program"):
        log.warning(
            "%s: setup %s: an outside program keeps every picture (last_pictures)", path, name
        )
        return ""
    if str(value).strip().lower() == "all":
        return "all"
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return str(value)
    log.warning("%s: setup %s: last_pictures is a number from 0, or all (ignored)", path, name)
    return ""


def load_task_order(path: Path | None = None) -> list[str]:
    """models.yaml's `task_order`: the setups that take over in an AI task, the first one first."""
    raw = config.parse_yaml((path or config.shared_path("models.yaml")).read_text()) or {}
    order = raw.get("task_order")
    return [str(n) for n in order] if isinstance(order, list) else list(TASK_ORDER)


def task_queue(name: str, setups: dict[str, Setup], order: list[str]) -> list[Setup]:
    """Who does an AI task, in order: the selected setup, then all others from the top of `order`.
    Each service is in it once, so the order never goes in a circle."""
    if name not in setups:
        raise NoSetup(f"There's no AI setup called {name!r} in models.yaml.")
    out: list[Setup] = []
    for setup in (setups[n] for n in [name, *order] if n in setups):
        if setup.service not in [s.service for s in out]:
            out.append(setup)
    return out


def pick(name: str, setups: dict[str, Setup] | None = None) -> Setup:
    """The setup `name`, or the first usable one along its `fallback` chain."""
    setups = load_setups() if setups is None else setups
    tried, current = [], name
    while current and current not in [t.name for t in tried]:
        setup = setups.get(current)
        if setup is None:
            raise NoSetup(f"There's no AI setup called {current!r} in models.yaml.")
        if setup.usable and not setup.program:
            return setup
        tried.append(setup)
        current = setup.fallback
    if all(t.program for t in tried):
        raise NoSetup(f"The AI setup {name!r} does only AI tasks. Choose another one.")
    keys = " or ".join(t.key_env for t in tried if t.key_env)
    env = config.env_file()  # the repo's own .env is at the top of the repo, not in config/
    short = env.name if config.is_default() else f"{env.parent.name}/{env.name}"
    raise NoSetup(
        f"Add an AI key to {short}, then restart.",
        f"The AI isn't set up here yet: add {keys} to {env}, then restart.",
    )
