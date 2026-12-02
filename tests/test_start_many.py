"""The start on many screens at once (issue #443), in real browsers (headless Chromium): one
greeting for a start, none at a reload or a later start, and Start and Back pressed fast leave a
correct start screen. Skipped where Playwright or its browser is missing (GitHub's tests):
`uv run --with playwright pytest tests/test_start_many.py`."""

import asyncio
import random

import aiohttp
import pytest
from test_voice import key, voice_app  # noqa: F401 (key: the fixture, used below)

from lab_os.hub import hub_devices
from lab_os.hub import voice as voice_mod

pw = pytest.importorskip("playwright.async_api")

SCREENS = ("pi01", "pi02", "pi03")
# a correct start screen: no startup runs, nothing of it shows, the stars are drawn (no network)
AT_START = """() => !S.booted && !S.booting && !S.hyper && !S.morph
  && document.body.classList.contains('waiting') && !!document.querySelector('#ignite:not(.unlock)')
  && getComputedStyle(document.querySelector('#boot-title-wrap')).display === 'none'
  && document.querySelector('#boot-greet').textContent === ''
  && document.querySelector('#bootlines').children.length === 0
  && stars.length > 0"""


@pytest.fixture
def spoken(monkeypatch):
    """Each piece of sound the brain sends to a page: (device, text)."""
    sent = []
    real = voice_mod.VoiceLink.send_audio

    def send_audio(self, seq, text, wav):
        sent.append((self.device, text))
        return real(self, seq, text, wav)

    monkeypatch.setattr(voice_mod.VoiceLink, "send_audio", send_audio)
    # shorter than in the lab, so the test needn't wait: the brain's own guard against a second
    # greeting would hide the bug
    monkeypatch.setattr(voice_mod, "GREET_EVERY_S", 0.5)
    monkeypatch.setattr(hub_devices, "SAME_START_S", 2.0, raising=False)
    return sent


async def browser_with(server, names):
    p = await pw.async_playwright().start()
    try:
        browser = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
    except pw.Error as e:  # Playwright is there, its browser isn't
        await p.stop()
        pytest.skip(f"no headless browser: {e.message.splitlines()[0]}")
    pages = {}
    for name in names:
        ctx = await browser.new_context(viewport={"width": 1280, "height": 720})
        page = await ctx.new_page()
        await page.goto(f"http://127.0.0.1:{server.port}/?device={name}&full=0")
        pages[name] = page
    for page in pages.values():
        await page.wait_for_function("S.ready && !!D", timeout=20_000)
    return p, browser, pages


async def on_hub(page):
    await page.wait_for_function("S.booted && !S.booting", timeout=30_000)


async def at_start(page, timeout=5_000):
    await page.wait_for_function(AT_START, timeout=timeout)


def greetings(spoken):
    return [d for d, text in spoken if text.startswith("Good ")]


@pytest.mark.usefixtures("key")
async def test_one_greeting_for_every_screen_and_none_after_a_reload(
    aiohttp_server, tmp_path, spoken
):
    app, conv, _ = await voice_app(aiohttp_server, tmp_path)
    server = await aiohttp_server(app)
    p, browser, pages = await browser_with(server, SCREENS)
    try:
        await pages["pi01"].click("#ignite")
        for page in pages.values():  # the other start screens start too
            await on_hub(page)
        assert greetings(spoken) == ["pi01"]
        opening = list(conv.messages)
        assert opening and opening[0]["role"] == "assistant"

        await asyncio.sleep(2.5)  # longer than SAME_START_S: a start runs
        await pages["pi02"].reload()
        await pages["pi02"].wait_for_function("S.ready", timeout=20_000)
        await asyncio.sleep(1.5)
        assert greetings(spoken) == ["pi01"]  # a reload alone says nothing

        await pages["pi02"].click("#ignite")  # the reloaded screen starts: it joins
        await on_hub(pages["pi02"])
        await asyncio.sleep(2.5)  # the greeting's place in the startup is over
        assert greetings(spoken) == ["pi01"]
        assert list(conv.messages) == opening  # the same conversation, not a fresh one
        shown = await pages["pi02"].evaluate("S.chat.map((m) => m.content)")
        assert shown == [opening[0]["content"]]

        # all screens back on the start screen: the next start is a new one, with its greeting
        for page in pages.values():
            await page.evaluate("toStart('the test')")
        await asyncio.sleep(1)
        await pages["pi03"].click("#ignite")
        for page in pages.values():
            await on_hub(page)
        assert greetings(spoken) == ["pi01", "pi03"]
    finally:
        await browser.close()
        await p.stop()


