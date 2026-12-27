"""The module pages in the hub's design (teleop, monitor, AI control, settings), the settings
(src/lab_os/settings.py) and what keeps the brain up when a port is taken. No hardware, no
internet; settings are only ever written into a temporary place."""

import asyncio
import shutil
import socket
import subprocess
from pathlib import Path

import pytest
from aiohttp import web
from test_hub_server import SRC, make_app

from lab_os import config, settings
from lab_os.hub import settings_api
from lab_os.hub.server import TOOLS, side_view_cm
from lab_os.kinematics import so101_kinematics
from lab_os.motion_rules import load_rules
from lab_os.plugins.so101 import training as training_api
from lab_os.theme import load_theme


@pytest.fixture
def home(tmp_path):
    folder = config.new_place(tmp_path / "home")
    config.use(folder)
    return folder


async def test_the_pages(aiohttp_client):
    client = await aiohttp_client(make_app())
    pages = {
        "/arm-control": ['id="enter"', 'id="desk-mode"', "/web/design/kit.css"],
        "/monitor": ['id="kinds"', "/static/monitor-list.js", "/web/design/kit.css"],
        "/monitor/so101": ['id="joints"', 'data-role="monitor"', "/web/design/kit.css"],
        "/monitor/xarm": ['id="joints"', 'data-role="monitor"', "/web/design/kit.css"],
        "/monitor/raspbot": [
            'id="raspbot-model"',
            'id="stop"',
            "/plugins/raspbot/raspbot-monitor.js",
        ],
        "/ai": ["/hub/ai.js", 'id="calls"'],
        "/settings": ["/hub/settings.js", 'id="list"'],
    }
    for path, parts in pages.items():
        text = await (await client.get(path)).text()
        for part in parts:
            assert part in text, (path, part)
    for path in ("/web/design/kit.js", "/web/design/icons.svg", "/static/pages.css", "/hub/ai.js"):
        assert (await client.get(path)).status == 200, path


async def test_every_page_has_the_full_screen_button(aiohttp_client):
    """Shown while not full screen, says why where the browser can't (focus: "Two taps"; GOTCHAS
    2026-11-10, /teleop on the Pi). Every page gets it from one helper, /web/fullscreen.js."""
    client = await aiohttp_client(make_app())
    kit = await (await client.get("/web/design/kit.js")).text()
    helper = await (await client.get("/web/fullscreen.js")).text()
    assert 'from "/web/fullscreen.js"' in kit and "fullscreenButton(btn" in kit
    assert "export function whyNot" in helper and "export function fullscreenButton" in helper
    # kit.js no longer hides the button when the browser says no: the helper explains instead
    assert "if (!embedded && document.fullscreenEnabled)" not in kit
    pages = {  # page → what brings the button
        "/arm-control": "/web/design/kit.js",
        "/monitor": "/web/design/kit.js",
        "/monitor/so101": "/web/design/kit.js",
        "/ai": "/web/design/kit.js",
        "/settings": "/web/design/kit.js",
        "/training": "/web/design/kit.js",
        "/xr": "/web/design/kit.js",
        "/": 'id="fs-btn"',
    }
    for path, part in pages.items():
        text = await (await client.get(path)).text()
        assert part in text, (path, part)
    assert 'import("/web/fullscreen.js")' in await (await client.get("/")).text()


def test_full_screen_and_window_buttons_are_icons_only():
    """Issue #447: the full screen and window buttons show an icon and no word. The four corners
    fill the screen, the inward arrows make a window, the outward arrows open a device larger."""
    web = Path(__file__).resolve().parents[1] / "src" / "lab_os"
    kit = (web / "web/design/kit.js").read_text()
    icons = (web / "web/design/icons.svg").read_text()
    cc = (web / "hub/web/command-center.js").read_text()
    assert '<symbol id="i-full"' in icons
    assert 'icons.svg#i-full"/></svg>`;' in kit and "</svg>Full screen" not in kit
    assert 'icons.svg#i-window"/></svg>`;' in kit and "</svg>Window" not in kit
    assert 'setAttribute("aria-label", "Window")' in kit
    assert '${ico("i-open")}Focus' not in cc and 'setAttribute("aria-label", "Focus")' in cc


