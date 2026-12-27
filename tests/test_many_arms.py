"""Any number of arms of any model (issue #784): a person chooses on Arm Control which one each hand
drives. Three simulated arms, one of them an xArm. No hardware."""

import asyncio
import json
import shutil
import subprocess

import pytest
from headless import launch
from mcp.server.mcpserver.exceptions import ToolError
from test_ai_task import call, ended, scripted, setup_for
from test_hub_server import VENUE, make_app
from test_ros2_plugin import until
from test_two_arms import args, controller, frame

from lab_os import config, devices, plugins
from lab_os.asker import for_task_robot
from lab_os.devices import Device
from lab_os.hub import new_arms
from lab_os.hub.app_state import AI_TASK, BRAIN, FIND_ARM, TOOLS
from lab_os.hub.server import create_brain_app
from lab_os.kinematics import kinematics_for
from lab_os.permissions import AUTO, PERMISSIONS, READ_ONLY
from lab_os.plugins import xarm
from lab_os.plugins.base import RobotPlugin
from lab_os.robots.fake import FakeArm
from lab_os.speeds import LIMITS
from lab_os.stops import AI, MARKS
from lab_os.teleop import cli as teleop_cli
from lab_os.teleop import server as srv
from lab_os.teleop.arms import Arms, CannotChoose
from lab_os.teleop.loop import InputState, Motion, TeleopLoop
from lab_os.teleop.mapping import ClutchMapper, MappingConfig
from lab_os.teleop.messages import parse_frame, parse_joint_frame
from lab_os.tools.robot import Refused
from lab_os.venues import Venue, load_venue

DT = 0.02
WHITE, GREEN, XARM = "so101-white", "so101-green", "xarm1"
NODE = shutil.which("node")


def loop_of(arm, inputs=None, kinematics=True):
    if not arm.connected:
        arm.connect()
    kin = kinematics_for(arm.model) if kinematics else None
    return TeleopLoop(
        arm=arm,
        inputs=inputs or InputState(),
        mapper=ClutchMapper(config=MappingConfig(), kinematics=kin),
        follow_deg_per_s=180.0,
    )


def three() -> Arms:
    """so101-white in the right hand, so101-green in the left hand, xarm1 in no hand."""
    arms = Arms(loop_of(FakeArm(name=WHITE)), loop_of(FakeArm(name=GREEN)))
    arms.add(loop_of(xarm.PLUGIN.simulated_arm(XARM)))
    return arms


def tick(arms, now, raw=None):
    if raw is not None:
        joints = raw["type"] == "joint_input"
        arms.inputs.update(parse_joint_frame(raw) if joints else parse_frame(raw), now=now)
    for loop in arms:
        loop.step(now, DT)


def drive(arms, start=0.0, x=0.1, ticks=40):
    """Both grips: let go, then held while the hands move. Returns the next time."""
    now = start
    tick(arms, now, frame(controller(), controller()))
    for i in range(ticks):
        now += DT
        at = controller(x=min(i * 0.005, x), grip=1.0)
        tick(arms, now, frame(at, at))
    return now + DT


def pan(arms, name):
    return arms.get(name).arm.read_joints()["shoulder_pan"]


def pans(arms):
    return {name: round(pan(arms, name), 2) for name in (WHITE, GREEN, XARM)}


# ---------- the hands ----------


def test_each_hand_drives_the_arm_that_was_chosen():
    arms = three()
    now = drive(arms)
    was = pans(arms)
    assert was[WHITE] > 2 and was[GREEN] > 2 and was[XARM] == 0.0
    arms.choose(WHITE, XARM)  # the grips are still held: nothing moves before a new one
    for i in range(20):
        tick(arms, now + i * DT, frame(*[controller(x=0.3, grip=1.0)] * 2))
    assert pans(arms)[GREEN] == was[GREEN] and pans(arms)[XARM] == 0.0
    assert arms.get(GREEN).frozen and arms.get(GREEN).arm.connected  # held, never let go of
    drive(arms, now + 1)
    assert pans(arms)[XARM] > 2 and pans(arms)[GREEN] == was[GREEN]


def test_the_keys_drive_only_the_right_hands_arm():
    arms = three()
    arms.choose(XARM, WHITE)
    for i in range(20):
        tick(arms, i * DT, {"type": "joint_input", "rates": {"shoulder_pan": 1.0 if i else 0.0}})
    moved = pans(arms)
    assert moved[XARM] > 1 and moved[WHITE] == moved[GREEN] == 0.0


