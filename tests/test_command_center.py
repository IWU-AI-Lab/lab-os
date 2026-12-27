"""The Command Center (quick job 134, docs/design/command-center.md): its page, the workspace's
layout (only the picture) and the teleop permission (which devices may drive a real arm)."""

import asyncio
import re

import yaml
from test_hub_devices import page, settle  # same folder (pytest puts it on the path)
from test_hub_server import SRC, make_app

from lab_os import config, plugins
from lab_os.activity import ACTIVITY, Activity
from lab_os.hub import command_center, hub_devices
from lab_os.hub.command_center import LayoutStore, clean_layout
from lab_os.hub.live_devices import LiveDevices, SeenStore
from lab_os.teleop.server import DRIVE_FROM


def test_layout_keeps_only_what_it_may(tmp_path):
    raw = {
        "places": {
            "d:desk": [10, 20.04],
            "s:desk#2": ["x", 1],
            "bad key!": [1, 2],
            "l:a": [1e9, 0],
        },
        "hidden": ["l:usb:1a86", "no spaces allowed"],
        "groups": {"s:quest#1": "l:quest-a", "s:x#1": "not ok!"},
        "other": 1,
    }
    got = clean_layout(raw)
    assert got == {
        "places": {"d:desk": [10.0, 20.0], "l:a": [100000.0, 0.0]},
        "hidden": ["l:usb:1a86"],
        "groups": {"s:quest#1": "l:quest-a"},
    }
    store = LayoutStore(lambda: tmp_path / "local" / "command-center.yaml")
    assert store.read() == {"places": {}, "hidden": [], "groups": {}}
    store.write(raw)
    assert store.read() == got
    (tmp_path / "local" / "command-center.yaml").write_text("places: [broken")
    assert store.read()["places"] == {}  # a broken file: an empty workspace, no error


async def test_page_and_layout(aiohttp_client):
    client = await aiohttp_client(make_app())
    html = await (await client.get("/command-center")).text()
    for part in ("ws", "devices", "pages", "insp"):  # quick job 148: Pages and the inspector
        assert f'id="{part}"' in html
    assert (await client.get("/hub/command-center.js")).status == 200
    hub = await (await client.get("/api/hub")).json()
    assert "/command-center" in {p["path"] for p in hub["pages"]}  # All Pages
    assert {"id": "command", "title": "Command Center", "page": "/command-center"} in hub["views"]
    state = await (await client.get("/api/command-center")).json()
    assert state["layout"] == {"places": {}, "hidden": [], "groups": {}}
    assert state["drive_from"] == {}  # make_app gives no --drive-from
    lay = {"places": {"d:desk": [5, 6]}, "hidden": ["s:desk#1"], "groups": {}}
    r = await (await client.post("/api/command-center/layout", json=lay)).json()
    assert r["ok"] and r["layout"]["places"] == {"d:desk": [5.0, 6.0]}
    kept = yaml.safe_load((config.local_dir() / "command-center.yaml").read_text())
    assert kept["hidden"] == ["s:desk#1"]


async def test_only_on_the_brains_computer(aiohttp_client, monkeypatch):
    """Another screen can't open the page, see the layout or give itself the right to drive."""
    import lab_os.hub.server as server

    client = await aiohttp_client(make_app())
    monkeypatch.setattr(command_center, "on_this_computer", lambda request: False)
    monkeypatch.setattr(server, "on_this_computer", lambda request: False)
    resp = await client.get("/command-center")
    assert resp.status == 403 and "only on the brain's own computer" in await resp.text()
    assert (await client.get("/api/command-center")).status == 403
    drive = {"addresses": ["192.168.8.50"], "allowed": True}
    assert (await client.post("/api/command-center/drive", json=drive)).status == 403
    assert (await client.post("/api/command-center/layout", json={})).status == 403
    assert (await client.get("/api/command-center/activity")).status == 403


