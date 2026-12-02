"""Issue #443: the start sequence on many screens at once, in a headless Chrome (skipped where no
Chrome-family browser is installed). Starts, reloads and Back to the start screen on several hub
pages, fast: one greeting for each start of the room, and every screen ends on a clean start
screen or a clean hub, the same as the brain's list says."""

import asyncio

import aiohttp
import pytest
from aiohttp import web
from headless import Browser, find_chrome  # same folder (pytest puts it on the path)
from test_hub_server import make_app

CHROME = find_chrome()
pytestmark = pytest.mark.skipif(CHROME is None, reason="no Chrome-family browser installed")

# a clean start screen: the stars behind it, nothing left from a startup
AT_START = """(() => {
  const ig = document.querySelector('#ignite');
  return document.querySelectorAll('#ignite').length === 1 && !ig.classList.contains('unlock')
    && document.body.classList.contains('waiting') && !S.booted && !S.booting && !S.started
    && !S.hyper && stars.length > 0
    && !document.querySelector('#boot-title').classList.contains('on')
    && document.querySelector('#bootlines').children.length === 0
    && document.querySelector('#boot-greet').textContent === '';
})()"""
# a clean hub: the startup's title, checks and greeting have gone to their places
AT_HUB = """(() => S.booted && S.started && !S.booting && !document.querySelector('#ignite')
  && !document.body.classList.contains('waiting')
  && getComputedStyle(document.querySelector('#boot-title-wrap')).display === 'none'
  && document.querySelector('#bootlines').children.length === 0)()"""
SETTLED = f"({AT_START}) ? 'start' : ({AT_HUB}) ? 'hub' : ''"


async def brain(aiohttp_server):
    """The brain, counting the start presses' new conversations: each one greets."""
    app = make_app()
    app["greets"] = []

    @web.middleware
    async def count(request, handler):
        if request.path == "/api/chat/start":
            app["greets"].append(request.path)
        return await handler(request)

    app.middlewares.append(count)
    server = await aiohttp_server(app)
    return app, f"http://127.0.0.1:{server.port}"


async def open_hub(browser, base, device):
    # full=0: never ask the brain to change this computer's windows (/api/window-state)
    page = await browser.page(f"{base}/?device={device}&full=0")
    await page.wait_for("S.ready && D && D.up()")
    return page


async def stages(http, base) -> dict[str, str]:
    got = await (await http.get(f"{base}/api/hub-devices")).json()
    return {w["id"]: w["stage"] for d in got["devices"] for w in d["windows"]}


async def settled(pages, http, base, want: str | None = None) -> list[str]:
    """Wait until every page shows a clean start screen or a clean hub (`want`: that one), and the
    brain's list says the same for each; what each shows."""
    shown = [
        await p.wait_for(SETTLED if want is None else f"({SETTLED}) === '{want}'", 20)
        for p in pages
    ]
    shown = [want or s for s in shown]
    for _ in range(40):
        brain_says = await stages(http, base)
        wids = [await p.js("D.window()") for p in pages]
        if [brain_says.get(w) for w in wids] == shown:
            break
        await asyncio.sleep(0.1)
    assert [brain_says.get(w) for w in wids] == shown, (brain_says, shown)
    for p in pages:
        assert not p.errors, p.errors
    return shown


async def test_one_greeting_for_the_room_and_none_at_a_reload(aiohttp_server):
    app, base = await brain(aiohttp_server)
    async with Browser(CHROME) as b, aiohttp.ClientSession() as http:
        desk, newline, pi = [await open_hub(b, base, n) for n in ("desk", "newline", "pi")]
        await settled([desk, newline, pi], http, base, "start")
        await desk.click()  # one press: every screen starts, one new conversation
        await settled([desk, newline, pi], http, base, "hub")
        assert len(app["greets"]) == 1
        opening = await desk.js("S.chat[0].content")
        assert opening and await newline.js("S.chat[0].content") == opening

        # a reload shows the start screen; its press joins the room: no greeting, the same talk
        await newline.reload()
        await newline.wait_for("S.ready && D && D.up()")
        await settled([newline], http, base, "start")
        await newline.click()
        await settled([desk, newline, pi], http, base, "hub")
        assert len(app["greets"]) == 1
        assert await newline.js("S.chat[0].content") == opening
        assert await desk.js("S.chat[0].content") == opening  # not a new conversation

        # a screen opened later joins too
        late = await open_hub(b, base, "late")
        await late.click()
        await settled([late], http, base, "hub")
        assert len(app["greets"]) == 1

        # back to the start screen everywhere (the Command Center): the next start greets again
        await http.post(
            f"{base}/api/hub-devices/idle", json={"windows": list(await stages(http, base))}
        )
        await settled([desk, newline, pi, late], http, base, "start")
        await asyncio.sleep(0.7)  # the press that went back can't start it again at once
        await pi.click()
        await settled([desk, newline, pi, late], http, base, "hub")
        assert len(app["greets"]) == 2


async def test_back_during_the_unlock_is_not_lost(aiohttp_server):
    """Before, Back from the Command Center in the first 1.4 s of a start was dropped: the brain
    said "start screen" while the screen went on to the hub."""
    app, base = await brain(aiohttp_server)
    async with Browser(CHROME) as b, aiohttp.ClientSession() as http:
        pages = [await open_hub(b, base, n) for n in ("desk", "newline", "pi")]
        await pages[0].click()
        await asyncio.sleep(0.5)
        await http.post(
            f"{base}/api/hub-devices/idle", json={"windows": list(await stages(http, base))}
        )
        await asyncio.sleep(3)  # past the unlock and into where the startup would be
        await settled(pages, http, base, "start")


async def test_start_and_back_fast_many_times(aiohttp_server):
    """Start and Back on three screens, fast, at different moments of the startup (the unlock, the
    jump, the checks), by a press and by the Command Center. Each time, every screen ends clean
    and as the brain says; a last start still plays to a clean hub."""
    app, base = await brain(aiohttp_server)
    async with Browser(CHROME) as b, aiohttp.ClientSession() as http:
        pages = [await open_hub(b, base, n) for n in ("desk", "newline", "pi")]
        await settled(pages, http, base, "start")

        async def back():
            await http.post(
                f"{base}/api/hub-devices/idle", json={"windows": list(await stages(http, base))}
            )

        for i, after in enumerate((0.3, 0.9, 1.6, 2.4, 4.0)):
            await asyncio.sleep(0.7)  # the press guard after Back
            await pages[i % 3].click()
            await asyncio.sleep(after)
            await back()
            await asyncio.sleep(0.1)  # Back, then at once Start from the Command Center
            await http.post(f"{base}/api/hub-devices/start", json={})
            await asyncio.sleep(after / 2)
            await back()
        await settled(pages, http, base, "start")
        greets = len(app["greets"])
        assert greets == 5  # one for each press; the Command Center's starts don't greet

        await asyncio.sleep(0.7)
        await pages[1].click()
        await settled(pages, http, base, "hub")
        assert len(app["greets"]) == greets + 1
        for p in pages:  # the title went to its place in the strip once, not twice
            assert await p.js("document.querySelectorAll('#boot-title').length") == 1
            assert await p.js("getComputedStyle(document.querySelector('.brand')).opacity") == "1"
