"""A headless Chrome for the tests (issue #443): several hub pages at once, driven through the
DevTools protocol over aiohttp (no Playwright). `find_chrome()` is None when no Chrome-family
browser is installed: the tests that need one skip then. LAB_OS_CHROME names one by hand."""

import asyncio
import contextlib
import glob
import json
import os
import shutil
import tempfile
from pathlib import Path

import aiohttp

NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")
# Playwright's headless shell, when a session installed it (docs/dev/GOTCHAS.md, snap browsers)
PLAYWRIGHT = (
    "~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell"
)


def find_chrome() -> str | None:
    if os.environ.get("LAB_OS_CHROME"):
        return os.environ["LAB_OS_CHROME"]
    for name in NAMES:
        path = shutil.which(name)
        if path and "/snap/" not in os.path.realpath(path):
            return path
    found = sorted(glob.glob(os.path.expanduser(PLAYWRIGHT)))
    return found[-1] if found else None


class Page:
    """One tab in its own browser context (its own storage, like another computer)."""

    def __init__(self, browser: "Browser", target: str, session: str):
        self.browser, self.target, self.session = browser, target, session
        self.errors: list[str] = []
        self.console: list[str] = []

    async def send(self, method: str, **params) -> dict:
        return await self.browser.send(method, params, self.session)

    async def js(self, expr: str):
        """The value of `expr` in the page (awaited when it is a promise)."""
        r = await self.send(
            "Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True
        )
        if "exceptionDetails" in r:
            raise AssertionError(f"{expr}: {r['exceptionDetails']}")
        return r["result"].get("value")

    async def wait_for(self, expr: str, timeout: float = 10.0):
        """Wait until `expr` is truthy in the page; its value."""
        end = asyncio.get_running_loop().time() + timeout
        while True:
            with contextlib.suppress(AssertionError):
                got = await self.js(expr)
                if got:
                    return got
            if asyncio.get_running_loop().time() > end:
                raise AssertionError(f"timed out waiting for {expr}")
            await asyncio.sleep(0.05)

    async def goto(self, url: str) -> None:
        await self.send("Page.navigate", url=url)
        await self.wait_for("document.readyState === 'complete'")

    async def reload(self) -> None:
        await self.send("Page.reload")
        await asyncio.sleep(0.2)
        await self.wait_for("document.readyState === 'complete'")

    async def click(self, x: float = 30, y: float = 30) -> None:
        """A real press (a user gesture, as a person's tap)."""
        for kind in ("mousePressed", "mouseReleased"):
            await self.send(
                "Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1
            )


class Browser:
    def __init__(self, path: str):
        self.path = path
        self.proc: asyncio.subprocess.Process | None = None
        self.folder = tempfile.mkdtemp(prefix="lab-os-chrome-")
        self.http: aiohttp.ClientSession | None = None
        self.ws = None
        self.next_id = 0
        self.waiting: dict[int, asyncio.Future] = {}
        self.pages: dict[str, Page] = {}
        self.reader: asyncio.Task | None = None

    async def __aenter__(self) -> "Browser":
        self.proc = await asyncio.create_subprocess_exec(
            self.path,
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            "--mute-audio",
            "--no-first-run",
            "--autoplay-policy=no-user-gesture-required",
            # each page stands for a screen of its own: no slowed timers for "background" tabs
            # (docs/dev/GOTCHAS.md, 2026-11-14)
            "--disable-background-timer-throttling",
            "--disable-renderer-backgrounding",
            "--disable-backgrounding-occluded-windows",
            "--remote-debugging-port=0",
            f"--user-data-dir={self.folder}",
            "--window-size=1280,800",
            "about:blank",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            # a busy CI runner took more than 10 s to start it, with every test worker at once
            port_file = Path(self.folder) / "DevToolsActivePort"
            for _ in range(1200):
                if port_file.is_file() and len(port_file.read_text().split()) >= 2:
                    break
                if self.proc.returncode is not None:
                    raise RuntimeError(f"{self.path} stopped ({self.proc.returncode})")
                await asyncio.sleep(0.05)
            port, path = port_file.read_text().split()[:2]
            self.http = aiohttp.ClientSession()
            self.ws = await self.http.ws_connect(f"ws://127.0.0.1:{port}{path}", max_msg_size=0)
            self.reader = asyncio.create_task(self._read())
        except BaseException:
            await self.__aexit__()
            raise
        return self

    async def __aexit__(self, *exc) -> None:
        if self.reader:
            self.reader.cancel()
        with contextlib.suppress(Exception):
            await self.send("Browser.close", {})
        if self.http:
            await self.http.close()
        if self.proc and self.proc.returncode is None:
            self.proc.kill()  # never leave a test browser behind (docs/dev/GOTCHAS.md, 2026-10-29)
            await self.proc.wait()
        shutil.rmtree(self.folder, ignore_errors=True)

    async def _read(self) -> None:
        async for m in self.ws:
            if m.type != aiohttp.WSMsgType.TEXT:
                continue
            msg = json.loads(m.data)
            if "id" in msg:
                fut = self.waiting.pop(msg["id"], None)
                if fut and not fut.done():
                    fut.set_result(msg)
                continue
            page = self.pages.get(msg.get("sessionId", ""))
            if not page:
                continue
            if msg["method"] == "Runtime.exceptionThrown":
                d = msg["params"]["exceptionDetails"]
                page.errors.append(d.get("exception", {}).get("description") or d.get("text"))
            elif msg["method"] == "Runtime.consoleAPICalled":
                args = msg["params"]["args"]
                page.console.append(" ".join(str(a.get("value", "")) for a in args))

    async def send(self, method: str, params: dict, session: str | None = None) -> dict:
        self.next_id += 1
        msg = {"id": self.next_id, "method": method, "params": params}
        if session:
            msg["sessionId"] = session
        fut = asyncio.get_running_loop().create_future()
        self.waiting[self.next_id] = fut
        await self.ws.send_str(json.dumps(msg))
        got = await asyncio.wait_for(fut, 15)
        if "error" in got:
            raise AssertionError(f"{method}: {got['error']}")
        return got.get("result", {})

    async def page(self, url: str) -> Page:
        ctx = (await self.send("Target.createBrowserContext", {}))["browserContextId"]
        target = (
            await self.send("Target.createTarget", {"url": "about:blank", "browserContextId": ctx})
        )["targetId"]
        session = (await self.send("Target.attachToTarget", {"targetId": target, "flatten": True}))[
            "sessionId"
        ]
        page = Page(self, target, session)
        self.pages[session] = page
        await page.send("Runtime.enable")
        await page.send("Page.enable")
        await page.goto(url)
        return page