async def test_teleop_permission(aiohttp_client):
    """Allow driving: the brain's set at once, and local/place.yaml for the next start; stop
    driving takes it out of both. place.yaml's other entries stay."""
    app = make_app()
    client = await aiohttp_client(app)
    listed = list(config.load_place().drive_from)
    r = await (
        await client.post(
            "/api/command-center/drive", json={"addresses": ["192.168.8.50"], "allowed": True}
        )
    ).json()
    assert r["ok"] and "192.168.8.50" in r["drive_from"] and "192.168.8.50" in app[DRIVE_FROM]
    assert list(config.load_place().drive_from) == [*listed, "192.168.8.50"]
    assert "drive_from" in (config.local_dir() / "place.yaml").read_text()
    r = await (
        await client.post(
            "/api/command-center/drive", json={"addresses": ["192.168.8.50"], "allowed": False}
        )
    ).json()
    assert r["ok"] and "192.168.8.50" not in app[DRIVE_FROM]
    assert list(config.load_place().drive_from) == listed
    bad = {"addresses": ["not an address; rm"], "allowed": True}
    assert (await client.post("/api/command-center/drive", json=bad)).status == 400


async def test_screens_carry_their_size(aiohttp_client):
    """Each screen's resolution and whether it is the brain's own computer, for the previews."""
    client = await aiohttp_client(make_app())
    screen = {"left": 0, "top": 0, "width": 1600, "height": 900, "ratio": 1.25}
    ws, _ = await page(client, "newline", screen=screen)
    got = (await (await client.get("/api/hub-devices")).json())["devices"]
    newline = next(d for d in got if d["name"] == "newline")
    assert newline["here"] is True  # the test client is on this computer
    assert newline["windows"][0]["screen"]["width"] == 1600
    assert newline["windows"][0]["screen"]["ratio"] == 1.25
    await ws.close()


async def test_the_listing_carries_each_devices_settings(aiohttp_client):
    """Issue #445: the Command Center's Settings show at once, from the list it polls."""
    client = await aiohttp_client(make_app())
    ws, _ = await page(client, "newline")
    assert (await client.post("/api/hub-devices/newline/settings", json={"quality": "minimal"})).ok
    got = (await (await client.get("/api/hub-devices")).json())["devices"]
    newline = next(d for d in got if d["name"] == "newline")
    assert newline["settings"]["quality"] == "minimal"
    await ws.close()


def test_the_page_keeps_its_rules():
    """Highlight never opens the focus modal; real and workspace-only actions look different."""
    js = (SRC / "hub" / "web" / "command-center.js").read_text()
    assert "function pick(key, add)" in js and "function focus(key, keep = false)" in js
    assert 'classList.contains("foc")) focus(node)' in js  # focus only from its own mark
    assert 'b.className = `btn small${a.real ? "" : " virtual"}`' in js
    assert "/api/hub-devices/open" in js and "/api/hub-devices/close" in js
    assert "/api/hub-devices/start" in js and "#start-all" in js  # quick job 139
    assert 'data-k="display_name"' in js
    # quick job 148: one drag carrier for every kind of pointer; a drop opens the page there
    assert "const carry = {" in js and "start(view, x, y)" in js and "drop(x, y)" in js
    assert "function openPageOn(view, key)" in js and "function renderInspector(" in js
    # issues #445, #531: May drive and May start, each one switch; the settings come with the list
    assert '{ kind: "drive", perm: true' in js and "DRIVE_WORDS" not in js
    assert "Allow driving" not in js
    assert "/settings`)).settings" not in js  # no request of its own for each device's settings


