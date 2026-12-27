"""Issue #647: after STOP, every page that holds a drive button, a stick, a grip or a key must let
go and press again, not only the page that drove. With the fake robots."""

import asyncio
import json
import shutil
import subprocess

import pytest
from robots_of import the_ros2
from test_hub_server import SRC, make_app  # same folder
from test_ros2_plugin import brain as ros2_brain
from test_ros2_plugin import robot_and_fake, stays_still, until  # noqa: F401 (a fixture)
from test_teleop_server import make_app as arm_app

from lab_os.devices import Device, Registry
from lab_os.plugins.raspbot import page as raspbot_page
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.plugins.ros2.driver import Ros2Desk
from lab_os.robots.fake import FakeArm
from lab_os.teleop import server as srv
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.teleop.mapping import ClutchMapper, MappingConfig

NODE = shutil.which("node")
DT = 0.02


# ---------- the Raspbot ----------


@pytest.mark.parametrize("held", [("forward", None), ("stick", (1.0, 0.0, 0.0))])
async def test_raspbot_both_pages_must_let_go(held):
    bot = FakeRaspbot()
    desk = RaspbotDesk(bot)
    a, b, idle = object(), object(), object()
    assert await desk.press(a, "forward") == ""
    assert await desk.press(b, *held) == "Another page has control."
    await desk.stop("pi01")
    sent = len(bot.sent)
    for _ in range(3):  # both still held: sent again every 100 ms
        assert "Let go" in await desk.press(a, "forward")
        assert "Let go" in await desk.press(b, *held)
    assert len(bot.sent) == sent and desk.driver is None
    await desk.release(a)  # only a's: b's button is still the old press
    assert "Let go" in await desk.press(b, *held)
    await desk.release(b)
    assert await desk.press(b, *held) == ""
    await desk.release(b)
    assert await desk.press(idle, "back") == ""  # held nothing at STOP: its first press drives


async def test_raspbot_a_page_that_let_go_before_stop_drives_at_once():
    desk = RaspbotDesk(FakeRaspbot())
    a, b = object(), object()
    await desk.press(a, "forward")
    await desk.press(b, "back")
    await desk.release(b)
    await desk.stop()
    assert await desk.press(b, "back") == ""


def press(app, *robots):
    """Stop of these robots, as a third page sends it; then their Resume."""
    app[srv.STOP_DESK].stop(robots, "pi01")
    app[srv.STOP_DESK].resume(robots, "pi01")


async def two_held_pages(client, path, desk, moves):
    """Two pages hold a button. STOP, then Resume: nothing moves until one presses again."""
    drive = {"type": "drive", "dir": "forward"}
    async with client.ws_connect(path) as a, client.ws_connect(path) as b:
        await a.send_json(drive)
        await until(lambda: desk.moving == "forward")
        await b.send_json(drive)
        await until(lambda: len(desk.held) == 2)
        press(client.app, desk.name)
        await until(lambda: desk.driver is None and not desk.moving)
        count = moves()
        for _ in range(3):
            await b.send_json(drive)
            await a.send_json(drive)
            await asyncio.sleep(0.05)
        assert desk.driver is None and desk.moving == "" and moves() == count
        await b.send_json({"type": "release"})
        await b.send_json(drive)
        await until(lambda: moves() > count)
    await until(lambda: not desk.held and not desk._blocked)  # closed pages are forgotten


async def test_raspbot_control_pages(aiohttp_client):
    desk = RaspbotDesk(FakeRaspbot())
    desk.INPUT_TIMEOUT_S = 60  # the stop below is STOP's, not the missing input's
    client = await aiohttp_client(make_app(robots={"raspbot": [desk]}))

    def moves():
        return sum(m[0] == "drive" for m in desk.bot.sent)

    await two_held_pages(client, "/ws/raspbot", desk, moves)


