import asyncio

import pytest

from lab_os import REPO_ROOT
from lab_os.robots.fake import FakeArm
from lab_os.speeds import LIMITS
from lab_os.stops import ALL, MARKS
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.teleop.server import (
    NAMES,
    OUTBOX,
    PAGES,
    STOP_DESK,
    WATCH_HZ,
    PageQueue,
    create_app,
)

FRAME = {
    "type": "xr_input",
    "t": 1,
    "hands": {"right": {"pos": [0, 1, 0], "quat": [0, 0, 0, 1], "grip": 0.0, "trigger": 0.0}},
}


def make_app(**kw):
    arm = FakeArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState())
    return create_app(loop, **kw), loop


async def wait_for(cond, timeout=1.0):
    for _ in range(int(timeout / 0.01)):
        if cond():
            return True
        await asyncio.sleep(0.01)
    return False


async def test_pages_served(aiohttp_client):
    app, _ = make_app()
    client = await aiohttp_client(app)
    for path in (
        "/",
        "/monitor",
        "/monitor/so101",
        "/monitor/xarm",
        "/static/monitor-list.js",
        "/static/arm/kinds.js",
        "/static/teleop-page.js",
        "/static/link.js",
        "/static/xr.js",
        "/static/desktop-input.js",
        "/static/xr-scene.js",
        "/static/status-text.js",  # the headset status panel's words (quick job 37)
        "/static/pill.js",  # the status pills of Arm Control, Webcam Control and the Monitor pages
        "/static/arm/arm-feed.js",
        "/static/monitor.js",
        "/web/theme.js",
        "/web/stop.js",  # STOP, from lab-os-teleop on its own too (issue #751)
        "/web/fullscreen.js",  # the full-screen button, from lab-os-teleop on its own too
        "/web/screen.js",  # this screen's drawing resolution (the 3D arm uses it)
        "/web/vendor/three/three.module.js",
        "/web/vendor/urdf-loader/URDFLoader.js",
    ):
        resp = await client.get(path)
        assert resp.status == 200, path


async def test_input_reaches_loop_and_disconnect_freezes(aiohttp_client):
    app, loop = make_app()
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws")
    await ws.send_json({"type": "hello", "agent": "test"})
    await ws.send_json(FRAME)
    assert await wait_for(lambda: loop.inputs.latest is not None)
    assert loop.inputs.connected
    await next_of(ws, "status")  # the loop's freeze may send `arm_stop` first (issue #637)
    await ws.close()
    assert await wait_for(lambda: not loop.inputs.connected)


async def test_bad_messages_ignored(aiohttp_client):
    app, loop = make_app()
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws")
    await ws.send_str("not json")
    await ws.send_json({"type": "xr_input", "hands": "nope"})
    await ws.send_json(FRAME)
    assert await wait_for(lambda: loop.inputs.latest is not None)


async def test_monitor_cannot_drive(aiohttp_client):
    app, loop = make_app()
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws?role=monitor")
    await ws.send_json(FRAME)
    await ws.receive_json(timeout=1)  # gets status
    assert loop.inputs.latest is None


async def test_replay_mode_rejects_live_input(aiohttp_client):
    app, loop = make_app(accept_input=False)
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws")
    msg = await ws.receive_json(timeout=1)
    assert msg["type"] == "error"


async def test_model_files_served(aiohttp_client):
    app, _ = make_app()
    client = await aiohttp_client(app)
    for path in (
        "/models/so101/so101_new_calib.urdf",
        "/models/so101/assets/base_so101_v2.stl",
        "/models/raspbot/Raspbot-V2.urdf",
        "/models/raspbot/assets/base_link.STL",
        "/plugins/raspbot/raspbot-model.js",
        "/plugins/so101/model.js",
        "/plugins/xarm/model.js",
        "/web/vendor/three/examples/jsm/loaders/STLLoader.js",
        "/static/arm/arm-panel.js",
    ):
        resp = await client.get(path)
        assert resp.status == 200, path


