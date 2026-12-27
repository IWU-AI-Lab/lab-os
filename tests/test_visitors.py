"""Visitor mode (quick job 35): "hey Jarvis, it's demo time" on the brain's own screen. The AI
decides: the hub's chat offers it tools to start and exit visitor mode and to wave, and it words the
welcome from the facts the start tool returns. Settings starts and exits it without asking. A
scripted stand-in plays the AI service (no internet, no keys); the wave runs on the fake arm."""

import asyncio
import json
from collections import deque
from dataclasses import replace

import pytest
from aiohttp import web
from test_chat import setup_for
from test_voice import key  # noqa: F401 (a fixture)

from lab_os import config, settings
from lab_os.ai.assistant import Assistant
from lab_os.ai.chat import Conversation
from lab_os.ai.spend import SpendLog
from lab_os.devices import Device, Registry
from lab_os.hub import chat_api, settings_api
from lab_os.hub import server as hub_server
from lab_os.hub.app_state import TOOLS_PROJECT
from lab_os.hub.live import LIVE_MODE
from lab_os.hub.server import TOOLS, create_brain_app, lab_status
from lab_os.hub.visitors import EXIT, START, WAVE, robots_here, spoken_name
from lab_os.kinematics import kinematics_for
from lab_os.permissions import PERMISSIONS, READ_ONLY
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.robots.fake import FakeArm
from lab_os.speeds import LIMITS
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.teleop.server import CONTROL, MOTION_ALLOWED
from lab_os.tools.robot import Refused, RobotTools, load_gestures, load_poses
from lab_os.venues import Venue, load_venue

FAST = {"deg_per_s": 900}


# ---------- the facts, the cards and the switches ----------


def test_robots_are_named_as_said_aloud():
    assert spoken_name("so101-white", "so101") == "the white SO-101 arm"
    assert spoken_name("xarm1", "xarm1s") == "the xArm xarm1"


def test_only_robots_really_plugged_in_are_named():
    reg = Registry(
        {
            "so101-white": Device("so101-white", "so101", ports=("/dev/w",)),
            "so101-green": Device("so101-green", "so101", ports=("/dev/g",)),
            "so101-green-leader": Device("so101-green-leader", "so101-leader", ports=("/dev/l",)),
            "fake-arm": Device("fake-arm", "fake"),
        }
    )
    plugged = {"/dev/g", "/dev/l"}
    exists = plugged.__contains__
    assert robots_here(reg, {"so101-white"}, exists) == ["so101-white", "so101-green"]
    assert robots_here(reg, set(), exists) == ["so101-green"]  # unplugged
    assert robots_here(reg, {"fake-arm"}, exists) == ["so101-green"]  # not a robot


def test_the_labs_cards_and_what_visitor_mode_hides():
    v = config.visitor_mode()
    assert v["hide_settings"] and v["hide_ai_spend"]
    assert {cid: c["say"] for cid, c in v["cards"].items()} == {
        "wave": "Ask me to wave",
        "vr-hub": "Open the VR hub",
    }
    assert v["cards"]["wave"]["ask"] and "ask" not in v["cards"]["vr-hub"]
    assert all(c["show"] for c in v["cards"].values())


def test_a_file_that_cannot_be_read_shows_visitors_nothing_private():
    (config.local_dir() / "place.yaml").write_text("visitor_mode: {hide_settings: false\n")
    assert config.visitor_mode() == {"hide_settings": True, "hide_ai_spend": True, "cards": {}}


def test_settings_have_a_switch_for_each_card_with_its_words():
    def switches() -> dict:
        lab = next(s for s in settings.read("lab") if s["id"] == "lab")
        own = [f for f in lab["fields"] if f["key"].startswith("place:visitor_mode.")]
        assert lab["fields"][: len(own)] == own  # together, first in The Lab
        assert all(f["kind"] == "bool" for f in own)
        return {f["label"]: f["value"] for f in own}

    lab = {"Hide Settings": True, "Hide AI Spend": True}
    lab |= {"Ask me to wave": True, "Open the VR hub": True}
    assert switches() == lab
    (config.local_dir() / "place.yaml").write_text(  # a new card needs no code
        'visitor_mode: {cards: {table: {say: "What is on the table?"}, broken: {ask: "Hm?"}}}\n'
    )
    assert switches() == lab | {"What is on the table?": True}
    settings.write("place:visitor_mode.cards.table.show", False, "lab")
    assert switches()["What is on the table?"] is False
    assert settings.reset("place:visitor_mode.cards.table.show", "lab") is True


