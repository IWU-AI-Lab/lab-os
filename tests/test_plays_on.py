"""The Command Center's speaker button and its "Plays on" list (issue #457), in a real browser
(headless Chromium): a switch for each device, the choice saved, the icon changed. The browser:
`headless.py`."""

import os

import pytest
from headless import launch
from test_voice import key, voice_app  # noqa: F401 (key: the fixture, used below)

SHOT = os.environ.get("LAB_OS_SHOT_DIR")  # set it to keep screenshots (a person looks at them)


@pytest.mark.documents
@pytest.mark.usefixtures("key")
async def test_the_speaker_button_chooses_where_the_sounds_play(aiohttp_server, tmp_path):
    from lab_os.hub.server import HUB_DEVICES

    app, _, _ = await voice_app(aiohttp_server, tmp_path)
    server = await aiohttp_server(app)
    p, browser = await launch()
    try:
        ctx = await browser.new_context(viewport={"width": 1400, "height": 860})
        for name in ("phone", "projector", "pi03"):
            page = await ctx.new_page()
            await page.goto(f"http://127.0.0.1:{server.port}/?device={name}&full=0")
            await page.wait_for_function("S.ready && !!D", timeout=20_000)
        cc = await ctx.new_page()
        await cc.goto(f"http://127.0.0.1:{server.port}/command-center")
        row = '#devices .row[data-key="d:phone"]'
        await cc.wait_for_selector(f"{row} .snd.out", timeout=20_000)
        assert await cc.locator("#devices .snd.m, #devices .snd.s, #devices .snd.c").count() == 0
        await cc.click(f"{row} .snd.out")
        menu = cc.locator(".menu.plays")
        await menu.wait_for()
        assert await menu.locator(".btn.perm").count() == 3
        assert await menu.locator(".btn.perm.on").count() == 1  # itself, by default
        await menu.locator(".btn.perm", has_text="projector").click()
        await cc.wait_for_function(
            "document.querySelectorAll('.menu.plays .btn.perm.on').length === 2"
        )
        await menu.locator(".btn.perm", has_text="phone").click()
        await cc.wait_for_function(
            "document.querySelectorAll('.menu.plays .btn.perm.on').length === 1"
        )
        assert app[HUB_DEVICES].settings.get("phone")["plays_on"] == ["projector"]
        if SHOT:
            await cc.screenshot(path=os.path.join(SHOT, "plays-on.png"))
        await cc.mouse.click(5, 5)  # closes the list
        await cc.wait_for_selector(f"{row} .snd.out.out")  # the speaker with an arrow
        await cc.click('#devices .row[data-key="d:pi03"] .snd.out')
        await menu.locator(".btn.perm", has_text="pi03").click()
        await cc.wait_for_selector('#devices .row[data-key="d:pi03"] .snd.out.none')  # nowhere
        assert app[HUB_DEVICES].settings.get("pi03")["plays_on"] == []
        if SHOT:
            await cc.screenshot(path=os.path.join(SHOT, "plays-on-2.png"))
    finally:
        await browser.close()
        await p.stop()