async def test_commands_broadcast_to_monitors(aiohttp_client):
    app, loop = make_app()
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws?role=monitor")
    loop._emit({"type": "arm_command", "joints": {"gripper": 12.5}, "speed_scale": 0.5})
    for _ in range(20):
        m = await ws.receive_json(timeout=1)
        if m["type"] == "arm_command":
            assert m["joints"] == {"gripper": 12.5} and m["device"] == "fake-arm"
            return
    raise AssertionError("no arm_command received")


def _texts(queue, drives=True, now=0.0):
    out = []
    while True:
        text, _ = queue.next(drives, now)
        if text is None:
            return out
        out.append(text)


async def test_a_slow_page_gets_the_newest_state_not_a_backlog():
    """Quick job 454: queued status and arm_command are replaced by newer ones of the same arm;
    arm_stop and arm_resume keep their place and order."""
    q = PageQueue()
    for i in range(50):
        q.put({"type": "arm_command", "device": "a"}, f"cmd{i}")
        q.put({"type": "status"}, f"status{i}")
    q.put({"type": "arm_command", "device": "b"}, "b0")  # another arm: its own newest
    assert _texts(q) == ["cmd49", "status49", "b0"]
    q.put({"type": "arm_command", "device": "a"}, "cmd-before")
    q.put({"type": "arm_stop", "device": "a"}, "stop")
    q.put({"type": "arm_command", "device": "a"}, "cmd-after1")
    q.put({"type": "arm_command", "device": "a"}, "cmd-after2")
    assert _texts(q) == ["cmd-before", "stop", "cmd-after2"]


async def test_a_watching_page_gets_fewer_arm_commands_and_always_the_last():
    q = PageQueue()
    q.put({"type": "arm_command", "device": "a"}, "c1")
    assert q.next(False, 10.0) == ("c1", 0.0)
    q.put({"type": "arm_command", "device": "a"}, "c2")
    q.put({"type": "status"}, "s")
    text, wait = q.next(False, 10.0 + 0.01)  # too soon for a page that watches
    assert text is None and 0 < wait <= 1 / WATCH_HZ
    q.put({"type": "arm_command", "device": "a"}, "c3")  # replaces c2: the newest arrives
    assert _texts(q, drives=False, now=10.0 + 1 / WATCH_HZ) == ["s", "c3"]
    q.put({"type": "arm_command", "device": "a"}, "c4")  # the driving page: every one at once
    assert q.next(True, 10.0 + 1 / WATCH_HZ + 0.001) == ("c4", 0.0)
    assert q.next(True, 0.0) == (None, float("inf"))


async def test_a_page_that_reads_nothing_holds_up_no_other_page(aiohttp_client):
    app, loop = make_app()
    client = await aiohttp_client(app)
    stuck = await client.ws_connect("/ws?role=monitor")  # never reads
    ws = await client.ws_connect("/ws?role=monitor")
    for i in range(3000):  # ~3 MB: more than the sockets hold
        loop._emit({"type": "arm_command", "joints": {"gripper": float(i)}, "x": "." * 1000})
        if i % 100 == 0:
            await asyncio.sleep(0)
    last = None
    while last != 2999.0:
        m = await ws.receive_json(timeout=2)
        if m["type"] == "arm_command":
            last = m["joints"]["gripper"]
    await stuck.close()


async def test_theme_served_fresh(aiohttp_client):
    app, _ = make_app()
    client = await aiohttp_client(app)
    resp = await client.get("/theme.json")
    assert resp.status == 200
    assert resp.headers["Cache-Control"] == "no-store"
    assert (await resp.json())["colors"]["text_dim"].startswith("#")


async def test_static_files_are_never_stale(aiohttp_client):
    app, _ = make_app()
    client = await aiohttp_client(app)
    for path in ("/", "/static/teleop-page.js", "/static/arm/arm-model.js"):
        resp = await client.get(path)
        assert resp.headers["Cache-Control"] == "no-cache", path