async def test_a_drawing_resolution_per_screen(aiohttp_client):
    """?res= or Settings → This device: the designed hub's canvases, the 3D arm and AI Control's
    drawing at fewer pixels, scaled up by the screen (for the Newline; focus step 1)."""
    client = await aiohttp_client(make_app())
    design = await (await client.get("/design")).text()
    assert 'params.get("res") ?? screenPrefs().res' in design and "S.dpr = drawRes()" in design
    assert "Math.min(devicePixelRatio || 1, 2);\n  W = innerWidth" not in design  # not fixed now
    screen = await (await client.get("/web/screen.js")).text()
    assert "export function drawRes" in screen and "prefs().res" in screen  # this device's
    for path in ("/static/arm/arm-view.js", "/hub/ai.js"):
        text = await (await client.get(path)).text()
        assert 'from "/web/screen.js"' in text and "drawRes()" in text, path
    settings = await (await client.get("/hub/settings.js")).text()
    assert 'key: "res"' in settings and '"auto", "1", "0.75", "0.5"' in settings


async def test_ai_calls_show_what_the_tools_did(aiohttp_client):
    app = make_app()
    client = await aiohttp_client(app)
    await app[TOOLS].right.call("arm_status")
    await app[TOOLS].right.call("gripper", open_pct=60)
    d = await (await client.get("/api/ai-calls")).json()
    assert [c["tool"] for c in d["calls"]] == ["arm_status", "gripper"]
    assert d["calls"][1]["outcome"] == "ok" and d["control"] == "free"
    assert d["mcp"] is None and d["motion_allowed"] is True  # no MCP port in tests
    later = await (await client.get(f"/api/ai-calls?after={d['calls'][0]['t']}")).json()
    assert [c["tool"] for c in later["calls"]] == ["gripper"]


async def test_arm_has_a_side_view(aiohttp_client):
    client = await aiohttp_client(make_app())
    arm = await (await client.get("/api/arm")).json()
    side = arm["side_cm"]
    assert side[0] == {"name": "base", "r": 0.0, "z": 0.0} and side[-1]["name"] == "tip"
    assert side[-1]["r"] == pytest.approx(arm["gripper_point_cm"]["x"], abs=0.2)  # pan 0: r = x


def test_side_view_turns_with_the_pan():
    straight = side_view_cm(so101_kinematics(), {"shoulder_pan": 0})
    turned = side_view_cm(so101_kinematics(), {"shoulder_pan": 60})
    assert [p["r"] for p in straight] == pytest.approx([p["r"] for p in turned], abs=0.15)
    assert side_view_cm(object(), {}) is None  # an arm without joint-by-joint kinematics


# ---------- settings ----------


def test_a_change_goes_into_local_with_only_the_changed_values(home):
    repo_theme = (config.DEFAULT_DIR / "theme.yaml").read_text()
    settings.write("theme:hub.type_to_chat", False)
    settings.write("theme:hub.modules", ["monitor", "teleop"])
    local = (home / "local" / "theme.yaml").read_text()
    assert local.startswith("# This place's own settings")  # the head comment stays
    assert "type_to_chat: false" in local and "modules: [monitor, teleop]" in local
    assert "layout" not in local and "colors" not in local  # nothing else copied
    assert not (home / "theme.yaml").exists()  # the place's own files: untouched
    assert (config.DEFAULT_DIR / "theme.yaml").read_text() == repo_theme
    theme = load_theme()
    assert theme["hub"]["type_to_chat"] is False
    assert theme["hub"]["modules"] == ["monitor", "teleop"]
    assert theme["hub"]["layout"] == "launcher"  # the rest of the section: the repo's


