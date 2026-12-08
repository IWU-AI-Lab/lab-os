"""The hub's buttons and panels (issue #556): every page in All Pages may be a Module Button, the
panels beside the core can be turned off (one list for each side), a side with no panels gets a
second column of buttons, and ⚙ warns when a hub has no room for a panel. No hardware, no browser
(the layout itself was checked with headless pages: the pull request)."""

import pytest
from test_hub_devices import page, settle  # same folder (pytest puts it on the path)
from test_hub_server import SRC, make_app

from lab_os import config, plugins, settings
from lab_os.hub.server import PANELS, modules, pages_now
from lab_os.theme import load_theme

ON = plugins.active()  # the robot plug-ins of the repo's devices.yaml (issue #477)
MODULES, PAGES = modules(ON), pages_now(ON)

WEB = SRC / "hub" / "web"
NEW = {
    "raspbot": "/raspbot",
    "webcam": "/webcam",
    "diagnostics": "/diagnostics",
    "command": "/command-center",
    "wake-word": "/wake-word",
    "remote": "/remote",
}


@pytest.fixture
def home(tmp_path):
    folder = config.new_place(tmp_path / "home")
    config.use(folder)
    return folder


def test_every_page_but_four_can_be_a_button():
    for mid, page_ in NEW.items():
        assert MODULES[mid][1] == page_
    pages = {p for p, _title, _line in PAGES}
    buttons = {pg for _title, pg in MODULES.values()}
    # the hub itself, Settings and All Pages (their buttons are next to ⚙), the VR Hub (a headset)
    assert pages - buttons == {"/", "/settings", "/pages", "/xr"}
    assert buttons <= pages  # each button opens a page that All Pages lists, with the same name
    titles = {p: t for p, t, _line in PAGES}
    assert all(titles[pg] == t for t, pg in MODULES.values())


def test_buttons_around_the_core_offers_them():
    f = settings.find("theme:hub.modules")
    assert set(NEW) <= set(f.options())
    assert f.titles()["command"] == "Command Center" and f.titles()["remote"] == "Phone Remote"


def test_the_vr_hub_keeps_its_own_rule():
    mods = (WEB / "xr" / "modules.js").read_text()
    vr = mods.split("export const VR_MODULES = {", 1)[1].split("};", 1)[0]
    assert "command" not in vr and "webcam" not in vr  # unchanged: VR shows what it can


def test_panels_beside_the_core_default_and_choices():
    hub = load_theme()["hub"]
    assert hub["panels"] == {"left": ["project", "spend"], "right": ["commits", "devices"]}
    for side in ("left", "right"):
        f = settings.find(f"theme:hub.panels.{side}")
        assert f.kind == "list" and f.options() == list(PANELS)
        assert f.label.startswith("Panels Beside the Core")
    # each choice is a panel on the hub (a new panel: one more entry in PANELS and its markup)
    design = (WEB / "design.html").read_text()
    for pid in PANELS:
        assert (
            f'<div class="panel{" devices" if pid == "devices" else ""}" data-detail="{pid}"'
            in design
        )


def test_a_side_can_be_empty_and_a_panel_is_on_one_side_only(home):
    settings.write("theme:hub.panels.left", [])
    assert load_theme()["hub"]["panels"]["left"] == []
    with pytest.raises(settings.SettingError, match="Devices: already on the right"):
        settings.write("theme:hub.panels.left", ["devices"])
    settings.write("theme:hub.panels.right", ["commits"])
    settings.write("theme:hub.panels.left", ["devices", "project"])
    assert load_theme()["hub"]["panels"] == {"left": ["devices", "project"], "right": ["commits"]}


async def test_a_hub_tells_the_brain_which_panels_have_no_room(aiohttp_client):
    client = await aiohttp_client(make_app())
    ws, _ = await page(client, "desk3", hidden_panels=["devices"])
    got = await (await client.get("/api/hub-devices")).json()
    win = next(d for d in got["devices"] if d["name"] == "desk3")["windows"][0]
    assert win["hidden_panels"] == ["devices"]
    await ws.send_json({"type": "state", "stage": "hub", "showing": None, "hidden_panels": []})
    await settle(client)
    got = await (await client.get("/api/hub-devices")).json()
    assert (
        next(d for d in got["devices"] if d["name"] == "desk3")["windows"][0]["hidden_panels"] == []
    )
    await ws.send_json({"type": "state", "hidden_panels": "devices"})  # not a list: ignored
    await settle(client)
    await ws.close()


def test_the_hub_lays_out_the_sides():
    design = (WEB / "design.html").read_text()
    # the panels: in ⚙'s order, the ones left out hidden, the last that does not fit hidden first
    assert "function applyPanels(cfg)" in design and "applyPanels(hub.panels)" in design
    assert "function fitPanels()" in design and "shown.pop()" in design
    assert "hidden_panels: S.hiddenPanels" in design  # the brain hears it: ⚙ warns
    # the buttons: a second column only where a side has no panels; smaller, then the last hidden
    assert '<div class="mcol l2"></div><div class="mcol l"></div>' in design
    assert '.panel:not(.off)")) sides.l.cols.push("l2")' in design
    assert "const MOD_SCALES = [1, 0.9, 0.8, 0.7, 0.6];" in design
    assert ".mod { font-size: calc(var(--ms) * 1rem); }" in design
    # the left column stops at the middle of the log (it keeps 4 lines)
    assert "logBottom - 2 * logLine" in design and "children.length > 4" in design
    # the traces: from the first columns only
    assert 'querySelectorAll("#mods .l .mod, #mods .r .mod")' in design
    # the ask line stays between the columns
    assert "#ask-btn { max-width: 100%; }" in design


def test_settings_warns_about_a_hidden_panel():
    js = (WEB / "settings.js").read_text()
    assert "/api/hub-devices" in js and "w.hidden_panels" in js
    assert '"theme:hub.panels.left", "theme:hub.panels.right"' in js
    assert "not fit on the screen, so the hub does not show" in js


@pytest.mark.documents
def test_the_dictionary_names_the_log():
    words = (SRC.parent.parent / "docs" / "design" / "dictionary.md").read_text()
    assert "**Recent Activity log**" in words
