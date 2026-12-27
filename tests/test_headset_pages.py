"""Pages on a headset in VR or AR (issue #795): from the Command Center and by the assistant. The
headset sends its own list of pages and answers if a page opened; the brain refuses while a person
drives a robot with it. The scene itself: docs/guides/quest-setup.md → "Tests without a headset"."""

import asyncio
import dataclasses
import json

import pytest
import sample_robot
from headless import launch
from test_hub_devices import next_of, settle
from test_hub_server import make_app
from test_plugins import LAB, brain
from test_screen_locks import DESK, QUEST, Page, addresses, at, window  # noqa: F401 (a fixture)
from test_teleop_server import FRAME

from lab_os import plugins
from lab_os.devices import Device, Registry
from lab_os.hub import hub_devices, server
from lab_os.hub.hub_devices import HUB_DEVICES, DeviceError, HubDevices, Screen
from lab_os.hub.room import set_up
from lab_os.hub.screen_locks import FULL, VISITOR
from lab_os.hub.screens import ScreensDesk
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.teleop.server import ARMS

VIEWS = {
    "teleop": "Arm Control",
    "cameras": "Cameras",
    "training": "Training",
    "monitor": "Monitor",
    "xr": "VR Hub",
}
PAGES = [
    {"id": "hub", "title": "VR Hub"},
    {"id": "teleop", "title": "Arm Control"},
    {"id": "cameras", "title": "Cameras"},
]
CAN_SHOW = "quest-a can show: Arm Control, Cameras."
DRIVES = "Somebody drives so101-white with quest-a. Try again when they stop."
PUT_ON = "quest-a is not in VR or AR now. Put on the headset and press Enter VR or Enter AR."
GRIP = json.loads(json.dumps(FRAME))
GRIP["hands"]["right"]["grip"] = 1.0


class Headset(Page):
    """A headset's page: it answers each change as `says` tells it (None: no answer)."""

    def __init__(self):
        super().__init__()
        self.says: dict | None = {"ok": True}
        self.window = None

    async def send_str(self, data: str) -> None:
        await super().send_str(data)
        number = self.got[-1].get("number")
        if number and self.says is not None:
            self.window.answers[number].set_result(self.says)

    def opened(self) -> list[str]:
        return [m["module"] for m in self.got if m["type"] == "open"]


def headset(hub, name="quest-a", address=QUEST, in_xr=True, pages=PAGES):
    w = window(hub, f"w-{name}", name, address, "xr", kind="xr", remote=True)
    w.ws = Headset()
    w.ws.window = w
    hub.apply_state(w, {"showing": None, "in_xr": in_xr, "pages": pages})
    return w


@pytest.fixture
def driven():
    return []


@pytest.fixture
def hub(driven):
    made = HubDevices(lambda: VIEWS, drives=lambda w: list(driven))
    window(made, "w-desk", "desk", DESK)
    return made


# ---------- the Command Center


async def test_a_page_opens_and_the_hub_comes_back(hub):
    w = headset(hub)
    r = await hub.open_on("cameras", "quest-a", window=w.id, sender="the Command Center")
    assert r["ok"] and r["message"] == "Cameras is open on quest-a."
    assert w.ws.opened() == ["cameras"] and w.showing == "cameras"
    assert w.sent_from == "the Command Center"
    await hub.close_on("quest-a", w.id)
    assert w.ws.got[-2]["type"] == "close" and w.showing == "xr" and w.at_hub
    listed = next(d for d in hub.listing() if d["name"] == "quest-a")["windows"][0]
    assert listed["pages"] == {p["id"]: p["title"] for p in PAGES} and listed["in_xr"]
    assert listed["remote"]  # "Open on…" on another device's page leaves it out


async def test_a_page_with_no_vr_version_is_refused_with_the_list(hub):
    w = headset(hub)
    with pytest.raises(DeviceError, match="Training has no VR version") as e:
        await hub.open_on("training", "quest-a", window=w.id)
    assert CAN_SHOW in str(e.value) and not w.ws.opened()
    await hub.open_on("training", "desk")  # the other selected device gets it
    assert hub.windows["w-desk"].showing == "training"