@pytest.mark.parametrize(
    ("right", "left", "why"),
    [
        (WHITE, WHITE, "cannot be in both hands"),
        ("", WHITE, "Choose an arm for the Right Hand"),
        ("nobody", "", "nobody is not connected"),
        ("busy", "", "busy: Another program uses it"),
    ],
)
def test_a_choice_that_cannot_be_changes_nothing(right, left, why):
    arms = three()
    arms.waiting["busy"] = "Another program uses it: lelab (pid 42)."
    with pytest.raises(CannotChoose, match=why):
        arms.choose(right, left)
    assert [x.arm.name for x in arms.chosen] == [WHITE, GREEN]


def test_a_change_of_hands_while_one_arm_is_stopped():
    """The STOP is the arm's own: it stays with it in the other hand."""
    arms = three()
    MARKS.press(GREEN)
    try:
        arms.choose(GREEN, WHITE)
        was = pans(arms)
        now = drive(arms)
        assert pans(arms)[GREEN] == was[GREEN] and pans(arms)[WHITE] > 2
        assert arms.status()["stopped"]  # the right hand's arm says it
    finally:
        MARKS.clear()
    drive(arms, now + 1)
    assert pans(arms)[GREEN] > 2


def test_an_arm_unplugged_during_a_drive_does_not_stop_the_other_one():
    arms = three()
    now = drive(arms)
    arms.right.arm.plugged = False
    arms.right.check_link(now, force=True)
    before = pan(arms, GREEN)
    for i in range(20):
        tick(arms, now + i * DT, frame(*[controller(x=0.2, grip=1.0)] * 2))
    assert pan(arms, GREEN) > before
    white = next(c for c in arms.status()["choices"] if c["name"] == WHITE)
    assert white["hand"] == "right" and not white["connected"]  # "Not connected"
    arms.choose(GREEN)  # it is in no hand and not connected: not in the lists any more
    assert [c["name"] for c in arms.choices()] == [GREEN, XARM]


def test_an_open_arm_that_another_program_has_is_in_the_lists_with_the_reason():
    arms = three()
    arms.get(XARM).lend("The trained policy has it now.")
    choice = next(c for c in arms.choices() if c["name"] == XARM)
    assert choice["why"] == "The trained policy has it now."
    with pytest.raises(CannotChoose, match="The trained policy has it now"):
        arms.choose(XARM)


def test_speed_and_max_speed_stay_with_the_arm():
    arms = three()
    LIMITS.set_max(XARM, 0.2)
    arms.set_speed(0.6)  # the slider: the two hands' arms
    assert arms.get(XARM).speed_scale == 0.2  # its limit, not the slider
    arms.choose(GREEN, XARM)
    assert (arms.right.speed_scale, arms.left.speed_scale) == (0.6, 0.2)
    assert arms.slider == 0.6 and arms.get(WHITE).speed_scale == 0.6


def test_a_mode_that_one_arm_does_not_have_is_off_for_that_arm_only():
    arms = Arms(loop_of(FakeArm(name=WHITE)))
    arms.add(loop_of(FakeArm(name="blimp-arm"), kinematics=False))
    arms.choose("blimp-arm", WHITE)
    assert arms.modes() == ["relative", "one_to_one"]
    assert arms.set_mode("one_to_one") == "one_to_one"
    s = arms.status()
    assert (s["mode"], s["hand_mode"]) == ("relative", "one_to_one")
    assert s["mode_note"] == "blimp-arm has no 1:1 mode: it stays in relative mode."
    assert arms.left.mapper.config.mode == "one_to_one"
    arms.choose(WHITE)
    assert arms.status()["mode_note"] == ""


# ---------- from the pages ----------


async def answer(ws, right, left=""):
    await ws.send_json({"type": "choose_arms", "right": right, "left": left})
    async with asyncio.timeout(5):
        while (m := await ws.receive_json())["type"] != "arms_chosen":
            pass
    return m["message"]


