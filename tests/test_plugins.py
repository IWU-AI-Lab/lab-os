"""Issue #477: robots as plug-ins. Remove a kind from devices.yaml, and the brain starts without
its pages, tools and cards; add a kind (the sample plug-in in tests/sample_robot/), and the hub,
the Command Center and the System Map show it with no change to their code."""

import asyncio
import contextlib
import importlib
import json
import pkgutil

import pytest
import sample_robot
from mcp.server.mcpserver.exceptions import ToolError

from lab_os import logparts, plugins
from lab_os.devices import Device, Registry
from lab_os.hub import live_devices_api, server
from lab_os.hub.server import BRAIN, create_brain_app
from lab_os.motion_rules import load_rules
from lab_os.plugins import Page, RobotPlugin
from lab_os.robots.fake import FakeArm
from lab_os.stops import AI, ALL, MARKS
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.teleop.server import ROBOT_PLUGINS, STOP_DESK

LAB = {  # one device of each kind the lab has, and the shared fake arm
    "so101-white": Device("so101-white", "so101"),
    "so101-white-leader": Device("so101-white-leader", "so101-leader"),
    "xarm1": Device("xarm1", "xarm1s"),
    "raspbot1": Device("raspbot1", "raspbot"),
    "fake-arm": Device("fake-arm", "fake"),
}
# what each kind adds: its pages (address), its AI tools, its Diagnostics card's kind
ADDS = {
    "raspbot": (["/raspbot", "/monitor/raspbot"], ["raspbot_status", "raspbot_drive"], "robot"),
    "so101": (["/monitor/so101", "/training"], ["training_lelab"], None),
    "xarm": (["/monitor/xarm"], [], None),
}


def registry_without(*names: str) -> Registry:
    """The lab's devices less every device of these plug-ins' kinds."""
    kinds = {k for n in names for k in plugins.discover()[n].kinds}
    return Registry({n: d for n, d in LAB.items() if d.kind not in kinds})


def brain(registry: Registry, fakes=()):
    arm = FakeArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState())
    on = plugins.active(registry, fakes)
    return create_brain_app(loop, load_rules(), internet=None, plugins=on)


async def _seen(client) -> dict:
    hub = await (await client.get("/api/hub")).json()
    diag = await (await client.get("/api/diagnostics")).json()
    js = await (await client.get("/plugins.js")).text()
    tools = {t.name for t in await client.app[BRAIN].chat.tools.server.list_tools()}
    return {
        "pages": {p["path"] for p in hub["pages"]},
        "views": {v["page"] for v in hub["views"]},
        "cards": {d["kind"] for d in diag["devices"]},
        "names": {d["name"] for d in diag["devices"]},
        "js": js,
        "tools": tools,
    }


def test_the_three_kinds_are_plug_ins():
    found = plugins.discover()
    assert {"raspbot", "so101", "xarm"} <= set(found)
    assert [p.name for p in plugins.active(Registry(LAB))] == ["raspbot", "so101", "xarm"]
    assert plugins.for_kind("so101-leader").name == "so101"
    with pytest.raises(ValueError, match="No robot plug-in called nothing"):
        plugins.active(Registry(LAB), ["nothing"])


def _modules(package: str) -> list[str]:
    """The package and every module in it, imported (a module that needs an extra is left out)."""
    names = [package]
    path = importlib.import_module(package).__path__
    for info in pkgutil.walk_packages(path, package + "."):
        with contextlib.suppress(ImportError):  # an extra (lerobot): its name gets the tag still
            importlib.import_module(info.name)
        names.append(info.name)
    return names


@pytest.mark.parametrize("name", sorted(plugins._built_in()))
def test_each_plug_in_has_its_log_tag_and_summary_line(name):
    """Issue #604: a new plug-in cannot miss its terminal log tag or its startup summary line
    (docs/dev/add-a-robot.md). An arm plug-in has the ARM tag and the summary's Arms line."""
    package = f"lab_os.plugins.{name}"
    for module in _modules(package):
        assert logparts.tag_of(module) not in ("HUB", logparts.DEFAULT_TAG), module
    part = logparts.part_of(package)
    if plugins.discover()[name].arm_kinds:
        assert part.tag == "ARM"
    else:
        assert part.summary is not None, f"{name}: no startup summary line"
        assert part.tag != "ARM"


def test_a_plug_in_cannot_leave_out_stop():
    with pytest.raises(TypeError):
        RobotPlugin(name="x", title="X", kinds=("x",))  # no stop at all
    with pytest.raises(ValueError, match="every robot must stop"):
        RobotPlugin(name="x", title="X", kinds=("x",), stop=None)