async def test_the_list_follows_the_headset(hub):
    w = headset(hub)
    hub.apply_state(w, {"pages": [*PAGES, {"id": "training", "title": "Training"}]})
    assert (await hub.open_on("training", "quest-a"))["ok"]
    hub.apply_state(w, {"pages": "all"})  # not a list: as an old page
    with pytest.raises(DeviceError, match="no page opens on it"):
        await hub.open_on("cameras", "quest-a")


async def test_an_old_headset_page_is_refused_as_before(hub):
    w = window(hub, "w-old", "quest-a", QUEST, "xr", kind="xr", remote=True)
    for change in (hub.open_on("cameras", "quest-a"), hub.close_on("quest-a", w.id)):
        with pytest.raises(DeviceError, match="a headset in the VR hub: no page opens on it"):
            await change
    assert "no page opens on it" in await ScreensDesk(lambda: hub).show("cameras", "quest-a")


async def test_not_in_vr_or_ar(hub):
    w = headset(hub, in_xr=False)
    with pytest.raises(DeviceError) as e:
        await hub.open_on("cameras", "quest-a")
    assert str(e.value) == PUT_ON and not w.ws.opened()
    w.in_xr, w.ws.says = True, {"ok": False, "why": "not_in_xr"}  # it left in this moment
    with pytest.raises(DeviceError, match="press Enter VR or Enter AR"):
        await hub.open_on("cameras", "quest-a")


async def test_starts_and_the_room_leave_headsets_out(hub, monkeypatch):
    w = headset(hub)
    monkeypatch.setattr("lab_os.hub.room.load_layout", lambda: [("quest-a", "cameras")])
    assert not (await set_up(hub))["opened"]
    assert await hub.to_start([w.id]) == 0 and await hub.start() == 0
    assert w.ws.got == []


# ---------- a person drives


async def test_refused_for_everybody_while_a_person_drives(hub, driven):
    w = headset(hub)
    driven.append("so101-white")
    for asker in (None, Screen("127.0.0.1"), Screen(DESK, "desk")):
        for change in (
            hub.open_on("cameras", "quest-a", window=w.id, asker=asker),
            hub.close_on("quest-a", w.id, asker=asker),
        ):
            with pytest.raises(DeviceError) as e:
                await change
            assert str(e.value) == DRIVES
    assert w.ws.got == [] and w.showing == "xr"


async def test_the_driver_starts_in_the_same_moment(hub, driven):
    """After the brain's check: the headset itself refuses, and nothing changes in the brain."""
    w = headset(hub)

    async def takes_the_arm(data, send=w.ws.send_str):
        driven.append("so101-white")
        w.ws.says = {"ok": False, "why": "drives"}
        await send(data)

    w.ws.send_str = takes_the_arm
    with pytest.raises(DeviceError) as e:
        await hub.open_on("cameras", "quest-a")
    assert str(e.value) == DRIVES and w.showing == "xr" and not w.answers


async def arm_client(aiohttp_client, **kw):
    app = make_app(**kw)
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws/hub-device?device=quest-a&kind=xr", headers=at(QUEST))
    pages = [*PAGES, {"id": "raspbot", "title": "Raspbot Control"}]
    await ws.send_json({"type": "hello", "showing": "teleop", "in_xr": True, "pages": pages})
    await settle(client)
    return app, client, ws


async def opens(hub, ws, page="cameras") -> str:
    """Open a page on the headset, which says yes. "" or why not."""
    (w,) = hub.of("quest-a")
    task = asyncio.ensure_future(hub.open_on(page, "quest-a", window=w.id))
    await asyncio.wait([task], timeout=0.05)
    if not task.done():
        m = await next_of(ws, "open")
        await ws.send_json({"type": "opened", "number": m["number"], "ok": True})
    try:
        await task
    except DeviceError as e:
        return str(e)
    return ""