def frame_at(x, grip=0.0):
    return FRAME | {"hands": {"right": FRAME["hands"]["right"] | {"pos": [x, 1, 0], "grip": grip}}}


async def next_of(ws, kind, timeout=1.0):
    for _ in range(50):
        msg = await ws.receive_json(timeout=timeout)
        if msg["type"] == kind:
            return msg
    raise AssertionError(f"no {kind} message")


async def test_only_one_page_drives_and_control_is_handed_over(aiohttp_client):
    app, loop = make_app()
    client = await aiohttp_client(app)
    a = await client.ws_connect("/ws")
    b = await client.ws_connect("/ws")
    await a.send_json(frame_at(0.1))
    assert await wait_for(lambda: loop.inputs.latest is not None)
    assert (await next_of(a, "status"))["control"] == "you"
    assert (await next_of(b, "status"))["control"] == "other"

    await b.send_json(frame_at(0.9))  # ignored: a has control
    assert (await next_of(b, "error"))["message"] == "another page has control"
    assert loop.inputs.latest.hands["right"].pos[0] == 0.1

    await b.send_json({"type": "session_end"})  # b's session ending must not freeze a
    await asyncio.sleep(0.05)
    assert loop.inputs.connected

    await a.send_json({"type": "session_end"})  # a hands control over
    assert await wait_for(lambda: not loop.inputs.connected)
    await b.send_json(frame_at(0.5))
    assert await wait_for(lambda: loop.inputs.latest.hands["right"].pos[0] == 0.5)
    assert (await next_of(b, "status"))["control"] == "you"


async def test_driver_disconnect_frees_control(aiohttp_client):
    app, loop = make_app()
    client = await aiohttp_client(app)
    a = await client.ws_connect("/ws")
    b = await client.ws_connect("/ws")
    await a.send_json(frame_at(0.1))
    assert await wait_for(lambda: loop.inputs.connected)
    await a.close()
    assert await wait_for(lambda: not loop.inputs.connected)  # dead-man freeze
    await b.send_json(frame_at(0.3))
    assert await wait_for(lambda: loop.inputs.connected)


async def test_stop_works_from_a_monitor(aiohttp_client):
    app, loop = make_app()
    client = await aiohttp_client(app)
    driver = await client.ws_connect("/ws")
    monitor = await client.ws_connect("/ws?role=monitor")
    # released first: if the loop ticked before the first frame, it froze and wants a release
    for x, grip in ((0.0, 0.0), (0.0, 1.0), (0.01, 1.0), (0.02, 1.0)):
        await driver.send_json(frame_at(x, grip=grip))
        await asyncio.sleep(0.03)
    assert await wait_for(lambda: loop.mapper.engaged)
    await monitor.send_json({"type": "stop"})
    assert await wait_for(lambda: loop.frozen and loop.mapper.needs_release)


async def test_joint_input_follows_the_same_control_rules(aiohttp_client):
    app, loop = make_app()
    client = await aiohttp_client(app)
    a = await client.ws_connect("/ws")
    b = await client.ws_connect("/ws")
    await a.send_json({"type": "joint_input", "t": 0, "rates": {"gripper": 0.5}})
    assert await wait_for(lambda: loop.inputs.latest is not None)
    await b.send_json({"type": "joint_input", "t": 0, "rates": {"gripper": -0.5}})
    assert (await next_of(b, "error"))["message"] == "another page has control"
    assert loop.inputs.latest.rates == {"gripper": 0.5}


