"""The words at STOP in the VR hub's windows (issue #649): "STOP not confirmed: press STOP again"
and "STOP makes the green arm go limp: hold it." are never cut off, with one arm and with two, also
with a long arm name. The window's title does not touch the power button (issue #729).
In a real browser (`headless.py`): the test measures each text as drawn."""

import pytest
from headless import launch
from test_hub_server import VENUE
from test_xr_start import ARGS, SHOW

from lab_os import plugins as robot_plugins
from lab_os.devices import Registry
from lab_os.hub.server import create_brain_app
from lab_os.plugins.base import Program
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.plugins.so101 import training
from lab_os.robots.fake import FakeArm
from lab_os.teleop.arms import Arms
from lab_os.teleop.loop import InputState, TeleopLoop

FAILED = "STOP not confirmed: press STOP again"
WARNING = "STOP makes the green arm go limp: hold it."
LONG = "so101-green-follower-on-the-long-table-by-the-window"
# each text the page draws on a canvas: how far it goes past the canvas's edges (px), its height
# as a part of the canvas's, and where it ends (0 to 1 across the canvas)
MEASURE = """(() => {
  window.drawn = {};
  const fill = CanvasRenderingContext2D.prototype.fillText;
  CanvasRenderingContext2D.prototype.fillText = function (text, x, y, ...max) {
    // the commit stream behind the windows: a commit's title can have any words, also "STOP"
    if (/^git [0-9a-f]+ /.test(text)) return fill.call(this, text, x, y, ...max);
    const m = this.measureText(text), t = this.getTransform(), c = this.canvas;
    const left = t.a * (x - m.actualBoundingBoxLeft) + t.e;
    const right = t.a * (x + m.actualBoundingBoxRight) + t.e;
    const top = t.d * (y - m.actualBoundingBoxAscent) + t.f;
    const bottom = t.d * (y + m.actualBoundingBoxDescent) + t.f;
    window.drawn[text] = { past: Math.max(-left, right - c.width, -top, bottom - c.height),
      part: (bottom - top) / c.height, end: right / c.width };
    return fill.call(this, text, x, y, ...max);
  };
})()"""


class DeafArm(FakeArm):
    """An arm that does not take the stop command."""

    def stop(self):
        raise OSError("no answer")


def loop_of(name, model, inputs, stop_failed):
    arm = (DeafArm if stop_failed else FakeArm)(name=name, model=model)
    arm.connect()
    return TeleopLoop(arm=arm, inputs=inputs)


def stop_app(names, model="so101", stop_failed=True):
    """A brain with these arms (the first one is the right arm), after a STOP."""
    inputs = InputState()
    loop = loop_of(names[0], model, inputs, stop_failed)
    if len(names) > 1:
        arms = Arms(loop, loop_of(names[1], model, inputs, stop_failed))
    else:
        arms = Arms(loop)
    for each in arms:
        each._freeze()
        assert each.stop_failed == stop_failed
    on = robot_plugins.active(Registry(), ["so101", "xarm", "raspbot"])
    robots = {"raspbot": [RaspbotDesk(FakeRaspbot())]}
    return create_brain_app(arms, VENUE, internet=None, plugins=on, robots=robots)


async def open_window(browser, port, module, size=(320, 240)):
    """The VR hub's preview with this module's window open."""
    ctx = await browser.new_context(viewport={"width": size[0], "height": size[1]})
    await ctx.add_init_script(MEASURE)
    page = await ctx.new_page()
    await page.goto(f"http://127.0.0.1:{port}/xr?preview")
    await page.wait_for_function(f"{SHOW}?.phase === 'ignite'", timeout=20_000)
    await page.evaluate(f"{SHOW}.press(__xrNow())")
    await page.evaluate(f"{SHOW}.press(__xrNow())")  # skip to the hub
    await page.wait_for_function(f"{SHOW}.phase === 'hub'", timeout=60_000)
    await next_window(page, module)
    return page


async def next_window(page, module):
    """Closes the open window, if there is one, and opens this module's."""
    await page.evaluate(f"{SHOW}.hub.closeModule(__xrNow()); window.drawn = {{}};")
    await page.evaluate(f"{SHOW}.hub.openModule({module!r}, __xrNow())")