async def test_only_a_page_that_may_drive_changes_the_hands(aiohttp_client, monkeypatch):
    arms = three()
    app = create_brain_app(arms, VENUE, internet=None, local_control_only=True)
    client = await aiohttp_client(app)
    page, monitor = await client.ws_connect("/ws"), await client.ws_connect("/ws?role=monitor")
    assert "Only a screen that may drive" in await answer(monitor, XARM)
    assert await answer(page, XARM, WHITE) == "" and arms.right.arm.name == XARM
    monkeypatch.setattr(srv, "is_local", lambda request: False)
    app[srv.DRIVE_FROM].add("127.0.0.1", [WHITE, GREEN])
    other = await client.ws_connect("/ws")
    assert XARM in await answer(other, GREEN, WHITE)  # the arm that leaves the hand counts too
    assert await answer(other, XARM, GREEN) == "" and arms.left.arm.name == GREEN


async def test_nobody_changes_the_hands_while_an_arm_is_driven(aiohttp_client):
    arms = three()
    app = create_brain_app(arms, VENUE, internet=None)
    client = await aiohttp_client(app)
    a, b = await client.ws_connect("/ws"), await client.ws_connect("/ws")
    await a.send_json(frame(controller(grip=0.0), controller()))
    await until(lambda: app[srv.CONTROL]["ws"] is not None)
    assert "has control" in await answer(b, XARM)
    assert await answer(a, GREEN, WHITE) == ""  # it has control, and no grip is held
    await a.send_json(frame(controller(grip=1.0), controller()))
    assert await answer(a, WHITE) == srv.SOMEBODY_DRIVES
    await a.send_json({"type": "session_end"})
    await until(lambda: app[srv.CONTROL]["ws"] is None)
    arms.get(XARM).start_motion(Motion(path=[{"shoulder_pan": 45.0}], deg_per_s=1.0))
    assert await answer(a, WHITE) == srv.AI_MOVES
    arms.get(XARM).stop()


async def test_every_page_has_every_arm(aiohttp_client):
    arms = three()
    client = await aiohttp_client(create_brain_app(arms, VENUE, internet=None))

    async def get(path):
        return await (await client.get(path)).json()

    names = {WHITE, GREEN, XARM}
    assert {a["name"] for a in (await get("/api/status"))["arms"]} == names
    assert names <= {d["id"] for d in (await get("/api/diagnostics"))["devices"]}
    assert names <= {d["name"] for d in (await get("/api/devices"))["devices"] if d["linked"]}
    assert names <= {r["robot"] for r in (await get("/api/speed"))["robots"]}
    ws = await client.ws_connect("/ws?role=monitor")
    async with asyncio.timeout(5):
        while (m := await ws.receive_json())["type"] != "status":
            pass
    assert [a["name"] for a in m["arms"]] == [WHITE, GREEN, XARM]
    assert [s["robot"] for s in m["speeds"]] == [WHITE, GREEN]  # Arm Control's own two


async def test_stop_is_for_the_two_hands_and_stop_all_for_every_arm(aiohttp_client):
    arms = three()
    app = create_brain_app(arms, VENUE, internet=None)
    await aiohttp_client(app)
    srv.handle_message(app, frame(controller(a=True), controller()))
    assert MARKS.stopped(WHITE) and MARKS.stopped(GREEN) and not MARKS.stopped(XARM)
    app[srv.STOP_DESK].resume([WHITE, GREEN])
    xarm_loop = arms.get(XARM)
    xarm_loop.start_motion(Motion(path=[{"shoulder_pan": 45.0}], deg_per_s=1.0))
    app[srv.STOP_DESK].stop([AI])
    assert xarm_loop.motion is None and xarm_loop.frozen
    app[srv.STOP_DESK].resume([AI])
    app[srv.STOP_DESK].stop(["all"])
    assert all(x.stops for x in arms) and all(MARKS.why_not(n) for n in arms.names())


@pytest.mark.parametrize("name", [WHITE, GREEN, XARM])
async def test_an_arms_own_stop_stops_no_other_arm(aiohttp_client, name):
    """Also an arm of the same model, and through the plug-in's own stop (so101-green has one)."""
    arms = three()
    arms.add(loop_of(xarm.PLUGIN.simulated_arm("xarm2")))
    app = create_brain_app(arms, VENUE, internet=None)
    await aiohttp_client(app)
    app[srv.STOP_DESK].stop([name])
    for p in app[srv.ROBOT_PLUGINS]:
        if p.live_kind == "arm":
            await p.stop(app, name)
    await asyncio.sleep(0.1)  # the plug-ins' own stops run in tasks
    assert {x.arm.name for x in arms if x.stops} == {name}


