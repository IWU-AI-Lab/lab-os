"""An outside program does an AI task (issue #711): the part that starts it, gives it the task's
tools and ends it. Nothing here knows the robot, or which program it is: a `Program` (Claude Code in
`lab_os.ai.claude_code`; Codex could be the next) knows its options and reads its lines.

- `Door`: the only way in for the program. A small MCP server on this computer, for one task: its
  own port and its own key, with only the task's tools. It runs no tool. Each call waits in
  `Session.events` until the task loop answers it, so the loop's checks (STOP, May drive, the
  limits) are the same as for every other model. When the door is closed, every call is refused.
- `Session`: one run of the program, in an empty folder of its own, in its own process group.
  `kill()` closes the door and ends the whole group at once. The program also ends when the brain
  dies (Linux: `setpriv --pdeathsig`; elsewhere it loses the door and its input).
"""

import asyncio
import contextlib
import hmac
import json
import logging
import os
import secrets
import shutil
import signal
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from aiohttp import web

from lab_os.ai.client import AiError, Usage
from lab_os.ai.models import Setup

log = logging.getLogger(__name__)

SERVER = "robot"  # the door's name in the program: its tools are mcp__robot__<tool>
CALL_LIMIT_S = 1900  # one call; longer than the longest task, so only the loop ends a call
LINE_LIMIT = 64 * 1024 * 1024  # one line of output can hold several pictures
SETTLE_S = 2.0  # after the task's end: how long the program gets to say its total cost
ENDED = "Error: not run: the task ended."
# What a program gets from the brain's environment: never a key (OPENAI_API_KEY, ANTHROPIC_API_KEY)
ENV = (
    *("HOME", "PATH", "USER", "LOGNAME", "LANG", "LC_ALL", "TZ", "TMPDIR"),
    *("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"),
    *("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy"),
    *("SSL_CERT_FILE", "SSL_CERT_DIR"),
)


class ProgramError(AiError):
    """`again`: a new start of the program can help."""

    def __init__(self, message: str, again: bool = False):
        super().__init__(message)
        self.again = again


# ---------- what the program does, as the task loop gets it ----------


@dataclass
class Asks:
    """A new request to the model: the task's next step."""


@dataclass
class Says:
    text: str


@dataclass
class Used:
    usage: Usage  # of one request to the model


@dataclass
class Call:
    name: str
    arguments: str  # JSON text
    answer: asyncio.Future = field(repr=False)  # the MCP content: a list of text and images


@dataclass
class Ended:
    """The model stopped by itself, and waits for the next message."""


@dataclass
class Failed:
    message: str
    again: bool = False


class Reader(Protocol):
    """Reads the output of one run."""

    open_usage: Usage | None  # of a request that is not finished yet
    total_usd: float | None  # the program's own total, when it said one
    interrupted: bool  # lab-os ended its turn, so an error of it is no news

    def read(self, line: dict) -> list: ...


class Program(Protocol):
    title: str

    def why_not(self) -> str:
        """Why it can't do a task now, as far as known (a sentence), or ""."""

    async def check(self) -> str:
        """The same, looked up now."""

    def refresh(self) -> None:
        """Look it up in the background when the last look is old (for the page)."""

    def command(self, setup: Setup, folder: Path, door: "Door", system: str) -> list[str]:
        """Its files in `folder`, and the command."""

    def env(self) -> dict[str, str]: ...

    def message(self, parts: list[dict]) -> bytes:
        """One message to the model, for the program's input."""

    def reader(self) -> Reader: ...


def basic_env() -> dict[str, str]:
    return {k: v for k in ENV if (v := os.environ.get(k))}


# ---------- the way in ----------


def mcp_content(parts: list[dict]) -> list[dict]:
    """Message parts (text, image_url) as an MCP tool's content."""
    out = []
    for p in parts:
        if p["type"] == "text":
            out.append({"type": "text", "text": p["text"]})
        else:
            head, data = p["image_url"]["url"].split(",", 1)
            kind = head.removeprefix("data:").removesuffix(";base64")
            out.append({"type": "image", "data": data, "mimeType": kind})
    return out