@pytest.mark.parametrize(
    "removed", [("raspbot",), ("so101",), ("xarm",), ("raspbot", "so101", "xarm")]
)
async def test_the_brain_starts_with_a_kind_removed(aiohttp_client, removed):
    client = await aiohttp_client(brain(registry_without(*removed)))
    seen = await _seen(client)
    for name, (pages, tools, card) in ADDS.items():
        here = name not in removed
        for path in pages:
            assert (path in seen["pages"]) == here, (name, path)
            assert (path in seen["views"]) == here, (name, path)
            assert ((await client.get(path)).status == 200) == here, (name, path)
        for tool in tools:
            assert (tool in seen["tools"]) == here, (name, tool)
        assert (f'"name": "{name}"' in seen["js"]) == here
        if card:
            assert (card in seen["cards"]) == here
    assert (await client.get("/")).status == 200  # the hub itself always
    assert "move_joints" in seen["tools"]  # the shared arm tools stay (the fake arm)


async def test_with_no_raspbot_there_is_no_fake_one(aiohttp_client):
    """Before issue #477 the brain started a fake Raspbot when devices.yaml had none."""
    client = await aiohttp_client(brain(registry_without("raspbot")))
    seen = await _seen(client)
    assert not any("raspbot" in n for n in seen["names"])
    assert (await client.get("/api/cameras")).status == 200
    assert (await client.get("/api/live-devices")).status == 200


async def test_fake_turns_a_plug_in_on_with_its_fake_robot(aiohttp_client):
    client = await aiohttp_client(brain(registry_without("raspbot"), fakes=["raspbot"]))
    seen = await _seen(client)
    assert "/raspbot" in seen["pages"] and "raspbot_status" in seen["tools"]
    assert "robot" in seen["cards"]


async def test_a_sample_plug_in_shows_on_the_hub_command_center_and_system_map(
    aiohttp_client, monkeypatch
):
    plugins.register(sample_robot.PLUGIN)
    try:
        lab = Registry({**LAB, "sample1": Device("sample1", "sample-bot")})
        monkeypatch.setattr(server, "load_registry", lambda: lab)
        assert "sample" in [p.name for p in plugins.active(lab)]
        client = await aiohttp_client(brain(lab))
        seen = await _seen(client)
        # the hub: its page in All Pages and as a view ("Open on…"), with its icon
        assert "/sample" in seen["pages"] and "/sample" in seen["views"]
        hub = await (await client.get("/api/hub")).json()
        assert {"id": "sample", "title": "Sample Control", "page": "/sample", "icon": "i-pi"} in (
            hub["views"]
        )
        assert "Sample Control" in await (await client.get("/sample")).text()
        # the Command Center: its device (live list, Diagnostics) and its module for that device
        await live_devices_api.look_at_devices(client.app)  # (the brain's own look may come later)
        live = await (await client.get("/api/live-devices")).json()
        assert any(d["id"] == "sample1" and d["model"] == "sample-bot" for d in live["devices"])
        assert "sample1" in seen["names"]
        on = json.loads(seen["js"].split("export const PLUGINS = ")[1].split(";\nexport")[0])
        sample = next(p for p in on if p["name"] == "sample")
        assert sample["kinds"] == ["sample-bot"] and sample["modules"] == ["sample"]
        # the System Map: its 3D model by its kind, served from its own folder
        assert '"sample-bot": "/plugins/sample/model.js"' in seen["js"]
        assert (await client.get("/plugins/sample/model.js")).status == 200
        # its AI tool, its own STOP, and the brain's stop at its end
        assert "sample_status" in seen["tools"]
        bot, desk = client.app[sample_robot.BOTS]["sample1"], client.app[STOP_DESK]
        call = client.app[BRAIN].chat.tools.server.call_tool
        assert "sample1" in desk.names()
        await call("sample_drive", {})
        for button in ("sample1", ALL, AI):  # nobody knows who drives it: Stop AI stops it too
            before = bot.stops
            desk.stop([button])
            await asyncio.sleep(0.05)
            assert bot.stops == before + 1
            with pytest.raises(ToolError, match=MARKS.stop_name(button)):
                await call("sample_drive", {})
            desk.resume([button])
        await call("sample_drive", {})
        assert bot.drives == 2
        before = bot.stops
        await plugins.stop_every_robot(client.app, client.app[ROBOT_PLUGINS])
        assert bot.stops == before + 1
    finally:
        plugins.unregister("sample")
    assert "sample" not in plugins.discover()


def test_the_pages_list_puts_the_plug_ins_after_monitor():
    from lab_os.hub.server import pages_now

    on = plugins.active(Registry(LAB))
    paths = [p for p, _, _ in pages_now(on)]
    at = paths.index("/monitor")
    assert paths[at + 1 : at + 6] == [
        "/raspbot",
        "/monitor/raspbot",
        "/monitor/so101",
        "/training",
        "/monitor/xarm",
    ]
    none = [p for p, _, _ in pages_now([])]
    assert "/raspbot" not in none and "/monitor/so101" not in none


def test_a_page_is_its_plug_ins_and_check_only_reads(tmp_path):
    p = plugins.discover()["raspbot"]
    assert all(isinstance(pg, Page) for pg in p.pages)
    assert isinstance(p.check(), list)  # what is missing here: only reads
