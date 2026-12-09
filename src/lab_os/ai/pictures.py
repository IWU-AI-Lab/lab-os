"""The pictures of an AI task's model (issue #674).

- `TaskPictures`: which pictures go in each request. The last few (place.yaml → ai_tasks.pictures),
  all pictures of the newest step once, and the older ones that the model asked for once. Each has a
  label in words: how long ago, and where the camera looked from the robot's front at that time (an
  arm: the camera's name). No distance and no place: after some moves they are not reliable.
- `PictureStore`: the brain keeps each picture that a model got for 1 hour, in
  `config/local/ai-pictures/` (not in git; the test mode has its own in `config/simulation/`), and
  then deletes it. A picture is two files: `<number>.jpeg`, and `<number>.json` for its label.
- `list_pictures` and `get_pictures`: the model's tools for them, also for those of earlier tasks.
- How many of its last pictures a model sees (issue #707): the setup's `last_pictures` in
  models.yaml (a number from 0, or `all`), else the place's AI Task Pictures setting
  (place.yaml → ai_tasks.pictures). The pictures of the newest step always go in once.
"""

import base64
import contextlib
import json
import logging
import math
from collections.abc import Callable
from pathlib import Path

from lab_os import config
from lab_os.tools import shots

log = logging.getLogger(__name__)

FOLDER = "ai-pictures"
KEEP_S = 3600.0
MAX_BYTES = 200_000_000  # all pictures together: the oldest goes when a new one comes
GET_MAX = 8  # older pictures in one call
CARRY = 4  # the last task's newest pictures that Continue gives (issue #694)
LIST_MAX = 60  # pictures in one list
LIST, GET = "list_pictures", "get_pictures"
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": LIST,
            "description": "List the camera pictures that the brain kept, in words, the newest "
            "first: the number, how long ago, where the camera looked, the robot and the task's "
            "goal. It has the pictures of the last hour, also those of earlier tasks. "
            "older_than_min: only the pictures that are older than this many minutes.",
            "parameters": {
                "type": "object",
                "properties": {"older_than_min": {"type": "number", "minimum": 0}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": GET,
            "description": f"See older pictures again: up to {GET_MAX} in one call, by their "
            f"numbers from {LIST}. You get them together, once, with their labels.",
            "parameters": {
                "type": "object",
                "properties": {
                    "numbers": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "minItems": 1,
                        "maxItems": GET_MAX,
                    }
                },
                "required": ["numbers"],
            },
        },
    },
]


def ago(seconds: float) -> str:
    s = max(0, round(seconds))
    if s < 60:
        return f"{s} s ago"
    return f"{s // 60} min {s % 60} s ago" if s < 600 else f"{s // 60} min ago"


def label(picture: dict, at: float) -> str:
    """For example "12 s ago, the camera looked 30° left"."""
    words = ago(at - picture["taken"])
    if picture.get("direction"):
        words += f", the camera looked {picture['direction']}"
    elif picture.get("camera"):
        words += f", the camera {picture['camera']}"
    return words + (", a part of the picture" if picture.get("part") else "")


def default_root() -> Path:
    return config.local_dir() / FOLDER