async def test_a_view_only_page_that_held_at_stop_must_let_go(aiohttp_client, monkeypatch):
    """May drive comes after STOP, with the button still held."""
    desk = RaspbotDesk(FakeRaspbot())
    desk.INPUT_TIMEOUT_S = 60
    client = await aiohttp_client(make_app(robots={"raspbot": [desk]}))
    allowed = False
    monkeypatch.setattr(raspbot_page, "robot_may_drive", lambda request, robot, fake: allowed)
    async with client.ws_connect("/ws/raspbot") as ws:
        await ws.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: desk.held)
        await desk.stop()
        allowed = True
        await ws.send_json({"type": "drive", "dir": "forward"})
        async with asyncio.timeout(3):
            while "Let go" not in (await ws.receive_json()).get("message", ""):
                pass
        assert desk.driver is None
        await ws.send_json({"type": "release"})
        await ws.send_json({"type": "drive", "dir": "forward"})
        await until(lambda: desk.moving == "forward")


@pytest.mark.skipif(NODE is None, reason="needs node")
def test_the_vr_window_waits_for_its_sticks_after_a_reconnect():
    """The brain forgets a window whose connection drops, so the window itself must wait."""
    js = (SRC / "plugins/raspbot/web/xr/raspbot.js").read_text()
    connect = js[js.index("  _connect() {") : js.index("  _say(text")]
    drive = js[js.index("    const driving = !!(") : js.index("  /** The window in front of the")]
    code = """
      const sockets = [], DRIVE_MS = 100, withRobot = (path) => path;
      globalThis.location = { protocol: "http:", host: "x" };
      globalThis.WebSocket = class { static OPEN = 1; readyState = 1; sent = [];
        constructor() { sockets.push(this); } send(m) { this.sent.push(JSON.parse(m).type); } };
      globalThis.setTimeout = (f) => f();
      class W { stops = { opened() {}, closed() {} }; labels = {}; waitForNeutral = false;
      CONNECT
      drive(forward, now) { const sideways = 0, turn = 0, rightStickActive = false, s = this.sent;
      DRIVE
      }
      const w = new W();
      w._connect();
      w.drive(1, 1000);
      w.ws.onclose();
      w.drive(1, 2000); w.drive(1, 3000);
      const held = [...sockets[1].sent];
      w.drive(0, 4000); w.drive(1, 5000);
      console.log(JSON.stringify([sockets[0].sent, held, sockets[1].sent]));
    """.replace("CONNECT", connect).replace("DRIVE\n", drive + "\n")
    out = subprocess.run([NODE, "-e", code], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [["drive"], [], ["drive"]]


# ---------- a ROS 2 robot ----------


async def test_ros2_control_pages(aiohttp_client):
    app = ros2_brain(Registry({"fake-arm": Device("fake-arm", "fake")}), ["ros2"])
    client = await aiohttp_client(app)
    desk, fake = the_ros2(app), the_ros2(app).fake_bridge
    await until(lambda: desk.robot.connected)
    desk.robot.stop_check = "ok"
    desk.INPUT_TIMEOUT_S = 60

    def moves():
        return sum(c != (0.0, 0.0) for c in fake.commands)

    await two_held_pages(client, "/ws/ros2", desk, moves)


async def test_ros2_stop_in_the_stop_check_holds_the_second_page_too(robot_and_fake):  # noqa: F811
    robot, fake = robot_and_fake
    desk = Ros2Desk(robot)
    a, b = object(), object()
    await desk.press(a, "forward")
    await until(lambda: fake.commands and fake.commands[-1] != (0.0, 0.0))
    assert (await desk.press(b, "back")).startswith("Checking")
    await desk.stop("a third page")
    check = desk._check
    assert "Let go" in await desk.press(b, "back")
    await stays_still(fake, 0.2)
    assert desk._check is check  # no new check, which would move the robot
    await desk.release(b)
    assert (await desk.press(b, "back")).startswith("Checking")
    await desk.release(b)


# ---------- the arms ----------


def keys(**rates):
    return {"type": "joint_input", "t": 1, "rates": rates}


def grip(value, x=0.0):
    hand = {"pos": [x, 1, 0], "quat": [0, 0, 0, 1], "grip": value, "trigger": 0.0}
    return {"type": "xr_input", "t": 1, "hands": {"right": hand, "left": hand}}


class Pages:
    """Pages that send by hand, and the loop's ticks by hand: the order is exact."""

    def __init__(self):
        self.app, self.loop = arm_app()
        left = FakeArm(name="left")
        left.connect()
        self.loop.left = TeleopLoop(
            arm=left,
            inputs=self.loop.inputs,
            mapper=ClutchMapper(MappingConfig(hand="left")),
            is_left=True,
        )
        self.commands = []
        self.loop.on_command = self.loop.left.on_command = self.commands.append

    def send(self, page, msg):
        return srv.handle_message(self.app, msg, page)

    def tick(self):
        now = self.loop.inputs.received_at
        self.loop.step(now, DT)
        self.loop.left.step(now, DT)

    @property
    def moves(self):
        return sum(m["type"] == "arm_command" for m in self.commands)


@pytest.mark.parametrize(
    ("open_", "held"),
    [(keys(), [keys(shoulder_pan=1.0)] * 2), (grip(0.0), [grip(1.0), grip(1.0, 0.1)])],
    ids=["keys", "grip"],
)
def test_arm_control_the_second_page_must_let_go_too(open_, held):
    """Page b holds all the time. Page a lets go after STOP, then leaves; b's next message comes
    before the loop's next tick (both run about every 20 ms)."""
    p = Pages()
    a, b = "a", "b"
    for msg in (open_, *held):
        assert p.send(a, msg)
        p.tick()
    assert p.moves
    assert not p.send(b, held[0])
    press(p.app, *srv._arms_of_page(p.app))
    count = p.moves
    p.send(a, held[1])
    p.tick()
    p.send(a, open_)  # a lets go: the arm would follow a's next grab
    p.tick()
    p.send(a, {"type": "session_end"})
    for msg in held * 3:
        assert p.send(b, msg)  # b has control now, with its old press
        p.tick()
    assert p.moves == count and p.loop.frozen and p.loop.left.frozen
    for msg in (open_, *held):
        p.send(b, msg)
        p.tick()
    assert p.moves > count


def test_a_held_key_at_rate_0_is_not_let_go():
    """Mouse mode: after STOP, the number key is held and the mouse rests, then moves again."""
    p = Pages()
    rest = keys() | {"held": True}
    turn = keys(shoulder_pan=0.5) | {"held": True}
    for msg in (keys(), turn):
        p.send("a", msg)
        p.tick()
    press(p.app, *srv._arms_of_page(p.app))
    count = p.moves
    for msg in (rest, rest, turn, turn):
        p.send("a", msg)
        p.tick()
    assert count and p.moves == count
    for msg in (keys() | {"held": False}, turn):
        p.send("a", msg)
        p.tick()
    assert p.moves > count


def test_release_never_ends_an_ai_move():
    arm = FakeArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState())
    loop.motion = motion = object()
    loop.release()
    assert loop.motion is motion and not loop.inputs.connected


@pytest.mark.skipif(NODE is None, reason="needs node")
def test_desktop_control_says_what_is_held():
    js = (SRC / "teleop/web/desktop-input.js").read_text()
    js = "\n".join(x for x in js.splitlines() if not x.startswith("import ")).replace("export ", "")
    js += """
      const pan = ["shoulder_pan"], none = new Set();
      const keys = (...k) => keysMode().tick(new Set(k), pan, none);
      const mouse = (k, b) => mouseMode({ value: 1 }).tick(new Set(k), pan, new Set(b));
      const all = [keys(), keys("ShiftLeft"), keys("KeyA"), keys("KeyA", "KeyD"),
        mouse([], []), mouse(["Digit1"], []), mouse([], [0]), mouse(["ShiftLeft"], [1])];
      console.log(JSON.stringify(all.map((m) => m.held)));
    """
    out = subprocess.run([NODE, "-e", js], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [False, False, True, True, False, True, True, False]
