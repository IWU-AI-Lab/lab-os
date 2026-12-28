"""The VR hub follows the venue without a reload, and says when the page needs one (issue #815).

The logic (xr/reload.js) runs with node. The rest runs in a real browser (`headless.py`), in the VR
hub's "Preview on this screen". A new `start_id` in the brain is what a page sees of a restart that
passed between two of its reads."""

import json
import shutil
import subprocess

import pytest
from headless import launch
from test_hub_server import SRC, make_app
from test_venues import new_venue, use
from test_xr_start import ARGS, SHOW, vr_on_hub
from test_xr_stop_line import MEASURE

from lab_os import venues
from lab_os.hub.server import BRAIN

STARTED = "lab-os started again and may be newer. Reload when you are ready, then enter again."
LOOK = "This venue has another look. Reload when you are ready, then enter again."
PINK = 'theme: {colors: {primary: "#ff5ad2"}, hub: {modules: [cameras, monitor]}}\n'
TWO_BUTTONS = "theme: {hub: {modules: [cameras, monitor]}}\n"
TWO = ["cameras", "monitor"]  # then the plug-ins' windows, which are always buttons in VR
HUB = f"{SHOW}.hub"
BUTTONS = f"{HUB}.buttons.map((b) => b.id)"
FIRST = f"{BUTTONS}.slice(0, 2)"
SHOWS = f"({HUB}.reload.group.visible && {HUB}.group.visible)"
NAME_60 = "The Large Reading Room on the Second Floor of Ames Library W"


# ---------- the logic ----------


def logic(steps: str):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node isn't installed")
    url = (SRC / "hub/web/xr/reload.js").as_uri()
    script = (
        f"import({json.dumps(url)}).then(({{ LoadedPage, sameLook }}) => {{\n"
        "const out = [], look = { colors: { a: 1, b: 2 }, clock: '24h', hub: { modules: [] } };\n"
        "const page = new LoadedPage(look);\n"
        f"{steps}\nconsole.log(JSON.stringify(out)); }});"
    )
    done = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def test_another_brain_shows_the_message_until_the_reload():
    assert logic("""
      page.heard({ start_id: "a", venue: null }); out.push(page.message);
      page.heard({ start_id: "a", venue: null }); out.push(page.message);
      page.heard({ start_id: "b", venue: null }); out.push(page.message);
      page.heard({ start_id: "b", venue: null }); out.push(page.message);
    """) == ["", "", STARTED, STARTED]


def test_another_look_shows_the_message_and_a_switch_back_takes_it_away():
    assert logic("""
      const at = (venue, theme) => { const st = { start_id: "a", venue }; page.heard(st);
        out.push(page.otherVenue(st)); if (page.otherVenue(st)) page.tookVenue(st, theme);
        out.push(page.message); };
      at(null); at("Hall", { ...look, clock: "12h" }); at("Hall"); at(null, look);
    """) == [False, "", True, LOOK, False, LOOK, True, ""]


def test_both_show_only_the_first_message():
    assert logic("""
      page.heard({ start_id: "a", venue: null });
      page.heard({ start_id: "b", venue: "Hall" });
      page.tookVenue({ venue: "Hall" }, { ...look, clock: "12h" }); out.push(page.message);
    """) == [STARTED]


def test_the_look_is_only_what_the_page_reads_at_its_load():
    out = logic("""
      out.push(sameLook(look, { hub: { modules: ["ai"] }, clock: "24h", colors: { b: 2, a: 1 } }));
      for (const key of ["colors", "font", "clock", "quality", "startup", "assistant"])
        out.push(sameLook(look, { ...look, [key]: { other: 1 } }));
    """)
    assert out == [True] + [False] * 6


async def test_each_start_of_the_brain_has_its_own_id(aiohttp_client):
    one, two = await aiohttp_client(make_app()), await aiohttp_client(make_app())
    ids = [(await (await c.get("/api/status")).json())["start_id"] for c in (one, one, two)]
    assert ids[0] and ids[0] == ids[1] != ids[2]


# ---------- in the browser ----------