# ---------- the wave on the fake arm ----------


@pytest.fixture
async def rig():
    arm = FakeArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState(), speed_scale=1.0)
    task = asyncio.create_task(loop.run())
    v = Venue("test", ("fake-arm",), True, ai_tools=FAST)
    yield RobotTools(loop, v, {"ws": None})
    task.cancel()


async def test_the_wave_plays_its_poses_and_ends_at_ready(rig):
    ready = load_poses()["so101"]["ready"]
    await rig.call("go_to_pose", name="ready")
    await rig.call("move_joints", joints={"shoulder_pan": ready["shoulder_pan"] + 20})
    assert rig.arm.read_joints()["shoulder_pan"] == pytest.approx(ready["shoulder_pan"] + 20)
    rig.limits = replace(rig.limits, deg_per_s=150)  # slow enough to reach each pose (~1 s)
    seen = []
    rig.loop.on_command = lambda m: seen.append(dict(m.get("joints") or {}))
    r = await rig.call("wave")
    assert r["result"] == "arrived"
    # every joint reaches the furthest the wave's steps send it, both ways (gestures.yaml)
    steps = load_gestures()["so101"]["wave"]["steps"]
    for j in ("shoulder_pan", "elbow_flex", "wrist_flex"):
        got = [c[j] for c in seen if j in c]
        deltas = [s.get(j, 0) for s in steps] + [0]
        assert max(got) == pytest.approx(ready[j] + max(deltas), abs=3), j  # within a tick (3°)
        assert min(got) == pytest.approx(ready[j] + min(deltas), abs=3), j
    # each swing turns back gently, like a pendulum (issue #455): the elbow slows to a crawl at
    # each turn, though it moves fast between them
    elbow = [c["elbow_flex"] for c in seen if "elbow_flex" in c]
    moves = [b - a for a, b in zip(elbow, elbow[1:], strict=False)]
    turns = [i for i, (a, b) in enumerate(zip(moves, moves[1:], strict=False)) if a * b < 0]
    assert len(turns) >= 4
    assert all(abs(moves[i]) < 1.5 and abs(moves[i + 1]) < 1.5 for i in turns)
    assert max(abs(d) for d in moves) > 2
    end = rig.arm.read_joints()
    assert all(abs(end[j] - ready[j]) < 1 for j in ready)
    assert rig.calls.entries[-1]["tool"] == "wave"  # on the AI Control page like a tool call


async def test_the_wave_keeps_the_safety_rules(rig):
    rig.control["ws"] = object()  # teleop has the arm
    with pytest.raises(Refused, match="a person has control"):
        rig.gesture_path("wave")
    rig.control["ws"] = None
    deep = {"from": "ready", "steps": [{"shoulder_lift": 60, "elbow_flex": -60, "wrist_flex": 60}]}
    rig.gestures = {"wave": deep}
    with pytest.raises(Refused, match="floor"):
        rig.gesture_path("wave")
    rig.gestures = {"wave": {"from": "ready", "steps": [{"shoulder_pan": 500}]}}
    path, notes = rig.gesture_path("wave")  # clipped to the soft limits, and says so
    assert path[1]["shoulder_pan"] < 120 and any("joint limit" in n for n in notes)


def test_every_gesture_stays_inside_the_limits_and_above_the_floor():
    arm = FakeArm()
    kin = kinematics_for(arm.model)
    floor = load_venue("lab").floor_cm
    poses = load_poses()
    for model, gestures in load_gestures().items():
        for name, g in gestures.items():
            base = poses[model][g["from"]]
            for step in g["steps"]:
                q = base | {j: base[j] + d for j, d in step.items()}
                for j, v in q.items():
                    lim = arm.limits[j]
                    assert lim.low + 3 <= v <= lim.high - 3, f"{model} {name}: {j} {v}"
                if model == arm.model:
                    lowest = min(p[2] for p, _ in kin.frames(q).values()) * 100
                    assert lowest > floor, f"{model} {name}: {lowest:.1f} cm"


# ---------- on the hub, with a stand-in for the AI ----------


