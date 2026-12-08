"""The VR hub's start (issue #505), in a real browser (headless Chromium, the VR hub's "Preview on
this screen"): fast presses, restarts and reloads leave one clean state, with one greeting for a
start. The VR hub is its own device (issue #529): every start greets, also when another screen
shows the hub and after a reload. The browser: `headless.py`."""

import asyncio
import os
import random

import pytest
from headless import launch
from test_start_many import greetings, on_hub
from test_start_many import spoken as said  # noqa: F401 (the fixture: what the brain spoke)
from test_voice import key, voice_app  # noqa: F401 (key: the fixture, used below)

QUEST = "quest1"
SHOW = "window.__xrShow"
# sound with no press, WebGL with no graphics card (GitHub's runners: the software renderer)
ARGS = (
    "--autoplay-policy=no-user-gesture-required",
    "--enable-unsafe-swiftshader",
    "--use-fake-device-for-media-stream",  # a microphone where there is none
)
# one clean state: the start screen with nothing of a startup or the hub on it, and no sound
AT_START = f"""() => {{ const s = {SHOW}; return !!s && s.phase === 'ignite' && s.ign.group.visible
  && !s.core.group.visible && !s.hub.group.visible && s.greet.t0 == null && s.title.t0 == null
  && !s.hub.ask.greeting && !s.hub.ask.state && !(s.hub.ask.V && s.hub.ask.V.speaking?.()); }}"""
# the startup's ends (finishBoot reaching the hub) and its greetings asked for, counted on the page
COUNT = f"""() => {{ const s = {SHOW}; window.ends = 0; window.asked = 0;
  const f = s.finishBoot.bind(s);
  s.finishBoot = () => {{ if (s.phase !== 'hub') window.ends++; f(); }};
  const g = s.hub.ask.greet.bind(s.hub.ask);
  s.hub.ask.greet = () => {{ window.asked++; g(); }}; }}"""


async def open_vr(browser, port):
    # small: the software renderer on GitHub draws it fast enough (the startup runs on frame time)
    ctx = await browser.new_context(viewport={"width": 320, "height": 240})
    page = await ctx.new_page()
    if os.environ.get("XR_CPU_SLOW"):  # GitHub's slower runners, here: XR_CPU_SLOW=6
        cdp = await ctx.new_cdp_session(page)
        await cdp.send("Emulation.setCPUThrottlingRate", {"rate": int(os.environ["XR_CPU_SLOW"])})
    await page.goto(f"http://127.0.0.1:{port}/xr?preview&device={QUEST}")
    await ready(page)
    return page


async def ready(page):
    """The VR hub's start screen, with the brain's voice there (else the test says what is not)."""
    try:
        await page.wait_for_function(
            f"!!{SHOW} && {SHOW}.phase === 'ignite' && !!{SHOW}.hub.ask.V"
            f" && !!{SHOW}.hub.ask.status?.voice?.available",
            timeout=20_000,
        )
    except Exception:
        why = await page.evaluate(
            f"JSON.stringify({{ show: !!{SHOW}, msg: document.querySelector('#msg')?.textContent,"
            f" phase: {SHOW}?.phase, V: !!{SHOW}?.hub.ask.V, can: {SHOW}?.hub.ask.V?.can() }})"
        )
        pytest.fail(f"the VR hub did not start: {why}")


async def press(page):
    await page.evaluate(f"{SHOW}.press(__xrNow())")


async def restart(page):
    """⏻ → the menu's start item: back to the start screen."""
    await page.evaluate(
        f"(() => {{ const s = {SHOW}; s.hub.menu.mesh.visible = true;"
        " s.press(__xrNow(), { what: { kind: 'menu', id: 'start' } }); })()"
    )


STATE = f"""() => {{ const s = {SHOW}; return {{ phase: s.phase, ign: s.ign.group.visible,
  core: s.core.group.visible, hub: s.hub.group.visible, greet: s.greet.t0, title: s.title.t0,
  asked: !!s.hub.ask.greeting, state: s.hub.ask.state, speaking: !!s.hub.ask.V?.speaking() }}; }}"""


async def clean_now(page):
    """The start screen is clean now: one look, with no waiting and no time-out. A time-out here
    measured how busy the page was, not its state (issue #637)."""
    look = await page.evaluate(f"() => ({{ clean: ({AT_START})(), state: ({STATE})() }})")
    assert look["clean"], f"not a clean start screen: {look['state']}"


async def clean(page):
    """The start screen gets clean after a restart (else the test says what is left)."""
    try:
        await page.wait_for_function(AT_START, timeout=3_000)
    except Exception:
        pytest.fail(f"not a clean start screen: {await page.evaluate(STATE)}")


async def vr_on_hub(page):
    try:
        await page.wait_for_function(f"{SHOW}.phase === 'hub'", timeout=60_000)
    except Exception:
        why = await page.evaluate(
            f"JSON.stringify({{ ...({STATE})(), now: __xrNow(), off: !!{SHOW}.off,"
            f" asking: !!{SHOW}.asking, misses: {SHOW}.misses }})"
        )
        pytest.fail(f"the VR hub did not reach the hub: {why}")


