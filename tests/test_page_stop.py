"""What each STOP does with the programs that move the green arm past the brain (issues #627 and
#750): LeRobot Control, the trained policy and LeLab's movements. Each STOP that ends one of them
warns before: the green arm goes limp. A model training, and LeLab itself, always go on.
Fake LeRobot programs and a fake LeLab; no LeRobot, no real port. The pages in a real browser:
`headless.py`."""

import asyncio
import json
import sys
import threading
import time

import pytest
from aiohttp import web
from headless import launch
from mcp import Client
from test_hub_server import make_app
from test_ros2_plugin import brain

from lab_os import ctrl_c, green
from lab_os import lerobot_teleop as lt
from lab_os import trained_policy as tp
from lab_os.devices import Registry
from lab_os.green import Check
from lab_os.hub.server import BRAIN
from lab_os.plugins.base import Program
from lab_os.plugins.so101 import lelab, training
from lab_os.stops import AI, ALL, MARKS
from lab_os.teleop.server import ARMS, STOP_DESK

GREEN = "so101-green"
WARNING = "STOP makes the green arm go limp: hold it."
# lets go slowly at Ctrl+C, as LeRobot does; a second Ctrl+C meanwhile would show in its lines
FAKE = """
import time
try:
    print("control loop started", flush=True)
    while True:
        time.sleep(0.02)
except KeyboardInterrupt:
    try:
        time.sleep(0.4)
        print("disconnected: torque off", flush=True)
    except KeyboardInterrupt:
        print("interrupted while it let go", flush=True)
"""
HAND = {"pos": [0, 1, 0], "quat": [0, 0, 0, 1], "grip": 0, "trigger": 0, "buttons": {}}


async def until(cond, s=8.0):
    for _ in range(int(s / 0.02)):
        if cond():
            return True
        await asyncio.sleep(0.02)
    return cond()


@pytest.fixture
def runners(monkeypatch, tmp_path):
    """Both of the brain's runners, with the fake program and checks that pass."""

    def popen(_argv, **kw):
        return ctrl_c.popen([sys.executable, "-c", FAKE], **kw)

    def copy(_plan):
        tmp = tmp_path / "copy"
        tmp.mkdir(exist_ok=True)
        return tmp

    monkeypatch.setattr(lt, "copy_calibration", copy)
    monkeypatch.setattr(lt, "check", lambda **kw: (Check([(True, "fine")]), lt.Plan()))
    monkeypatch.setattr(tp, "check", lambda **kw: (Check([(True, "fine")]), tp.Plan()))
    monkeypatch.setattr(lt, "RUNNER", lt.Runner(popen=popen))
    monkeypatch.setattr(tp, "RUNNER", tp.Runner(popen=popen))
    yield {"lerobot-teleop": lt.RUNNER, "trained-policy": tp.RUNNER}
    for r in (lt.RUNNER, tp.RUNNER):
        if r.running():
            r.stop()


async def start(client, api, runner):
    await client.post(f"/api/{api}/start")
    assert await until(lambda: "control loop started" in runner.lines)


async def activity(client):
    return [e["text"] for e in (await (await client.get("/api/activity")).json())["events"]]


def warnings(app) -> dict[str, str]:
    """The words beside each STOP now."""
    state = app[STOP_DESK].state()
    robots = {name: r["warning"] for name, r in state["robots"].items()}
    return {ALL: state["all"]["warning"], AI: state["ai"]["warning"]} | robots


def beside(app) -> set[str]:
    """The STOPs that warn that the green arm goes limp."""
    said = warnings(app)
    assert set(said.values()) <= {"", WARNING}
    return {name for name, text in said.items() if text}


PROGRAMS = [("lerobot-teleop", "LeRobot Control"), ("trained-policy", "the trained policy")]