async def test_a_plug_ins_stop_with_no_name_stops_each_of_its_arms():
    arms = three()
    app = srv.create_app(arms)
    await plugins.discover()["so101"].stop(app, "")
    assert {x.arm.name for x in arms if x.stops} == {WHITE, GREEN}


# ---------- the AI ----------


@pytest.fixture
def auto():
    PERMISSIONS.load()
    before = PERMISSIONS.default
    PERMISSIONS.set_default(AUTO)
    yield
    PERMISSIONS.set_default(before)


@pytest.fixture
async def lab(aiohttp_client, auto):
    arms = three()
    app = create_brain_app(arms, VENUE, internet=None)
    PERMISSIONS.set_default(AUTO)
    await aiohttp_client(app)
    server = app[BRAIN].chat.tools.server

    async def use(tool, **kw):
        return json.loads((await server.call_tool(tool, kw)).content[0].text)

    return app, arms, use


async def test_an_ai_uses_an_arm_with_no_hand_by_its_name(lab):
    app, arms, use = lab
    was = pans(arms)
    await use("move_joints", joints={"shoulder_pan": 10}, arm=XARM)
    assert pan(arms, XARM) == pytest.approx(10, abs=1)
    assert pans(arms) | {XARM: 0} == was | {XARM: 0}
    for tool, kw in (("move_joints", {"joints": {"shoulder_pan": 1}}), ("arm_status", {})):
        with pytest.raises(ToolError, match=f"Give the arm's name in `arm`.*{XARM}"):
            await use(tool, **kw)
    with for_task_robot(GREEN):  # an AI task: its own arm
        assert (await use("arm_status"))["arm"] == GREEN
    for name in (WHITE, GREEN):  # one arm connected: that one
        arms.get(name).arm_connected = False
    assert app[TOOLS].pick().name == XARM


async def test_no_ai_moves_an_arm_while_a_person_drives_another_one(lab):
    app, arms, use = lab
    app[srv.CONTROL]["ws"] = object()
    with pytest.raises(ToolError, match="a person has control"):
        await use("gripper", open_pct=50, arm=XARM)
    app[srv.CONTROL]["ws"] = None


async def test_two_ai_requests_do_not_move_two_arms(lab):
    """Also between two moves of the first one, and the second one does not end the first."""
    app, arms, use = lab
    white, green = app[TOOLS].get(WHITE), app[TOOLS].get(GREEN)
    with arms.claim(WHITE):  # a pick_at that thinks between two of its moves
        with pytest.raises(Refused, match=f"an AI moves {WHITE} now"):
            await green.call("gripper", open_pct=50)
        assert app[TOOLS].calls.entries[-1]["outcome"] == "refused"
        assert (await white.call("gripper", open_pct=50))["result"] == "arrived"
        with pytest.raises(RuntimeError, match="one arm at a time"):
            arms.get(GREEN).start_motion(Motion(path=[{"gripper": 10.0}]))
        # a person can't drive either while the arm moves; reading is no move
        assert (await green.call("arm_status"))["arm"] == GREEN
    assert (await green.call("gripper", open_pct=50))["result"] == "arrived"


async def test_the_ai_mode_stays_with_the_arm(lab):
    _, arms, use = lab
    PERMISSIONS._own[XARM] = READ_ONLY
    try:
        arms.choose(XARM, WHITE)
        with pytest.raises(ToolError, match="Read-only"):
            await use("gripper", open_pct=50, arm=XARM)
        assert (await use("gripper", open_pct=50, arm=WHITE))["result"] == "arrived"
    finally:
        del PERMISSIONS._own[XARM]


# ---------- the arms that are connected ----------


class Finder(teleop_cli.ArmFinder):
    """The real rules, with software arms in place of the real ones."""

    def __init__(self, monkeypatch, there, used=()):
        super().__init__()
        self.there, self.used, self.opened = set(there), set(used), []
        real = teleop_cli._make_arm

        def make(name, venue):
            if name.startswith("fake"):
                return real(name, venue)
            self.opened.append(name)
            return FakeArm(name=name)

        monkeypatch.setattr(teleop_cli, "_make_arm", make)
        monkeypatch.setattr(devices, "arm_plugged_in", lambda d: d.name in self.there)
        monkeypatch.setattr(
            devices, "users_of", lambda p: ["lelab (pid 42)"] if GREEN in self.used else []
        )