def test_a_local_file_keeps_its_comments(home):
    settings.write("place:chat_keep_minutes", 45)
    path = home / "local" / "place.yaml"
    path.write_text(path.read_text().replace("45", "45   # long enough for a class"))
    settings.write("place:name", "Home Lab")
    assert "45   # long enough for a class" in path.read_text()
    assert config.load_place().chat_keep_minutes == 45 and config.load_place().name == "Home Lab"


def test_values_are_checked(home):
    with pytest.raises(settings.SettingError, match="between 1 and 100%"):
        settings.write("place:master_max_speed", 101)
    with pytest.raises(settings.SettingError, match="one of"):
        settings.write("theme:quality.default", "ultra")
    with pytest.raises(settings.SettingError, match="no setting"):
        settings.write("theme:nope", 1)
    assert settings.write("place:master_max_speed", "35") == 35
    assert config.load_yaml("place.yaml")["master_max_speed"] == 35
    assert settings.write("place:one_to_one", True) is True
    assert load_rules().one_to_one
    assert settings.write("place:name", "  Home Lab ") == "Home Lab"
    assert config.load_place().name == "Home Lab"


def test_a_module_adds_its_own_section(monkeypatch):
    monkeypatch.setattr(settings, "SECTIONS", list(settings.SECTIONS))
    settings.register(
        settings.Section(
            "xarm",
            "xArm",
            (settings.Field("place", "xarm.speed", "Speed", "number", min=0, max=1),),
        )
    )
    assert settings.find("place:xarm.speed").label == "Speed"
    assert settings.read()[-1]["id"] == "xarm"


async def test_settings_change_only_from_this_computer(aiohttp_client, home, monkeypatch):
    client = await aiohttp_client(make_app(rules=load_rules()))
    got = await (await client.get("/api/settings")).json()
    assert got["writable"] is True and got["venue"] is None and got["place"] == "My lab"
    keys = {f["key"] for s in got["sections"] for f in s["fields"]}
    assert {
        "theme:hub.type_to_chat",
        "theme:quality.default",
        "place:persona",
        "place:motion_allowed",
    } <= keys

    res = await client.post("/api/settings", json={"key": "theme:clock", "value": "12h"})
    assert (await res.json()) == {
        "ok": True,
        "key": "theme:clock",
        "value": "12h",
        "applies": "reload",
        "changed": True,
        "only_in": "",
        "restart_needed": [],
        "restart_keys": [],
    }
    assert (await (await client.get("/theme.json")).json())["clock"] == "12h"
    bad = await client.post("/api/settings", json={"key": "theme:clock", "value": "25h"})
    assert bad.status == 400 and "one of" in (await bad.json())["message"]

    monkeypatch.setattr(settings_api, "is_local", lambda request: False)  # a hallway screen
    assert (
        await client.post("/api/settings", json={"key": "theme:clock", "value": "24h"})
    ).status == 403
    assert (await (await client.get("/api/settings")).json())["writable"] is False


async def test_the_title_follows_place_yaml_without_a_restart(aiohttp_client, home):
    client = await aiohttp_client(make_app(rules=load_rules()))
    settings.write("place:name", "Renamed")
    assert (await (await client.get("/api/hub")).json())["title"] == "Renamed"


# ---------- a port that's taken ----------


def _taken_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    return s, s.getsockname()[1]


async def test_the_brain_runs_on_when_the_ai_tools_port_is_taken(caplog):
    from lab_os.tools.mcp_server import McpHttp, create_mcp_server
    from lab_os.tools.project import ProjectTools

    app = make_app()
    sock, port = _taken_port()
    try:
        mcp = McpHttp(create_mcp_server(app[TOOLS].right, ProjectTools(config.DEFAULT_DIR)), port)
        await asyncio.wait_for(mcp.serve(), 10)  # returns instead of exiting the program
    finally:
        sock.close()
    assert mcp.failed and "AI tools (MCP) are off" in caplog.text


