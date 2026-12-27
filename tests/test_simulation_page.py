"""The test mode, part 2 (issue #564): the Simulation page's fake devices with screens, their
microphones and speakers, the robots and cameras plugged in or not, a tab for each screen, and
Reset. No hardware."""

import asyncio
import shutil

import pytest
from robots_of import the_car

from lab_os import REPO_ROOT, camera_feed, config, devices, settings, simulation, venues
from lab_os.hub import live_devices_api, room, server
from lab_os.hub.hub_devices import HUB_DEVICES, HubDevices, NoPage
from lab_os.hub.live_devices import SeenStore
from lab_os.motion_rules import load_rules
from lab_os.plugins.raspbot import driver as raspbot
from lab_os.robots.fake import FakeArm
from lab_os.teleop.arms import Arms
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.theme import load_theme

WEB = REPO_ROOT / "src" / "lab_os"


@pytest.fixture
def lab(tmp_path):
    """A copy of the lab's place (its devices.yaml and room.yaml), with its own local/ folder."""
    folder = tmp_path / "lab"
    folder.mkdir()
    for name in ("place.yaml", "devices.yaml", "room.yaml"):
        shutil.copyfile(REPO_ROOT / "config" / name, folder / name)
    config.use(folder)
    return folder


@pytest.fixture
def sim(lab):
    config.start_simulation()
    return lab


def brain(sim_folder):
    white, green = FakeArm(name="so101-white"), FakeArm(name="so101-green")
    white.connect()
    green.connect()
    loop = TeleopLoop(arm=white, inputs=InputState())
    arms = Arms(loop, TeleopLoop(arm=green, inputs=InputState()))
    return server.create_brain_app(
        arms,
        load_rules(),
        internet=None,
        seen_devices=SeenStore(lambda: sim_folder / "seen.yaml"),
        robots={"raspbot": raspbot.from_registry(devices.load_registry())},
    )


# ---------- the fake devices ----------
def test_the_start_set_is_the_rooms_devices(sim):
    st = simulation.state()
    names = [d.name for d in st.devices]
    assert names == [n for n, _ in room.load_layout()]
    sizes = {d.name: d.screens for d in st.devices}
    assert sizes["newline"] == [(1600, 900)]
    assert sizes["pi-1"] == [(800, 480)]
    assert sizes["win-1"] == [(1920, 1080)]
    assert all(d.mic and d.speaker for d in st.devices)


def test_the_presets():
    sizes = {p["id"]: (p["width"], p["height"]) for p in simulation.PRESETS}
    assert sizes["newline"] == (1600, 900) and sizes["pi-touch"] == (800, 480)
    assert sizes["desktop"] == (1920, 1080) and sizes["phone"] == (412, 915)
    assert "quest" in sizes


def test_a_change_is_kept_in_the_test_folder_only(sim):
    simulation.set_devices([{"name": "desk", "screens": [{"width": 1600, "height": 900}]}])
    assert (sim / "simulation" / simulation.FILE_NAME).is_file()
    assert not (sim / "local").exists()
    simulation._cache = None  # read again from the file
    assert [d.name for d in simulation.state().devices] == ["desk"]


@pytest.mark.parametrize(
    "devices, why",
    [
        ([{"name": "Bad Name", "screens": [{"width": 800, "height": 480}]}], "not a device name"),
        ([{"name": "a", "screens": []}], "1 to 4 screens"),
        ([{"name": "a", "screens": [{"width": 50, "height": 480}]}], "from 200"),
        ([{"name": "a", "screens": [{"width": "x", "height": 480}]}], "whole number"),
        (
            [
                {"name": "a", "screens": [{"width": 800, "height": 480}]},
                {"name": "a", "screens": [{"width": 800, "height": 480}]},
            ],
            "Two devices",
        ),
    ],
)
def test_a_wrong_device_is_refused(sim, devices, why):
    with pytest.raises(simulation.SimulationError, match=why):
        simulation.set_devices(devices)


def test_no_fake_devices_outside_the_test_mode(lab):
    with pytest.raises(simulation.SimulationError):
        simulation.save(simulation.State())
    assert simulation.unplugged() == set()


# ---------- the screens: windows the brain keeps ----------
def two_screens():
    return [simulation.FakeDevice("desk", [(1600, 900), (800, 480)], mic=False)]