@pytest.fixture
def looks_only_when_asked(monkeypatch):
    monkeypatch.setattr(new_arms, "EVERY_S", 3600)


async def test_arms_that_come_later_open_by_themselves_but_not_the_green_one(
    aiohttp_client, monkeypatch, looks_only_when_asked
):
    finder = Finder(monkeypatch, [])
    app = make_app(venue=load_venue("lab"), find_arm=finder)
    client = await aiohttp_client(app)
    arms = app[srv.ARMS]
    assert not await new_arms.take_new_arms(app)
    finder.there |= {WHITE, GREEN, XARM}
    assert await new_arms.take_new_arms(app)
    assert finder.opened == [WHITE, XARM] and arms.names() == ["fake-arm", WHITE, XARM]
    assert arms.right.arm.name == "fake-arm" and arms.left is None  # no hand changed
    assert app[srv.LOCAL_CONTROL_ONLY]["on"]  # a real arm: only the listed screens drive
    assert arms.waiting == {GREEN: ""} and arms.get(XARM).frozen
    page = await client.ws_connect("/ws")
    assert await answer(page, WHITE, GREEN) == ""  # a person chooses it: now it opens
    assert finder.opened[-1] == GREEN and arms.left.arm.name == GREEN
    assert await answer(page, WHITE) == "" and arms.get(GREEN).arm.connected  # it stays open


async def test_a_green_arm_that_lelab_uses_stays_closed(
    aiohttp_client, monkeypatch, looks_only_when_asked
):
    finder = Finder(monkeypatch, [GREEN], used=[GREEN])
    app = make_app(venue=load_venue("lab"), find_arm=finder)
    client = await aiohttp_client(app)
    await new_arms.take_new_arms(app)
    page = await client.ws_connect("/ws")
    assert "lelab (pid 42)" in await answer(page, GREEN)
    assert finder.opened == [] and GREEN not in app[srv.ARMS]
    choice = next(c for c in app[srv.ARMS].choices() if c["name"] == GREEN)
    assert "lelab (pid 42)" in choice["why"]


@pytest.mark.parametrize("robots", [[], [WHITE], [GREEN]], ids=["none", "another", "only-it"])
async def test_a_screen_without_the_permission_does_not_open_the_green_arm(
    aiohttp_client, monkeypatch, looks_only_when_asked, robots
):
    """The brain runs on the software arm, which every screen may drive. The green arm must not open
    for a choice that is refused after it."""
    finder = Finder(monkeypatch, [GREEN])
    app = make_app(venue=load_venue("lab"), find_arm=finder)
    client = await aiohttp_client(app)
    await new_arms.take_new_arms(app)
    monkeypatch.setattr(srv, "is_local", lambda request: False)
    if robots:
        app[srv.DRIVE_FROM].add("127.0.0.1", robots)
    assert not app[srv.LOCAL_CONTROL_ONLY]["on"]
    page = await client.ws_connect("/ws")
    async with asyncio.timeout(5):
        while (m := await page.receive_json())["type"] != "status":
            pass
    assert (GREEN in m["may_drive_arms"]) == (GREEN in robots)  # the lists say it too
    assert "Only a screen that may drive" in await answer(page, GREEN)  # fake-arm leaves the hand
    assert finder.opened == [] and GREEN not in app[srv.ARMS]
    said = await answer(page, "fake-arm", GREEN)  # the left hand is free: only the green arm counts
    assert (said == "") == (GREEN in robots)
    assert finder.opened == ([GREEN] if GREEN in robots else [])


async def test_the_green_arm_opens_for_an_ai_task(
    aiohttp_client, aiohttp_server, monkeypatch, looks_only_when_asked
):
    finder = Finder(monkeypatch, [GREEN])
    app = make_app(venue=load_venue("lab"), find_arm=finder)
    client = await aiohttp_client(app)
    await new_arms.take_new_arms(app)
    task = app[AI_TASK]
    task.settings = lambda: config.AI_TASKS_DEFAULTS | {"on": True}
    model = await aiohttp_server(scripted([call("finish", result="done", summary="Ok.")], []))
    setup = setup_for(model)
    task.setups = lambda: {"arm": setup}
    assert GREEN in [r["name"] for r in task.status()["robots"]]
    with pytest.raises(ToolError, match="A person opens it"):  # an AI does not open it
        await app[BRAIN].chat.tools.server.call_tool("arm_status", {"arm": GREEN})
    body = {"task": "Look", "model": "arm", "robot": GREEN}
    assert (await client.post("/api/ai-task/start", json=body)).status == 200
    assert (await ended(task))["result"] == "done"
    assert finder.opened == [GREEN] and app[srv.ARMS].get(GREEN).hand == ""


