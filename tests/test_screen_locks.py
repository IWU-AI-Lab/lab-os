"""Screen locks (issue #782): a person keeps a device on one activity. A lock is only about where a
screen can go. Each test client says its own address in its User-Agent ("at/10.0.0.5"), because a
lock is for another device than the brain's own computer."""

import asyncio
import json
import re
from collections import deque

import pytest
from aiohttp import web
from test_full_access import chat_app, offered  # same folder (pytest puts it on the path)
from test_hub_devices import next_of, settle
from test_hub_server import SRC, make_app
from test_live_mode import FakeService, begin, desk, until  # noqa: F401 (desk: a fixture)
from test_voice import key  # noqa: F401 (a fixture)

from lab_os import config
from lab_os.ai.tools import SCREEN_TOOLS
from lab_os.hub import hub_devices, live
from lab_os.hub.hub_devices import HUB_DEVICES, DeviceError, HubDevices, NoPage, Screen, Window
from lab_os.hub.live import LIVE_MODE
from lab_os.hub.room import set_up
from lab_os.hub.screen_locks import FULL, UNLOCKED, VISITOR, ScreenLocks
from lab_os.hub.screens import ScreensDesk
from lab_os.hub.server import BRAIN
from lab_os.simulation import FakeDevice
from lab_os.teleop.server import DRIVE_FROM

PI, DESK, PHONE, QUEST = "10.0.0.5", "10.0.0.6", "10.0.0.7", "10.0.0.8"
VIEWS = {"teleop": "Arm Control", "monitor": "Monitor", "remote": "Phone Remote", "xr": "VR Hub"}
PATHS = {"/arm-control": "teleop", "/monitor": "monitor", "/remote": "remote", "/xr": "xr"}
LOCKED = "This screen is locked to Arm Control."


@pytest.fixture(autouse=True)
def addresses(monkeypatch):
    def remote(request):
        said = re.search(r"at/([\d.]+)", request.headers.get("User-Agent", ""))
        return said.group(1) if said else "127.0.0.1"

    monkeypatch.setattr(web.BaseRequest, "remote", property(remote))


def at(address: str, agent: str = "") -> dict:
    return {"User-Agent": f"{agent} at/{address}"}


class Page(NoPage):
    """A window's page that keeps what the brain sent it."""

    def __init__(self):
        self.got: list[dict] = []

    async def send_str(self, data: str) -> None:
        self.got.append(json.loads(data))

    def last(self, kind: str) -> dict:
        return [m for m in self.got if m["type"] == kind][-1]


def window(hub, wid, device, address, showing=None, stage="hub", **more) -> Window:
    w = Window(wid, device, Page(), address, stage=stage, showing=showing, **more)
    hub.windows[wid] = w
    return w


def make_hub() -> HubDevices:
    return HubDevices(lambda: VIEWS, page_ids=lambda: PATHS)


@pytest.fixture
def hub():
    made = make_hub()
    window(made, "w-pi", "pi", PI, "teleop")
    window(made, "w-desk", "desk", DESK)
    window(made, "w-brain", "brain", "127.0.0.1", here=True)
    return made


# ---------- the three modes


async def test_unlocked_is_as_before(hub):
    await hub.open_on("monitor", "desk", asker=Screen(PI, "pi"))
    await hub.close_on("pi", "w-pi", asker=Screen(DESK, "desk"))
    assert hub.windows["w-desk"].showing == "monitor" and hub.windows["w-pi"].showing is None
    assert all(d["lock"] is None for d in hub.listing())