class PictureStore:
    def __init__(self, root: Callable[[], Path] = default_root, max_bytes: int = MAX_BYTES):
        self.root, self.max_bytes = root, max_bytes
        self._kept: dict[int, dict] | None = None  # number → what its .json has
        self._next = 1

    def _all(self) -> dict[int, dict]:
        """What is kept. The first time, it reads the files of the brain's last run."""
        if self._kept is None:
            self._kept = {}
            files = [p for p in self.root().glob("*.*") if p.stem.isdecimal()]
            for p in files:
                if p.suffix == ".json" and (d := self._read(p)):
                    self._kept[d["number"]] = d
            for p in files:  # half of a picture: the brain stopped while it wrote
                if int(p.stem) not in self._kept:
                    _delete(p)
            self._next = max(self._kept, default=0) + 1
        return self._kept

    def _read(self, path: Path) -> dict | None:
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            good = (
                d["number"] == int(path.stem)
                and isinstance(d["taken"], int | float)
                and isinstance(d["bytes"], int)
                and {"robot", "goal"} <= d.keys()
                and self._file(d).is_file()
            )
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None
        return d if good else None

    def _file(self, d: dict) -> Path:
        return self.root() / f"{d['number']}.{'png' if d['type'] == 'image/png' else 'jpeg'}"

    def clean(self) -> None:
        """Delete the pictures that are older than 1 hour, and the oldest ones over the limit."""
        kept, at = self._all(), shots.now()
        size = sum(d["bytes"] for d in kept.values())
        for d in sorted(kept.values(), key=_age):
            if at - d["taken"] < KEEP_S and size <= self.max_bytes:
                break
            del kept[d["number"]]
            size -= d["bytes"]
            _delete(self._file(d))
            _delete(self.root() / f"{d['number']}.json")

    def add(self, picture: dict, robot: str, goal: str) -> int | None:
        """Keep a picture (from `ChatTools.take_images`). Returns its number, or None when the
        files can't be written: the task goes on."""
        try:
            kept = self._all()
            head, data = picture["url"].split(",", 1)
            raw = base64.b64decode(data)
            d = {
                "number": self._next,
                "taken": picture["taken"],
                "robot": robot,
                "goal": goal,
                "camera": picture.get("camera", ""),
                "direction": picture.get("direction", ""),
                "part": picture.get("part", False),
                "type": head.removeprefix("data:").removesuffix(";base64"),
                "bytes": len(raw),
            }
            self._next += 1
            self.root().mkdir(parents=True, exist_ok=True)
            self._file(d).write_bytes(raw)
            path = self.root() / f"{d['number']}.json"
            path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        except (OSError, ValueError) as e:
            log.warning("AI task: keeping a picture: %r", e)
            return None
        kept[d["number"]] = d
        self.clean()
        return d["number"]

    def entries(self) -> list[dict]:
        """What is kept, the newest first."""
        self.clean()
        there = [d for d in self._all().values() if self._file(d).is_file()]
        return sorted(there, key=_age, reverse=True)

    def get(self, number: int) -> dict | None:
        """A kept picture with its `url`, or None."""
        self.clean()
        d = self._all().get(number)
        if d is None:
            return None
        try:
            data = base64.b64encode(self._file(d).read_bytes()).decode()
        except OSError:  # a person deleted the file
            return None
        return d | {"url": f"data:{d['type']};base64,{data}"}


def _age(d: dict) -> tuple[float, int]:
    return d["taken"], d["number"]


def _delete(path: Path) -> None:
    with contextlib.suppress(OSError):
        path.unlink()


GONE = "(An older picture was here. list_pictures and get_pictures show it again.)"


def how_many(last_pictures: str, setting: int) -> int | None:
    """The last pictures that a model sees: a setup's `last_pictures` ("" = the place's
    `setting`). None = all."""
    if last_pictures == "all":
        return None
    return int(last_pictures) if last_pictures else setting


def _tail(items: list, n: int | None) -> list:
    """The last `n` items (None = all, 0 = none)."""
    return list(items) if n is None else items[max(0, len(items) - n) :] if n else []


def drop_older(messages: list[dict], keep: int | None, new: int) -> None:
    """For a model that keeps its messages (`Setup.keeps`): every picture before its last `keep`
    becomes a short text, in its place. The `new` pictures of the newest step stay. A change to an
    earlier message ends the service's cache from there, and a model that thinks loses its earlier
    thoughts, so each step then costs more."""
    if keep is None:
        return
    seen = 0
    for m in reversed(messages):
        content = m.get("content")
        if not isinstance(content, list):
            continue
        for i in reversed(range(len(content))):
            if content[i].get("type") != "image_url":
                continue
            seen += 1
            if seen > max(keep, new):
                content[i] = {"type": "text", "text": GONE}


