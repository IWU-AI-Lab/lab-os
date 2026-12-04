"""A memory for each robot (issue #569): short notes and small programs that worked, which the AI
task loop reads at the start of a task and adds to after it.

One folder per robot: `config/local/arm-memory/<robot>/` (not in git; the test mode keeps its own in
`config/simulation/`), so each robot (embodiment) learns on its own. Each entry is one file a
person can read and edit:
- a note: `<id>.md`, the note on its first line, then "Task: ..." (the task it came from);
- a program: `<id>.py`, "# <what it does>", "# Task: ...", then the code.
The id is the time it was saved and a count (20261204-153000-000). AI Control lists a robot's
notes, and the person can delete one. Nothing here names a robot or a model.
"""

import re
import time
from collections.abc import Callable
from pathlib import Path

from lab_os import config

FOLDER = "arm-memory"
MAX_ENTRIES = 40  # per robot: the oldest goes when a new one comes
MAX_NOTE_CHARS = 300
MAX_PROGRAM_CHARS = 4000
PROMPT_ENTRIES = 20  # the newest few go to the model
PROMPT_CHARS = 8000
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")
_ID = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9]{3}$")  # the time it was saved, and a count
KINDS = {".md": "note", ".py": "program"}


def default_root() -> Path:
    return config.local_dir() / FOLDER


def _one_line(text: str, limit: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


class RobotMemory:
    def __init__(self, root: Callable[[], Path] = default_root):
        self.root = root

    def _folder(self, robot: str) -> Path:
        if not _NAME.match(robot or ""):
            raise ValueError(f"not a robot name: {robot!r}")
        return self.root() / robot

    def _files(self, robot: str) -> list[Path]:
        """The robot's entries, newest first."""
        folder = self._folder(robot)
        if not folder.is_dir():
            return []
        files = [p for p in folder.iterdir() if p.suffix in KINDS and _ID.match(p.stem)]
        return sorted(files, key=lambda p: p.stem, reverse=True)

    @staticmethod
    def _read(path: Path) -> dict:
        kind = KINDS[path.suffix]
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        if kind == "program":
            head = []
            while lines and lines[0].startswith("#"):
                head.append(lines.pop(0)[1:].strip())
            code = "\n".join(lines).strip()
        else:
            head, code = [ln.strip() for ln in lines if ln.strip()], ""
        task = next((h[5:].strip() for h in head if h.startswith("Task:")), "")
        text = next((h for h in head if not h.startswith("Task:")), "") or "A program that worked."
        out = {"id": path.stem, "kind": kind, "text": text, "task": task}
        return out | ({"code": code} if kind == "program" else {})

    def entries(self, robot: str) -> list[dict]:
        """The robot's notes and programs, newest first ({id, kind, text, task, code?})."""
        out = []
        for p in self._files(robot):
            try:
                out.append(self._read(p))
            except OSError:
                continue
        return out

    def _new_path(self, robot: str, suffix: str) -> Path:
        folder = self._folder(robot)
        folder.mkdir(parents=True, exist_ok=True)
        now = time.strftime("%Y%m%d-%H%M%S")
        counts = [int(p.stem[-3:]) for p in folder.glob(f"{now}-*") if _ID.match(p.stem)]
        return folder / f"{now}-{max(counts, default=-1) + 1:03d}{suffix}"  # after the newest

    def _trim(self, robot: str) -> None:
        for old in self._files(robot)[MAX_ENTRIES:]:
            old.unlink(missing_ok=True)

    def add_note(self, robot: str, text: str, task: str = "") -> dict | None:
        """Keep a short note for the robot's next tasks. None: the note was empty."""
        text = _one_line(text, MAX_NOTE_CHARS)
        if not text:
            return None
        path = self._new_path(robot, ".md")
        path.write_text(f"{text}\n\nTask: {_one_line(task, MAX_NOTE_CHARS)}\n", encoding="utf-8")
        self._trim(robot)
        return self._read(path)

    def add_program(self, robot: str, code: str, text: str, task: str = "") -> dict | None:
        """Keep a small program that worked. None: no code, or too long to keep."""
        code = str(code or "").strip()
        if not code or len(code) > MAX_PROGRAM_CHARS:
            return None
        text = _one_line(text, MAX_NOTE_CHARS) or "A program that worked."
        path = self._new_path(robot, ".py")
        head = f"# {text}\n# Task: {_one_line(task, MAX_NOTE_CHARS)}\n"
        path.write_text(head + code + "\n", encoding="utf-8")
        self._trim(robot)
        return self._read(path)

    def delete(self, robot: str, entry_id: str) -> bool:
        """Delete one note or program (AI Control's Delete). False: no such entry."""
        if not _ID.match(entry_id or ""):
            return False
        gone = False
        for suffix in KINDS:
            path = self._folder(robot) / f"{entry_id}{suffix}"
            if path.is_file():
                path.unlink()
                gone = True
        return gone

    def prompt(self, robot: str) -> str:
        """The robot's newest notes and programs, as text for the model."""
        entries = self.entries(robot)[:PROMPT_ENTRIES]
        if not entries:
            return "No notes yet: this is the first task on this robot, or the notes were deleted."
        parts, size = [], 0
        for e in entries:
            line = f"- {e['text']}" + (f" (task: {e['task']})" if e["task"] else "")
            if e["kind"] == "program":
                line += f"\n  A program that worked:\n```python\n{e['code']}\n```"
            if size + len(line) > PROMPT_CHARS:
                break
            parts.append(line)
            size += len(line)
        return "\n".join(parts)