def ai_service(script: deque, seen: list):
    """Each request gets the next reply: ("tool", name) or ("words", text)."""

    async def completions(request):
        seen.append(await request.json())
        kind, what = script.popleft()
        resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await resp.prepare(request)
        if kind == "tool":
            call = {"index": 0, "id": f"c{len(seen)}", "type": "function"}
            call["function"] = {"name": what, "arguments": "{}"}
            chunks = [{"choices": [{"index": 0, "delta": {"tool_calls": [call]}}]}]
            end = "tool_calls"
        else:
            chunks = [{"choices": [{"index": 0, "delta": {"content": what}}]}]
            end = "stop"
        chunks.append({"choices": [{"index": 0, "delta": {}, "finish_reason": end}]})
        chunks.append({"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 10}})
        for c in chunks:
            await resp.write(f"data: {json.dumps(c)}\n\n".encode())
        await resp.write(b"data: [DONE]\n\n")
        return resp

    async def models(request):
        return web.json_response({"data": []})

    app = web.Application()
    app.router.add_post("/v1/chat/completions", completions)
    app.router.add_get("/v1/models", models)
    return app


@pytest.fixture
async def hub(aiohttp_server, aiohttp_client, tmp_path, key, monkeypatch):  # noqa: F811
    """The brain on the fake arm, its chat answered by the stand-in. Returns (app, client, script,
    seen): put the AI's next replies in `script`; `seen` has every request the chat sent. No arm
    counts as plugged in, even if one is plugged in to this computer."""
    monkeypatch.setattr(
        settings_api, "robots_here", lambda reg, *a: robots_here(reg, *a, exists=lambda p: False)
    )
    script, seen = deque(), []
    setup = setup_for(await aiohttp_server(ai_service(script, seen)))
    chat = Conversation(Assistant(), SpendLog(tmp_path / "spend"), setups=lambda: {"main": setup})
    arm = FakeArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState())
    app = create_brain_app(loop, load_venue("lab"), internet=None, chat=chat)
    return app, await aiohttp_client(app), script, seen


async def start(client, on: bool = True) -> None:
    resp = await client.post("/api/visitor-mode", json={"on": on})
    assert await resp.json() == {"ok": True, "on": on}


async def change(client, setting: str, value) -> int:
    return (await client.post("/api/settings", json={"key": setting, "value": value})).status


async def get(client, path: str) -> dict:
    return await (await client.get(path)).json()


async def ask(client, text):
    resp = await client.post("/api/chat", json={"text": text})
    return [json.loads(line) for line in (await resp.text()).splitlines() if line]


def answer(events) -> str:
    return "".join(e["text"] for e in events if e["type"] == "text")


def offered(request) -> set[str]:
    return {t["function"]["name"] for t in request.get("tools") or []}


def tool_result(request) -> str:
    return next(m["content"] for m in reversed(request["messages"]) if m["role"] == "tool")


async def test_the_ai_starts_visitor_mode_and_welcomes_them(hub):
    app, client, script, seen = hub
    assert (await (await client.get("/api/status")).json())["visitors"] is None
    script.extend([("tool", START), ("words", "Welcome to the AI Comp Lab!")])
    events = await ask(client, "Hey Jarvis, it's demo time")
    assert offered(seen[0]) >= {START} and not offered(seen[0]) & {EXIT, WAVE}
    assert {"type": "visitor_mode", "on": True} in events
    facts = json.loads(tool_result(seen[1]))  # what the AI words the welcome from
    assert facts["place"] == "AI Comp Lab" and facts["about"].startswith("a lab where")
    assert "robots_here" not in facts  # the fake arm isn't a robot: none listed, none mentioned
    assert facts["cards_on_screen"] == ["Ask me to wave", "Open the VR hub"]
    assert answer(events) == "Welcome to the AI Comp Lab!"
    assert app[hub_server.BRAIN].chat.take_say() == "Welcome to the AI Comp Lab!"  # typed: speak it
    st = await (await client.get("/api/status")).json()
    assert st["venue"] == "lab" and st["visitors"]["cards"][0]["say"] == "Ask me to wave"
    assert not (await (await client.get("/api/spend")).json())["available"]
    s = await (await client.get("/api/settings")).json()
    assert s["sections"] == [] and s["visitor_mode"] == {"on": True, "hides": True, "here": True}
    r = await client.post("/api/settings", json={"key": "theme:clock", "value": "12h"})
    assert r.status == 403

    script.extend([("tool", EXIT), ("words", "Visitor mode is off.")])
    events = await ask(client, "Thanks Jarvis, you can exit visitor mode")
    assert offered(seen[2]) >= {EXIT, WAVE} and START not in offered(seen[2])
    assert {"type": "visitor_mode", "on": False} in events
    assert (await (await client.get("/api/status")).json())["visitors"] is None
    assert (await (await client.get("/api/settings")).json())["sections"]


async def test_the_ai_waves_only_in_visitor_mode(hub):
    app, client, script, seen = hub
    script.extend([("words", "I can't wave right now.")])
    await ask(client, "wave")
    assert WAVE not in offered(seen[-1])
    await start(client)
    script.extend([("tool", WAVE), ("words", "Hello!")])
    events = await ask(client, "Can the robot say hi to us?")
    assert {"type": "wave"} in events and answer(events) == "Hello!"
    tools = app[TOOLS].right
    for _ in range(100):
        if tools.who_has_control() == "ai":
            break
        await asyncio.sleep(0.02)
    assert tools.who_has_control() == "ai"  # waving
    script.extend([("tool", WAVE), ("words", "I'm already waving.")])
    await ask(client, "wave again")
    assert "already moving" in tool_result(seen[-1])
    await tools.stop()  # STOP ends the wave
    for _ in range(100):
        if tools.calls.entries:
            break
        await asyncio.sleep(0.02)
    assert tools.calls.entries[-1]["outcome"] == "stopped"
    app[CONTROL]["ws"] = object()  # teleop has the arm
    script.extend([("tool", WAVE), ("words", "Someone is driving the arm.")])
    await ask(client, "wave")
    assert "Arm Control" in tool_result(seen[-1])


async def test_only_from_the_brains_own_screen(hub, monkeypatch):
    app, client, script, seen = hub
    monkeypatch.setattr(hub_server, "is_local", lambda request: False)
    monkeypatch.setattr(settings_api, "is_local", lambda request: False)
    monkeypatch.setattr(chat_api, "is_local", lambda request: False)
    script.extend([("tool", START), ("words", "I can't from here.")])
    await ask(client, "it's demo time")
    assert START not in offered(seen[0])  # not offered: a call is refused
    assert len(seen) == 1 or "isn't a tool you have" in tool_result(seen[1])
    assert (await (await client.get("/api/status")).json())["visitors"] is None
    assert (await client.post("/api/visitor-mode", json={"on": True})).status == 403


async def test_settings_start_and_exit_it_without_asking(hub):
    app, client, script, seen = hub
    s = await get(client, "/api/settings")
    assert s["visitor_mode"] == {"on": False, "hides": False, "here": True}
    await start(client)
    assert app[hub_server.BRAIN].visitor_mode
    await start(client, False)
    assert not app[hub_server.BRAIN].visitor_mode
    for bad in ({"to": "visitors"}, {"on": "yes"}, {}):
        assert (await client.post("/api/visitor-mode", json=bad)).status == 400
    assert (await client.post("/api/venue", json={"to": "visitors"})).status == 404
    assert seen == []  # no AI needed


async def test_the_mcp_tool_switches_it(hub):
    app, client, *_ = hub
    server = app[hub_server.BRAIN].chat.tools.server
    for on in (True, False):
        await server.call_tool("visitor_mode", {"on": on})
        assert app[hub_server.BRAIN].visitor_mode is on


async def test_nothing_about_a_robot_changes(aiohttp_client):
    """Issue #805: before, visitor mode loaded another venue, and a limit that a person set could
    go away."""
    arm = FakeArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState(), one_to_one=False)
    loop.mapper.config.floor_m = 0.031
    venue = replace(
        load_venue("lab"),
        motion_allowed=False,
        one_to_one=False,
        ai_tools={"max_joint_change_deg": 7, "max_move_cm": 3, "min_z_cm": 2.5},
    )
    car = RaspbotDesk(FakeRaspbot(name="raspbot1"))
    app = create_brain_app(loop, venue, internet=None, robots={"raspbot": [car]})
    client = await aiohttp_client(app)
    LIMITS.set_master(0.9)
    LIMITS.set_max("raspbot1", 0.4)
    LIMITS.set_max(arm.name, 0.3)
    PERMISSIONS.set_mode(arm.name, READ_ONLY)

    async def now() -> dict:
        brain, tools = app[hub_server.BRAIN], app[TOOLS].right
        st = await get(client, "/api/status")
        return {
            "venue": (st["venue"], brain.venue, tools.venue, app[TOOLS_PROJECT].venue),
            "speeds": (LIMITS.venue, LIMITS.master, LIMITS.own("raspbot1"), LIMITS.own(arm.name)),
            "limits": (car.limit, loop.limit, loop.speed_scale),
            "motion": app[MOTION_ALLOWED](),
            "one_to_one": (loop.one_to_one, loop.modes()),
            "floor": (loop.mapper.config.floor_m, tools.venue.floor_cm),
            "each move": tools.limits,
            "ai mode": PERMISSIONS.own(arm.name),
            "assistant": (st["persona"], st["voice"]["wake"]),
        }

    before = await now()
    assert before["limits"][:2] == (0.4, 0.3) and before["motion"] is False
    assert before["ai mode"] == READ_ONLY and before["each move"].max_move_cm == 3
    await start(client)
    assert await now() == before
    await start(client, False)
    assert await now() == before