@pytest.fixture
async def vr(aiohttp_server):
    """The VR hub's page before anyone enters, and its brain."""
    app = make_app()
    server = await aiohttp_server(app)
    p, browser = await launch(*ARGS)
    ctx = await browser.new_context(viewport={"width": 320, "height": 240})
    await ctx.add_init_script(MEASURE)
    page = await ctx.new_page()
    page.app, page.base = app, f"http://127.0.0.1:{server.port}"
    yield page
    await browser.close()
    await p.stop()


async def preview(page):
    await page.goto(f"{page.base}/xr?preview")
    await started(page)


async def started(page):
    await page.wait_for_function(
        f"{SHOW}?.phase === 'ignite' && !!{HUB}.facts.status", timeout=20_000
    )


async def to_hub(page):
    await page.evaluate(f"{SHOW}.press(__xrNow())")
    await page.evaluate(f"{SHOW}.press(__xrNow())")  # skips the startup
    await vr_on_hub(page)


async def switch(page, vid: str):
    res = await page.request.post(f"{page.base}/api/venues/use", data={"id": vid})
    assert res.ok, await res.text()


async def until(page, what: str):
    await page.wait_for_function(what, timeout=20_000)


async def says(page, text: str):
    """The message is there with these words ("": it is not there)."""
    await until(
        page, f"{HUB}.reloadText === {json.dumps(text)} && {SHOWS} === {str(bool(text)).lower()}"
    )


def restart(page):
    page.app[BRAIN].start_id = "another-start"


async def test_the_name_and_the_buttons_follow_the_venue(vr):
    """Another venue with the same look: its name and its buttons, and no message."""
    vid = new_venue("Doe Hall Atrium", TWO_BUTTONS)
    await preview(vr)
    before = await vr.evaluate(BUTTONS)
    title = await vr.evaluate(f"{SHOW}.placeName")
    assert before[:2] != TWO and await vr.evaluate(f"{SHOW}.ign.place") == title
    await switch(vr, vid)
    await until(vr, f"{SHOW}.ign.place === {json.dumps(f'{title}, Doe Hall Atrium')}")
    await to_hub(vr)
    await until(vr, "'Doe Hall Atrium' in drawn")  # the Status Strip
    await until(vr, f"{FIRST}.join() === {','.join(TWO)!r}")
    await says(vr, "")
    venues.rename(vid, "Doe Hall")
    await until(vr, "'Doe Hall' in drawn")
    await says(vr, "")
    await switch(vr, "")
    await until(vr, f"{BUTTONS}.length === {len(before)}")
    assert await vr.evaluate(BUTTONS) == before
    assert await vr.evaluate(f"{SHOW}.ign.place") == title


async def test_a_name_of_60_letters_is_cut_in_the_strip(vr):
    assert len(NAME_60) == 60
    use(new_venue(NAME_60))
    await preview(vr)
    await until(vr, f"Object.keys(drawn).some((t) => t.endsWith({json.dumps(', ' + NAME_60)}))")
    await to_hub(vr)
    # Stop All's words are at the left of the strip: the name is shorter while they are there
    cut = "Object.keys(drawn).filter((t) => t.startsWith('The L') && t.endsWith('…'))"
    await until(vr, f"{cut}.length > 0")
    normal = await vr.evaluate(f"{cut}[0]")
    await vr.evaluate("import('/web/stops.js').then((m) => m.pressStop([m.ALL]))")
    await until(vr, f"{cut}.some((t) => t.length < {len(normal)})")
    drawn = await vr.evaluate("drawn")
    mine = {t: d for t, d in drawn.items() if NAME_60[:5] in t}
    assert all(d["past"] <= 0 for d in mine.values()), mine