async def whole(page, words):
    """A text with these words was drawn, and no text with them is cut off. Gives those texts."""
    await page.wait_for_function(
        "(w) => Object.keys(drawn).some((t) => t.toLowerCase().includes(w.toLowerCase()))",
        arg=words,
        timeout=20_000,
    )
    drawn = await page.evaluate("drawn")
    mine = {t: d for t, d in drawn.items() if words.lower() in t.lower()}
    assert all(d["past"] <= 0 for d in mine.values()), mine
    return mine


@pytest.mark.documents
@pytest.mark.parametrize(
    "names",
    [["so101-white"], [LONG], ["so101-white", "so101-green"], [LONG, f"{LONG}-2"]],
    ids=["one", "one-long", "two", "two-long"],
)
async def test_stop_not_confirmed_is_whole(aiohttp_server, names):
    """A long name gets smaller, never the red words."""
    server = await aiohttp_server(stop_app(names))
    p, browser = await launch(*ARGS)
    try:
        page = await open_window(browser, server.port, "monitor-so101")
        for module in ("monitor-so101", "monitor", "ai"):
            if module != "monitor-so101":
                await next_window(page, module)
            for text, d in (await whole(page, FAILED)).items():
                assert d["part"] > 0.25, (module, text, d)  # the line's usual size
            await whole(page, names[0])
        await next_window(page, "teleop")
        # two arms: "Right: STOP" and "not confirmed" on two lines, so larger (issue #729)
        for text, d in (await whole(page, "not confirmed")).items():
            assert d["part"] > 0.045, (text, d)
        if len(names) > 1:
            await whole(page, "Left: STOP")
            await whole(page, "Right: STOP")
    finally:
        await browser.close()
        await p.stop()


@pytest.mark.documents
async def test_the_title_does_not_touch_the_power_button(aiohttp_server):
    """Issue #729: "SO-101 MONITOR" went under ⏻. A long title goes on two lines."""
    server = await aiohttp_server(stop_app(["so101-white"], stop_failed=False))
    p, browser = await launch(*ARGS)
    try:
        page = await open_window(browser, server.port, "monitor-so101")
        for module in ("monitor-so101", "monitor-xarm", "monitor", "ai", "cameras"):
            if module != "monitor-so101":
                await next_window(page, module)
            title = await page.evaluate(f"{SHOW}.hub.tab.title")
            await whole(page, title.split()[-1])
            # the tab is drawn again with the real font, then each line of the title is measured
            await page.evaluate("document.fonts.ready")
            await page.evaluate(
                f"(() => {{ const tab = {SHOW}.hub.tab; window.drawn = {{}}; tab.p.key = null;"
                " tab.paint(); window.onTab = window.drawn; })()"
            )
            lines = await page.evaluate("onTab")
            mine = {t: d for t, d in lines.items() if t in title.upper()}
            assert " ".join(mine) == title.upper()
            for text, d in mine.items():
                at = await page.evaluate(f"(u) => {SHOW}.hub.tab.hit(u, 0.5).kind", d["end"] + 0.01)
                assert at == "tab", (module, text, d)  # not on ⏻, and a gap before it
    finally:
        await browser.close()
        await p.stop()


@pytest.mark.documents
async def test_the_green_arm_warning_is_whole(aiohttp_server, monkeypatch):
    """Beside the green arm's STOP (issue #750), not beside the Raspbot's."""
    monkeypatch.setattr(training, "programs", lambda app: [Program("so101-green", True, WARNING)])
    server = await aiohttp_server(stop_app(["so101-green"], stop_failed=False))
    p, browser = await launch(*ARGS)
    try:
        page = await open_window(browser, server.port, "monitor-so101")
        await whole(page, WARNING)
        for module in ("teleop", "ai"):  # Stop AI ends the trained policy too
            await next_window(page, module)
            await whole(page, WARNING)
        await next_window(page, "raspbot")
        await page.wait_for_timeout(1500)
        assert WARNING not in await page.evaluate("Object.keys(drawn)")
    finally:
        await browser.close()
        await p.stop()