async def test_teleop_input_is_refused_while_the_ai_tools_move(aiohttp_client):
    from lab_os.teleop.loop import Motion

    app, loop = make_app()
    client = await aiohttp_client(app)
    loop.start_motion(Motion(path=[{"shoulder_pan": 45.0}], deg_per_s=1.0))
    ws = await client.ws_connect("/ws")
    await ws.send_json({"type": "joint_input", "t": 1, "rates": {"gripper": 0.5}})
    for _ in range(50):
        m = await ws.receive_json(timeout=1)
        if m["type"] == "error":
            break
    assert m["message"] == "the AI tools have control"
    assert loop.inputs.latest is None
    await ws.send_json({"type": "stop"})  # STOP from a page still wins
    assert await wait_for(lambda: not loop.motion_active)
    await ws.close()


async def test_a_or_x_stops_an_ai_move(aiohttp_client, monkeypatch):
    """Issue #628: Stop of the arm, from a page without control too. The rest of the input is
    ignored during the move, and one press is one STOP."""
    from lab_os.teleop.loop import Motion

    app, loop = make_app()
    client = await aiohttp_client(app)
    sent = []
    monkeypatch.setattr(loop.arm, "stop", lambda: sent.append(1))

    def hands(side, a):
        hand = FRAME["hands"]["right"] | {"grip": 1.0, "buttons": {"a": a}}
        return FRAME | {"hands": {side: hand}}

    for side, role in [("right", "input"), ("left", "input"), ("left", "monitor")]:
        ws = await client.ws_connect(f"/ws?role={role}")
        assert await wait_for(lambda: loop.frozen)
        motion = Motion(path=[{"shoulder_pan": 45.0}], deg_per_s=1.0)
        loop.start_motion(motion)
        assert await wait_for(lambda: not loop.frozen)
        sent.clear()
        n = loop.stops
        await ws.send_json(hands(side, a=False))
        await asyncio.sleep(0.1)
        assert loop.motion is motion and loop.stops == n  # driving is ignored
        for _ in range(5):  # held
            await ws.send_json(hands(side, a=True))
            await asyncio.sleep(0.02)
        assert not loop.motion_active and loop.frozen
        assert MARKS.stopped(loop.arm.name) and not MARKS.stopped(ALL) and len(sent) == 1
        with pytest.raises(RuntimeError, match="Press Resume fake-arm first"):
            loop.start_motion(motion)
        pan = loop.arm.read_joints()["shoulder_pan"]
        await ws.send_json(hands(side, a=False))  # the grip is still held: no grab
        await asyncio.sleep(0.1)
        assert loop.frozen and loop.arm.read_joints()["shoulder_pan"] == pan
        await ws.close()
        assert await wait_for(lambda: not loop.inputs.connected)
        app[STOP_DESK].resume([loop.arm.name])


async def test_other_computers_only_watch_a_real_arm(aiohttp_client, monkeypatch):
    """local_control_only (a real arm served to the network): a page from another computer is a
    watcher: its input never reaches the arm, it's told why, and its STOP still works."""
    import lab_os.teleop.server as srv

    app, loop = make_app(local_control_only=True)
    client = await aiohttp_client(app)
    monkeypatch.setattr(srv, "is_local", lambda request: False)  # the test client is localhost
    ws = await client.ws_connect("/ws")
    told = await next_of(ws, "error")
    assert "view only" in told["message"]
    await ws.send_json(FRAME)
    await asyncio.sleep(0.05)
    assert loop.inputs.latest is None and app[srv.CONTROL]["ws"] is None
    await ws.send_json({"type": "stop"})
    assert await wait_for(lambda: loop.frozen)
    status = await next_of(ws, "status")
    assert status["may_drive"] is False  # its buttons are grey (job 76)
    assert status["address"] == "127.0.0.1"  # its line says which address to allow (job 95)
    await ws.close()

    monkeypatch.setattr(srv, "is_local", lambda request: True)  # this computer still drives
    ws = await client.ws_connect("/ws")
    await ws.send_json(FRAME)
    assert await wait_for(lambda: loop.inputs.latest is not None)
    await ws.close()