def test_a_page_opens_at_once_and_follows_other_devices():
    """Quick job 167: a choice in a page list, or a press on a page tile while a screen is
    highlighted, opens the page at once (no Open button); the lists, the tiles and the focus window
    follow a change that another device makes; All to the Start Screen keeps the robot pages;
    the sound buttons are in the inspector and the focus window, which is a grid."""
    js = (SRC / "hub" / "web" / "command-center.js").read_text()
    html = (SRC / "hub" / "web" / "command-center.html").read_text()
    assert "if (sel.value) { a.run(sel.value); after(); }" in js
    assert 'label: one ? "Open"' not in js and not re.search(r"S\.page\b", js)
    assert "function choosePage(id) {\n  const targets = selectedScreens(" in js
    assert "syncPageSelects();" in js and "refreshFocus();" in js and "markTiles();" in js
    # the pages that stay open: the shared ones and each plug-in's `keep_open` (issue #477)
    groups = (SRC / "hub" / "web" / "page-groups.js").read_text()
    shared = 'export const KEEP_OPEN = new Set(["teleop", "webcam", "ai", "command", ...PLUGIN'
    assert shared in groups
    assert "import { KEEP_OPEN, PAGE_GROUPS, VIEW_ICON }" in js
    keep = {pg.id for p in plugins.active() for pg in p.all_pages() if pg.keep_open}
    assert keep == {"raspbot", "training"}
    assert 'id="all-idle"' in html and "All to the Start Screen" in html  # quick job 168
    assert '"/api/hub-devices/idle"' in js
    assert "part(s ? `${sw} (${esc(sd.title)})` : sw, soundBlock(sd))" in js  # job 174: + mic
    assert '<h3>${hasSound(d) ? "Microphone and Sound" : "Microphone"}</h3>${soundBlock(d)}' in js
    assert ".fgrid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));" in html
    assert 'class="fscreens"' in js and "<h3>Modules</h3>" in js


# ---------- quick job 149: the activity list, the devices that are off ----------
def test_activity_keeps_the_newest_first():
    t = [100.0]
    act = Activity(clock=lambda: t[0], size=3)
    for word in ("a", "b", "c", "d"):
        t[0] += 1
        act.add(f"pi7  {word}\n", "page")
    assert [e["text"] for e in act.recent()] == [
        "pi7 d",
        "pi7 c",
        "pi7 b",
    ]  # names stay as they are
    assert act.recent()[0] == {"t": 104.0, "text": "pi7 d", "kind": "page"}
    act.add("   ")
    assert len(act.recent()) == 3  # an empty line is not an event


def test_devices_that_come_and_go_are_noted(tmp_path):
    act = Activity()
    live = LiveDevices(SeenStore(lambda: tmp_path / "seen.yaml"), activity=act)
    arm = {"id": "so101-white", "name": "so101-white", "kind": "arm"}
    screen = {"id": "screen:desk", "name": "desk", "kind": "screen"}
    live.update([arm, screen])
    live.update([screen])
    assert [e["text"] for e in act.recent()] == [
        "so101-white disconnected",
        "so101-white connected",
    ]
    off = next(d for d in live.listing() if d["id"] == "so101-white")
    assert off["connected"] is False and off["last_seen"]  # the Command Center's dim card


async def test_screens_opening_pages_are_noted(aiohttp_client, monkeypatch):
    """A page that wakes reports nothing for a moment: no "went back to the hub" for that."""
    monkeypatch.setattr(hub_devices, "BACK_QUIET_S", 0.05)
    app = make_app()
    client = await aiohttp_client(app)
    texts = lambda: [e["text"] for e in app[ACTIVITY].recent()]  # noqa: E731
    ws, _ = await page(client, "pi7")
    assert texts() == ["pi7 opened the hub"]
    await ws.send_json({"type": "state", "showing": None})  # waking: nothing yet
    await ws.send_json({"type": "state", "showing": "teleop", "from": "desk"})
    await settle(client)
    await asyncio.sleep(0.1)
    assert texts()[0] == "pi7 opened Arm Control (from desk)" and len(texts()) == 2
    await ws.send_json({"type": "state", "showing": None})
    await settle(client)
    await asyncio.sleep(0.1)
    assert texts()[0] == "pi7 went back to the hub"
    await ws.close()
    await settle(client)
    assert texts()[0] == "pi7 closed the hub"
    got = await (await client.get("/api/command-center/activity")).json()
    assert got["events"][0]["text"] == "pi7 closed the hub"