@pytest.mark.documents
@pytest.mark.usefixtures("key")
async def test_fast_starts_and_restarts_leave_one_clean_state(
    aiohttp_server,
    tmp_path,
    said,  # noqa: F811 (the fixture)
):
    """Start, skip and restart fast, at random moments (in the unlock, the jump, the startup and
    the greeting): after each restart the start screen is clean, and the last start has one
    startup and one greeting."""
    app, _, _ = await voice_app(aiohttp_server, tmp_path)
    server = await aiohttp_server(app)
    p, browser = await launch(*ARGS)
    rnd = random.Random(505)
    try:
        page = await open_vr(browser, server.port)
        for _ in range(5):
            await press(page)
            await asyncio.sleep(rnd.uniform(0.05, 3.0))
            await press(page)  # skips the startup (or does nothing on the hub)
            await vr_on_hub(page)
            await asyncio.sleep(rnd.uniform(0.7, 2.0))  # the hub takes presses 0.6 s after it lands
            await restart(page)
            await clean(page)
        await asyncio.sleep(7)  # longer than a whole startup: nothing of one may come back
        await clean_now(page)
        await page.evaluate(COUNT)
        before = len(greetings(said))
        await press(page)
        await press(page)
        await vr_on_hub(page)
        await asyncio.sleep(0.7)
        await restart(page)  # restart twice fast: the second press starts it again
        await asyncio.sleep(0.05)
        await press(page)
        await vr_on_hub(page)
        await asyncio.sleep(3)
        assert await page.evaluate("window.ends") == 2
        assert await page.evaluate("window.asked") == 2
        assert len(greetings(said)) == before + 2
    finally:
        await browser.close()
        await p.stop()


@pytest.mark.documents
@pytest.mark.usefixtures("key")
async def test_a_restart_stops_the_greeting(
    aiohttp_server,
    tmp_path,
    said,  # noqa: F811 (the fixture)
):
    """A skipped startup plays its greeting at once (as the flat hub does), not 15 s later. A
    restart then stops it: the start screen stays quiet, and the next start plays its own."""
    app, _, _ = await voice_app(aiohttp_server, tmp_path)
    server = await aiohttp_server(app)
    p, browser = await launch(*ARGS)
    played = f"({SHOW}.hub.ask.events || []).filter((e) => e === 'playing').length"
    try:
        page = await open_vr(browser, server.port)
        await press(page)
        await press(page)  # skip to the hub
        await vr_on_hub(page)
        await page.wait_for_function(f"{played} > 0", timeout=4_000)
        await asyncio.sleep(0.7)
        await restart(page)
        await clean(page)
        await press(page)
        await press(page)
        await vr_on_hub(page)
        await asyncio.sleep(0.7)
        await restart(page)  # right after a skip: its greeting may still be on the way
        await clean(page)
        n = await page.evaluate(played)
        await asyncio.sleep(16)  # longer than a held greeting waits: the start screen stays quiet
        await clean_now(page)
        assert await page.evaluate(played) == n
    finally:
        await browser.close()
        await p.stop()


@pytest.mark.documents
@pytest.mark.usefixtures("key")
async def test_a_greeting_when_another_screen_shows_the_hub(
    aiohttp_server,
    tmp_path,
    said,  # noqa: F811 (the fixture)
):
    """The VR hub is its own device (issue #529): another screen has started and shows the hub,
    and the VR hub's start still speaks its own greeting, once."""
    app, _, _ = await voice_app(aiohttp_server, tmp_path)
    server = await aiohttp_server(app)
    p, browser = await launch(*ARGS)
    try:
        ctx = await browser.new_context(viewport={"width": 1280, "height": 720})
        flat = await ctx.new_page()
        await flat.goto(f"http://127.0.0.1:{server.port}/?device=pi01&full=0")
        await flat.wait_for_function("S.ready && !!D", timeout=20_000)
        await flat.click("#ignite")
        await on_hub(flat)
        await asyncio.sleep(1)
        assert greetings(said) == ["pi01"]
        page = await open_vr(browser, server.port)
        await page.evaluate(COUNT)
        await press(page)
        await vr_on_hub(page)
        await asyncio.sleep(3)
        assert await page.evaluate("window.ends") == 1
        assert await page.evaluate("window.asked") == 1
        assert greetings(said) == ["pi01", QUEST]
    finally:
        await browser.close()
        await p.stop()


@pytest.mark.documents
@pytest.mark.usefixtures("key")
async def test_a_reload_on_the_hub_greets_again(
    aiohttp_server,
    tmp_path,
    said,  # noqa: F811 (the fixture)
):
    """Every start greets (issue #529): the VR hub was on the hub, the page is reloaded, and the
    next start greets again, once."""
    app, _, _ = await voice_app(aiohttp_server, tmp_path)
    server = await aiohttp_server(app)
    p, browser = await launch(*ARGS)
    try:
        page = await open_vr(browser, server.port)
        await press(page)
        await vr_on_hub(page)
        await asyncio.sleep(1)
        assert greetings(said) == [QUEST]
        await page.reload()  # on the hub
        await ready(page)
        await clean_now(page)
        await page.evaluate(COUNT)
        await press(page)
        await vr_on_hub(page)
        await asyncio.sleep(3)
        assert await page.evaluate("window.asked") == 1
        assert greetings(said) == [QUEST, QUEST]
    finally:
        await browser.close()
        await p.stop()