@pytest.mark.parametrize("button", [ALL, GREEN])
@pytest.mark.parametrize(("api", "name"), PROGRAMS)
async def test_stop_on_a_page_ends_it(aiohttp_client, runners, api, name, button):
    client = await aiohttp_client(make_app())
    runner = runners[api]
    assert beside(client.app) == set()
    await start(client, api, runner)
    policy = {AI} if api == "trained-policy" else set()
    assert beside(client.app) == {ALL, GREEN} | policy
    said = f"{MARKS.stop_name(button)} pressed on pi7 ended {name}. The green follower is limp."
    async with client.ws_connect("/ws?role=monitor") as ws:  # a page that only watches
        for _ in range(3):  # pressed again and again: LeRobot gets one Ctrl+C
            await ws.send_json({"type": "stop", "targets": [button], "device": "pi7"})
            await asyncio.sleep(0.05)
        assert await until(lambda: runner.said == said)
    assert not runner.running() and beside(client.app) == set()
    assert await until(lambda: "disconnected: torque off" in runner.lines)
    assert "interrupted while it let go" not in runner.lines
    assert (await (await client.get(f"/api/{api}")).json())["said"] == said
    async with asyncio.timeout(8):  # the activity list gets it just after the Training page
        while said not in await activity(client):
            await asyncio.sleep(0.02)
    await asyncio.sleep(0.1)
    assert (await activity(client)).count(said) == 1
    # nothing starts until Resume
    res = await (await client.post(f"/api/{api}/start")).json()
    assert f"Press {MARKS.resume_name(button)} first." in res["said"] and not runner.running()


async def test_stop_ai_ends_only_the_trained_policy(aiohttp_client, runners):
    """LeRobot Control is a person who drives the green arm by hand."""
    client = await aiohttp_client(make_app())
    await start(client, "lerobot-teleop", lt.RUNNER)
    client.app[STOP_DESK].stop([AI], "pi7")
    await asyncio.sleep(0.6)
    assert lt.RUNNER.running() and beside(client.app) == {ALL, GREEN}
    res = await (await client.post("/api/trained-policy/start")).json()
    assert "Press Resume AI first." in res["said"] and not tp.RUNNER.running()
    lt.RUNNER.stop()

    client.app[STOP_DESK].resume([AI], "pi7")
    await start(client, "trained-policy", tp.RUNNER)
    client.app[STOP_DESK].stop([AI], "pi7")
    assert await until(lambda: "Stop AI pressed on pi7 ended" in tp.RUNNER.said)
    assert not tp.RUNNER.running() and not MARKS.stopped(GREEN)


@pytest.mark.parametrize("robot", ["raspbot", "ros2"])
async def test_another_robots_stop_does_not_end_it(aiohttp_client, runners, robot):
    app = brain(Registry({}), ("so101", robot))
    client = await aiohttp_client(app)
    await start(client, "lerobot-teleop", lt.RUNNER)
    other = next(n for n in app[STOP_DESK].names() if n not in (GREEN, "fake-arm"))
    app[STOP_DESK].stop([other, "fake-arm"], "pi3")
    await asyncio.sleep(0.6)
    assert lt.RUNNER.running() and MARKS.stopped(other) and not MARKS.stopped(GREEN)


@pytest.mark.parametrize("who", ["Claude Code", "the assistant"])
@pytest.mark.parametrize(("api", "name"), PROGRAMS)
async def test_the_stop_tool_of_an_ai_ends_it(aiohttp_client, runners, monkeypatch, api, name, who):
    """Issue #651: an AI's own stop of the green arm. It sets no mark (issue #750)."""
    app = make_app()
    monkeypatch.setattr(app[ARMS].right.arm, "name", GREEN)  # the green arm is the brain's arm
    client = await aiohttp_client(app)
    runner, tools = runners[api], app[BRAIN].chat.tools

    async def stop() -> dict:
        if who == "Claude Code":
            async with Client(tools.server) as ai:
                return json.loads((await ai.call_tool("stop", {})).content[0].text)
        tools.full_access = lambda: True
        await tools.openai_tools()
        return json.loads(await tools.call("stop", "{}"))

    assert "warning" not in await stop()  # nothing runs: as before
    await start(client, api, runner)
    answer = await stop()
    assert answer["result"] == "stopped" and answer["warning"] == WARNING
    said = f"An AI's stop ended {name}. The green follower is limp."
    assert await until(lambda: runner.said == said)
    assert not runner.running() and app[ARMS].right.frozen and not MARKS.something
    async with asyncio.timeout(8):
        while said not in await activity(client):
            await asyncio.sleep(0.02)


async def test_the_pages_say_it_when_the_arm_may_still_hold(aiohttp_client, runners, monkeypatch):
    """Issue #651: LeRobot did not end in its normal way."""
    client = await aiohttp_client(make_app())
    bad = FAKE.replace('print("disconnected: torque off", flush=True)', "raise SystemExit(1)")
    monkeypatch.setattr(
        tp.RUNNER, "popen", lambda _argv, **kw: ctrl_c.popen([sys.executable, "-c", bad], **kw)
    )
    await start(client, "trained-policy", tp.RUNNER)
    client.app[STOP_DESK].stop([GREEN], "pi7")
    said = f"Stop {GREEN} pressed on pi7 ended the trained policy. {lt.MAY_HOLD}"
    assert await until(lambda: tp.RUNNER.said == said)
    assert (await (await client.get("/api/trained-policy")).json())["said"] == said
    async with asyncio.timeout(8):
        while said not in await activity(client):
            await asyncio.sleep(0.02)