async def test_stop_is_noted(aiohttp_client):
    app = make_app()
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws?role=monitor")
    await ws.send_json({"type": "stop"})
    for _ in range(50):
        if app[ACTIVITY].recent():
            break
        await asyncio.sleep(0.01)
    assert app[ACTIVITY].recent()[0]["text"].startswith("Stop All pressed")
    assert app[ACTIVITY].recent()[0]["kind"] == "stop"
    await ws.close()


# ---------- quick job 140: the way in on the brain's hub, and the opening ----------
async def test_the_way_in_is_on_the_brains_hub_only(aiohttp_client, monkeypatch):
    import lab_os.hub.server as server

    client = await aiohttp_client(make_app())
    assert (await (await client.get("/api/hub")).json())["here"] is True
    monkeypatch.setattr(server, "on_this_computer", lambda request: False)
    assert (await (await client.get("/api/hub")).json())["here"] is False
    hub = (SRC / "hub" / "web" / "design.html").read_text()
    assert 'id="cc-launch"' in hub and 'data-module="command"' in hub
    assert '$("#cc-launch").hidden = !(hub?.here && S.page.command)' in hub  # not on other screens
    assert 'id === "command" ? $("#cc-launch")' in hub  # it unfolds from there, also by voice


async def test_there_is_no_opening(aiohttp_client):
    """Quick job 164: the builder removed the opening (it was clunky); it is in docs/archive/."""
    client = await aiohttp_client(make_app())
    assert (await client.get("/hub/command-center-intro.js")).status == 404
    js = (SRC / "hub" / "web" / "command-center.js").read_text()
    html = await (await client.get("/command-center")).text()
    assert "playIntro" not in js and "#intro" not in html and 'class="page wait"' not in html
    hub = (SRC / "hub" / "web" / "design.html").read_text()
    assert "lab-os-sfx" not in hub  # its sounds came through the hub


def test_the_cards_and_the_panels():
    """Quick job 169: the names on a card, "Screen 1" under a preview, no off devices, the search
    above the devices, the lines that resize the panels, and one size for Select multiple."""
    js = (SRC / "hub" / "web" / "command-center.js").read_text()
    html = (SRC / "hub" / "web" / "command-center.html").read_text()
    assert "<b>Screen ${s.n}</b>" in js and 'class="nm"' in js
    assert "gone: true" not in js  # a device that is off is not shown
    assert html.index('id="search"') < html.index('id="devices"') < html.index('id="ws"')
    assert all(f'data-size="{k}"' in html for k in ("lw", "rw", "ah", "ph"))
    # issue #456: the workspace takes all the room; one text size
    assert "minmax(0, 1fr) 1rem var(--rw" in html and "html { font-size: 16px; }" in html
    assert html.count('<span class="sizer" aria-hidden="true">Selecting multiple</span>') == 2
    hub = (SRC / "hub" / "web" / "design.html").read_text()
    assert 'id="f-muted"' in hub and '$("#f-muted").hidden = mine.sound !== false;' in hub
    # issue #631: the tooltip names what turns the sound on now
    assert "The Command Center's speaker button, or ⚙ → This Device, turns it on again." in hub


def test_each_device_has_a_microphone_button():
    """Quick job 174: a microphone on each card and each row, beside the speaker (the Quest too);
    the hub's top strip says "Mic off"; the hub page closes its microphone while it is off."""
    js = (SRC / "hub" / "web" / "command-center.js").read_text()
    hub = (SRC / "hub" / "web" / "design.html").read_text()
    icons = (SRC / "web" / "design" / "icons.svg").read_text()
    assert 'data-snd="mic"' in js and '{ mic: h.mic === false ? "" : false }' in js
    assert 'const hasMic = (d) => d.kind === "hub" && !d.gone;' in js
    assert 'id="i-mic"' in icons and 'id="i-mic-off"' in icons
    assert "<span>Mic off</span>" in hub and '$("#f-mic-off").hidden = mine.mic !== false;' in hub
    assert "screenPrefs().mic !== false && S.booted" in hub