async def test_arm_control_open_is_not_driving_and_a_held_grip_is(aiohttp_client):
    app, client, ws = await arm_client(aiohttp_client)
    hub, name = app[HUB_DEVICES], app[ARMS].right.arm.name
    arm = await client.ws_connect("/ws", headers=at(QUEST))
    await arm.send_json(FRAME)  # Arm Control is open: it has control, and nobody drives
    await settle(client)
    assert await opens(hub, ws) == ""
    await arm.send_json(GRIP)
    await settle(client, 2)
    assert await opens(hub, ws) == DRIVES.replace("so101-white", name)
    await arm.send_json(FRAME)  # let go
    await settle(client, 2)
    assert await opens(hub, ws) == ""


async def test_another_device_that_drives_does_not_count(aiohttp_client):
    app, client, ws = await arm_client(aiohttp_client)
    arm = await client.ws_connect("/ws", headers=at(DESK))
    await arm.send_json(GRIP)
    await settle(client, 2)
    assert await opens(app[HUB_DEVICES], ws) == ""


async def test_the_raspbot_too(aiohttp_client):
    desk = RaspbotDesk(FakeRaspbot())
    app, client, ws = await arm_client(aiohttp_client, robots={"raspbot": [desk]})
    hub = app[HUB_DEVICES]
    car = await client.ws_connect("/ws/raspbot", headers=at(QUEST))
    await settle(client)
    assert await opens(hub, ws) == ""
    await car.send_json({"type": "drive", "dir": "stick", "stick": [0, 0, 0.5]})
    await settle(client, 2)
    assert await opens(hub, ws) == DRIVES.replace("so101-white", desk.name)
    await car.send_json({"type": "release"})
    await settle(client, 2)
    assert await opens(hub, ws) == ""


# ---------- the headset's answer


async def test_it_disconnects_before_it_answers(aiohttp_client):
    app, client, ws = await arm_client(aiohttp_client)
    hub = app[HUB_DEVICES]
    task = asyncio.ensure_future(hub.open_on("cameras", "quest-a", window=hub.of("quest-a")[0].id))
    await next_of(ws, "open")
    await ws.close()
    with pytest.raises(DeviceError, match="quest-a disconnected before it answered"):
        await task
    assert not hub.of("quest-a")


async def test_no_answer_changes_nothing(hub, monkeypatch):
    monkeypatch.setattr(hub_devices, "ANSWER_S", 0.02)
    w = headset(hub)
    w.ws.says = None
    await hub.set_lock("quest-a", VISITOR)
    with pytest.raises(DeviceError, match="quest-a did not answer"):
        await hub.open_on("cameras", "quest-a")
    assert w.showing == "xr" and hub.lock_message(w)["id"] == "xr" and not w.answers


# ---------- the locks


async def test_the_locks(hub):
    w = headset(hub)
    await hub.set_lock("quest-a", VISITOR)
    await hub.open_on("cameras", "quest-a", window=w.id, asker=Screen(DESK, "desk"))
    lock = {"mode": "visitor", "id": "cameras", "title": "Cameras"}
    assert w.ws.last("open")["lock"] == lock and hub.lock_message(w) == lock
    with pytest.raises(DeviceError, match="This screen is locked to Cameras"):
        await hub.open_on("teleop", "quest-a", window=w.id, asker=Screen(QUEST, "quest-a"))
    await hub.close_on("quest-a", w.id)
    assert w.ws.last("close")["lock"]["id"] == "xr" and hub.lock_message(w)["id"] == "xr"
    await hub.set_lock("quest-a", FULL)
    with pytest.raises(DeviceError, match="quest-a is Fully Locked"):
        await hub.open_on("cameras", "quest-a", window=w.id)


# ---------- the assistant


async def test_the_assistant_opens_a_page_on_the_headset(hub, driven):
    w, screens = headset(hub), ScreensDesk(lambda: hub)
    assert "quest-a" in json.dumps(screens.tools(False))
    assert await screens.show("cameras", "the headset") == "Cameras is open on quest-a."
    said = await screens.show("training", "headset")
    assert said.startswith("Error") and CAN_SHOW in said
    assert "Back to the hub" in await screens.show("hub", "quest-a") and w.at_hub
    assert (await hub.open_on("teleop", "headset"))["ok"]  # open_on_device, for an AI tool
    driven.append("so101-white")
    assert DRIVES in await screens.show("cameras", "headset")
    assert "Arm Control (teleop), Cameras (cameras)" in hub.summary()


