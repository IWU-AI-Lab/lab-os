"""STOP on any page ends LeRobot Control and the trained policy (issue #627), and every page that
shows STOP warns before: the green arm goes limp. Fake LeRobot programs; no LeRobot, no real port.
The pages in a real browser: `headless.py`."""

import asyncio
import json
import sys
import threading
import time

import pytest
from headless import launch
from mcp import Client
from test_hub_server import make_app
from test_ros2_plugin import brain

from lab_os import ctrl_c
from lab_os import lerobot_teleop as lt
from lab_os import trained_policy as tp
from lab_os.devices import Registry
from lab_os.green import Check
from lab_os.hub.server import BRAIN
from lab_os.plugins.so101 import training
from lab_os.teleop.server import AI_STOP, LOOP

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


async def warning(client):
    return (await (await client.get("/api/stop-warning")).json())["warning"]


@pytest.mark.parametrize(
    ("api", "name"),
    [("lerobot-teleop", "LeRobot Control"), ("trained-policy", "the trained policy")],
)
async def test_stop_on_a_page_ends_it(aiohttp_client, runners, api, name):
    client = await aiohttp_client(make_app())
    runner = runners[api]
    assert await warning(client) == ""
    await start(client, api, runner)
    assert await warning(client) == WARNING
    said = f"STOP on pi7 ended {name}. The green follower is limp."
    async with client.ws_connect("/ws?role=monitor") as ws:  # a page that only watches
        await ws.send_json({"type": "hello", "agent": "x", "device": "pi7"})
        for _ in range(3):  # pressed again and again: LeRobot gets one Ctrl+C
            await ws.send_json({"type": "stop"})
            await asyncio.sleep(0.05)
        assert await until(lambda: runner.said == said)
    assert not runner.running() and await warning(client) == ""
    assert await until(lambda: "disconnected: torque off" in runner.lines)
    assert "interrupted while it let go" not in runner.lines
    assert (await (await client.get(f"/api/{api}")).json())["said"] == said
    async with asyncio.timeout(8):  # the activity list gets it just after the Training page
        while said not in await activity(client):
            await asyncio.sleep(0.02)
    await asyncio.sleep(0.1)
    assert (await activity(client)).count(said) == 1


@pytest.mark.parametrize("who", ["Claude Code", "the assistant"])
@pytest.mark.parametrize(
    ("api", "name"),
    [("lerobot-teleop", "LeRobot Control"), ("trained-policy", "the trained policy")],
)
async def test_the_stop_tool_of_an_ai_ends_it(aiohttp_client, runners, api, name, who):
    """Issue #651: the same as STOP on a page, but no Resume is needed after an AI's own stop."""
    app = make_app()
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
    said = f"STOP ended {name}. The green follower is limp."
    assert await until(lambda: runner.said == said)
    assert not runner.running() and app[LOOP].frozen and not app[AI_STOP].stopped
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
    training.page_stop(client.app, "pi7")
    said = f"STOP on pi7 ended the trained policy. {lt.MAY_HOLD}"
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


@pytest.mark.parametrize("robot", ["raspbot", "ros2"])
async def test_a_robot_pages_own_stop_ends_it_too(aiohttp_client, runners, robot):
    client = await aiohttp_client(brain(Registry({}), ("so101", robot)))
    await start(client, "trained-policy", tp.RUNNER)
    async with client.ws_connect(f"/ws/{robot}") as ws:
        await ws.send_json({"type": "stop", "device": "pi3"})
        assert await until(lambda: "STOP on pi3 ended" in tp.RUNNER.said)
    assert not tp.RUNNER.running()


async def test_a_or_x_in_the_headset_ends_it(aiohttp_client, runners):
    client = await aiohttp_client(make_app())
    await start(client, "lerobot-teleop", lt.RUNNER)
    async with client.ws_connect("/ws") as ws:
        await ws.send_json({"type": "hello", "agent": "x", "device": "quest1"})
        await ws.send_json({"type": "xr_input", "t": 1, "hands": {"right": HAND}})
        await asyncio.sleep(0.2)
        assert lt.RUNNER.running()  # input without A or X ends nothing
        pressed = HAND | {"buttons": {"a": True}}
        for t in range(2, 7):  # held
            await ws.send_json({"type": "xr_input", "t": t, "hands": {"right": pressed}})
        assert await until(lambda: "STOP on quest1 ended" in lt.RUNNER.said)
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
    training.page_stop(client.app, "desk")
    go.set()
    assert (await (await post).json())["said"] == "Not started: STOP was pressed."
    assert tp.RUNNER.proc is None

    real = tp.RUNNER.start

    def start_then_stop(plan):
        tp.RUNNER.stops += 1  # STOP came before its process was there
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
    training.page_stop(client.app, "desk")
    assert await until(ended.is_set)
    assert await until(lambda: tp.RUNNER.said != "")
    assert tp.RUNNER.said.startswith("STOP on desk ended the trained policy.")