def test_each_device_chooses_where_its_sounds_play():
    """Issue #457: M, S and C are gone. The speaker button opens the "Plays on" list (one switch
    for each device); its icon shows the choice with no words; no microphone: struck through, no
    press, a tooltip that says why."""
    js = (SRC / "hub" / "web" / "command-center.js").read_text()
    icons = (SRC / "web" / "design" / "icons.svg").read_text()
    assert 'data-snd="out"' in js and 'data-snd="m"' not in js and 'data-snd="s"' not in js
    assert "function openPlaysOn(key, btn)" in js and 'plays_on: own ? "" : next' in js
    assert 'id="i-speaker-off"' in icons and 'id="i-speaker-out"' in icons
    assert "`No microphone: ${none}`" in js and "aria-disabled" in js


def test_the_hand_comes_before_a_long_name():
    """Issue #514: in the Devices list, the "May drive" hand is before the name, so the "…" of a
    long name cannot hide it; the list has no column headings (issue #506 was undone)."""
    js = (SRC / "hub" / "web" / "command-center.js").read_text()
    html = (SRC / "hub" / "web" / "command-center.html").read_text()
    assert '<b class="dn" title="${esc(d.title)}">${drive}${lockMark(d)}<span class="nm">' in js
    assert ".row b.dn .drv { flex: none;" in html
    assert "text-overflow: ellipsis" in html.split(".row b.dn .nm {")[1].split("}")[0]
    assert "issue #506" not in html and "issue #506" not in js


def test_a_module_opens_in_a_new_window_with_the_pop_out_icon():
    """Issue #516: "Own window" is a pop-out icon with no word (a square with an arrow out of its
    top-right corner), with a tooltip and a label for screen readers. Open LeLab has it too."""
    html = (SRC / "hub" / "web" / "command-center.html").read_text()
    training = (SRC / "plugins" / "so101" / "web" / "training.html").read_text()
    icons = (SRC / "web" / "design" / "icons.svg").read_text()
    assert '<symbol id="i-popout"' in icons
    assert "Own window" not in html
    own = html.split('id="module-own"')[1].split("</button>")[0]
    assert 'aria-label="Open in a new window"' in own and 'title="Open in a new window"' in own
    assert "icons.svg#i-popout" in own and own.endswith("</svg>")
    lelab = training.split('id="open"')[1].split("</a>")[0]
    assert "icons.svg#i-popout" in lelab


