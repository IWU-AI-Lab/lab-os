"""Issue #499: every lab-os page says "lab-os is off" when the brain stops, in a real browser
(headless Chromium). A page in full screen stays in full screen, and one button below the
message exits it. The browser: `headless.py`."""

import asyncio

import aiohttp
import pytest
from headless import launch
from test_hub_server import make_app

from lab_os.hub.server import PAGES

OFF = """() => document.querySelector('#lab-os-off h1')?.textContent === 'lab-os is off'"""

# counts the page's open links that hear "brain_off" (/ws and /ws/hub-device, not /ws/raspbot and
# the others), so the test waits until each page can hear the brain
COUNT_SOCKETS = """(() => {
  const Real = window.WebSocket;
  const HEARS_OFF = ["/ws", "/ws/hub-device"];
  window.__brainLinks = 0;
  window.WebSocket = function (...args) {
    const ws = new Real(...args);
    const hears = HEARS_OFF.includes(new URL(args[0], location.href).pathname);
    if (hears) ws.addEventListener("open", () => window.__brainLinks++);
    return ws;
  };
  window.WebSocket.prototype = Real.prototype;
  Object.assign(window.WebSocket, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 });
})()"""


def address(path: str) -> str:
    return "/?device=test&full=0" if path == "/" else path


async def linked(page) -> None:
    """Wait until the page has a link to the brain."""
    await page.wait_for_function("() => window.__brainLinks > 0", timeout=15_000)


async def shut_down(server) -> None:
    """Press "Shut down lab-os" (the brain's computer: this one)."""
    url = f"http://127.0.0.1:{server.port}/api/shutdown"
    async with aiohttp.ClientSession() as s, s.post(url, json={"from": "desk"}) as r:
        assert r.status == 200


# One page alone in the browser for each test: on GitHub, the browser has no graphics card, and
# 19 pages open at once (with 3D pages drawn in software) kept the last ones from linking at all.
@pytest.mark.documents
@pytest.mark.parametrize("path", [path for path, _, _ in PAGES])
async def test_every_page_says_lab_os_is_off(aiohttp_server, path):
    server = await aiohttp_server(make_app())
    p, browser = await launch()
    try:
        page = await browser.new_page(viewport={"width": 1280, "height": 720})
        await page.add_init_script(COUNT_SOCKETS)
        await page.goto(f"http://127.0.0.1:{server.port}{address(path)}")
        await linked(page)
        await shut_down(server)
        await page.wait_for_function(OFF, timeout=5_000)
    finally:
        await browser.close()
        await p.stop()


async def test_full_screen_stays_and_the_button_exits_it(aiohttp_server):
    server = await aiohttp_server(make_app())
    p, browser = await launch()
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
        # only while in full screen (the page hides it on "fullscreenchange", a moment later)
        await exit_btn.wait_for(state="hidden", timeout=5_000)
        assert await page.evaluate(OFF)  # the message stays
    finally:
        await browser.close()
        await p.stop()
