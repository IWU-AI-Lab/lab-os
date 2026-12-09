"""Claude Code as the AI of a task (issue #711): where its program is, its options, and what its
lines of output mean. `lab_os.ai.outside` starts and ends it.

It uses the Claude login of the person who is logged in on this computer. lab-os never reads that
login: it only asks the program whether there is one (the exit code of `claude auth status`), and it
does not give the program an API key, so the plan is used.

It gets the task's robot tools and nothing else: no built-in tools (no terminal, files or web), no
other MCP servers, no settings, hooks, skills or CLAUDE.md. Its first line lists the tools that it
has: with any other tool in it, the task does not use it.
"""

import asyncio
import contextlib
import json
import logging
import os
import re
import shutil
import time
from pathlib import Path

from lab_os.ai.client import Usage
from lab_os.ai.models import Setup
from lab_os.ai.outside import (
    CALL_LIMIT_S,
    SERVER,
    Asks,
    Door,
    Ended,
    Failed,
    Says,
    Used,
    basic_env,
)

log = logging.getLogger(__name__)

NOT_HERE = "Claude Code is not installed on the brain's computer."
NO_LOGIN = "Claude Code is not logged in on the brain's computer."
PLAN_LIMIT = "The usage limit of Claude Code's plan is reached."
OTHER_TOOLS = "Claude Code had other tools than the robot's, so lab-os did not use it."
NO_DOOR = "Claude Code did not get the robot's tools."
CHECK_S = 10.0  # `auth status` answers in under a second
KEEP_CHECK_S = 60.0  # how long the page shows the last look
PREFIX = f"mcp__{SERVER}__"
# https://code.claude.com/docs/en/env-vars
SETTINGS = {
    "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",  # a long move stays one call
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    "CLAUDE_CODE_MAX_RETRIES": "1",  # one new try, then the next AI takes over
    "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
    "ENABLE_TOOL_SEARCH": "false",  # every tool from the start
    "MAX_MCP_OUTPUT_TOKENS": "100000",  # several pictures in one answer
}


def _version(path: Path) -> tuple[int, ...]:
    return tuple(map(int, re.findall(r"\d+", path.name)[:3]))


def find(home: Path | None = None) -> str | None:
    """The program: on the PATH, installed for the user, or in the newest VS Code extension (its
    folder's name changes with each update, so look each time)."""
    home = home or Path.home()
    if there := shutil.which("claude"):
        return there
    folders = [
        d
        for code in (".vscode", ".vscode-server")
        for d in (home / code / "extensions").glob("anthropic.claude-code-*")
    ]
    newest = sorted(folders, key=_version, reverse=True)
    paths = [d / "resources" / "native-binary" / "claude" for d in newest]
    for path in [home / ".local" / "bin" / "claude", *paths]:
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    return None


class ClaudeCode:
    title = "Claude Code"

    def __init__(self) -> None:
        self._login: bool | None = None  # None: not asked yet
        self._asked = float("-inf")
        self._asking: asyncio.Task | None = None

    # ---------- can it work? ----------

    def why_not(self) -> str:
        if find() is None:
            return NOT_HERE
        return NO_LOGIN if self._login is False else ""

    async def check(self) -> str:
        exe = find()
        if exe is None:
            return NOT_HERE
        self._login, self._asked = await self._logged_in(exe), time.monotonic()
        return self.why_not()

    def refresh(self) -> None:
        asking = self._asking is not None and not self._asking.done()
        if not asking and time.monotonic() - self._asked > KEEP_CHECK_S and find():
            self._asking = asyncio.create_task(self.check())

    async def _logged_in(self, exe: str) -> bool:
        """Only the exit code: the answer itself (it has the account's name) is not read."""
        quiet = asyncio.subprocess.DEVNULL
        try:
            proc = await asyncio.create_subprocess_exec(
                exe, "auth", "status", stdin=quiet, stdout=quiet, stderr=quiet, env=self.env()
            )
        except OSError as e:
            log.warning("Claude Code: %r", e)
            return False
        try:
            return await asyncio.wait_for(proc.wait(), CHECK_S) == 0
        except TimeoutError:
            log.warning("Claude Code: no answer about the login in %.0f s", CHECK_S)
            return False
        finally:
            if proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                await proc.wait()

    # ---------- how it starts ----------

    def env(self) -> dict[str, str]:
        own = {"CLAUDE_CONFIG_DIR": d} if (d := os.environ.get("CLAUDE_CONFIG_DIR")) else {}
        return basic_env() | own | SETTINGS

    def command(self, setup: Setup, folder: Path, door: Door, system: str) -> list[str]:
        """The key is in a file that only this user can read, not in the command line."""
        server = {
            "type": "http",
            "url": door.url,
            "headers": {"Authorization": f"Bearer {door.key}"},
            "timeout": CALL_LIMIT_S * 1000,
        }
        mcp, prompt = folder / "mcp.json", folder / "system.md"
        mcp.touch(mode=0o600)
        mcp.write_text(json.dumps({"mcpServers": {SERVER: server}}), encoding="utf-8")
        prompt.write_text(system, encoding="utf-8")
        return [
            find() or "claude",
            "-p",
            *("--input-format", "stream-json"),
            *("--output-format", "stream-json", "--verbose", "--include-partial-messages"),
            *("--model", setup.model),
            *("--system-prompt-file", str(prompt)),
            *("--tools", ""),  # no built-in tool
            *("--mcp-config", str(mcp), "--strict-mcp-config"),
            *("--allowedTools", f"mcp__{SERVER}"),
            *("--permission-mode", "dontAsk"),  # what is not allowed is refused
            *(
                "--setting-sources",
                "",
            ),  # no settings files: no hooks, no key helper
            *("--restricted", "--disable-slash-commands", "--no-session-persistence"),
        ]

    def message(self, parts: list[dict]) -> bytes:
        content = []
        for p in parts:
            if p["type"] == "text":
                content.append({"type": "text", "text": p["text"]})
            else:
                head, data = p["image_url"]["url"].split(",", 1)
                kind = head.removeprefix("data:").removesuffix(";base64")
                source = {"type": "base64", "media_type": kind, "data": data}
                content.append({"type": "image", "source": source})
        line = {"type": "user", "message": {"role": "user", "content": content}}
        return json.dumps(line).encode() + b"\n"

    def reader(self) -> "ClaudeReader":
        return ClaudeReader()