def test_what_counts_as_this_computer():
    from types import SimpleNamespace

    from lab_os.teleop.server import is_local

    for addr, local in [
        ("127.0.0.1", True),
        ("::1", True),
        ("::ffff:127.0.0.1", True),
        ("10.0.0.7", False),
        ("192.168.1.20", False),
        (None, False),
    ]:
        assert is_local(SimpleNamespace(remote=addr)) is local, addr


async def test_speed_control_stays_within_the_arms_limit(aiohttp_client):
    app, loop = make_app()
    LIMITS.set_max(loop.arm.name, 0.5)
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws")
    await ws.send_json({"type": "set_speed", "speed_scale": 0.2})
    assert await wait_for(lambda: loop.speed_scale == 0.2)
    await ws.send_json({"type": "set_speed", "speed_scale": 0.9})
    assert await wait_for(lambda: loop.speed_scale == 0.5)
    await ws.send_json({"type": "set_speed", "speed_scale": 0.0})
    assert await wait_for(lambda: loop.speed_scale == 0.05)  # never 0: the arm wouldn't move
    monitor = await client.ws_connect("/ws?role=monitor")
    await monitor.send_json({"type": "set_speed", "speed_scale": 0.3})
    await asyncio.sleep(0.05)
    assert loop.speed_scale == 0.05  # watchers can only STOP
    assert loop.status()["max_speed_scale"] == 0.5


async def test_the_teleop_page_switches_relative_and_one_to_one(aiohttp_client):
    from lab_os.kinematics import so101_kinematics

    app, loop = make_app()
    loop.mapper.kinematics = so101_kinematics()
    loop.follow_deg_per_s = 180.0  # the SO-101's
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws")
    await ws.send_json({"type": "set_mode", "mode": "one_to_one"})
    assert await wait_for(lambda: loop.mapper.config.mode == "one_to_one")
    assert loop.status()["mode"] == "one_to_one"
    monitor = await client.ws_connect("/ws?role=monitor")
    await monitor.send_json({"type": "set_mode", "mode": "relative"})
    await asyncio.sleep(0.05)
    assert loop.mapper.config.mode == "one_to_one"  # watchers can only STOP
    await ws.send_json({"type": "set_mode", "mode": "sideways"})  # ignored (logged)
    await asyncio.sleep(0.05)
    assert loop.mapper.config.mode == "one_to_one"


async def test_listed_computers_may_drive_a_real_arm(aiohttp_client, monkeypatch):
    """--drive-from: a listed address drives like this computer; others still only watch."""
    import lab_os.teleop.server as srv

    monkeypatch.setattr(srv, "is_local", lambda request: False)
    app, loop = make_app(local_control_only=True, drive_from=frozenset({"127.0.0.1"}))
    client = await aiohttp_client(app)  # the test client arrives as 127.0.0.1: "the Pi"
    ws = await client.ws_connect("/ws")
    await ws.send_json(FRAME)
    assert await wait_for(lambda: loop.inputs.latest is not None)
    assert "address" not in await next_of(ws, "status")  # it drives: nothing to allow
    await ws.close()

    app, loop = make_app(local_control_only=True, drive_from=frozenset({"192.168.7.118"}))
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws")
    assert "view only" in (await next_of(ws, "error"))["message"]
    await ws.close()


async def test_the_other_pages_learn_who_has_control(aiohttp_client):
    """Quick job 76: each page's status says who drives (its device name from `hello`) and
    whether this page may drive, so the other pages grey their control buttons."""
    app, loop = make_app()
    client = await aiohttp_client(app)
    a = await client.ws_connect("/ws")
    b = await client.ws_connect("/ws")
    await a.send_json({"type": "hello", "agent": "test", "device": "desk"})
    await a.send_json(frame_at(0.1))
    assert await wait_for(lambda: loop.inputs.latest is not None)
    seen = await next_of(b, "status")
    assert (seen["control"], seen["driver"], seen["may_drive"]) == ("other", "desk", True)
    mine = await next_of(a, "status")
    assert (mine["control"], mine["driver"]) == ("you", "")
    await a.close()  # its name goes with it
    assert await wait_for(lambda: len(app[NAMES]) == 0)
    assert (await next_of(b, "status"))["control"] == "free"
    await b.close()