async def test_start_permission(aiohttp_client, monkeypatch):
    """Issue #531: a device with "May start" off does not start lab-os from its own start screen;
    the brain refuses its start message. Start All still starts it, and it still follows a start
    from another device. Kept in local/place.yaml; the device's pages hear a change at once."""
    from test_hub_devices import next_of

    app = make_app()
    client = await aiohttp_client(app)
    hub = app[hub_devices.HUB_DEVICES]
    # every page of the test comes from 127.0.0.1: as if from another computer
    monkeypatch.setattr(hub_devices, "on_this_computer", lambda request: False)
    newline, welcome = await page(client, "newline", stage="start")
    assert welcome["may_start"] is True  # the default: every device may
    r = await (
        await client.post(
            "/api/command-center/start", json={"addresses": ["127.0.0.1"], "allowed": False}
        )
    ).json()
    assert r == {"ok": True, "start_off": ["127.0.0.1"]} and hub.start_off == {"127.0.0.1"}
    assert list(config.load_place().start_off) == ["127.0.0.1"]
    assert "start_off" in (config.local_dir() / "place.yaml").read_text()
    assert await next_of(newline, "may_start") == {"type": "may_start", "on": False}
    state = await (await client.get("/api/command-center")).json()
    assert state["start_off"] == ["127.0.0.1"]
    desk, welcome = await page(client, "desk", stage="start")
    assert welcome["may_start"] is False
    # a page that gets around its own check: the brain refuses, and no other screen starts
    await newline.send_json({"type": "start", "how": "tap"})
    assert await next_of(newline, "may_start") == {"type": "may_start", "on": False}
    listed = (await (await client.get("/api/hub-devices")).json())["devices"]
    assert {w["stage"] for d in listed for w in d["windows"]} == {"start"}
    # Start All always works
    r = await (await client.post("/api/hub-devices/start", json={})).json()
    assert r["started"] == 2
    assert (await next_of(desk, "start"))["from"] == "the Command Center"
    # on again: at once, and out of local/place.yaml
    r = await (
        await client.post(
            "/api/command-center/start", json={"addresses": ["127.0.0.1"], "allowed": True}
        )
    ).json()
    assert r["start_off"] == [] and not hub.start_off
    assert list(config.load_place().start_off) == []
    assert await next_of(newline, "may_start") == {"type": "may_start", "on": True}
    bad = {"addresses": ["not an address; rm"], "allowed": False}
    assert (await client.post("/api/command-center/start", json=bad)).status == 400
    for ws in (newline, desk):
        await ws.close()


async def test_start_permission_only_on_the_brains_computer(aiohttp_client, monkeypatch):
    client = await aiohttp_client(make_app())
    monkeypatch.setattr(command_center, "on_this_computer", lambda request: False)
    off = {"addresses": ["192.168.8.50"], "allowed": False}
    assert (await client.post("/api/command-center/start", json=off)).status == 403


def test_the_brains_computer_always_may_start():
    w = hub_devices.Window("w-test", "desk", None, "127.0.0.1", here=True)
    other = hub_devices.Window("w-other", "newline", None, "192.168.8.50")
    devices = hub_devices.HubDevices(dict, start_off={"127.0.0.1", "192.168.8.50"})
    assert devices.may_start(w) and not devices.may_start(other)


def test_may_drive_has_a_switch_for_each_robot_and_may_start_is_an_icon():
    """Issue #777: May Drive has a switch for All Robots and for each robot, with its name. Issue
    #531: May start (a key) is an icon and an on/off switch with no words; the tooltip and the
    screen reader label say what it is. The mark
    in the Devices list and on the cards is the game controller. The start screen says where to
    start when this device may not."""
    js = (SRC / "hub" / "web" / "command-center.js").read_text()
    html = (SRC / "hub" / "web" / "command-center.html").read_text()
    hub = (SRC / "hub" / "web" / "design.html").read_text()
    device = (SRC / "web" / "device.js").read_text()
    icons = (SRC / "web" / "design" / "icons.svg").read_text()
    assert '<symbol id="i-startkey"' in icons and '<symbol id="i-pad"' in icons
    assert 'START_LABEL = "May start lab-os"' in js
    assert '["all", "All Robots", (d) => drivesOf(d) === "all"], ...S.robots.map(' in js
    assert 'title="${esc(driveTitle(d))}"' in js  # the mark names the robots
    assert 'b.setAttribute("aria-label", a.label);' in js and "b.title = a.label;" in js
    assert '"/api/command-center/start"' in js and 'ico("i-hand")' not in js
    assert ".btn.perm .sw {" in html
    assert '$("#ign-what").textContent = "Start lab-os on the main screen.";' in hub
    assert "if (!remote && tell && D && !D.mayStart()) { notHere(); return; }" in hub
    assert "}, 3000);" in hub.split("function notHere()")[1].split("\n}")[0]
    assert 'm.type === "may_start"' in device and "mayStart: () => mayStart," in device