async def test_a_taken_hub_port_says_so():
    from lab_os.teleop.cli import serve

    sock, port = _taken_port()
    try:
        with pytest.raises(SystemExit, match="is another lab-os already running"):
            await serve(web.Application(), port)
    finally:
        sock.close()


async def test_training_starts_only_when_safe_and_only_here(aiohttp_client, monkeypatch):
    from lab_os import green

    started = []
    monkeypatch.setattr(green, "open_terminal", lambda: started.append(1))
    monkeypatch.setattr(green, "remember", lambda c: None)
    unsafe = green.Check([(False, "unplug so101-white")])
    monkeypatch.setattr(green, "check", lambda: unsafe)
    client = await aiohttp_client(make_app())
    assert (await client.get("/training")).status == 200
    got = await (await client.get("/api/green")).json()
    assert got["ok"] is False and got["here"] is True
    res = await (await client.post("/api/green/start")).json()
    assert res["started"] is False and not started  # refused: nothing opened

    monkeypatch.setattr(green, "check", lambda: green.Check([(True, "fine")]))
    assert (await (await client.post("/api/green/start")).json())["started"] is True
    assert started == [1]

    monkeypatch.setattr(training_api, "is_local", lambda request: False)  # another screen
    assert (await client.post("/api/green/start")).status == 403
    assert started == [1]


def test_teleop_3d_view_and_joints_in_their_own_boxes():
    """Quick job 14: a jog names only the joints that move; the readout still keeps one row per
    joint (fixed height, notes cut with …) in a column beside the 3D view, so the view never
    resizes. Checked in headless Chrome on 2026-11-14 (one view size over 10 s of jogging)."""
    web = Path(__file__).resolve().parents[1] / "src" / "lab_os" / "teleop" / "web"
    js = (web / "arm" / "arm-panel.js").read_text()
    css = (web / "pages.css").read_text()
    assert 'class="arm3d-body"' in js and 'class="arm-readout"' in js
    assert "shown.set(name" in js and "feed.status?.joints" in js  # every joint keeps its row
    assert "<table" not in js
    body = css.split(".arm3d-body {", 1)[1].split("}", 1)[0]
    assert "grid-template-columns: minmax(0, 1fr) 15rem" in body  # the readout: a fixed column
    row = css.split(".jrow {", 1)[1].split("}", 1)[0]
    assert "grid-template-rows: 1.35rem 1.05rem" in row  # every row the same height
    assert "text-overflow: ellipsis" in css.split(".jf {", 1)[1].split("}", 1)[0]
    assert css.index(
        "@media (max-width: 600px), (orientation: portrait) {\n  /* narrow: the readout"
    ) > css.index(".arm3d-body {")


def test_x_stop_is_shown_where_you_look():
    """Quick job 19: while desktop control is on, the X key shows on the STOP button, the X row
    is the key help's first row, and the key help opens (quick job 66: the on-button said it, too
    long; now "Desktop control on"). Hidden while X doesn't stop (it only works in desktop
    control), so the page never claims what isn't true."""
    web = Path(__file__).resolve().parents[1] / "src" / "lab_os" / "teleop" / "web"
    js = (web / "desktop-input.js").read_text()
    start = js.split("function startControl", 1)[1].split("function stopControl")[0]
    stop = js.split("function stopControl", 1)[1].split("function tick")[0]
    assert "stopKey(true)" in start and "stopKey(false)" in stop
    assert (
        'button.textContent = "Desktop control on"' in start and '"desk-help").open = true' in start
    )
    assert "// X = the page's Stop in every mode" in js
    # quick job 161: X is on the STOP button, as "(X)" since quick job 164 (beside it, "X = STOP"
    # read as "X leaves"); the way out (`) is its own line under the button that starts the control
    assert '["stop-x", "leave-key"]' in js
    for page in ("index.html", "webcam.html"):
        html = (web / page).read_text()
        key = '<span id="stop-x" class="key" hidden aria-hidden="true">(X)</span></button>'
        assert key in html, page
        assert '<p id="leave-key" class="leave-key" hidden>To leave ' in html, page
        assert "press <kbd>`</kbd>" in html, page
        start = html.index('id="desktop"' if page == "index.html" else 'id="start"')
        # under the button that starts the control
        assert 0 < html.index('id="leave-key"') - start < 200, page
        if page == "webcam.html":
            continue
        table = html.split('<table class="keys">', 1)[1]
        assert table.index("<kbd>X</kbd>") < table.index('id="desk-keys"'), page  # first row
        assert "<kbd>Esc</kbd>" in table, page