async def test_visitor_lock_keeps_the_person_there_and_lets_others_change_it(hub):
    await hub.set_lock("pi", VISITOR)
    pi, me = hub.windows["w-pi"], Screen(PI, "pi")
    assert pi.ws.last("lock")["lock"] == {"mode": "visitor", "id": "teleop", "title": "Arm Control"}
    for change in (
        lambda: hub.open_on("monitor", "pi", asker=me),
        lambda: hub.open_on("monitor", "desk", asker=me),
        lambda: hub.close_on("pi", "w-pi", asker=me),
        lambda: hub.to_start(["w-desk"], asker=me),
        lambda: hub.start(asker=me),
    ):
        with pytest.raises(DeviceError, match=re.escape(LOCKED)):
            await change()
    # another name in the page's address does not help
    assert hub.may_change(Screen(PI, "desk")) == LOCKED
    # another device, the Command Center and an AI tool put another activity on it: still locked
    await hub.open_on("monitor", "pi", window="w-pi", asker=Screen(DESK, "desk"))
    assert pi.ws.last("open")["lock"]["title"] == "Monitor"
    assert hub.may_change(me) == "This screen is locked to Monitor."
    await hub.close_on("pi", "w-pi")
    assert pi.ws.last("close")["lock"]["id"] == "hub"
    await hub.to_start(["w-pi"])
    assert pi.ws.last("idle")["lock"]["id"] == "start"
    await hub.start()
    assert pi.ws.last("start")["lock"]["id"] == "hub"
    assert hub.lock_of(pi).mode == VISITOR


async def test_fully_locked_changes_for_nobody(hub, monkeypatch):
    await hub.set_lock("pi", FULL)
    pi = hub.windows["w-pi"]
    for asker in (None, Screen("127.0.0.1"), Screen(DESK, "desk")):
        with pytest.raises(DeviceError, match="pi is Fully Locked to Arm Control"):
            await hub.open_on("monitor", "pi", window="w-pi", asker=asker)
        with pytest.raises(DeviceError, match="Unlock it in the Command Center first"):
            await hub.close_on("pi", "w-pi", asker=asker)
    # a change of several screens leaves it out, and the answer names it
    window(hub, "w-new", "newline", "10.0.0.9", "monitor")
    await hub.set_lock("newline", VISITOR)
    ids = ["w-pi", "w-new", "w-desk"]
    assert hub.left_out("hub", ids) == " Left out, because they are Fully Locked: pi."
    assert await hub.to_start(ids) == 2
    assert (pi.stage, pi.showing) == ("hub", "teleop") and hub.windows["w-new"].stage == "start"
    monkeypatch.setattr(
        "lab_os.hub.room.load_layout", lambda: [("pi", "teleop"), ("newline", "monitor")]
    )
    r = await set_up(hub)
    assert [o["device"] for o in r["opened"]] == ["newline"]
    assert r["skipped"][0]["device"] == "pi" and "Fully Locked" in r["message"]
    said, _ = await ScreensDesk(lambda: hub).call(
        "show_on_screens", True, '{"page": "monitor", "screens": ["pi"]}'
    )
    assert "Fully Locked" in said and pi.showing == "teleop"
    # a locked start screen: Start All leaves it out too
    away = window(hub, "w-start", "pi2", "10.0.0.11", stage="start")
    await hub.set_lock("pi2", FULL)
    assert "pi2" in hub.left_out("start")
    await hub.start()
    assert away.stage == "start"


async def test_the_room_is_not_set_up_from_a_locked_screen(hub):
    await hub.set_lock("pi", VISITOR)
    r = await set_up(hub, Screen(PI, "pi"))
    assert not r["ok"] and r["message"] == LOCKED


# ---------- where a person sets it


async def test_only_the_command_center_locks(aiohttp_client):
    client = await aiohttp_client(make_app())
    pi = await client.ws_connect("/ws/hub-device?device=pi", headers=at(PI))
    assert (await pi.receive_json(timeout=2))["locked"] is False
    await pi.send_json({"type": "hello", "stage": "hub", "showing": "teleop"})
    here = await client.ws_connect("/ws/hub-device?device=brain")
    await here.send_json({"type": "hello", "stage": "hub", "showing": None})
    await settle(client)
    url, both = "/api/command-center/lock", {"devices": ["pi", "brain"], "mode": "visitor"}
    refused = await client.post(url, json=both, headers=at(DESK))
    assert refused.status == 403
    r = await (await client.post(url, json=both)).json()
    assert r["ok"] and r["locked"] == ["pi"]
    assert "The brain's own computer has no screen lock." in r["message"]
    assert (await next_of(pi, "lock"))["lock"]["title"] == "Arm Control"
    only = await client.post(url, json={"devices": ["brain"], "mode": "full"})
    assert only.status == 400
    assert (await client.post(url, json={"devices": ["pi"], "mode": "shut"})).status == 400
    listed = {
        d["name"]: d for d in (await (await client.get("/api/hub-devices")).json())["devices"]
    }
    assert listed["pi"]["lock"] == {"mode": "visitor", "title": "Arm Control"}
    assert listed["brain"]["lock"] is None
    # the locked device cannot unlock itself; the Command Center can
    out = {"devices": ["pi"], "mode": "unlocked"}
    assert (await client.post(url, json=out, headers=at(PI))).status == 403
    assert (await (await client.post(url, json=out)).json())["ok"]
    assert (await next_of(pi, "lock"))["lock"] is None
    await pi.close()
    await here.close()