async def test_two_headsets_and_no_name(hub):
    headset(hub)
    headset(hub, "quest-b", "10.0.0.11")
    said = await ScreensDesk(lambda: hub).show("cameras", "the headset")
    assert said.endswith("2 headsets are connected: quest-a and quest-b. Which one?")
    with pytest.raises(DeviceError, match="Which one"):
        await hub.open_on("cameras", "headset")
    assert "ask which of the headsets" in hub.summary()


# ---------- the pages, in a browser


VR_WINDOW = """import * as THREE from "three";
export class VrModule { constructor() { this.group = new THREE.Group(); } open() {} close() {} }"""


async def test_a_new_vr_page_appears_by_itself(aiohttp_server, monkeypatch):
    """A made-up plug-in with a VR page: the headset's list has it, and it opens with no button in
    the VR hub. The Command Center shows only the pages of the list."""
    page = dataclasses.replace(sample_robot.PLUGIN.pages[0], vr="/plugins/sample/vr.js")
    plugins.register(dataclasses.replace(sample_robot.PLUGIN, pages=(page,)))
    p = browser = None
    try:
        lab = Registry({**LAB, "sample1": Device("sample1", "sample-bot")})
        monkeypatch.setattr(server, "load_registry", lambda: lab)
        srv = await aiohttp_server(brain(lab))
        url = f"http://127.0.0.1:{srv.port}"
        p, browser = await launch("--enable-unsafe-swiftshader")
        vr = await browser.new_page(viewport={"width": 320, "height": 240})
        await vr.route(
            "**/plugins/sample/vr.js",
            lambda r: r.fulfill(body=VR_WINDOW, content_type="text/javascript"),
        )
        await vr.goto(f"{url}/xr?preview")
        await vr.wait_for_function("window.__xrShow?.camera && __xrShow.phase === 'ignite'")
        pages = await vr.evaluate("import('/hub/xr/hub.js').then((m) => m.xrPages())")
        ids = [each["id"] for each in pages]
        assert {"id": "sample", "title": "Sample Control"} in pages and "training" not in ids
        assert {"hub", "teleop", "cameras", "raspbot", "spend", "settings"} <= set(ids)
        await vr.evaluate("__xrShow.hub.setModules([])")  # a person removed every button
        for each in ("sample", "cameras", "spend", "settings"):
            await vr.evaluate(f"__xrShow.openFor('{each}')")  # the first one from the start screen
            assert await vr.evaluate("__xrShow.hub.showing") == each
        await vr.evaluate("__xrShow.openFor('hub')")
        assert await vr.evaluate("[__xrShow.phase, __xrShow.hub.showing]") == ["hub", None]

        w = headset(srv.app[HUB_DEVICES], pages=pages)
        window(srv.app[HUB_DEVICES], "w-desk", "desk", DESK)
        cc = await browser.new_page(viewport={"width": 1400, "height": 900})
        await cc.goto(f"{url}/command-center")
        row = cc.locator("#devices .row", has_text="quest-a").first
        await row.click()
        tiles = "[...document.querySelectorAll('#pages .tile')].map((t) => t.dataset.view)"
        await cc.wait_for_function(f"{tiles}.includes('sample') && !{tiles}.includes('system')")
        assert set(await cc.evaluate(tiles)) == set(ids)
        await cc.locator("#pages .tile[data-view=sample]").click()
        await cc.locator("#insp .msg", has_text="Sample Control is open on 1 screen.").wait_for()
        assert w.showing == "sample"
        # with another device: every page, and the answer names the headset that did not get it
        desk = cc.locator("#devices .row", has_text="desk").first
        await desk.click(modifiers=["Shift"])
        await cc.locator("#pages .tile[data-view=system]").click()
        said = cc.locator("#insp .msg", has_text="System Diagram is open on 1 screen.")
        await said.wait_for()
        assert "quest-a: System Diagram has no VR version" in await said.inner_text()
    finally:
        if browser:
            await browser.close()
            await p.stop()
        plugins.unregister("sample")