class Door:
    """The task's MCP server (streamable HTTP, JSON answers). `tools`: as the chat services take
    them; `events`: where each call waits."""

    def __init__(self, tools: list[dict], events: asyncio.Queue):
        self.tools = [
            {
                "name": t["function"]["name"],
                "description": t["function"]["description"],
                "inputSchema": t["function"]["parameters"] or {"type": "object"},
            }
            for t in tools
        ]
        self.names = {t["name"] for t in self.tools}
        self.events = events
        self.key = secrets.token_urlsafe(32)
        self.url = ""
        self.closed = False
        self._waiting: set[asyncio.Future] = set()
        self._runner: web.AppRunner | None = None

    async def open(self) -> None:
        app = web.Application(client_max_size=4 * 1024 * 1024)
        app.router.add_post("/mcp", self._post)
        self._runner = web.AppRunner(app, access_log=None, shutdown_timeout=0.5)
        await self._runner.setup()
        site = web.TCPSite(self._runner, "127.0.0.1", 0)
        await site.start()
        self.url = f"http://127.0.0.1:{self._runner.addresses[0][1]}/mcp"

    def shut(self) -> None:
        """Refuse every call from now on, also the ones that wait."""
        self.closed = True
        for waiting in self._waiting:
            if not waiting.done():
                waiting.set_result([{"type": "text", "text": ENDED}])

    async def close(self) -> None:
        self.shut()
        if self._runner is not None:
            await self._runner.cleanup()

    async def _post(self, request: web.Request) -> web.Response:
        given = request.headers.get("Authorization", "").encode()
        if self.closed or not hmac.compare_digest(given, f"Bearer {self.key}".encode()):
            return web.Response(status=403, text="This task ended, or the key is not its key.")
        try:
            message = await request.json()
        except ValueError:
            message = None
        if not isinstance(message, dict):
            return web.Response(status=400, text="One JSON-RPC message, please.")
        if "id" not in message or "method" not in message:
            return web.Response(status=202)  # a notification
        params = message.get("params")
        result = await self._answer(message["method"], params if isinstance(params, dict) else {})
        out = {"jsonrpc": "2.0", "id": message["id"]}
        if result is None:
            out["error"] = {"code": -32601, "message": "Method not found"}
        else:
            out["result"] = result
        return web.json_response(out)

    async def _answer(self, method: str, params: dict) -> dict | None:
        if method == "initialize":
            return {
                "protocolVersion": params.get("protocolVersion") or "2025-06-18",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "lab-os-task", "version": "1"},
            }
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": self.tools}
        if method == "tools/call":
            content = await self._call(params)
            first = content[0].get("text", "") if content else ""
            return {"content": content, "isError": first.startswith("Error:")}
        return None

    async def _call(self, params: dict) -> list[dict]:
        name = str(params.get("name") or "")
        if self.closed:
            return [{"type": "text", "text": ENDED}]
        if name not in self.names:
            return [{"type": "text", "text": f"Error: {name!r} isn't a tool you have now."}]
        answer = asyncio.get_running_loop().create_future()
        self._waiting.add(answer)
        try:
            self.events.put_nowait(Call(name, json.dumps(params.get("arguments") or {}), answer))
            return await answer
        finally:
            self._waiting.discard(answer)


# ---------- one run ----------


class Session:
    def __init__(self, program: Program, setup: Setup, system: str, tools: list[dict]):
        self.program, self.setup, self.system = program, setup, system
        self.events: asyncio.Queue = asyncio.Queue()
        self.door = Door(tools, self.events)
        self.reader = program.reader()
        self.proc: asyncio.subprocess.Process | None = None
        self._folder: Path | None = None
        self._tasks: list[asyncio.Task] = []
        self._killed = False
        self._stderr = ""

    async def start(self, first: list[dict]) -> None:
        """Start the program with its first message. Raises ProgramError."""
        await self.door.open()
        self._folder = Path(tempfile.mkdtemp(prefix="lab-os-task-"))  # only this user can read it
        work = self._folder / "work"  # the program's own folder: empty
        work.mkdir()
        argv = self.program.command(self.setup, self._folder, self.door, self.system)
        if setpriv := shutil.which("setpriv"):
            argv = [setpriv, "--pdeathsig", "KILL", "--", *argv]
        if self._killed:  # STOP while it was getting ready
            return
        try:
            self.proc = await asyncio.create_subprocess_exec(
                *argv,
                cwd=work,
                env=self.program.env(),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                limit=LINE_LIMIT,
                start_new_session=True,  # its own group: kill() reaches all of it, not the brain
            )
        except OSError as e:
            raise ProgramError(f"{self.program.title} did not start ({e.strerror}).") from None
        if self._killed:
            self.kill()
            return
        self._tasks = [asyncio.create_task(self._read()), asyncio.create_task(self._read_errors())]
        await self.say(first)

    async def say(self, parts: list[dict]) -> None:
        if self.proc is None or self.proc.stdin is None:
            return
        with contextlib.suppress(ConnectionError):  # it ended: `_read` says so
            self.proc.stdin.write(self.program.message(parts))
            await self.proc.stdin.drain()

    async def _read(self) -> None:
        try:
            async for raw in self.proc.stdout:
                try:
                    line = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(line, dict):
                    for event in self.reader.read(line):
                        self.events.put_nowait(event)
        except ValueError:  # a line over LINE_LIMIT
            log.warning("%s: a line of its output was too long", self.program.title)
        code = await self.proc.wait()
        if not self._killed:
            log.warning("%s ended by itself (%s): %s", self.program.title, code, self._stderr)
        self.events.put_nowait(Failed(f"{self.program.title} ended by itself.", again=True))

    async def _read_errors(self) -> None:
        while chunk := await self.proc.stderr.read(4096):
            self._stderr = (self._stderr + chunk.decode("utf-8", "replace"))[-1000:]

    def kill(self) -> None:
        """End it now: no later call runs, and no part of the program stays."""
        self._killed = True
        self.door.shut()
        self._signal(signal.SIGKILL)

    def _signal(self, sig: signal.Signals) -> None:
        if self.proc is not None:
            with contextlib.suppress(ProcessLookupError, PermissionError):  # already gone
                os.killpg(self.proc.pid, sig)

    async def close(self, settle: bool = False) -> None:
        """End the program. `settle`: the task ended normally, so let it say its total cost first
        (an interrupt ends its turn: no new request to the model)."""
        try:
            if settle and self.proc is not None and not self._killed:
                self._killed = self.reader.interrupted = True  # its end is expected from here on
                self._signal(signal.SIGINT)
                with contextlib.suppress(TimeoutError):
                    async with asyncio.timeout(SETTLE_S):
                        while self.reader.total_usd is None and self.proc.returncode is None:
                            await asyncio.sleep(0.02)
        finally:
            self.kill()
            if self.proc is not None:
                await self.proc.wait()
            for task in self._tasks:
                task.cancel()
            await asyncio.gather(*self._tasks, return_exceptions=True)
            await self.door.close()
            if self._folder is not None:
                shutil.rmtree(self._folder, ignore_errors=True)