async def test_no_ai_tool_locks_and_ai_can_read_it(hub):
    app = make_app()
    names = {t.name for t in await app[LIVE_MODE].server.list_tools()}  # every tool of the brain
    names |= {t["function"]["name"] for t in app[BRAIN].chat.actions.tools(True)}
    assert "hub_screens" in names and not [n for n in names if "lock" in n]
    assert not [s for s in hub_devices.SETTINGS if "lock" in s]  # change_device_setting
    await hub.set_lock("pi", FULL)
    assert "- pi [Fully Locked, to Arm Control]: Arm Control" in hub.summary("desk")


async def test_the_way_the_page_asks_does_not_matter(aiohttp_client):
    """Open on…, close, the start screens and the room, from a locked device: all refused."""
    app = make_app()
    client = await aiohttp_client(app)
    hub = app[HUB_DEVICES]
    window(hub, "w-pi", "pi", PI, "teleop")
    window(hub, "w-desk", "desk", DESK, "monitor")
    await hub.set_lock("pi", VISITOR)
    for url, body in (
        ("open", {"module": "monitor", "device": "desk", "window": "w-desk", "from": "desk"}),
        ("close", {"device": "desk", "window": "w-desk"}),
        ("start", {}),
        ("idle", {"windows": ["w-desk"]}),
    ):
        r = await client.post(f"/api/hub-devices/{url}", json=body, headers=at(PI))
        assert r.status == 400 and (await r.json())["message"] == LOCKED, url
    r = await client.post("/api/room/setup", headers=at(PI))
    assert (await r.json())["message"] == LOCKED
    assert hub.windows["w-desk"].showing == "monitor"


# ---------- it stays locked


async def test_a_restart_of_the_brain_and_of_the_device(hub):
    window(hub, "w-pi2", "pi", PI, "monitor", screen={"left": 1920.0, "top": 0.0})
    await hub.set_lock("pi", VISITOR)
    again = make_hub()  # a new brain reads the same file
    # the device started again: new window ids, and each monitor has its own activity
    right = window(again, "w-new1", "pi", PI, stage="start", screen={"left": 1920.0, "top": 0.0})
    left = window(again, "w-new2", "pi", PI, stage="start", screen={"left": 0.0, "top": 0.0})
    for w, title in ((right, "Monitor"), (left, "Arm Control")):
        await again._hold(w, at_once=True)  # its hello
        assert w.ws.last("lock")["lock"]["title"] == title
    # one more window of the device is locked too
    more = window(again, "w-more", "pi", PI)
    assert again.lock_message(more)["id"] in ("teleop", "monitor")
    await again.set_lock("pi", UNLOCKED)
    assert not ScreenLocks().locks


async def test_a_lock_that_cannot_be_kept_is_not_set(hub, tmp_path):
    (tmp_path / "file").write_text("")
    hub.locks = ScreenLocks(lambda: tmp_path / "file" / "locks.yaml")
    with pytest.raises(OSError):
        await hub.set_lock("pi", FULL)
    assert hub.lock_of(hub.windows["w-pi"]) is None