class TaskPictures:
    """The pictures of one task. `show`: how many of the last ones each request has (None = all;
    the loop sets it for each AI, `how_many`)."""

    def __init__(self, store: PictureStore, robot: str, goal: str, show: int | None):
        self.store, self.robot, self.goal, self.show = store, robot, goal, show
        self._last: list[dict] = []  # the model got them already: the newest `show`
        self._new: list[dict] = []  # from the newest step
        self._asked: dict[int, dict] = {}  # the older ones that the model asked for
        self._carried: list[dict] = []  # the last task's last pictures (Continue, issue #694)
        self._recent: list[dict] = []  # this task's newest pictures, for a Continue after it

    def add(self, images: list[dict]) -> None:
        """The pictures that the newest step's tools gave."""
        self._new += [{"taken": shots.now()} | im for im in images]

    def last(self) -> list[dict]:
        """The newest pictures of this task (up to `CARRY`), for a task that continues it."""
        return [dict(im) for im in (self._recent + self._new)[-CARRY:]]

    def carry(self, pictures: list[dict]) -> None:
        """The last task's last pictures: they go in the first request under their own title, and
        then count as earlier pictures."""
        self._carried = [dict(im) for im in pictures]

    def next_parts(self, earlier_too: bool = True) -> list[dict]:
        """The pictures for the next request, as message parts. The new ones and the ones that the
        model asked for all go in, once. `earlier_too` False: not the earlier ones (Claude Code
        keeps every picture in its own conversation)."""
        new = [im | {"number": self.store.add(im, self.robot, self.goal)} for im in self._new]
        carried, self._carried = self._carried, []
        kept = _tail(self._last + new, self.show)
        earlier = kept[: max(0, len(kept) - len(new))]
        self._last = _tail(carried + self._last + new, self.show)
        self._recent = (self._recent + new)[-CARRY:]
        sent = {im.get("number") for im in carried + earlier + new}
        asked = sorted((d for n, d in self._asked.items() if n not in sent), key=_age)
        self._new, self._asked = [], {}
        at, out = shots.now(), []

        def put(title: str, pictures: list[dict], words: Callable[[dict], str]) -> None:
            if pictures:
                out.append({"type": "text", "text": title})
            for im in pictures:
                out.append({"type": "text", "text": f"{words(im)}:"})
                out.append({"type": "image_url", "image_url": {"url": im["url"]}})

        put("The older pictures that you asked for:", asked, lambda d: self._older(d, at))
        put("The last task's last pictures, the oldest first:", carried, lambda im: label(im, at))
        if earlier_too:
            put("Your earlier pictures, the oldest first:", earlier, lambda im: label(im, at))
        put(
            "The new pictures, from the last step's tool calls:",
            new,
            lambda im: f"From {im['tool']}, {label(im, at)}",
        )
        return out

    def _older(self, d: dict, at: float) -> str:
        other = "" if d["robot"] == self.robot else f", from {d['robot']}"
        return f"Picture {d['number']}, {label(d, at)}{other}"

    # ---------- the model's tools ----------

    def call(self, name: str, args: dict) -> tuple[dict, str]:
        """LIST or GET: the arguments for the log, and the answer."""
        if name == LIST:
            older = args.get("older_than_min")
            if isinstance(older, bool) or not isinstance(older, int | float) or not older > 0:
                return {}, self._list(0.0)
            return {"older_than_min": older}, self._list(older)
        numbers = args.get("numbers")
        good = isinstance(numbers, list) and all(type(n) is int for n in numbers)
        numbers = list(dict.fromkeys(numbers)) if good else []
        logged = {"numbers": ", ".join(map(str, numbers))}
        if not 1 <= len(numbers) <= GET_MAX:
            return logged, f"Error: give 1 to {GET_MAX} numbers from {LIST}."
        found = {n: d for n in numbers if (d := self.store.get(n))}
        self._asked |= found
        gone = ", ".join(str(n) for n in numbers if n not in found)
        no = f"Not there: {gone} (the brain keeps a picture for 1 hour)." if gone else ""
        if not found:
            return logged, f"Error: {no}"
        have = ", ".join(map(str, found))
        return logged, f"After the tool answers, you see: {have}. {no}".strip()

    def _list(self, older_than_min: float) -> str:
        at = shots.now()
        kept = [d for d in self.store.entries() if at - d["taken"] >= older_than_min * 60]
        if not kept:
            return "The brain has no such pictures."
        lines, task = [], None
        for d in kept[:LIST_MAX]:
            if task != (d["robot"], d["goal"]):
                task = d["robot"], d["goal"]
                lines.append(f'{d["robot"]}, the task "{d["goal"]}":')
            lines.append(f"- Picture {d['number']}: {label(d, at)}")
        if len(kept) > LIST_MAX:
            last = math.floor((at - kept[LIST_MAX - 1]["taken"]) / 6) / 10  # minutes, rounded down
            lines.append(f"{len(kept) - LIST_MAX} more: give older_than_min {last:g}.")
        return "\n".join(lines)