def test_the_pages_grey_their_control_buttons():
    from pathlib import Path

    web = Path(__file__).resolve().parents[1] / "src/lab_os/teleop/web"
    gate = (web / "control-gate.js").read_text()
    assert "has control. It must stop first." in gate and "s.may_drive === false" in gate
    assert "to drive_from in place.yaml" in gate  # how to let a device drive (quick job 95)
    for page, script in (("index.html", "teleop-page.js"), ("webcam.html", "webcam.js")):
        assert 'id="control-why"' in (web / page).read_text(), page
        js = (web / script).read_text()
        assert 'from "./control-gate.js"' in js and "device: deviceName()" in js, script


def test_every_arm_urdf_has_its_meshes():
    """Issue #449: the SO-101 leader has its own URDF (a handle and a trigger in place of the jaw).
    Each URDF in models/ finds every mesh it names, and the 3D views load the leader's."""
    import re

    for urdf in sorted((REPO_ROOT / "models").glob("*/*.urdf")):
        for mesh in re.findall(r'<mesh filename="([^"]+)"', urdf.read_text()):
            mesh = re.sub(r"^package://[^/]+/", "", mesh)  # the xArm's package: its own folder
            assert (urdf.parent / mesh).is_file(), f"{urdf.name}: {mesh}"
    web = REPO_ROOT / "src/lab_os"
    assert "so101_leader_new_calib.urdf" in (web / "plugins/so101/web/model.js").read_text()
    # the System Map draws each kind by its plug-in's models (issue #477): the leader by its own
    from lab_os import plugins

    models = {m for p in plugins.discover().values() for m in p.models}
    assert {"so101", "so101-leader", "xarm1s", "raspbot"} <= models
    assert "Object.keys(MODELS)" in (web / "hub/web/system-map-scene.js").read_text()
    # the xArm Monitor in VR draws an xArm, not an SO-101, while no xArm is connected
    assert "KINDS[this.feed.kind].models[0]" in (web / "hub/web/xr/modules.js").read_text()


async def _drain(ws, seconds: float = 0.3) -> list[str]:
    """The types of the messages this page gets in the next `seconds`."""
    kinds, end = [], asyncio.get_running_loop().time() + seconds
    while (left := end - asyncio.get_running_loop().time()) > 0:
        try:
            kinds.append((await ws.receive_json(timeout=left))["type"])
        except TimeoutError:
            break
    return kinds


async def test_a_page_gets_only_what_it_watches(aiohttp_client):
    """Issue #454: a page that shows no arm (the Command Center, the VR hub) says so with `watch`
    and gets no status and no arm_* messages; brain_off and errors still come."""
    app, loop = make_app()
    client = await aiohttp_client(app)
    quiet = await client.ws_connect("/ws?role=monitor")
    await quiet.send_json({"type": "watch", "status": False, "arm": False})
    status_only = await client.ws_connect("/ws?role=monitor")
    await status_only.send_json({"type": "watch", "status": True, "arm": False})
    assert await wait_for(lambda: all(not o.wants["arm"] for o in app[PAGES].values()))
    await _drain(quiet)  # a status that was on its way before the watch
    await _drain(status_only)
    loop._emit({"type": "arm_command", "joints": {"gripper": 1.0}, "speed_scale": 0.5})
    loop._emit({"type": "arm_stop"})
    await asyncio.sleep(0.25)  # two statuses
    app[OUTBOX].put_nowait({"type": "brain_off", "from": "", "time_ms": 1})
    assert await _drain(quiet) == ["brain_off"]
    kinds = await _drain(status_only)
    assert "status" in kinds and "brain_off" in kinds
    assert not set(kinds) & {"arm_command", "arm_stop"}