async def test_a_page_that_leaves_is_sent_back(hub, monkeypatch):
    monkeypatch.setattr(hub_devices, "HOLD_S", 0.02)
    await hub.set_lock("pi", VISITOR)
    pi = hub.windows["w-pi"]
    pi.ws.got.clear()
    hub.apply_state(pi, {"stage": "hub", "showing": None})  # it changes pages: a moment of nothing
    await hub._hold(pi)
    hub.apply_state(pi, {"stage": "hub", "showing": "teleop"})
    await hub._hold(pi)
    await asyncio.sleep(0.05)
    assert not pi.ws.got
    hub.apply_state(pi, {"stage": "hub", "showing": "monitor"})
    await hub._hold(pi)
    await asyncio.sleep(0.05)
    assert pi.ws.last("lock")["lock"]["id"] == "teleop"


async def test_the_locked_hub(hub, monkeypatch):
    """Its start screen starts, its conversation opens; a page does not stay."""
    monkeypatch.setattr(hub_devices, "HOLD_S", 0.02)
    w = window(hub, "w-hub", "pi2", "10.0.0.11", stage="start")
    await hub.set_lock("pi2", VISITOR)
    assert hub.may_change(Screen("10.0.0.11")) == "This screen is locked to the hub."
    hub.apply_state(w, {"stage": "hub", "showing": None})
    await hub._hold(w)
    await asyncio.sleep(0.05)
    assert w.ws.last("lock")["lock"]["id"] == "hub"
    lock = hub.lock_of(w)
    hub.apply_state(w, {"stage": "hub", "showing": "chat"})
    assert hub._on_its_activity(w, lock)
    hub.apply_state(w, {"stage": "hub", "showing": "monitor"})
    assert not hub._on_its_activity(w, lock)


async def test_a_start_on_a_locked_screen_starts_no_other(aiohttp_client):
    app = make_app()
    client = await aiohttp_client(app)
    other = window(app[HUB_DEVICES], "w-desk", "desk", DESK, stage="start")
    pi = await client.ws_connect("/ws/hub-device?device=pi", headers=at(PI))
    await pi.send_json({"type": "hello", "stage": "start", "showing": None})
    await settle(client)
    await app[HUB_DEVICES].set_lock("pi", VISITOR)
    await pi.send_json({"type": "start", "how": "tap"})
    await settle(client)
    assert other.stage == "start"
    await app[HUB_DEVICES].set_lock("pi", UNLOCKED)
    await pi.send_json({"type": "start", "how": "tap"})
    await settle(client)
    assert other.stage == "hub"
    await pi.close()


async def test_a_typed_address_goes_back(aiohttp_client):
    app = make_app()
    client = await aiohttp_client(app)
    hub = app[HUB_DEVICES]
    window(hub, "w-pi", "pi", PI, "teleop")
    await hub.set_lock("pi", VISITOR)

    async def goes(path, address, agent=""):
        r = await client.get(path, headers=at(address, agent), allow_redirects=False)
        return r.headers.get("Location", "") if r.status == 302 else r.status

    assert await goes("/cameras", PI) == "/" and await goes("/settings", PI) == "/"
    assert await goes("/", PI) == 200 and await goes("/arm-control", PI) == 200
    assert await goes("/cameras", DESK) == 200 and await goes("/cameras", "127.0.0.1") == 200
    # what the page needs is no page: it comes as always
    assert await goes("/api/status", PI) == 200 and await goes("/theme.json", PI) == 200
    # a phone: its Phone Remote, or the page that it opened by its address
    android = "Mozilla/5.0 (Linux; Android 15) Chrome/141.0 Mobile Safari/537.36"
    window(hub, "w-ph", "phone", PHONE, "remote", remote=True, kind="remote")
    await hub.set_lock("phone", FULL)
    assert await goes("/pages", PHONE, android) == "/remote"
    assert await goes("/", PHONE, android) == 200
    window(hub, "w-ph2", "phone2", "10.0.0.12", "ai", remote=True, kind="page")
    await hub.set_lock("phone2", FULL)
    assert await goes("/", "10.0.0.12", android) == "/ai"
    assert await goes("/ai", "10.0.0.12", android) == 200
    # a page with no link to the device list asks by itself
    r = await client.get("/api/screen-lock?path=/cameras", headers=at(PI))
    out = await r.json()
    assert out["back"] == "/" and out["lock"]["title"] == "Arm Control"
    r = await client.get("/api/screen-lock?path=/cameras")
    assert await r.json() == {"lock": None, "back": ""}