async def test_the_training_pages_stop_stays_as_it_was(aiohttp_client, runners):
    client = await aiohttp_client(make_app())
    await start(client, "trained-policy", tp.RUNNER)
    res = await (await client.post("/api/trained-policy/stop")).json()
    assert res["said"] == "The trained policy stopped. The green follower is limp."
    assert not any("ended" in t for t in await activity(client))


async def test_a_and_x_together_in_the_headset_end_it(aiohttp_client, runners):
    """Arm Control drives the fake arm: A alone stops only that one."""
    client = await aiohttp_client(make_app())
    await start(client, "lerobot-teleop", lt.RUNNER)
    down, up = HAND | {"buttons": {"a": True}}, HAND
    async with client.ws_connect("/ws") as ws:
        await ws.send_json({"type": "hello", "agent": "x", "device": "quest1"})
        await ws.send_json({"type": "xr_input", "t": 1, "hands": {"right": down, "left": up}})
        await asyncio.sleep(0.3)
        assert lt.RUNNER.running() and MARKS.stopped("fake-arm")
        for t in range(2, 7):  # both held
            await ws.send_json({"type": "xr_input", "t": t, "hands": {"right": down, "left": down}})
        assert await until(lambda: "Stop All pressed on quest1 ended" in lt.RUNNER.said)
    assert "interrupted while it let go" not in lt.RUNNER.lines


async def test_stop_during_the_start(aiohttp_client, runners, monkeypatch):
    """STOP while the checks run: it does not start. STOP while the program starts: it ends."""
    client = await aiohttp_client(make_app())
    checking, go = threading.Event(), threading.Event()
    fine = tp.check

    def slow_check(**kw):
        checking.set()
        go.wait(5)
        return fine(**kw)

    monkeypatch.setattr(tp, "check", slow_check)
    post = asyncio.create_task(client.post("/api/trained-policy/start"))
    assert await until(checking.is_set)
    client.app[STOP_DESK].stop([AI], "desk")
    client.app[STOP_DESK].resume([AI], "desk")  # a Resume meanwhile starts nothing either
    go.set()
    assert (await (await post).json())["said"] == "Not started: STOP was pressed."
    assert tp.RUNNER.proc is None

    real = tp.RUNNER.start

    def start_then_stop(plan):
        MARKS.press(GREEN)  # STOP came before its process was there
        return real(plan)

    monkeypatch.setattr(tp.RUNNER, "start", start_then_stop)
    res = await (await client.post("/api/trained-policy/start")).json()
    assert res["said"].startswith("STOP ended the trained policy.") and not tp.RUNNER.running()


async def test_the_end_does_not_replace_what_stop_said(aiohttp_client, runners, monkeypatch):
    """The thread that waits for the program's end was slow to say "stopped", and wrote it over
    "STOP ended ..." (seen on GitHub)."""
    client = await aiohttp_client(make_app())

    def slow(_code):
        time.sleep(0.5)
        return "The trained policy stopped."

    monkeypatch.setattr(tp.RUNNER, "_ended", slow)
    ended = threading.Event()
    await start(client, "trained-policy", tp.RUNNER)
    tp.RUNNER.on_end = ended.set
    client.app[STOP_DESK].stop([GREEN], "desk")
    assert await until(ended.is_set)
    assert await until(lambda: tp.RUNNER.said != "")
    assert tp.RUNNER.said.startswith("Stop so101-green pressed on desk ended the trained")


async def test_stop_with_nothing_running_is_as_before(aiohttp_client, runners):
    client = await aiohttp_client(make_app())
    async with client.ws_connect("/ws?role=monitor") as ws:
        await ws.send_json({"type": "stop"})
        await asyncio.sleep(0.2)
    assert not any("ended" in t for t in await activity(client))


# ---------- LeLab's movements, and a training ----------