def test_backtick_leaves_desktop_control_like_esc():
    """Backtick (`) frees the pointer and ends desktop control, the same as Esc (2026-11-17): a key
    no mode uses, so leaving doesn't need a reach to Esc. Esc stays (browsers always allow it)."""
    web = Path(__file__).resolve().parents[1] / "src" / "lab_os" / "teleop" / "web"
    js = (web / "desktop-input.js").read_text()
    keydown = js.split('document.addEventListener("keydown"', 1)[1].split("keyup")[0]
    leave = keydown.split('e.code === "Escape" || e.code === "Backquote"', 1)[1].split("return;")[0]
    assert "document.exitPointerLock()" in leave
    assert js.count("Backquote") == 1  # no mode uses the key for anything else
    node = shutil.which("node")
    if node:  # a bare ` inside the button's template string once broke the whole script
        subprocess.run([node, "--check", str(web / "desktop-input.js")], check=True)
    for page in ("index.html",):
        table = (web / page).read_text().split('<table class="keys">', 1)[1].split("</table>")[0]
        assert "<kbd>`</kbd> or <kbd>Esc</kbd>" in table, page


def test_settings_scroll_down_not_off_to_the_side():
    """Quick job 21: the settings page (also what the designed hub's ⚙ opens) used CSS columns in a
    box of fixed height, so every section after "This device" (the AI budget, the safety limits)
    spilled into columns off to the right, out of reach: 4612 px of page in a 1526 px box at
    1600×900 (headless Chrome, 2026-11-17). Then a grid that scrolls down; since quick job 38 one
    list of groups beside a sidebar, scrolling down."""
    html = (Path(__file__).resolve().parents[1] / "src/lab_os/hub/web/settings.html").read_text()
    rule = html.split("#list {", 1)[1].split("}", 1)[0]
    assert "columns:" not in rule and "overflow-y: auto" in rule


def test_no_long_press_menu_on_the_hub_pages():
    """Quick job 65: a long press on the Newline opened the browser's menu (Inspect, Save image).
    Every hub page loads the blocker; text fields and a mouse's right click keep the menu."""
    menu = (SRC / "web" / "no-menu.js").read_text()
    assert 'pointerType === "mouse"' in menu and "input, textarea" in menu
    assert "/web/no-menu.js" in (SRC / "hub" / "web" / "design.html").read_text()
    assert 'import "/web/no-menu.js"' in (SRC / "web" / "design" / "kit.js").read_text()


