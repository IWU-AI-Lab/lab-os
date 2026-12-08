"""Issue #515: the hub's Devices window has columns that a drag on the line between two headings
makes wider or narrower. The width stays after a reload, a double click puts the column back,
and the table never gets wider than the window. In a real browser (`headless.py`)."""

import pytest
from headless import launch
from test_hub_server import make_app

# the test's own list, and no list from the brain after it (it has the fake arm only)
DEVICES = """() => { window.realSetLive ||= setLive; setLive = () => {}; realSetLive([
  { id: "a", name: "so101-white", kind: "arm", connected: true, power: "on", what: "SO-101 arm",
    known: true },
  { id: "b", name: "a camera with a name so long that it never fits in its column, not even after"
    + " the drag of this test, on a screen 1280 pixels wide", kind: "camera", connected: false,
    what: "USB camera", known: false, last_seen: "Yesterday 14:02" },
]); }"""

WIDTHS = """() => [...document.querySelectorAll("#mod-slot .detail table.rs thead th")].map(
  (th) => Math.round(th.getBoundingClientRect().width))"""

TABLE_FITS = """() => { const t = document.querySelector("#mod-slot .detail table.rs");
  return t.getBoundingClientRect().width <= t.parentElement.clientWidth + 1; }"""


async def open_devices(page) -> None:
    await page.wait_for_function("() => S.booted", timeout=15_000)
    await page.evaluate(DEVICES)
    await page.evaluate("() => openModule(document.querySelector('.panel.devices'))")
    await page.wait_for_selector("#mod-slot .detail table.rs.fixed", timeout=5_000)
    await page.evaluate(DEVICES)  # a fresh list from the brain draws the window again
    # the window unfolds for 0.7 s; until then a press goes to the hub below it
    unfolded = "() => getComputedStyle(document.querySelector('#module')).clipPath === 'inset(0px)'"
    await page.wait_for_function(unfolded)
    await page.wait_for_timeout(100)


async def line_box(page, i: int):
    return await page.locator(f"#mod-slot .detail .rz[data-i='{i}']").bounding_box()


@pytest.mark.documents
async def test_drag_keep_and_double_click(aiohttp_server):
    server = await aiohttp_server(make_app())
    p, browser = await launch()
    try:
        page = await browser.new_page(viewport={"width": 1280, "height": 720})
        url = f"http://127.0.0.1:{server.port}/?device=test&full=0#skip"
        await page.goto(url)
        await open_devices(page)
        first = await page.evaluate(WIDTHS)
        assert await page.evaluate(TABLE_FITS)

        # drag the line between "Device" and "Connected" 120 px to the right
        box = await line_box(page, 1)
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        await page.mouse.move(x, y)
        assert (
            await page.evaluate("() => getComputedStyle(document.querySelector('.rz')).cursor")
            == "col-resize"
        )
        await page.mouse.down()
        await page.mouse.move(x + 60, y, steps=5)
        await page.evaluate(DEVICES)  # a list update during the drag does not stop it
        await page.mouse.move(x + 120, y, steps=5)
        await page.mouse.up()
        dragged = await page.evaluate(WIDTHS)
        assert abs(dragged[1] - (first[1] + 120)) <= 3
        # the columns to the right give it
        assert all(d <= f for d, f in zip(dragged[2:], first[2:], strict=True))
        assert await page.evaluate(TABLE_FITS)

        # the long name ends in "…" and shows in full on pointing
        name = page.locator("#mod-slot .detail tr[data-dev='b'] td").nth(1)
        assert "1280 pixels wide" in (await name.get_attribute("title") or "")
        assert await name.evaluate("(td) => getComputedStyle(td).textOverflow") == "ellipsis"

        # after a reload, the width stays
        await page.reload()
        await open_devices(page)
        assert abs((await page.evaluate(WIDTHS))[1] - dragged[1]) <= 3

        # a double click on the line puts the column back
        box = await line_box(page, 1)
        await page.mouse.dblclick(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        assert abs((await page.evaluate(WIDTHS))[1] - first[1]) <= 3
        await page.reload()
        await open_devices(page)
        assert abs((await page.evaluate(WIDTHS))[1] - first[1]) <= 3
    finally:
        await browser.close()
        await p.stop()


@pytest.mark.documents
async def test_a_narrow_window_still_fits(aiohttp_server):
    server = await aiohttp_server(make_app())
    p, browser = await launch()
    try:
        page = await browser.new_page(viewport={"width": 1280, "height": 720})
        await page.goto(f"http://127.0.0.1:{server.port}/?device=test&full=0#skip")
        await page.evaluate(
            "() => localStorage.setItem('lab-os.devices.columns',"
            " JSON.stringify({ id: 900, on: 900, use: 900 }))"
        )
        await open_devices(page)
        assert await page.evaluate(TABLE_FITS)
        await page.set_viewport_size({"width": 700, "height": 720})
        await page.wait_for_timeout(300)
        assert await page.evaluate(TABLE_FITS)
    finally:
        await browser.close()
        await p.stop()
