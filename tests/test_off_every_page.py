"""Issue #499: every lab-os page says "lab-os is off" when the brain stops, in a real browser
(headless Chromium). A page in full screen stays in full screen, and one button below the
message exits it. Skipped where Playwright or its browser is missing (GitHub's tests):
`uv run --with playwright pytest tests/test_off_every_page.py`."""

import asyncio

import aiohttp
import pytest
from test_hub_server import make_app

from lab_os.hub.server import PAGES

pw = pytest.importorskip("playwright.async_api")

OFF = """() => document.querySelector('#lab-os-off h1')?.textContent === 'lab-os is off'"""

# counts the page's open WebSockets, so the test waits until each page can hear the brain
COUNT_SOCKETS = """(() => {
  const Real = window.WebSocket;
  window.__brainLinks = 0;
  window.WebSocket = function (...args) {
    const ws = new Real(...args);
    ws.addEventListener("open", () => window.__brainLinks++);
    return ws;
  };
  window.WebSocket.prototype = Real.prototype;
  Object.assign(window.WebSocket, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 });
})()"""


def address(path: str) -> str:
    return "/?device=test&full=0" if path == "/" else path


async def start_browser():
    p = await pw.async_playwright().start()
    try:
        browser = await p.chromium.launch()
    except pw.Error as e:  # Playwright is there, its browser isn't
        await p.stop()
        pytest.skip(f"no headless browser: {e.message.splitlines()[0]}")
    return p, browser


async def linked(page) -> None:
    """Wait until the page has a link to the brain."""
    await page.wait_for_function("() => window.__brainLinks > 0", timeout=15_000)


async def shut_down(server) -> None:
    """Press "Shut down lab-os" (the brain's computer: this one)."""
    url = f"http://127.0.0.1:{server.port}/api/shutdown"
    async with aiohttp.ClientSession() as s, s.post(url, json={"from": "desk"}) as r:
        assert r.status == 200


async def test_every_page_says_lab_os_is_off(aiohttp_server):
    server = await aiohttp_server(make_app())
    p, browser = await start_browser()
    try:
        ctx = await browser.new_context(viewport={"width": 1280, "height": 720})
        await ctx.add_init_script(COUNT_SOCKETS)
        pages = {}
        for path, _, _ in PAGES:
            page = await ctx.new_page()
            await page.goto(f"http://127.0.0.1:{server.port}{address(path)}")
            pages[path] = page
        unlinked = []
        for path, page in pages.items():
            try:
                await linked(page)
            except pw.TimeoutError:
                unlinked.append(path)
        assert not unlinked, f"no link to the brain on {unlinked}"
        await shut_down(server)
        missing = []
        for path, page in pages.items():
            try:
                await page.wait_for_function(OFF, timeout=5_000)
            except pw.TimeoutError:
                missing.append(path)
        assert not missing, f"no 'lab-os is off' on {missing}"
    finally:
        await browser.close()
        await p.stop()


async def test_full_screen_stays_and_the_button_exits_it(aiohttp_server):
    server = await aiohttp_server(make_app())
    p, browser = await start_browser()
    try:
        # a screen larger than the window: else the page counts as full screen already (F11)
        screen = {"width": 1920, "height": 1080}
        page = await browser.new_page(viewport={"width": 1280, "height": 720}, screen=screen)
        await page.add_init_script(COUNT_SOCKETS)
        await page.goto(f"http://127.0.0.1:{server.port}/cameras")
        await linked(page)
        await page.click("#fs-btn")  # a press: the browser's rule for full screen
        await page.wait_for_function("() => !!document.fullscreenElement", timeout=5_000)
        await shut_down(server)
        await page.wait_for_function(OFF, timeout=5_000)
        await asyncio.sleep(0.3)
        assert await page.evaluate("() => !!document.fullscreenElement")  # it stays full screen
        exit_btn = page.locator("#lab-os-off button.exit-fs")
        assert await exit_btn.is_visible()
        assert await exit_btn.get_attribute("aria-label") == "Exit full screen"
        await exit_btn.click()
        await page.wait_for_function("() => !document.fullscreenElement", timeout=5_000)
        assert not await exit_btn.is_visible()  # only while in full screen
        assert await page.evaluate(OFF)  # the message stays
    finally:
        await browser.close()
        await p.stop()