class FakeLeLab:
    """LeLab's own calls on its port. `missing`: calls that this LeLab does not have; `stuck`:
    movements that do not end."""

    def __init__(self):
        self.moves: set[str] = set()
        self.training = True  # a model training, which no STOP ends
        self.asked: list[str] = []  # each POST
        self.missing: set[str] = set()
        self.stuck: set[str] = set()
        self.app = web.Application()
        self.app.router.add_post("/{call:.*}", self.post)
        self.app.router.add_get("/{kind}-status", self.status)

    async def post(self, request):
        call = request.match_info["call"]
        self.asked.append(call)
        if call in self.missing or not call.startswith("stop-"):
            self.training = self.training and not call.startswith("jobs/")
            return web.json_response({"detail": "Not Found"}, status=404)
        kind = call.removeprefix("stop-")
        if kind not in self.stuck:
            self.moves.discard(kind)
        return web.json_response({"success": True})

    async def status(self, request):
        kind = request.match_info["kind"]
        return web.json_response({f"{kind}_active": kind in self.moves})


@pytest.fixture
async def with_lelab(aiohttp_server, aiohttp_client, monkeypatch):
    fake = FakeLeLab()
    server = await aiohttp_server(fake.app)
    monkeypatch.setattr(green, "LELAB_URL", str(server.make_url("")).rstrip("/"))
    monkeypatch.setattr(lelab, "LOOK_S", 0.05)
    monkeypatch.setattr(lelab, "CONFIRM_S", 0.3)
    monkeypatch.setattr(lelab, "STOP_S", 0.6)

    def ends(*_a, **_kw):  # the Training page's own button only
        raise AssertionError("a STOP ended LeLab")

    monkeypatch.setattr(green, "stop_lelab", ends)
    app = make_app()
    await aiohttp_client(app)
    return fake, app


@pytest.mark.parametrize("kind", ["teleoperation", "recording", "replay", "inference"])
@pytest.mark.parametrize("button", [ALL, GREEN, AI, "fake-arm"])
async def test_each_stop_and_each_movement_of_lelab(with_lelab, kind, button):
    fake, app = with_lelab
    fake.moves = {kind}
    policy = kind == "inference"
    assert await until(lambda: beside(app) == {ALL, GREEN} | ({AI} if policy else set()))
    app[STOP_DESK].stop([button], "pi7")
    if button in (ALL, GREEN) or (policy and button == AI):
        assert await until(lambda: not fake.moves, 1)
        assert await until(lambda: beside(app) == set())
    else:
        await asyncio.sleep(0.3)
        assert fake.moves == {kind}
    every = {f"stop-{k}" for k in lelab.MOVEMENTS}
    sent = {ALL: every, GREEN: every, AI: {"stop-inference"}}.get(button, set())
    assert set(fake.asked) == sent and fake.training  # the training goes on
    assert not app[STOP_DESK].state()["robots"][GREEN]["failed"]


async def test_stop_all_during_only_a_training_changes_nothing_in_lelab(with_lelab):
    fake, app = with_lelab
    app[STOP_DESK].stop([ALL], "pi7")
    assert await until(lambda: len(fake.asked) == 4)
    await asyncio.sleep(0.2)
    assert fake.training and not any("jobs" in call for call in fake.asked)
    assert not app[STOP_DESK].state()["robots"][GREEN]["failed"]


@pytest.mark.parametrize("why", ["missing", "stuck"])
async def test_a_movement_that_lelab_does_not_end_is_not_confirmed(with_lelab, why):
    """LeLab is not ended instead."""
    fake, app = with_lelab
    fake.moves = {"teleoperation"}
    fake.missing |= {"stop-teleoperation"} if why == "missing" else set()
    fake.stuck |= {"teleoperation"} if why == "stuck" else set()
    app[STOP_DESK].stop([GREEN], "pi7")

    def failed():
        return app[STOP_DESK].state()["robots"][GREEN]["failed"]

    assert await until(failed, 3)
    assert not app[STOP_DESK].state()["robots"]["fake-arm"]["failed"]
    fake.missing.clear()
    fake.stuck.clear()
    app[STOP_DESK].stop([GREEN], "pi7")  # again
    assert await until(lambda: not failed(), 3)


async def test_no_robot_waits_for_lelab(with_lelab):
    fake, app = with_lelab
    fake.moves = fake.stuck = {"teleoperation"}
    t0 = time.monotonic()
    app[STOP_DESK].stop([ALL], "pi7")
    assert app[ARMS].right.stops and time.monotonic() - t0 < 0.1