# ---------- what it says ----------


def _usage(u: dict) -> Usage:
    """The API's token counts. `input_tokens` has neither the cached nor the written ones."""
    cached, written = u.get("cache_read_input_tokens") or 0, u.get("cache_creation_input_tokens")
    written = written or 0
    hour = min(written, (u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0)
    return Usage(
        (u.get("input_tokens") or 0) + cached + written,
        u.get("output_tokens") or 0,
        cached,
        written_5m=written - hour,
        written_1h=hour,
    )


class ClaudeReader:
    """Claude Code's `stream-json` lines → the events of `lab_os.ai.outside`."""

    def __init__(self) -> None:
        self.open_usage: Usage | None = None
        self.total_usd: float | None = None
        self.interrupted = False
        self._counts: dict = {}
        self._error = ""  # the kind of the last message's error

    def read(self, line: dict) -> list:
        kind = line.get("type")
        if kind == "system" and line.get("subtype") == "init":
            return self._init(line)
        if kind == "system" and line.get("subtype") == "api_retry":
            log.info("Claude Code tries again: %s", line.get("error"))
        if kind == "stream_event":
            return self._stream(line.get("event") or {})
        if kind == "assistant":
            self._error = line.get("error") or ""
            if self._error:
                return []  # the result line comes next
            blocks = (line.get("message") or {}).get("content") or []
            texts = [b["text"].strip() for b in blocks if b.get("type") == "text"]
            return [Says(t) for t in texts if t]
        if kind == "rate_limit_event":
            info = line.get("rate_limit_info") or {}
            # "overage": extra usage, which costs money. The plan's own limit is the end.
            if info.get("status") == "rejected" or info.get("isUsingOverage"):
                return [Failed(PLAN_LIMIT)]
        if kind == "result":
            return self._result(line)
        return []

    def _init(self, line: dict) -> list:
        others = [t for t in line.get("tools") or [] if not str(t).startswith(PREFIX)]
        servers = {s.get("name"): s.get("status") for s in line.get("mcp_servers") or []}
        if others or set(servers) - {SERVER}:
            log.error("Claude Code had other tools: %s, servers %s", others, sorted(servers))
            return [Failed(OTHER_TOOLS)]
        if servers.get(SERVER) not in ("connected", "pending"):
            return [Failed(NO_DOOR, again=True)]
        return []

    def _stream(self, event: dict) -> list:
        kind = event.get("type")
        if kind == "message_start":
            self._counts = dict((event.get("message") or {}).get("usage") or {})
            self.open_usage = _usage(self._counts)
            return [Asks()]
        if kind == "message_delta" and self.open_usage is not None:
            new = {k: v for k, v in (event.get("usage") or {}).items() if v is not None}
            self._counts |= new
            self.open_usage = _usage(self._counts)
        if kind == "message_stop" and self.open_usage is not None:
            used, self.open_usage = self.open_usage, None
            return [Used(used)]
        return []

    def _result(self, line: dict) -> list:
        total = line.get("total_cost_usd")
        self.total_usd = float(total) if isinstance(total, int | float) else 0.0
        if self.interrupted:
            return []
        if not line.get("is_error"):
            return [Ended()]
        if self._error == "authentication_failed":
            return [Failed(NO_LOGIN)]
        if self._error in ("rate_limit", "billing_error"):
            return [Failed(PLAN_LIMIT)]
        why = str(
            line.get("result") or "; ".join(map(str, line.get("errors") or [])) or "no reason"
        )
        log.warning("Claude Code: %s: %s", self._error or line.get("subtype"), why[:500])
        return [Failed(f"Claude Code gave an error ({' '.join(why.split())[:150]}).")]
