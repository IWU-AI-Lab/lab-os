"""A log of every AI tool call: time, tool, arguments, outcome (ok / clipped / short / refused /
stopped / replaced / error) and the result, one JSON line each, one file per brain run in
logs/ai-tools/, so runs can be compared later.

A move's before and after camera pictures (issue #566) are JPEG files in a folder next to the run's
file (logs/ai-tools/<run>/); its entry names them under "pictures". A call made by a program
(`run_program`) has the program's number under "program", so the AI Control page shows it under
that program."""

import contextvars
import json
import re
import time
from datetime import datetime
from pathlib import Path

from lab_os import REPO_ROOT

LOG_DIR = REPO_ROOT / "logs" / "ai-tools"
KEEP_PICTURES = 120  # in memory (no log file: tests), the newest
# The program that makes the calls in this task: run_program sets it for each call it makes.
PROGRAM: contextvars.ContextVar[int | None] = contextvars.ContextVar("program", default=None)


class CallLog:
    def __init__(self, path: Path | None = None, keep: int = 200):
        """`path=None`: keep the entries (and pictures) in memory only (tests)."""
        self.path = path
        self.keep = keep
        self.entries: list[dict] = []
        self._pictures: dict[str, bytes] = {}  # in memory only
        self._n = 0  # pictures saved this run

    @classmethod
    def for_this_run(cls, folder: Path = LOG_DIR) -> "CallLog":
        return cls(folder / f"{datetime.now():%Y-%m-%d_%H%M%S}.jsonl")

    def write(
        self, tool: str, args: dict, outcome: str, result, pictures: dict | None = None
    ) -> dict:
        entry = {
            "time": datetime.now().isoformat(timespec="milliseconds"),
            "t": round(time.time(), 3),
            "tool": tool,
            "args": args,
            "outcome": outcome,
            "result": result,
        }
        if (program := PROGRAM.get()) is not None:
            entry["program"] = program
        if pictures:
            entry["pictures"] = pictures
        self.entries = [*self.entries[-(self.keep - 1) :], entry]
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps(entry, default=str) + "\n")
        return entry

    def of(self, robot: str, robots: list[str]) -> "CallLog | RobotCalls":
        """The log for one robot's tools. Its plug-in has more than one: each entry says which."""
        return self if len(robots) == 1 else RobotCalls(self, robot)

    # ---------- a move's before and after pictures ----------

    @property
    def picture_dir(self) -> Path | None:
        """The run's picture folder (logs/ai-tools/<run>/), or None in memory."""
        return self.path.with_suffix("") if self.path else None

    def save_pictures(self, when: str, jpegs: dict[str, bytes]) -> dict[str, str]:
        """Keep `jpegs` ({camera: JPEG}) taken `when` ("before" or "after"); returns {camera:
        file name}. The file names are what `picture` takes."""
        out = {}
        for camera, jpeg in jpegs.items():
            self._n += 1
            name = f"{self._n:04d}-{when}-{re.sub(r'[^A-Za-z0-9_-]', '_', camera)}.jpg"
            if self.picture_dir:
                self.picture_dir.mkdir(parents=True, exist_ok=True)
                (self.picture_dir / name).write_bytes(jpeg)
            else:
                self._pictures[name] = jpeg
                while len(self._pictures) > KEEP_PICTURES:
                    self._pictures.pop(next(iter(self._pictures)))
            out[camera] = name
        return out

    def picture(self, name: str) -> bytes | None:
        """A saved picture by its file name, or None (an unknown name, or a path: refused)."""
        if not re.fullmatch(r"\d{4}-(before|after)-[A-Za-z0-9_-]+\.jpg", name):
            return None
        if self.picture_dir:
            path = self.picture_dir / name
            return path.read_bytes() if path.is_file() else None
        return self._pictures.get(name)

    def picture_path(self, name: str) -> str:
        """Where a saved picture is, for the AI: the file's full path (or its name in memory)."""
        return str(self.picture_dir / name) if self.picture_dir else name


class RobotCalls:
    """The same log for the tools of one of several robots (issue #781): each entry names it."""

    def __init__(self, log: CallLog, robot: str) -> None:
        self.log, self.robot = log, robot

    def write(self, tool: str, args: dict, *more, **kw) -> dict:
        return self.log.write(tool, args | {"robot": self.robot}, *more, **kw)

    def __getattr__(self, name: str):
        return getattr(self.log, name)