def test_each_screen_is_a_window_with_its_size():
    hub = HubDevices(lambda: {"teleop": "Arm Control"})
    hub.simulate(two_screens())
    (d,) = hub.listing()
    assert d["name"] == "desk" and d["simulated"] is True
    sizes = [(w["screen"]["width"], w["screen"]["height"]) for w in d["windows"]]
    assert sizes == [(1600, 900), (800, 480)]
    assert [w["label"] for w in d["windows"]] == ["left monitor", "right monitor"]
    hub.simulate([simulation.FakeDevice("desk", [(1920, 1080)])])  # one screen, another size
    (d,) = hub.listing()
    assert [w["screen"]["width"] for w in d["windows"]] == [1920]
    hub.simulate([])
    assert hub.listing() == []


async def test_open_on_and_the_room_reach_a_screen_with_no_tab():
    hub = HubDevices(lambda: {"teleop": "Arm Control", "ai": "AI Control"})
    hub.simulate([simulation.FakeDevice("pi-1", [(800, 480)])])
    r = await hub.open_on("teleop", "pi-1")
    assert r["ok"] and hub.windows["sim-pi-1-1"].showing == "teleop"
    assert isinstance(hub.windows["sim-pi-1-1"].ws, NoPage)


async def test_a_screen_with_no_tab_goes_back_to_its_start_screen():
    hub = HubDevices(lambda: {"teleop": "Arm Control"}, idle_after_s=lambda: 0.05)
    hub.simulate([simulation.FakeDevice("pi-1", [(800, 480)])])
    assert await hub.start(sender="desk") == 1
    w = hub.windows["sim-pi-1-1"]
    assert w.stage == "hub"
    await asyncio.sleep(0.15)
    assert w.stage == "start" and w.showing is None


async def test_the_tab_takes_the_screen_over_and_shows_what_it_showed(sim, aiohttp_client):
    app = brain(sim)
    simulation.set_devices([{"name": "desk", "screens": [{"width": 800, "height": 480}]}])
    hub = app[HUB_DEVICES]
    hub.simulate(simulation.state().devices)
    client = await aiohttp_client(app)
    await hub.open_on("teleop", "desk")
    ws = await client.ws_connect("/ws/hub-device?device=desk&window=sim-desk-1")
    welcome = await ws.receive_json()
    assert welcome["window"] == "sim-desk-1"
    screen = {"left": 0, "top": 0, "width": 2560, "height": 1440, "ratio": 2}
    await ws.send_json({"type": "hello", "stage": "start", "showing": None, "screen": screen})
    seen = []
    while not any(m.get("type") == "open" for m in seen):
        seen.append(await asyncio.wait_for(ws.receive_json(), 2))
    assert next(m for m in seen if m["type"] == "open")["module"] == "teleop"
    w = hub.windows["sim-desk-1"]
    assert w.tab and len(hub.of("desk")) == 1
    assert w.screen["width"] == 800  # its own size, not the computer's monitor
    await ws.close()
    for _ in range(50):
        if not w.tab:
            break
        await asyncio.sleep(0.02)
    assert not w.tab and isinstance(w.ws, NoPage) and "sim-desk-1" in hub.windows


# ---------- the page and its endpoints ----------
async def test_the_page_is_only_in_the_test_mode(lab, aiohttp_client):
    arm = FakeArm()
    arm.connect()
    app = server.create_brain_app(TeleopLoop(arm=arm, inputs=InputState()), load_rules())
    client = await aiohttp_client(app)
    assert (await client.get("/simulation")).status == 404
    pages = (await (await client.get("/api/hub")).json())["pages"]
    assert "/simulation" not in {p["path"] for p in pages}


async def test_the_page_lists_and_changes_the_fake_devices(sim, aiohttp_client):
    app = brain(sim)
    client = await aiohttp_client(app)
    assert "Fake devices" in await (await client.get("/simulation")).text()
    assert "sim-window" in await (await client.get("/simulation/screen?device=newline")).text()
    pages = (await (await client.get("/api/hub")).json())["pages"]
    assert "/simulation" in {p["path"] for p in pages}  # All Pages lists it
    st = await (await client.get("/api/simulation")).json()
    assert {d["name"] for d in st["devices"]} >= {"newline", "pi-1"}
    assert {r["name"] for r in st["robots"]} >= {"so101-white", "so101-green", "raspbot1"}
    hubs = (await (await client.get("/api/hub-devices")).json())["devices"]
    assert {"newline", "pi-1"} <= {d["name"] for d in hubs}  # each one has the hub open
    body = {
        "devices": [{"name": "desk", "screens": [{"width": 1600, "height": 900}]} | {"mic": False}]
    }
    r = await client.post("/api/simulation/devices", json=body)
    assert (await r.json())["devices"][0]["mic"] is False
    hubs = (await (await client.get("/api/hub-devices")).json())["devices"]
    assert [d["name"] for d in hubs] == ["desk"]
    assert hubs[0]["no_mic"] == "No microphone is plugged in." and hubs[0]["simulated"]
    live = await (await client.get("/api/live-devices")).json()
    screen = next(d for d in live["devices"] if d["id"] == "screen:desk")
    assert screen["simulated"] and screen["via"] == "Simulated"
    bad = await client.post("/api/simulation/devices", json={"devices": [{"name": "A B"}]})
    assert bad.status == 400 and not (await bad.json())["ok"]


