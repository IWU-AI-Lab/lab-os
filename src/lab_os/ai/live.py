"""The live mode's services (issue #756, docs/dev/live-mode.md): one interface for a model that
hears, sees and speaks in one open session, like a call.

`config/models.yaml` → `live` lists them. To add a service: one file in `lab_os/ai/live_services/`
with a class `Service(LiveService)`, and one entry in `live` whose `service:` is the file's name.
The hub (`lab_os.hub.live`) and the page (`web/live.js`) know no service: they use this interface.

A service has one of two ways for the sound (`transport`):
- `relay`: the page's microphone, pictures and the voice go through the brain.
- `webrtc`: the page and the service send sound and pictures to each other. The brain makes the
  connection (the page gives its offer, `open` returns the answer), so the page gets no key. The
  words, the tool calls and the cost still come to the brain.
"""

import importlib
import logging
import os
import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path

import aiohttp

from lab_os import config

log = logging.getLogger(__name__)

RELAY, WEBRTC = "relay", "webrtc"
HEARS_HZ, SPEAKS_HZ = 16_000, 24_000  # `relay`: 16-bit mono PCM in and out
FIELDS = {
    "title",
    "where",
    "service",
    "base_url",
    "model",
    "voice",
    "key_env",
    "note",
    "price_per_min",
    "backend",
}


class LiveError(RuntimeError):
    """The service did not start, or it ended. The message is a full sentence for the screen."""


@dataclass(frozen=True)
class LiveSetup:
    name: str
    service: str  # the file in lab_os/ai/live_services/
    model: str
    title: str = ""  # its button in the Live panel
    where: str = ""
    base_url: str = ""
    voice: str = ""
    key_env: str | None = None
    note: str = ""  # a sentence that the Live panel shows while it is on
    price_audio: float = 0.0  # US dollars per minute of the session
    price_video: float = 0.0  # ... more, per minute with the camera on
    backend: dict = field(default_factory=dict)  # the service's own (OpenAI: who runs the tools)

    @property
    def key(self) -> str | None:
        return os.environ.get(self.key_env) or None if self.key_env else None

    @property
    def usable(self) -> bool:
        return self.key_env is None or bool(self.key)

    @property
    def costs_money(self) -> bool:
        return self.price_audio > 0 or self.price_video > 0


def load_live(path: Path | None = None) -> dict[str, LiveSetup]:
    """The live services, in the file's order: the first one is the default."""
    path = path or config.shared_path("models.yaml")
    raw = (config.parse_yaml(path.read_text()) or {}).get("live") or {}
    out = {}
    for name, spec in raw.items():
        for key in set(spec) - FIELDS:
            log.warning("%s: live %s: unknown field %r (ignored)", path, name, key)
        price = spec.get("price_per_min") or {}
        key_env = spec.get("key_env")
        out[name] = LiveSetup(
            name=name,
            service=str(spec["service"]),
            model=str(spec["model"]),
            title=str(spec.get("title") or name),
            where=str(spec.get("where") or ""),
            base_url=str(spec.get("base_url") or "").rstrip("/"),
            voice=str(spec.get("voice") or ""),
            key_env=None if key_env in (None, "none", "") else str(key_env),
            note=str(spec.get("note") or ""),
            price_audio=float(price.get("audio", 0)),
            price_video=float(price.get("video", 0)),
            backend=dict(spec.get("backend") or {}),
        )
    return out


@dataclass(frozen=True)
class LiveEvent:
    """What a service tells the brain. `type`:
    audio (`pcm`)          the voice, only with `relay`
    heard / said (`text`)  a piece of the person's or the assistant's words
    interrupted            a person spoke, so the service stopped its answer
    turn_done              the answer is complete
    call                   run a tool: `id`, `name`, `arguments` (JSON text)
    cancel (`ids`)         the service does not want these calls' results any more
    problem (`text`)       something failed, and the session goes on (only for the log)
    ended (`text`)         the service ended the session: a sentence why"""

    type: str
    text: str = ""
    pcm: bytes = b""
    id: str = ""
    name: str = ""
    arguments: str = ""
    ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class Brief:
    """What a session starts with. `tools`: the OpenAI-style list, as in the chat."""

    instructions: str
    tools: list[dict]


class LiveService:
    """One open session with a live service. Subclasses: lab_os/ai/live_services/*.py."""

    transport = RELAY

    def __init__(self, setup: LiveSetup, session: aiohttp.ClientSession):
        self.setup, self.session = setup, session
        self._opened_at: float | None = None
        self._closed_at: float | None = None
        self._video_s, self._video_from = 0.0, None

    async def open(self, brief: Brief, offer: str = "") -> str:
        """Start. `offer`: the page's, with `webrtc`; returns the answer for the page ("" with
        `relay`). Raises LiveError."""
        raise NotImplementedError

    def events(self) -> AsyncIterator[LiveEvent]:
        """Everything the service says, until the session ends."""
        raise NotImplementedError

    async def audio(self, pcm: bytes) -> None:
        """The microphone, only with `relay`."""

    async def picture(self, jpeg: bytes) -> None:
        """One picture from the page's camera or from a file, only with `relay`."""

    async def tell(self, text: str) -> None:
        """A fact for the model that it does not need to answer (the camera is on)."""

    async def result(
        self, call_id: str, name: str, text: str, images: list[dict] = (), dropped: bool = False
    ) -> None:
        """A tool's result. `images`: [{"url": "data:image/jpeg;base64,…"}]. `dropped`: the person
        corrected the request, so the model must not talk about this one."""
        raise NotImplementedError

    async def close(self) -> None:
        raise NotImplementedError

    # ---------- the cost: the session's minutes; a service that reports its own use replaces it

    def started(self) -> None:
        self._opened_at = time.monotonic()

    def finished(self) -> None:
        if self._closed_at is None:
            self.camera(False)
            self._closed_at = time.monotonic()

    def camera(self, on: bool) -> None:
        """The page's camera went on or off (its minutes can have a price)."""
        now = time.monotonic()
        if self._video_from is not None:
            self._video_s += now - self._video_from
        self._video_from = now if on else None

    @property
    def seconds(self) -> float:
        if self._opened_at is None:
            return 0.0
        return (self._closed_at or time.monotonic()) - self._opened_at

    @property
    def video_seconds(self) -> float:
        now = time.monotonic()
        return self._video_s + (now - self._video_from if self._video_from is not None else 0.0)

    @property
    def cost_usd(self) -> float:
        s = self.setup
        return (self.seconds * s.price_audio + self.video_seconds * s.price_video) / 60


def service_class(setup: LiveSetup) -> type[LiveService]:
    """The adapter of `setup.service`. Raises LiveError when there is none."""
    if not re.fullmatch(r"[a-z][a-z0-9_]*", setup.service):
        raise LiveError(f"The live service {setup.service!r} has a wrong name in models.yaml.")
    try:
        return importlib.import_module(f"lab_os.ai.live_services.{setup.service}").Service
    except (ImportError, AttributeError) as e:
        log.warning("live: no adapter %r (%r)", setup.service, e)
        raise LiveError(f"lab-os has no live service {setup.service!r}.") from None


def http_problem(setup: LiveSetup, status: int) -> LiveError:
    """The sentence for an HTTP status that a service answered with."""
    who = setup.title
    if status in (401, 403):
        return LiveError(f"{who} refused the key ({setup.key_env}).")
    if status == 404:
        return LiveError(f"{who} has no model {setup.model}.")
    if status == 429:
        return LiveError(f"{who} is over its limit now. Try again later.")
    return LiveError(f"{who} did not start the live session (HTTP {status}).")