@pytest.mark.usefixtures("key")
async def test_start_and_back_fast_on_several_screens(aiohttp_server, tmp_path, spoken):
    """Start, then Back to the start screen at once or during the startup, 5 times on each of
    several screens together: each start screen is correct, and the last start ends on the hub
    with one startup."""
    app, _, _ = await voice_app(aiohttp_server, tmp_path)
    server = await aiohttp_server(app)
    p, browser, pages = await browser_with(server, SCREENS)
    rnd = random.Random(443)
    try:
        for page in pages.values():  # count the startups that end (one each, at the end)
            await page.evaluate(
                "window.ends = 0; const f = finishBoot;"
                " finishBoot = () => { if (!S.booted) window.ends++; f(); }"
            )

        async def fast(name, page):
            for _ in range(5):
                await page.evaluate("S.startGuardUntil = 0; ignite()")  # a press
                await asyncio.sleep(rnd.uniform(0.05, 4.0))
                await page.evaluate("toStart('the test')")  # Back to the start screen
                await asyncio.sleep(0.1)

        # each press here starts the other start screens too (one start for every start screen)
        await asyncio.gather(*(fast(n, pg) for n, pg in pages.items()))
        for page in pages.values():  # a start from another screen may have come last: Back
            await page.evaluate("toStart('the test')")
        await asyncio.sleep(9)  # longer than a whole startup: nothing of one may come back
        for page in pages.values():
            await at_start(page)
        for page in pages.values():
            await page.evaluate("window.ends = 0")
        await pages["pi01"].click("#ignite")
        for page in pages.values():
            await on_hub(page)
        await asyncio.sleep(3)
        for name, page in pages.items():
            assert await page.evaluate("window.ends") == 1, name
            assert await page.evaluate("S.booted && !document.querySelector('#ignite')"), name
            assert await page.evaluate("!document.body.classList.contains('waiting')"), name
    finally:
        await browser.close()
        await p.stop()


def stage(app, window):
    """What the brain's list (the Command Center's) says this window shows."""
    from lab_os.hub.server import HUB_DEVICES

    return app[HUB_DEVICES].windows[window].stage


@pytest.mark.usefixtures("key")
async def test_a_reload_of_the_only_screen_joins_with_no_greeting(aiohttp_server, tmp_path, spoken):
    """Issue #498: only one hub screen is open. It is reloaded on the hub, then pressed again: no
    second greeting and the same conversation (no other screen shows the hub to join)."""
    app, conv, _ = await voice_app(aiohttp_server, tmp_path)
    server = await aiohttp_server(app)
    p, browser, pages = await browser_with(server, ("pi01",))
    page = pages["pi01"]
    try:
        await page.click("#ignite")
        await on_hub(page)
        await asyncio.sleep(2.5)  # longer than GREET_EVERY_S and SAME_START_S
        assert greetings(spoken) == ["pi01"]
        opening = list(conv.messages)
        await page.reload()
        await page.wait_for_function("S.ready && !!D", timeout=20_000)
        await page.click("#ignite")
        await on_hub(page)
        await asyncio.sleep(2.5)
        assert greetings(spoken) == ["pi01"]
        assert list(conv.messages) == opening
        # Back, then a press: a new start, with its greeting
        await page.evaluate("toStart('the test')")
        await asyncio.sleep(1)
        await page.click("#ignite")
        await on_hub(page)
        await asyncio.sleep(1)
        assert greetings(spoken) == ["pi01", "pi01"]
    finally:
        await browser.close()
        await p.stop()