async def test_a_new_name_and_a_new_address_keep_the_lock(hub, aiohttp_client):
    await hub.set_lock("pi", FULL)
    await hub.rename("pi", "pi-touch")
    assert hub.locks.find("pi-touch").mode == FULL and not hub.locks.find("pi")
    app = make_app()  # the same file: the router gave the device another address
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws/hub-device?device=pi-touch", headers=at("10.0.0.99"))
    assert (await ws.receive_json(timeout=2))["locked"] is True
    assert app[HUB_DEVICES].may_change(Screen("10.0.0.99")) == LOCKED
    assert app[HUB_DEVICES].may_change(Screen(PI)) == ""  # its old address is another device's
    await ws.close()


async def test_a_simulated_screen_does_not_go_to_its_start_screen():
    hub = HubDevices(lambda: VIEWS, idle_after_s=lambda: 0.02)
    fake = [FakeDevice("sim-pi", ((1280, 800),))]
    hub.simulate(fake)
    await hub.open_on("monitor", "sim-pi")
    await hub.set_lock("sim-pi", VISITOR)
    await asyncio.sleep(0.06)
    (w,) = hub.of("sim-pi")
    assert w.showing == "monitor"
    again = make_hub()
    again.simulate(fake)
    (w,) = again.of("sim-pi")
    assert (w.stage, w.showing) == ("hub", "monitor")
    assert again.may_change(Screen("127.0.0.1", "sim-pi")) == "This screen is locked to Monitor."


# ---------- the headset


async def test_the_headset(aiohttp_client):
    app = make_app()
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws/hub-device?device=quest&kind=xr", headers=at(QUEST))
    await ws.send_json({"type": "hello", "stage": "hub", "showing": None})
    await settle(client)
    hub = app[HUB_DEVICES]
    (w,) = hub.of("quest")
    assert w.view == "xr"
    await ws.send_json({"type": "state", "stage": "hub", "showing": "monitor"})
    await settle(client)
    await hub.set_lock("quest", VISITOR)
    assert (await next_of(ws, "lock"))["lock"]["id"] == "monitor"
    assert hub.may_change(Screen(QUEST)) == "This screen is locked to Monitor."
    with pytest.raises(DeviceError, match="a headset in the VR hub"):
        await hub.open_on("teleop", "quest")
    assert "a headset; no page can be opened on it" in hub.summary()
    await ws.close()


# ---------- the assistant, and what a lock does not change


async def test_the_assistant_opens_nothing_from_a_locked_screen(
    aiohttp_server,
    aiohttp_client,
    tmp_path,
    monkeypatch,
    key,  # noqa: F811
):
    monkeypatch.setattr(config, "assistant_full_access", lambda: True)
    script, seen = deque(), []
    app, _ = await chat_app(aiohttp_server, aiohttp_client, tmp_path, script, seen)
    hub = app[HUB_DEVICES]
    window(hub, "w-pi", "pi", PI, "teleop")
    desk_window = window(hub, "w-desk", "desk", DESK)
    await hub.set_lock("pi", VISITOR)
    chat = app[BRAIN].chat

    async def ask(address, device):
        return [
            ev
            async for ev in chat.ask(
                "open the Monitor", {"monitor": "Monitor"}, device=device, address=address
            )
        ]

    for name, args in (
        ("open_page", {"page": "monitor"}),
        ("show_on_screens", {"page": "monitor", "screens": ["desk"]}),
        ("open_on_device", {"view": "monitor", "device": "desk"}),
        ("set_up_room", {}),
        ("set_up_the_room", {}),
        ("bring_back", {"device": "desk", "window": "w-desk"}),
    ):
        assert name in SCREEN_TOOLS
        script.extend([("tool", name, args), ("words", "This screen is locked.")])
        events = await ask(PI, "pi")
        assert not [e for e in events if e["type"] == "open"], name
        result = [m for m in seen[-1]["messages"] if m["role"] == "tool"][-1]["content"]
        assert LOCKED in result, name
    assert desk_window.showing is None
    # every other request works, with the same tools as before the lock
    script.extend([("tool", "hub_screens", {}), ("words", "Two screens.")])
    await ask(PI, "pi")
    assert "Error" not in [m for m in seen[-1]["messages"] if m["role"] == "tool"][-1]["content"]
    locked_tools = offered(seen[-1])
    # asked at a third device: Visitor Lock lets it change, Fully Locked does not
    script.extend(
        [("tool", "open_on_device", {"view": "monitor", "device": "pi", "window": "w-pi"})]
    )
    script.append(("words", "Done."))
    await ask(DESK, "desk")
    assert hub.windows["w-pi"].showing == "monitor" and offered(seen[-1]) == locked_tools
    await hub.set_lock("pi", FULL)
    script.extend(
        [("tool", "open_on_device", {"view": "teleop", "device": "pi", "window": "w-pi"})]
    )
    script.append(("words", "It is locked."))
    await ask(DESK, "desk")
    assert hub.windows["w-pi"].showing == "monitor"