async def test_an_open_window_stays_and_the_buttons_change_after_it(vr):
    vid = new_venue("Doe Hall Atrium", PINK)
    await preview(vr)
    await to_hub(vr)
    before = await vr.evaluate(BUTTONS)
    for show, close in (
        ("openSettings(__xrNow())", "closeSettings(__xrNow())"),
        (f"openDetails({HUB}.callouts.commits, __xrNow())", "closeDetails(__xrNow())"),
        ("openModule('monitor', __xrNow())", "closeModule(__xrNow())"),
    ):
        await vr.evaluate(f"{HUB}.{show}")
        shown = await vr.evaluate(f"{HUB}.showing")
        await switch(vr, vid)
        await until(vr, f"{HUB}.reloadText === {json.dumps(LOOK)} && !!{HUB}.nextModules")
        assert await vr.evaluate(f"{HUB}.showing") == shown
        assert await vr.evaluate(BUTTONS) == before
        assert not await vr.evaluate(SHOWS)
        await vr.evaluate(f"{HUB}.{close}")
        await says(vr, LOOK)
        assert await vr.evaluate(FIRST) == TWO
        await switch(vr, "")  # the look that the page has: the message goes away
        await says(vr, "")
        assert await vr.evaluate(BUTTONS) == before


async def test_a_restart_between_two_reads(vr):
    vid = new_venue("Doe Hall Atrium", PINK)
    await preview(vr)
    await to_hub(vr)
    await switch(vr, vid)
    await says(vr, LOOK)
    restart(vr)
    await says(vr, STARTED)  # both: only this one
    assert not await vr.evaluate(f"!!{SHOW}.off")
    await vr.evaluate(f"{SHOW}.toIgnite()")
    await until(vr, f"!{SHOWS}")  # not on the start screen
    await to_hub(vr)
    await says(vr, STARTED)


async def test_a_restart_and_another_look_before_a_person_enters(vr):
    """A headset that slept during an update: the page heard the first brain, with nobody in VR."""
    async with vr.expect_response("**/api/status") as first:
        await vr.goto(f"{vr.base}/xr")
    await (await first.value).finished()
    await vr.wait_for_timeout(500)
    await switch(vr, new_venue("Doe Hall Atrium", PINK))
    await vr.click("#vr")  # on a computer: Preview on this screen
    await started(vr)
    await to_hub(vr)
    await says(vr, LOOK)
    await vr.reload()
    await vr.wait_for_timeout(1500)
    restart(vr)
    await vr.click("#vr")
    await started(vr)
    await to_hub(vr)
    await says(vr, STARTED)


async def test_where_the_message_shows_and_what_can_be_pressed(vr):
    await preview(vr)
    await to_hub(vr)
    restart(vr)
    await says(vr, STARTED)
    # one look with no frame between: what the page draws next cannot change it
    out = await vr.evaluate(f"""() => {{
      const h = {HUB}, now = __xrNow(), button = h.reload.button.mesh;
      const hit = {{ obj: button, what: {{ kind: "reload" }} }};
      const look = () => {{ h.step(0.016, now, []);
        return [h.reload.group.visible, h.targets().includes(button), h.press(hit, now)]; }};
      const out = {{ hub: look() }};
      out.planes = h.targets().filter((t) => t.parent === h.reload.group).length;
      h.question.group.visible = true; out.question = look(); h.question.group.visible = false;
      h.lock = {{ mode: "visitor", id: "xr", title: "VR Hub" }}; out.lock = look(); h.lock = null;
      out.after = look();
      return out; }}""")
    assert out["hub"] == [True, True, "reload"] and out["planes"] == 1  # only the button
    assert out["question"] == [True, False, None]  # behind the question: not pressed through it
    assert out["lock"] == [False, False, None]
    assert out["after"] == [True, True, "reload"]
    # Reload loads the page again, and the message is gone
    await vr.evaluate("window.before = true")
    await vr.evaluate(
        f"{SHOW}.press({SHOW}.hubAt + 1000,"
        f" {{ obj: {HUB}.reload.button.mesh, what: {{ kind: 'reload' }} }})"
    )
    await vr.wait_for_function("!window.before", timeout=20_000)
    await started(vr)
    await to_hub(vr)
    await vr.wait_for_timeout(2000)  # longer than one read
    await says(vr, "")


async def test_only_the_card_when_lab_os_is_off(vr):
    await preview(vr)
    await to_hub(vr)
    restart(vr)
    await says(vr, STARTED)
    await vr.evaluate(f"{SHOW}.turnOff({{ restart: true }})")
    assert await vr.evaluate(f"!!{SHOW}.off && !{SHOW}.stage.visible")