async def test_any_place_any_venue_and_any_arm(aiohttp_client, tmp_path):
    """A place with no cards, a venue with another name, and an arm that is not in the venue."""
    config.use(config.new_place(tmp_path / "home"))
    arm = FakeArm()
    arm.connect()
    loop = TeleopLoop(arm=arm, inputs=InputState())
    app = create_brain_app(loop, Venue("garage", ("so101-white",), True), internet=None)
    client = await aiohttp_client(app)
    await start(client)
    st = await get(client, "/api/status")
    assert st["venue"] == "garage"
    assert st["visitors"] == {"cards": [], "hides_ai_spend": True}
    assert "cards_on_screen" not in settings_api._facts(app)  # the welcome names none


async def test_a_restart_ends_it(hub, aiohttp_client):
    app, client, *_ = hub
    await start(client)
    again = await aiohttp_client(
        create_brain_app(
            TeleopLoop(arm=FakeArm(), inputs=InputState()), load_venue("lab"), internet=None
        )
    )
    assert (await get(again, "/api/status"))["visitors"] is None


async def test_a_card_switched_off_does_not_show_and_the_wave_stays(hub):
    app, client, script, seen = hub
    assert await change(client, "place:visitor_mode.cards.wave.show", False) == 200
    script.extend([("tool", START), ("words", "Welcome!"), ("words", "Hello again.")])
    await ask(client, "our guests are here")
    assert json.loads(tool_result(seen[1]))["cards_on_screen"] == ["Open the VR hub"]
    cards = (await get(client, "/api/status"))["visitors"]["cards"]
    assert [c["say"] for c in cards] == ["Open the VR hub"] and "show" not in cards[0]
    await ask(client, "hello")
    assert WAVE in offered(seen[-1])