async def test_the_test_mode_asks_no_lelab(with_lelab, monkeypatch):
    """There, the green arm is a simulated one: a STOP must not stop LeLab's real one."""
    fake, app = with_lelab
    monkeypatch.setattr(training.config, "simulating", lambda: True)
    app[STOP_DESK].stop([ALL], "pi7")
    await asyncio.sleep(0.2)
    assert not fake.asked


# ---------- the words on the pages ----------

SHOWN = """([line, text]) => { const w = document.querySelector(line);
  if (!w || w.hidden || !w.textContent.endsWith(text)) return false;
  const r = w.getBoundingClientRect();
  return r.width > 0 && r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; }"""
CORNER = ".stop-all-line"
GONE = """([line, text]) => { const w = document.querySelector(line);
  return !w || w.hidden || !w.textContent.includes(text); }"""


async def words_of(page, line, text) -> None:
    await page.wait_for_function(SHOWN, arg=[line, text], timeout=30_000)


@pytest.mark.parametrize(
    ("path", "own"),
    [
        ("/arm-control", ""),  # it drives the fake arm: only Stop All ends LeRobot there
        ("/webcam", ""),
        ("/monitor", ""),
        ("/monitor/so101", ""),
        ("/raspbot", ""),
        ("/monitor/raspbot", ""),
        ("/ros2", ""),
        ("/training", GREEN),
        ("/ai", AI),
    ],
)
async def test_the_warning_is_beside_each_stop_that_ends_it(aiohttp_server, monkeypatch, path, own):
    now = [Program(GREEN, True, WARNING)]
    monkeypatch.setattr(training, "programs", lambda app: now)
    server = await aiohttp_server(brain(Registry({}), ("so101", "raspbot", "ros2")))
    p, browser = await launch("--enable-unsafe-swiftshader")
    try:
        page = await browser.new_page(
            viewport={"width": 800, "height": 480}
        )  # small: GitHub draws 3D in software
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.goto(f"http://127.0.0.1:{server.port}{path}", wait_until="domcontentloaded")
        await words_of(page, CORNER, WARNING)
        # a page with no robot for its own STOP: that button's error hid the words of Stop All
        assert not [e for e in errors if "toUpperCase" in e]
        if path != "/training":  # its buttons can be below the edge of this small screen
            both = await page.evaluate(
                "(t) => [...document.querySelectorAll('.stop-warn')]"
                ".filter((w) => !w.hidden && w.textContent.includes(t)).length",
                WARNING,
            )
            assert both == (1 if own else 0)
        if own == AI:  # LeRobot Control: Stop AI does not end it
            now[:] = [Program(GREEN, False, WARNING)]
            await page.wait_for_function(GONE, arg=[".stop-warn", WARNING], timeout=30_000)
            await words_of(page, CORNER, WARNING)
        now.clear()  # the program ended
        await page.wait_for_function(GONE, arg=[CORNER, WARNING], timeout=30_000)
    finally:
        await browser.close()
        await p.stop()


async def test_the_phone_remote_says_limp_and_not_confirmed(aiohttp_server, monkeypatch):
    """Issues #623 and #627 together: the green arm goes limp while another arm does not take the
    STOP. The Phone Remote says both; when a second STOP works, it stops saying "not confirmed"."""
    monkeypatch.setattr(training, "programs", lambda app: [Program(GREEN, False, WARNING)])
    app = make_app()
    arm, broken = app[ARMS].right.arm, {"on": True}
    works = arm.stop

    def stop():
        if broken["on"]:
            raise OSError("no answer")
        works()

    monkeypatch.setattr(arm, "stop", stop)
    server = await aiohttp_server(app)
    p, browser = await launch()
    failed = "STOP not confirmed on fake-arm: press STOP again"
    says = "([t, on]) => document.body.innerText.includes(t) === on"
    try:
        page = await browser.new_page(viewport={"width": 390, "height": 780})
        await page.goto(f"http://127.0.0.1:{server.port}/remote", wait_until="domcontentloaded")
        await page.wait_for_function(says, arg=[WARNING, True], timeout=15_000)
        await page.click("#stop")
        await page.wait_for_function(says, arg=[failed, True], timeout=5_000)
        assert await page.evaluate(says, [WARNING, True])
        broken["on"] = False
        await page.click("#stop")
        await page.wait_for_function(says, arg=[failed, False], timeout=5_000)
        assert await page.evaluate(says, [WARNING, True])
    finally:
        await browser.close()
        await p.stop()