async def test_live_opens_nothing_from_a_locked_screen(desk, aiohttp_client):  # noqa: F811
    app = web.Application()
    app[LIVE_MODE] = desk
    live.add_routes(app)
    app.on_cleanup.append(lambda a: desk.close())
    asked = []
    desk.chat.locked = lambda address, device: asked.append((address, device)) or LOCKED
    client = await aiohttp_client(app)
    await begin(client)
    model = FakeService.made[0]
    model.call("c1", "open_page", page="monitor-so101")
    model.call("c2", "open_on_device")
    model.call("c3", "lab_status")
    await until(lambda: len(model.results) == 3)
    results = {call: text for call, text, _ in model.results}
    assert LOCKED in results["c1"] and LOCKED in results["c2"]
    assert results["c3"] == '{"result": "lab_status ran"}' and "open_on_device" not in desk.ran
    assert asked[0] == ("127.0.0.1", "desk")


async def test_a_lock_changes_no_permission(aiohttp_client):
    """May drive, May start and STOP are the same on a locked device, in each mode."""
    app = make_app(local_control_only=True, drive_from=frozenset({PI}))
    client = await aiohttp_client(app)
    hub = app[HUB_DEVICES]
    window(hub, "w-pi", "pi", PI, "teleop")
    window(hub, "w-desk", "desk", DESK, "teleop")
    for mode in (UNLOCKED, VISITOR, FULL):
        for name in ("pi", "desk"):
            await hub.set_lock(name, mode)
        assert app[DRIVE_FROM].listing() == {PI: "all"}
        for address, may in ((PI, True), (DESK, False)):
            ws = await client.ws_connect("/ws", headers=at(address))  # Arm Control
            assert (await next_of(ws, "status", lambda m: "may_drive" in m))["may_drive"] is may
            await ws.close()
        assert hub.may_start(hub.windows["w-pi"])


# ---------- the pages


def test_the_pages_keep_themselves_on_the_activity():
    web_dir, hub_dir = SRC / "web", SRC / "hub" / "web"
    lock = (web_dir / "lock.js").read_text()
    assert "This screen is locked to ${lock.title}." in lock and "badge.title = sentence()" in lock
    assert "h.onLock?.(m.lock, m.type)" in (web_dir / "device.js").read_text()
    design = (hub_dir / "design.html").read_text()
    ways = design.split("const WAYS_OUT = ")[1].split(";")[0]
    for way in ("#mods .mod", "#settings-btn", "#pages-btn", "#mod-send", ".side .panel"):
        assert way in ways, way
    assert "#stop-all" not in ways and "#mod-stop" not in ways and "resume" not in ways.lower()
    assert "if (S.lock) return;" in design.split("async function checkReset()")[1][:200]
    kit = (web_dir / "design" / "kit.js").read_text()
    assert "toHub.hidden = !!lock" in kit
    cc = (hub_dir / "command-center.js").read_text()
    for name in ("Unlocked", "Visitor Lock", "Fully Locked"):
        assert f'"{name}"' in cc
    vr = (hub_dir / "xr" / "hub.js").read_text()
    assert '["back", "settings", "module", "open"].includes(w.kind) && this.refuse(now)' in vr