async def test_every_page_is_listed(aiohttp_client):
    """Quick job 67: every page the brain serves is in ⚙ → All Pages (two taps from the hub)."""
    from lab_os.hub.server import ROBOT_PLUGINS, pages_now

    app = make_app()
    PAGES = pages_now(app[ROBOT_PLUGINS])  # with the robot plug-ins' pages (issue #477)
    client = await aiohttp_client(app)
    served = set()
    for r in app.router.routes():
        path = r.resource.canonical if r.resource else ""
        if r.method != "GET" or "{" in path or isinstance(r.resource, web.StaticResource):
            continue
        if path.startswith(("/api/", "/ws", "/static", "/web", "/models", "/hub/", "/mcp")):
            continue
        if path.endswith((".json", ".js", ".css", ".svg", ".png", ".webmanifest", ".crt")):
            continue
        served.add(path)
    served.discard("/design")  # it goes to / (quick job 131)
    served.discard("/teleop")  # it goes to /arm-control (its old address)
    listed = {p for p, _, _ in PAGES}
    assert served <= listed, f"pages missing from PAGES: {served - listed}"
    got = await (await client.get("/api/hub")).json()
    assert [p["path"] for p in got["pages"]] == [p for p, _, _ in PAGES]
    # quick job 123: the hub guide is paused (docs/archive/guides-2026-11-25/): no guide check
    # quick job 82: All Pages is a page of its own, a button next to ⚙ in the strip (not in ⚙)
    assert "pagesGroup" not in (SRC / "hub" / "web" / "settings.js").read_text()
    assert "/api/hub" in await (await client.get("/pages")).text()
    assert 'id="pages-btn"' in (SRC / "hub" / "web" / "design.html").read_text()


def test_settings_fixes_from_the_laptop_check():
    """Quick job 82: the restart bar stays in view, a restart row's note has its place kept,
    Assistant Language is in the Assistant group (stacked), the new names, a short computer name."""
    from lab_os.ai.spend import short_host
    from lab_os.settings import SECTIONS

    html = (SRC / "hub" / "web" / "settings.html").read_text()
    js = (SRC / "hub" / "web" / "settings.js").read_text()
    assert "position: fixed" in html.split("#restart-bar {")[1].split("}")[0]
    assert ".row.may-restart .rs:not(.on)" in html and '"may-restart"' in js
    assert 'if (s.id === "assistant") rows.append(languageRow());' in js
    assert '"pair stack"' in js and "This device only" in js
    labels = [f.label for s in SECTIONS for f in s.fields]
    assert "Persona" in labels and "Wake Word" in labels
    assert not any(label.startswith("Who It Is") for label in labels)
    assert short_host("Mac.indy.rr.com") == "Mac" and short_host("lab-desktop") == "lab-desktop"


async def test_the_unused_pages_are_gone(aiohttp_client):
    """The builder, 2026-11-20: /classic/teleop, /classic/monitor, /plain and /perf go (git keeps
    them). Quick job 131: the plain hub goes too (docs/archive/plain-hub-2026-11-25/)."""
    client = await aiohttp_client(make_app())
    for path in ("/classic/teleop", "/classic/monitor", "/plain", "/perf"):
        assert (await client.get(path)).status == 404, path
    assert "/hub/hub.js" not in await (await client.get("/")).text()
    assert (await client.get("/hub/hub.js")).status == 404


def test_settings_has_a_search_bar():
    """Quick job 104: a search bar at the top of ⚙; only the rows whose name or hint has every word
    show, their groups open (a folded one too); the VR hub's Settings have none."""
    html = (SRC / "hub" / "web" / "settings.html").read_text()
    js = (SRC / "hub" / "web" / "settings.js").read_text()
    assert 'id="search" type="search"' in html and 'id="no-hits"' in html
    assert ".group.searching.folded .rows { display: block; }" in html
    assert "function applySearch()" in js and "want.every((w) => rowText(r).includes(w))" in js
    assert 'type="search"' not in (SRC / "hub" / "web" / "xr-hub.js").read_text()


async def test_every_page_opens_as_a_module(aiohttp_client):
    """Quick job 133: each page in All Pages opens as a module of the hub (a view the hub can
    show); "Open on…" moves it to a window of its own. Only the hub itself has no view."""
    client = await aiohttp_client(make_app())
    got = await (await client.get("/api/hub")).json()
    pages = {v["page"] for v in got["views"] if v["page"]}
    assert {p["path"] for p in got["pages"]} - pages == {"/"}
    html = await (await client.get("/pages")).text()
    assert '"lab-os-open-view"' in html and 'viewOf["/"] = "hub"' in html
    design = (SRC / "hub" / "web" / "design.html").read_text()
    assert '"lab-os-open-view"' in design and "openHere(e.data.id, null)" in design
