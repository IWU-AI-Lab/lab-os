"""The finished AI tasks (issue #707), so that a person can compare the models: one JSON line for
each task in <logs>/ai-tasks.jsonl (not in git), and AI Control's Finished Tasks list.

A line has the time, the goal, the robot, the setup and its model, the result with its sentence, the
steps (the model's requests), the seconds, and the cost: `cost_usd` is money, `api_equivalent_usd`
is Claude Code's (not money). When another AI took over, the setup and the model are the last ones,
and `took_over` says it: such a task does not compare one model."""

import json
import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from lab_os import config

log = logging.getLogger(__name__)

FILE = "ai-tasks.jsonl"
SHOWN = 100  # the newest tasks on the page


def default_path() -> Path:
    return config.logs_dir() / FILE


class TaskHistory:
    def __init__(self, path: Callable[[], Path] = default_path):
        self.path = path

    def add(self, state: dict) -> None:
        """Keep a task that ended. `state`: the task loop's. A full disk does not end the task."""
        entry = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "goal": state["text"],
            "robot": state["robot"],
            "setup": state["setup"],
            "model": state["model"],
            "result": state["result"],
            "message": state["message"],
            "steps": state["rounds"],
            "seconds": state["seconds"],
            "cost_usd": state["cost_usd"],
            "api_equivalent_usd": state["api_equivalent_usd"],
            "took_over": state["took_over"],
            "continues": state.get("continues", ""),  # Continue: the last task's goal (#694)
        }
        try:
            path = self.path()
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as e:
            log.warning("AI task: keeping the finished task: %r", e)

    def entries(self) -> list[dict]:
        """The newest tasks, the newest first."""
        try:
            lines = self.path().read_text(encoding="utf-8").splitlines()
        except OSError:  # none yet
            return []
        out = []
        for line in reversed(lines[-SHOWN:]):
            try:
                entry = json.loads(line)
            except ValueError:
                continue  # a half-written line (the brain stopped while it wrote)
            if isinstance(entry, dict):
                out.append(entry)
        return out