async def test_with_hide_settings_off_a_setting_changes_at_once(hub):
    app, client, *_ = hub
    assert await change(client, "place:visitor_mode.hide_settings", False) == 200
    await start(client)
    s = await get(client, "/api/settings")
    assert s["sections"] and s["visitor_mode"] == {"on": True, "hides": False, "here": True}
    assert await change(client, "theme:clock", "12h") == 200
    assert await change(client, "place:visitor_mode.cards.vr-hub.show", False) == 200
    cards = (await get(client, "/api/status"))["visitors"]["cards"]
    assert [c["say"] for c in cards] == ["Ask me to wave"]
    assert await change(client, "place:visitor_mode.hide_settings", True) == 200
    assert await change(client, "theme:clock", "24h") == 403  # hidden again, at once
    reset = await client.post("/api/settings/reset", json={"keys": ["theme:clock"]})
    assert reset.status == 403


async def test_hide_ai_spend(hub):
    app, client, *_ = hub
    live = app[LIVE_MODE]

    async def shown() -> set[bool]:
        spend = (await get(client, "/api/spend"))["available"]
        return {spend, "ai_spend" in lab_status(app), not live.hides_cost()}

    assert await shown() == {True}
    await start(client)
    assert await shown() == {False}
    assert (await get(client, "/api/status"))["visitors"]["hides_ai_spend"] is True
    settings.write("place:visitor_mode.hide_ai_spend", False)
    assert await shown() == {True}  # at once, while visitor mode is on
    assert (await get(client, "/api/status"))["visitors"]["hides_ai_spend"] is False


async def test_a_locked_limit_stays_on_in_visitor_mode(hub):
    app, client, *_ = hub
    (config.local_dir() / "venues").mkdir(exist_ok=True)
    (config.local_dir() / "venues" / "lab.yaml").write_text("limits_locked: true\n")
    settings.write("place:visitor_mode.hide_settings", False)
    await start(client)
    resp = await client.post("/api/settings", json={"key": "venue:limits.floor", "value": False})
    assert resp.status == 400 and "limits_locked: true" in (await resp.json())["message"]