async def test_an_arm_that_does_not_open_says_why(
    aiohttp_client, monkeypatch, looks_only_when_asked
):
    finder = Finder(monkeypatch, [XARM])

    def broken(name, venue):
        raise OSError("open failed")

    app = make_app(venue=load_venue("lab"), find_arm=finder)
    await aiohttp_client(app)
    monkeypatch.setattr(teleop_cli, "_make_arm", broken)
    assert not await new_arms.take_new_arms(app)
    assert "open failed" in app[srv.ARMS].waiting[XARM]


async def test_an_arm_that_the_venue_does_not_list_is_not_active(monkeypatch):
    finder = Finder(monkeypatch, [XARM])
    finder.look(Venue("home", (WHITE,), True), [])
    assert finder.to_open == [] and "active_devices" in finder.waiting[XARM]


@pytest.mark.parametrize(
    ("options", "arm", "finds"),
    [
        (["--arm", "fake"], "fake-arm", False),
        (["--arm", "fake-xarm1"], "fake-xarm1", False),
        (["--fake", "xarm"], "fake-xarm1", False),
        (["--fake", "so101"], "fake-arm", False),
        (["--fake", "raspbot"], "fake-arm", False),
        ([], WHITE, True),
        (["--arm", WHITE], WHITE, True),
    ],
)
def test_no_real_arm_opens_when_a_fake_one_was_asked_for(monkeypatch, options, arm, finds):
    from lab_os import cli

    finder = Finder(monkeypatch, [WHITE, GREEN, XARM])
    monkeypatch.setattr("asyncio.run", lambda coro: coro.close())
    seen, real = {}, cli.create_brain_app

    def spy(arms, venue, **kw):
        seen.update(kw, names=arms.names(), stand_in=arms.stand_in)
        return real(arms, venue, **kw)

    monkeypatch.setattr(cli, "create_brain_app", spy)
    cli.main(["serve", "--quiet", "--mcp-port", "0", *options])
    assert seen["names"][0] == arm and (seen["find_arm"] is not None) == finds
    if not finds:
        assert finder.opened == [] and seen["names"] == [arm] and not seen["stand_in"]


async def test_a_brain_with_a_fake_arm_offers_no_real_one(aiohttp_client, monkeypatch):
    """--arm fake: the green arm does not open for a choice or an AI task either."""
    finder = Finder(monkeypatch, [WHITE, GREEN, XARM])
    app = make_app(venue=load_venue("lab"), find_arm=None)
    client = await aiohttp_client(app)
    page = await client.ws_connect("/ws")
    for name in (WHITE, GREEN):
        assert "is not connected" in await answer(page, name)
    assert [c["name"] for c in app[srv.ARMS].choices()] == ["fake-arm"]
    assert GREEN not in [r["name"] for r in app[AI_TASK].status()["robots"]]
    assert finder.opened == []


def test_a_brain_that_chose_the_software_arm_takes_the_first_real_one(monkeypatch):
    Finder(monkeypatch, [])
    chosen, asked = teleop_cli.make_arms(args(arm=None)), teleop_cli.make_arms(args(arm="fake"))
    assert chosen.stand_in == "fake-arm" and asked.stand_in == ""


def test_the_xarm_is_found_by_its_usb(monkeypatch):
    device = devices.load_registry().devices[XARM]
    assert not devices.arm_plugged_in(device)
    here = {"vendor_id": 0x0483, "product_id": 0x5750, "product_string": "xArm", "path": b"1"}
    here["serial_number"] = "720710C0D60063300023D4D4"
    monkeypatch.setattr(devices, "hid_enumerate", lambda vendor_id, product_id: [here])
    assert devices.arm_plugged_in(device)
    assert devices.plugged_in_arms(devices.load_registry(), [XARM]) == [XARM]