async def test_stop_with_nothing_running_is_as_before(aiohttp_client, runners):
    client = await aiohttp_client(make_app())
    async with client.ws_connect("/ws?role=monitor") as ws:
        await ws.send_json({"type": "stop"})
        await asyncio.sleep(0.2)
    assert not any("ended" in t for t in await activity(client))


SHOWN = """(text) => { const w = document.querySelector('.bar .stop-warn');
  if (!w || w.textContent !== text) return false;
  const r = w.getBoundingClientRect();
  return r.width > 0 && r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; }"""
STOP_PAGES = (
    "/arm-control",
    "/webcam",
    "/monitor",
    "/monitor/so101",
    "/ai",
    "/remote",
    "/raspbot",
    "/monitor/raspbot",
    "/ros2",
)


@pytest.mark.parametrize("path", STOP_PAGES)
async def test_every_page_with_stop_shows_the_warning(aiohttp_server, monkeypatch, path):
    """The page asks the brain again only after it used the last answer. So at its second
    question, the page must show the first answer: one look, however slowly it draws (#650)."""
    now = {"text": WARNING, "asked": 0}

    def words():
        now["asked"] += 1
        return now["text"]

    async def used(text):
        now.update(text=text, asked=0)
        assert await until(lambda: now["asked"] >= 2, 30), f"{path} does not ask the brain"

    monkeypatch.setattr(training, "stop_warning", words)
    server = await aiohttp_server(brain(Registry({}), ("so101", "raspbot", "ros2")))
    p, browser = await launch("--enable-unsafe-swiftshader")
    try:
        page = await browser.new_page(
            viewport={"width": 800, "height": 480}
        )  # small: GitHub draws 3D in software
        url = f"http://127.0.0.1:{server.port}{path}"
        await page.goto(url, wait_until="domcontentloaded")
        await used(WARNING)
        assert await page.evaluate(SHOWN, WARNING)
        await used("")  # the program ended
        assert await page.evaluate("document.querySelector('.bar .stop-warn').hidden")
    finally:
        await browser.close()
        await p.stop()


async def test_the_phone_remote_says_limp_and_not_confirmed(aiohttp_server, monkeypatch):
    """Issues #623 and #627 together: the green arm goes limp while another arm does not take the
    STOP. The Phone Remote says both; when a second STOP works, it stops saying "not confirmed"."""
    monkeypatch.setattr(training, "stop_warning", lambda: WARNING)
    app = make_app()
    arm, broken = app[LOOP].arm, {"on": True}
    works = arm.stop

    def stop():
        if broken["on"]:
            raise OSError("no answer")
        works()

    monkeypatch.setattr(arm, "stop", stop)
    server = await aiohttp_server(app)
    p, browser = await launch()
    said = "(t) => document.querySelector('#msg').textContent === t"
    limp = "The green arm goes limp: hold it."
    try:
        page = await browser.new_page(viewport={"width": 390, "height": 780})
        await page.goto(f"http://127.0.0.1:{server.port}/remote", wait_until="domcontentloaded")
        await page.wait_for_function(SHOWN, arg=WARNING, timeout=15_000)
        await page.wait_for_function(
            "() => document.querySelector('#stop').title.includes('fake-arm')", timeout=15_000
        )
        await page.click("#stop")
        failed = "STOP not confirmed on fake-arm. Press STOP again, or switch off the arm's power."
        await page.wait_for_function(said, arg=f"{failed} {limp}", timeout=5_000)
        broken["on"] = False
        await page.click("#stop")
        await page.wait_for_function(said, arg=f"STOP pressed. {limp}", timeout=5_000)
    finally:
        await browser.close()
        await p.stop()