@pytest.mark.usefixtures("key")
async def test_a_command_center_start_right_after_back_starts(aiohttp_server, tmp_path, spoken):
    """Issue #498: Start all in the Command Center in the 0.6 s after Back starts the screen; the
    guard stays for a press on the screen itself."""
    app, _, _ = await voice_app(aiohttp_server, tmp_path)
    server = await aiohttp_server(app)
    p, browser, pages = await browser_with(server, ("pi01",))
    page = pages["pi01"]
    client = aiohttp.ClientSession(f"http://127.0.0.1:{server.port}")
    try:
        await page.click("#ignite")
        await on_hub(page)
        await page.evaluate("toStart('the test'); ignite()")  # a press at once: the guard holds it
        assert await page.evaluate("!!document.querySelector('#ignite:not(.unlock)')")
        await asyncio.sleep(0.15)  # the page has told the brain; still in the 0.6 s
        r = await client.post("/api/hub-devices/start", json={})
        assert (await r.json())["started"] == 1
        await on_hub(page)
        assert stage(app, await page.evaluate("D.window()")) == "hub"
    finally:
        await client.close()
        await browser.close()
        await p.stop()


@pytest.mark.usefixtures("key")
async def test_the_command_center_list_follows_the_screen(aiohttp_server, tmp_path, spoken):
    """Issue #498: the brain's list says what the screen really shows: "hub" from the press on, so
    a Back from the Command Center during the startup reaches the screen."""
    app, _, _ = await voice_app(aiohttp_server, tmp_path)
    server = await aiohttp_server(app)
    p, browser, pages = await browser_with(server, ("pi01",))
    page = pages["pi01"]
    wid = await page.evaluate("D.window()")
    client = aiohttp.ClientSession(f"http://127.0.0.1:{server.port}")
    try:
        assert stage(app, wid) == "start"
        await page.click("#ignite")
        await asyncio.sleep(0.3)  # in the unlock
        assert stage(app, wid) == "hub"
        r = await client.post("/api/hub-devices/idle", json={"windows": [wid]})
        assert (await r.json())["idle"] == 1
        await at_start(page)
        await asyncio.sleep(3)  # longer than the startup that was stopped
        await at_start(page)
        assert stage(app, wid) == "start"
    finally:
        await client.close()
        await browser.close()
        await p.stop()


@pytest.mark.usefixtures("key")
async def test_back_keeps_the_conversation_while_another_screen_shows_the_hub(
    aiohttp_server, tmp_path, spoken
):
    """Issue #498: Back on one screen puts the conversation aside only when no other screen shows
    the hub. A Back from the Command Center for every screen puts it aside."""
    app, conv, _ = await voice_app(aiohttp_server, tmp_path)
    server = await aiohttp_server(app)
    p, browser, pages = await browser_with(server, ("pi01", "pi02"))
    client = aiohttp.ClientSession(f"http://127.0.0.1:{server.port}")
    try:
        await pages["pi01"].click("#ignite")
        for page in pages.values():
            await on_hub(page)
        opening = list(conv.messages)
        assert opening
        await pages["pi01"].evaluate("toStart('the test')")
        await asyncio.sleep(0.5)
        assert list(conv.messages) == opening  # pi02 still shows the hub
        await pages["pi02"].evaluate("toStart('the test')")
        await asyncio.sleep(0.5)
        assert conv.messages == []  # the last screen went back: put aside

        await asyncio.sleep(0.7)  # past the guard after Back
        await pages["pi02"].click("#ignite")
        for page in pages.values():
            await on_hub(page)
        assert conv.messages
        wins = [await pg.evaluate("D.window()") for pg in pages.values()]
        await client.post("/api/hub-devices/idle", json={"windows": wins})
        for page in pages.values():
            await at_start(page)
        await asyncio.sleep(0.5)
        assert conv.messages == []
    finally:
        await client.close()
        await browser.close()
        await p.stop()