def test_the_test_mode_has_three_arms(monkeypatch, tmp_path):
    folder = tmp_path / "place"
    shutil.copytree(config.DEFAULT_DIR, folder, ignore=shutil.ignore_patterns("local"))
    config.use(folder)
    config.start_simulation()
    arms = teleop_cli.make_arms(args(arm=None))
    try:
        assert arms.names() == [WHITE, GREEN]
        finder = teleop_cli.ArmFinder()
        finder.look(load_venue(), arms.names())
        assert finder.to_open == [XARM]
        third = finder.open(XARM, load_venue(), arms.inputs)
        assert third.arm.model == "xarm1s" and isinstance(third.arm, FakeArm)
        arms.add(third)
    finally:
        teleop_cli.close_arms(arms)
    assert not any(x.arm.connected for x in arms)


async def test_a_made_up_plug_in_with_two_arms(monkeypatch):
    """A new arm type gives `make_arm` and `arm_plugged_in`, and gets the rest."""

    async def stop(_app, _robot):
        return None

    made = RobotPlugin(
        "crane",
        "Crane",
        ("crane",),
        stop,
        live_kind="arm",
        arm_kinds={"crane": "crane"},
        make_arm=lambda name, _device: FakeArm(name=name),
        arm_plugged_in=lambda device: device.name == "crane-2",
    )
    plugins.register(made)
    try:
        reg = devices.Registry({n: Device(n, "crane") for n in ("crane-1", "crane-2")})
        monkeypatch.setattr(teleop_cli, "load_registry", lambda: reg)
        venue, finder = Venue("v", ("crane-1", "crane-2"), True), teleop_cli.ArmFinder()
        finder.look(venue, [])
        assert finder.to_open == ["crane-2"]
        arms = Arms(finder.open("crane-2", venue, InputState()))
        arms.add(finder.open("crane-1", venue, arms.inputs))
        arms.choose("crane-2", "crane-1")
        drive(arms)
        assert pan(arms, "crane-1") > 2 and pan(arms, "crane-2") > 2
    finally:
        plugins.unregister("crane")


async def test_the_finder_is_the_brains(aiohttp_client):
    assert make_app()[FIND_ARM] is None  # `lab-os serve` gives it; a test looks for nothing


# ---------- the lists ----------


@pytest.mark.skipif(NODE is None, reason="node isn't installed")
def test_what_the_lists_offer():
    arms = three()
    arms.waiting["busy"] = "Another program uses it."
    status = arms.status() | {"control": "free", "may_drive_arms": [WHITE, GREEN, XARM, "busy"]}
    module = (config.REPO_ROOT / "src/lab_os/teleop/web/hand-lists.js").as_uri()

    def lists(s):
        code = f"import({json.dumps(module)}).then(m => console.log(JSON.stringify([m.handOptions("
        code += f"{json.dumps(s)}), m.chosenArms({json.dumps(s)}, 'left', '')])))"
        out = subprocess.run([NODE, "-e", code], capture_output=True, text=True, check=True)
        return json.loads(out.stdout)

    (options, message) = lists(status)
    right = {o["value"]: o["enabled"] for o in options["right"]}
    assert right == {WHITE: True, GREEN: False, XARM: True, "busy": False}
    assert [o["label"] for o in options["left"]][0] == "None"
    assert message == {"type": "choose_arms", "right": WHITE, "left": ""}
    busy = lists(status | {"control": "ai"})[0]
    assert [o["value"] for o in busy["right"] if o["enabled"]] == [WHITE]
    one = Arms(loop_of(FakeArm(name=WHITE)))
    assert lists(one.status())[0] is None  # one arm: the page looks as before


async def test_arm_control_shows_the_lists_and_sends_the_choice(aiohttp_server):
    arms = three()
    app = create_brain_app(arms, VENUE, internet=None)
    server = await aiohttp_server(app)
    p, browser = await launch("--enable-unsafe-swiftshader")
    try:
        page = await browser.new_page()
        await page.goto(f"http://127.0.0.1:{server.port}/arm-control")
        await page.wait_for_function("() => !document.querySelector('#hands').hidden")
        await page.select_option("#hands label:nth-of-type(2) select", XARM)
        await until(lambda: arms.left.arm.name == XARM, 5)
        await page.wait_for_function(
            "(n) => document.querySelector('#arm-joints').innerText.includes(n)", arg=XARM
        )
    finally:
        await browser.close()
        await p.stop()