async def test_unplug_a_robot_and_a_camera(sim, aiohttp_client):
    app = brain(sim)
    client = await aiohttp_client(app)
    for name in ("so101-green", "so101-white-cam-stand", "raspbot1"):
        r = await client.post("/api/simulation/plug", json={"name": name, "plugged": False})
        assert (await r.json())["ok"]
    arms = app[server.ARMS]
    assert arms.left.arm.plugged is False and arms.right.arm.plugged is True
    assert the_car(app).desk.bot.connected is False
    with pytest.raises(LookupError, match="plugged in"):
        devices.camera_device("so101-white-cam-stand")
    assert not camera_feed.TestPicture("so101-white-cam-stand").grab()
    got = {d["id"] for d in live_devices_api.live_entries(app, [], [], [], {})}
    assert "so101-white-cam-stand" not in got and "raspbot1" not in got
    await client.post("/api/simulation/plug", json={"name": "so101-green", "plugged": True})
    assert arms.left.arm.plugged is True
    r = await client.post("/api/simulation/plug", json={"name": "no-such-robot", "plugged": False})
    assert r.status == 400


async def test_reset_clears_the_test_folder_and_starts_again(sim, aiohttp_client):
    (sim / "local").mkdir()
    (sim / "local" / "hub-devices.yaml").write_text("devices: {}\n")
    config.start_simulation()  # copies the start point
    app = brain(sim)
    client = await aiohttp_client(app)
    folder = sim / "simulation"
    (folder / "place.yaml").write_text("name: Test lab\n")
    (folder / "logs").mkdir(exist_ok=True)
    (folder / "logs" / "brain.log").write_text("kept\n")
    await client.post("/api/simulation/devices", json={"devices": []})
    await client.post("/api/simulation/plug", json={"name": "so101-green", "plugged": False})
    r = await (await client.post("/api/simulation/reset", json={})).json()
    assert r["ok"] and "Reset" in r["message"]
    assert not (folder / "place.yaml").exists() and not (folder / simulation.FILE_NAME).exists()
    assert (folder / "logs" / "brain.log").read_text() == "kept\n"  # the open log stays
    assert (folder / "hub-devices.yaml").read_text() == "devices: {}\n"  # copied again
    assert (sim / "local" / "hub-devices.yaml").read_text() == "devices: {}\n"
    assert {d["name"] for d in r["devices"]} >= {"newline"}  # the room's devices again
    assert app[server.ARMS].left.arm.plugged is True


def test_reset_never_clears_the_real_folder(lab):
    (lab / "local").mkdir()
    (lab / "local" / "place.yaml").write_text("name: Real\n")
    with pytest.raises(simulation.SimulationError):
        simulation.reset()
    assert (lab / "local" / "place.yaml").is_file()


def test_the_pages_have_the_fake_microphone_and_speaker():
    hub = (WEB / "hub" / "web" / "design.html").read_text()
    assert '<script src="/web/sim-devices.js"></script>' in hub
    fake = (WEB / "web" / "sim-devices.js").read_text()
    assert '"audioinput"' in fake and "NotFoundError" in fake and "gain.value" in fake
    device = (WEB / "web" / "device.js").read_text()
    assert 'get("sim-window")' in device
    cc = (WEB / "hub" / "web" / "command-center.js").read_text()
    assert 'sub: d.simulated ? "Simulated"' in cc


async def test_reset_in_a_venue_that_is_only_in_the_test_mode(sim, aiohttp_client):
    """Issue #806: Reset deletes that venue's file, so the brain goes back to the normal values."""
    client = await aiohttp_client(brain(sim))
    r = await client.post("/api/venues/save-as", json={"name": "Only a Test"})
    assert (await r.json())["ok"], await r.text()
    settings.write("theme:clock", "12h")
    r = await client.post("/api/simulation/reset")
    assert r.status == 200, await r.text()
    assert config.venue() == "" and venues.ids() == [] and load_theme()["clock"] == "24h"
    assert (await (await client.get("/api/status")).json())["venue"] is None
