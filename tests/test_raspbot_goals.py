"""Issue #658: AI tasks with a goal on the Raspbot (drive to an object, look for something, wander).
On the fake Raspbot in its room with things in it, with a clock that jumps (tests/raspbot_room.py).
A scripted model drives through the brain's own task loop and MCP tools: no internet, no keys."""

import asyncio
import io
import json
import math
import time
from types import SimpleNamespace

import numpy as np
import pytest
from mcp.server.mcpserver import MCPServer
from PIL import Image
from raspbot_room import Car, at_once, play
from test_raspbot_exact import known, until

from lab_os import config
from lab_os.ai import recovery, task_loop
from lab_os.ai.client import ToolCall
from lab_os.ai.models import Setup
from lab_os.ai.robot_memory import RobotMemory
from lab_os.ai.spend import SpendLog
from lab_os.ai.task_loop import FINISH, NOTE, TIME_OVER, TaskLoop
from lab_os.ai.tools import ChatTools
from lab_os.plugins.raspbot import INSTRUCTIONS, follow, marks, sight
from lab_os.plugins.raspbot.moves import Move
from lab_os.plugins.raspbot.tools import AWAY_DEG, RaspbotTools, Refused, add_raspbot_tools
from lab_os.plugins.raspbot.trip import BLOCKED_DRIVES, STILL_MOVES, Trip
from lab_os.plugins.raspbot.world import Room, Thing
from lab_os.tools.calllog import CallLog

RED, BLUE, GREEN = (210, 30, 30), (30, 50, 210), (30, 180, 40)


class ColourDetector:
    """A stand-in for YOLOE: each colour in the picture is a thing."""

    names = ["chair", "box", "cup", "red cube", "blue cube"]
    colours = {"chair": 0, "box": 2, "cup": 1}  # the word → its colour (RGB)
    blind = False

    def detect(self, jpeg: bytes) -> list[dict]:
        rgb = np.asarray(Image.open(io.BytesIO(jpeg)).convert("RGB")).astype(int)
        h, w, _ = rgb.shape
        out = []
        for name, c in self.colours.items():
            others = [rgb[:, :, n] for n in range(3) if n != c]
            mask = (rgb[:, :, c] > 110) & (rgb[:, :, c] - np.maximum(*others) > 70)
            columns = np.flatnonzero(mask.sum(0) >= 4)
            for part in np.split(columns, np.flatnonzero(np.diff(columns) > 3) + 1):
                if len(part) < 3 or self.blind:
                    continue
                rows = np.flatnonzero(mask[:, part].any(1))
                x, y = part[0] / w, rows[0] / h
                box = {"x": x, "y": y, "w": len(part) / w, "h": (rows[-1] + 1) / h - y}
                out.append({"name": name, "score": 0.9, "box": box})
        return out


class Brain:
    """The car's tools on an MCP server, and the task loop. `model(sent)` is the scripted model: it
    returns the next tool calls, as (name, arguments)."""

    def __init__(self, car: Car, monkeypatch, tmp_path, model=None, minutes: float = 5.0) -> None:
        clock = asyncio.get_running_loop().time
        monkeypatch.setattr(task_loop, "time", SimpleNamespace(monotonic=clock, time=time.time))
        self.car, self.model, self.calls, self.offered = car, model, CallLog(), []
        car.desk.calibration = known()
        server = MCPServer(name="t")
        self.detector = ColourDetector()
        self.tools = RaspbotTools(
            car.desk, self.snapshot, self.calls, lambda: True, car.bot.pictures
        )
        add_raspbot_tools(server, [self.tools])
        self.tools.mover.compute = at_once
        self.tools.detector = lambda: self.detector
        setup = Setup("test", "http://none", "test-model", None, "Test AI", 0.1, 0.5)
        self.loop = TaskLoop(
            ChatTools(server),
            lambda: [self.tools],
            SpendLog(tmp_path / "spend.jsonl"),
            self.calls,
            settings=lambda: config.AI_TASKS_DEFAULTS | {"on": True, "time_limit_min": minutes},
            setups=lambda: {"test": setup},
            memory=RobotMemory(lambda: tmp_path / "memory"),
        )
        self.loop._ask = self._ask

    async def snapshot(self) -> bytes:
        return self.car.room.picture()

    async def _ask(self, _setup, sent, reply, tools) -> None:
        self.offered = [t["function"]["name"] for t in tools]
        await asyncio.sleep(2)  # the model thinks
        n = self.loop.state["rounds"]
        reply.tool_calls = [
            ToolCall(f"c{n}-{i}", name, json.dumps(args))
            for i, (name, args) in enumerate(self.model(sent))
        ]

    def start(self, goal: str) -> None:
        self.loop.start(goal, "test", self.tools.name)

    async def end(self) -> dict:
        while self.loop.running:
            await asyncio.sleep(0.1)
        return self.loop.status()["task"]

    def did(self, tool: str) -> list[dict]:
        return [e for e in self.calls.entries if e["tool"] == tool]


def answers(sent: list[dict]) -> list[dict]:
    """The tool answers of the last round."""
    out = []
    for m in reversed(sent):
        if m["role"] == "assistant":
            break
        if m["role"] == "tool":
            text = m["content"]
            out.append(json.loads(text) if text.startswith("{") else {"text": text})
    return out[::-1]


def note(sent: list[dict]) -> str:
    """The note with the time and the path. There is only the newest one."""
    parts = [p for m in sent if isinstance(m["content"], list) for p in m["content"]]
    notes = [p["text"] for p in parts if p.get("text", "").startswith(NOTE)]
    assert len(notes) <= 1
    return notes[0] if notes else ""


def finish(result: str, summary: str) -> list:
    return [(FINISH, {"result": result, "summary": summary})]


def go_to_the_chair(sent: list[dict]) -> list:
    last = answers(sent)
    if last and last[0].get("result") == "arrived":
        return finish("done", "The car is at the chair.")
    return [("raspbot_drive_to", {"label": "chair"})]


def wander(sent: list[dict]) -> list:
    """Drive until something is in the way, then turn. It ends only when the time is over."""
    if any(m["content"] == TIME_OVER for m in sent):
        return finish("done", "I drove around and saw a box.")
    last = answers(sent)
    if last and last[0].get("result") == "obstacle":
        return [("raspbot_turn", {"direction": "right", "degrees": 100}), ("raspbot_camera", {})]
    return [("raspbot_drive", {"direction": "forward", "cm": 60}), ("raspbot_camera", {})]


# ---- a goal with an end ----


def test_a_goal_with_an_end_drives_to_the_object(monkeypatch, tmp_path):
    chair = Thing(70, 230, rgb=RED)

    async def scene():
        async with Car(wall_cm=300, things=(chair, Thing(-70, 240, rgb=BLUE))) as car:
            brain = Brain(car, monkeypatch, tmp_path, go_to_the_chair)
            brain.start("Drive to the red chair")
            out = await brain.end()
            assert out["result"] == "done" and out["message"] == "The car is at the chair."
            room = car.room
            # at the front stop: the sensor is 9 cm in front of the car's middle
            gap = math.dist((room.x, room.y), (chair.x, chair.y)) - chair.radius - 9
            assert 12 < gap < 22
            moves = [m["outcome"] for m in brain.did("raspbot_drive_to")]
            assert len(moves) > 1  # each one 5 s at most, and the model called it again
            assert moves == ["time_limit"] * (len(moves) - 1) + ["arrived"]
            assert out["retries"] == 0 and not brain.tools.trip.blocked
            trip = brain.tools.trip
            assert math.dist((trip.x, trip.y), (room.x, room.y)) < 25

    play(monkeypatch, scene)


def test_one_drive_to_an_object_lasts_5_s_at_most(monkeypatch, tmp_path):
    async def scene():
        async with Car(wall_cm=300, things=(Thing(100, 250, rgb=RED),)) as car:
            brain = Brain(car, monkeypatch, tmp_path)
            clock, driven = asyncio.get_running_loop().time, 0.0
            task = asyncio.create_task(brain.tools.call("drive_to", label="chair"))
            while not task.done():
                before = clock()
                await asyncio.sleep(0.01)
                driven += clock() - before if car.desk.moving else 0.0
            out = task.result()
            assert out["result"] == "time_limit" and "Call it again" in out["message"]
            assert 4.5 < driven <= 5.2
            assert 12 < car.room.turn < 30  # it turned to the chair first

    play(monkeypatch, scene)


def test_the_car_brings_the_object_to_the_middle(monkeypatch, tmp_path):
    """Issue #705: raspbot1 ended with the chair 22° to the right."""

    async def scene():
        async with Car(wall_cm=300, things=(Thing(25, 230, rgb=RED),)) as car:
            brain = Brain(car, monkeypatch, tmp_path)
            car.room.gains = np.array([0.9, 0.9, 1.0, 1.0])  # it drifts to the left
            out = await brain.tools.call("drive_to", label="chair", speed_pct=40)
            assert out["result"] in ("time_limit", "arrived")
            room = car.room
            to_chair = math.degrees(math.atan2(25 - room.x, 230 - room.y))
            assert abs(to_chair - room.turn) < 10

    play(monkeypatch, scene)


def test_the_car_stops_and_turns_when_the_object_is_far_from_the_middle(monkeypatch, tmp_path):
    async def scene():
        async with Car(wall_cm=300, things=(Thing(0, 250, rgb=RED),)) as car:
            brain = Brain(car, monkeypatch, tmp_path)
            mover, run, did = brain.tools.mover, brain.tools.mover.run, []

            async def watch(direction, *args, **how):
                move = await run(direction, *args, **how)
                did.append((direction, move.result, move.drove_s))
                return move

            mover.run = watch
            task = asyncio.create_task(brain.tools.call("drive_to", label="chair"))
            await until(lambda: car.desk.moving == "forward")
            await asyncio.sleep(0.8)
            for _ in range(3):  # somebody pushes it: the chair is now to the right
                car.room.step()
                car.room.turn -= 8
                await asyncio.sleep(0.15)
            out = await task
            assert [d[:2] for d in did[:2]] == [("forward", "done"), ("right", "done")]
            assert did[-1][0] == "forward" and out["result"] == "time_limit"
            assert sum(d[2] for d in did) <= 5.3  # all its moves together
            assert abs(car.room.turn) < 10 and out["driven_cm"] > 20

    play(monkeypatch, scene)


def test_the_car_stops_when_the_camera_loses_the_object(monkeypatch, tmp_path):
    async def scene():
        async with Car(wall_cm=300, things=(Thing(0, 250, rgb=RED),)) as car:
            brain = Brain(car, monkeypatch, tmp_path)
            clock = asyncio.get_running_loop().time
            task = asyncio.create_task(brain.tools.call("drive_to", label="chair"))
            await until(lambda: car.desk.moving)
            await asyncio.sleep(1)
            brain.detector.blind = True
            lost = clock()
            await until(lambda: not car.desk.moving)
            assert 0.35 < clock() - lost < 0.65
            out = await task
            assert out["result"] == "lost" and "did not see the chair" in out["message"]
            # not there at all: nothing moves
            sent = len(car.bot.sent)
            out = await brain.tools.call("drive_to", label="chair")
            assert out["result"] == "not_seen"
            assert not [c for c in car.bot.sent[sent:] if c[0] == "drive"]
            with pytest.raises(Refused, match="no word for"):
                await brain.tools.call("drive_to", label="dragon")

    play(monkeypatch, scene)


def test_the_car_stops_when_the_camera_stops(monkeypatch, tmp_path):
    async def scene():
        async with Car(wall_cm=300, things=(Thing(0, 250, rgb=RED),)) as car:
            brain = Brain(car, monkeypatch, tmp_path)
            clock = asyncio.get_running_loop().time
            task = asyncio.create_task(brain.tools.call("drive_to", label="chair"))
            await until(lambda: car.desk.moving)
            await asyncio.sleep(1)
            monkeypatch.setattr(car.bot, "PICTURE_S", 30)
            stopped = clock()
            await until(lambda: not car.desk.moving)
            assert clock() - stopped < 0.75
            assert (await task)["result"] == "lost"

    play(monkeypatch, scene)


def test_another_thing_in_the_way_is_not_the_object(monkeypatch, tmp_path):
    async def scene():
        # a low box, and behind it a high chair: the camera sees the chair above the box
        box, chair = Thing(0, 100, 14, up_cm=1, rgb=BLUE), Thing(0, 260, 20, rgb=RED)
        async with Car(wall_cm=300, things=(box, chair)) as car:
            brain = Brain(car, monkeypatch, tmp_path)
            # the sensor's beam is wider than the chair's own place in the picture
            monkeypatch.setattr(follow, "AHEAD_DEG", -20.0)
            out = {"result": "time_limit"}
            while out["result"] == "time_limit":
                out = await brain.tools.call("drive_to", label="chair")
            assert out["result"] == "obstacle" and "Drive around it" in out["message"]
            assert brain.tools.trip.blocked and car.room.y < 75

    play(monkeypatch, scene)


# ---- the picture counts more than the detector (issue #706) ----


class ShyDetector(ColourDetector):
    """As YOLOE with raspbot1's chair: it does not know a thing from very near."""

    def detect(self, jpeg: bytes) -> list[dict]:
        return [d for d in super().detect(jpeg) if d["box"]["h"] < 0.8]


def between_the_legs(room: Room) -> int:
    """The front sensor looks between the chair's legs: it measures the wall."""
    room.step()
    return round((room.walls[0] - 9 - room.y) * 10)


def go_until_near(sent: list[dict]) -> list:
    last = answers(sent)
    if last and last[0].get("result") == "near":
        return finish("done", "The chair is large and straight ahead.")
    return [("raspbot_drive_to", {"label": "chair"})]


def test_a_thing_with_thin_legs_is_near_when_the_detector_loses_it(monkeypatch, tmp_path):
    monkeypatch.setattr(Room, "distance_mm", between_the_legs)
    chair = Thing(0, 180, rgb=RED)

    async def scene():
        async with Car(wall_cm=400, things=(chair,)) as car:
            brain = Brain(car, monkeypatch, tmp_path, go_until_near)
            brain.detector = ShyDetector()
            brain.start("Drive to the chair")
            out = await brain.end()
            assert out["result"] == "done" and out["retries"] == 0
            last = brain.did("raspbot_drive_to")[-1]
            assert last["outcome"] == "near" and last["result"]["distance_mm"] > 1000
            assert "probably directly in front" in last["result"]["message"]
            gap = math.dist((car.room.x, car.room.y), (chair.x, chair.y)) - chair.radius - 9
            assert 10 < gap < 80
            # again: the car does not move, and the model gets a new picture
            tools, sent = brain.tools, len(car.bot.sent)
            server = brain.loop.tools.server
            result = await server.call_tool("raspbot_drive_to", {"label": "chair"})
            assert [c.type for c in result.content] == ["text", "image"]
            assert json.loads(result.content[0].text)["result"] == "near"
            assert not [c for c in car.bot.sent[sent:] if c[0] == "drive"]
            # after a small turn, the car still stands in front of it
            await tools.call("turn", direction="right", degrees=15)
            assert (await tools.call("drive_to", label="chair"))["result"] == "near"
            # now it looks away
            await tools.call("turn", direction="right", degrees=60)
            assert (await tools.call("drive_to", label="chair"))["result"] == "not_seen"
            assert (await tools.call("drive_to", label="cup"))["result"] == "not_seen"

    play(monkeypatch, scene)


def test_a_large_thing_at_the_side_is_not_near():
    follower = follow.Follower(None, None, known())
    follower._from = 0.0

    def see(x: float, w: float, h: float) -> None:
        box = {"x": x * 640, "y": 0, "w": w * 640, "h": h * 480}
        one = {"picture_px": {"x": (x + w / 2) * 640, "y": h * 240}, "box_px": box}
        follower._near = math.inf
        follower._take({"width_px": 640, "height_px": 480, "found": [one]}, 1.0)

    see(0.43, 0.21, 0.46)  # raspbot1's chair from far away
    assert not follower.large and follower.ahead
    see(0.8, 0.2, 0.78)  # near, at the right side
    assert follower.large and not follower.ahead and follower.deg > AWAY_DEG
    see(0.03, 0.58, 0.82)  # directly in front of the car
    assert follower.large and follower.ahead


def test_not_found_says_what_the_detector_did_and_brings_a_picture(monkeypatch, tmp_path):
    async def scene():
        async with Car(wall_cm=300, things=(Thing(0, 250, rgb=RED),)) as car:
            brain = Brain(car, monkeypatch, tmp_path)
            brain.detector.blind = True
            out = await brain.tools.call("find_object", label="chair")
            assert out["count"] == 0 and "It can still be there" in out["message"]
            server = brain.loop.tools.server
            result = await server.call_tool("raspbot_drive_to", {"label": "chair"})
            assert [c.type for c in result.content] == ["text", "image"]
            out = json.loads(result.content[0].text)
            assert out["result"] == "not_seen" and "The detector found no chair" in out["message"]
            assert "look at the new picture yourself" in out["message"]
            brain.detector.blind = False
            result = await server.call_tool("raspbot_drive_to", {"label": "chair"})
            assert [c.type for c in result.content] == ["text"]  # the detector saw it all the time

    play(monkeypatch, scene)


def test_the_car_becomes_slower_before_an_object(monkeypatch, tmp_path):
    async def scene():
        async with Car(wall_cm=150) as car:
            brain = Brain(car, monkeypatch, tmp_path)
            speeds: list[tuple[int, float]] = []  # (the front distance, the fastest wheel)
            drive = car.bot.drive

            async def watch(wheels, **how):
                speeds.append((car.bot.fresh_distance_mm, max(wheels)))
                await drive(wheels, **how)

            car.bot.drive = watch
            out = await brain.tools.call("approach", speed_pct=50)
            assert out["result"] == "obstacle" and out["speed_pct"] == 50
            assert car.desk.speed == 0.5  # the Speed slider stays
            assert max(s for mm, s in speeds if mm > 1000) == pytest.approx(0.5)
            near = [s for mm, s in speeds if 200 < mm < 350]
            assert near and max(near) == pytest.approx(0.2, abs=0.02)  # the AI's lowest speed
            assert out["distance_mm"] > 170
            car.bot.drive = drive
            await brain.tools.call("drive", direction="back", cm=20, speed_pct=50)
            back = [c for c in car.bot.sent if c[0] == "drive" and max(c[1:]) < 0]
            assert min(min(c[1:]) for c in back) == pytest.approx(-0.5)  # only forward is slower

    play(monkeypatch, scene)


def test_the_model_reads_that_its_own_look_counts(monkeypatch, tmp_path):
    seen = []

    def model(sent):
        seen.append(note(sent))
        return finish("done", "At the chair.") if len(seen) > 1 else [("raspbot_camera", {})]

    async def scene():
        async with Car() as car:
            brain = Brain(car, monkeypatch, tmp_path, model)
            brain.start("Drive to the chair")
            assert (await brain.end())["result"] == "done"
            assert "you are there" in seen[-1]

    play(monkeypatch, scene)
    assert "counts more than the object detector" in INSTRUCTIONS
    assert "raspbot_turn right 10, then raspbot_drive forward 30" in INSTRUCTIONS


# ---- an open goal ----


def test_an_open_goal_ends_as_done_at_its_time_also_with_many_obstacles(monkeypatch, tmp_path):
    things = (Thing(0, 120, rgb=BLUE), Thing(130, -20, rgb=RED), Thing(-20, -120, rgb=GREEN))

    async def scene():
        async with Car(things=things) as car:
            brain = Brain(car, monkeypatch, tmp_path, wander, minutes=4)
            brain.start("Wander around the room")
            out = await brain.end()
            assert out["result"] == "done" and out["message"] == "I drove around and saw a box."
            assert 200 < out["seconds"] < 240
            drives = [e["outcome"] for e in brain.did("raspbot_drive")]
            assert drives.count("obstacle") > recovery.RETRIES + 1
            assert brain.offered == [FINISH]  # at the end, it can only finish
            assert not brain.did("ai_check")  # no obstacle was a failed step

    play(monkeypatch, scene)


def test_the_model_gets_the_time_and_one_note_with_its_path(monkeypatch, tmp_path):
    notes = []

    def model(sent):
        notes.append(note(sent))
        if len(notes) == 1:
            system = sent[0]["content"]
            assert "An open goal" in system and "An obstacle is not a failed step" in system
        return wander(sent) if len(notes) < 50 else finish("done", "It wandered 50 steps.")

    async def scene():
        async with Car() as car:
            brain = Brain(car, monkeypatch, tmp_path, model, minutes=30)
            brain.start("Wander around the room")
            out = await brain.end()
            assert out["result"] == "done" and out["rounds"] == 50  # more than 40
            assert "since the start" in notes[1] and "estimate" in notes[1]
            assert "Something was in the way at" in notes[-1] and len(notes[-1]) < 1300

    play(monkeypatch, scene)


def test_a_slow_model_still_ends_an_open_goal(monkeypatch, tmp_path):
    async def scene():
        async with Car() as car:
            brain = Brain(car, monkeypatch, tmp_path, wander, minutes=1)
            quick = brain.loop._ask

            async def slow(setup, sent, reply, tools):
                if len(tools) > 1:
                    await asyncio.sleep(80)
                await quick(setup, sent, reply, tools)

            brain.loop._ask = slow
            brain.start("Wander")
            assert (await brain.end())["result"] == "done"
            assert not car.bot.sent

    play(monkeypatch, scene)


def test_a_model_that_does_not_finish_ends_at_the_time_limit(monkeypatch, tmp_path):
    late = []

    def model(sent):
        if any(m["content"] == TIME_OVER for m in sent):
            late.append(answers(sent))
        return [("raspbot_turn", {"direction": "right", "degrees": 30})]

    async def scene():
        async with Car() as car:
            brain = Brain(car, monkeypatch, tmp_path, model, minutes=1)
            brain.start("Wander")
            out = await brain.end()
            assert out["result"] == "time limit" and 60 <= out["seconds"] < 62
            assert brain.did("raspbot_turn")  # after the time, no move runs
            assert len(late) > 2 and "the time is over" in late[-1][0]["text"]

    play(monkeypatch, scene)


# ---- a car that is stuck ----


@pytest.mark.parametrize("wall_cm", [150, 400])  # the sensor sees the wall, or it is too far
def test_a_stuck_car_ends_the_task(monkeypatch, tmp_path, wall_cm):
    async def scene():
        async with Car(wall_cm=wall_cm) as car:
            car.room.held = True
            brain = Brain(car, monkeypatch, tmp_path, wander)
            brain.start("Wander around the room")
            out = await brain.end()
            assert out["result"] == "failed" and "The car is stuck" in out["message"]
            drives = [e["result"] for e in brain.did("raspbot_drive")]
            assert len(drives) == STILL_MOVES
            assert abs(drives[0]["driven_cm"]) < 1 and "stuck" in drives[0]["message"]

    play(monkeypatch, scene)


def test_a_car_that_is_shut_in_ends_the_task(monkeypatch, tmp_path):
    ring = [(34 * math.sin(a), 34 * math.cos(a)) for a in np.radians(range(0, 360, 30))]

    async def scene():
        async with Car(things=tuple(Thing(x, y, 9, rgb=BLUE) for x, y in ring)) as car:
            brain = Brain(car, monkeypatch, tmp_path, wander)
            brain.start("Find out where you can go")
            out = await brain.end()
            assert out["result"] == "failed" and f"in {BLOCKED_DRIVES} drives" in out["message"]
            assert brain.did("raspbot_turn")

    play(monkeypatch, scene)


def test_failed_steps_count_only_in_a_row(monkeypatch, tmp_path):
    bad = [("raspbot_drive_to", {"label": "dragon"})]
    good = [("raspbot_turn", {"direction": "left", "degrees": 20})]
    steps = [*[bad] * 3, good, good, *[bad] * 9]

    async def scene():
        async with Car() as car:
            brain = Brain(car, monkeypatch, tmp_path, lambda sent: steps.pop(0))
            brain.start("Drive to the dragon")
            out = await brain.end()
            assert out["result"] == "failed" and "no word for" in out["message"]
            assert out["rounds"] == 5 + recovery.RETRIES + 1

    play(monkeypatch, scene)


# ---- STOP ----


@pytest.mark.parametrize("goal", ["chair", "wander", "stuck", "look around"])
def test_stop_ends_each_kind_of_task_at_once(monkeypatch, tmp_path, goal):
    async def scene():
        async with Car(wall_cm=300, things=(Thing(0, 250, rgb=RED),)) as car:
            look = [("raspbot_look_around", {"behind": True})]
            model = {"chair": go_to_the_chair, "look around": lambda sent: look}.get(goal, wander)
            car.room.held = goal == "stuck"
            brain = Brain(car, monkeypatch, tmp_path, model)
            brain.start("A goal")
            await until(lambda: car.desk.moving, 30)
            await asyncio.sleep(0.5)
            await car.desk.stop("a page")
            assert not car.desk.moving and car.bot.sent[-1] == ("stop",)
            clock = asyncio.get_running_loop().time
            stopped, sent = clock(), [c for c in car.bot.sent if c[0] == "drive"]
            out = await brain.end()
            assert out["result"] == "stopped" and clock() - stopped < 4
            assert [c for c in car.bot.sent if c[0] == "drive"] == sent
            assert car.desk.driver is None

    play(monkeypatch, scene)


def test_stop_before_the_car_moves_ends_the_drive_to_an_object(monkeypatch, tmp_path):
    async def scene():
        async with Car(wall_cm=300, things=(Thing(0, 250, rgb=RED),)) as car:
            brain = Brain(car, monkeypatch, tmp_path)
            task = asyncio.create_task(brain.tools.call("drive_to", label="chair"))
            await asyncio.sleep(0.2)  # it looks for the chair
            await car.desk.stop("a page")
            assert (await task)["result"] == "stopped"
            assert not [c for c in car.bot.sent if c[0] == "drive"]

    play(monkeypatch, scene)


# ---- the pictures ----


def test_look_around_gives_pictures_with_their_directions(monkeypatch, tmp_path):
    async def scene():
        async with Car(things=(Thing(0, -150, 20, rgb=RED),)) as car:
            brain = Brain(car, monkeypatch, tmp_path)
            out = await brain.tools.call("look_around")
            assert out["result"] == "done" and not car.bot.sent
            names = [p.split(": ")[1] for p in out["pictures"]]
            assert names[1] == "0°" and names[0].endswith("left") and names[2].endswith("right")
            assert len(out["images_jpeg"]) == 3 and car.bot.looked == (0, 0)
            out = await brain.tools.call("look_around", behind=True)
            assert len(out["images_jpeg"]) == 6
            assert abs(car.room.turn) == pytest.approx(180, abs=12)
            # the directions are from the new front: the chair is there, in the last three
            has = [bool(brain.detector.detect(jpeg)) for jpeg in out["images_jpeg"]]
            assert has == [False, False, False, False, True, False]
            assert out["pictures"][4] == "Picture 5: 0°" and "17" in out["pictures"][1]
            result = await brain.loop.tools.server.call_tool("raspbot_look_around", {})
            assert [c.type for c in result.content] == ["text", "image", "image", "image"]

    play(monkeypatch, scene)


def test_the_picture_has_a_scale_in_degrees():
    for deg, pan, tilt in ((0, 0, 0), (20, 0, 0), (-70, 60, 0), (10, 0, 30)):
        x = marks.scale_px(deg, 640, 0.9, pan, tilt)
        assert sight.direction_deg(x / 640 - 0.5, 0, 0.9, pan, tilt) == pytest.approx(deg)
    assert marks.scale_px(60, 640, 0.9, 0, 0) is None
    buffer = io.BytesIO()
    Image.new("RGB", (640, 480), (0, 90, 0)).save(buffer, "JPEG")
    out = Image.open(io.BytesIO(marks.mark(buffer.getvalue(), 0.9, (0, 0), 1234)))
    assert out.width == 640 and out.height > 480  # under the picture: the pixels keep their places
    assert marks.mark(b"no picture", 0.9, (0, 0), None) == b"no picture"


# ---- the path ----


def test_the_path_in_words():
    trip = Trip()
    for direction, amount, result in (
        ("forward", 100, "done"),
        ("right", 90, "done"),
        ("forward", 50, "obstacle"),
        ("back", 10, "done"),
    ):
        trip.add(Move(direction, result, amount=amount, started=1.0))
    words = trip.words()
    assert "estimate" in words and "You are at (0.4, 1) and look 90° right" in words
    assert "You were at (0, 0), (0, 1), (0.5, 1)" in words
    assert "in the way at (0.5, 1) 90° right" in words and not trip.stuck()
    trip.add(Move("left", amount=90, started=1.0))
    trip.add(Move("forward", amount=20, turned_deg=90, started=1.0))  # a curve
    assert (trip.x, trip.y) == pytest.approx((54.1, 114.1), abs=0.1) and trip.turn == 90
    for _ in range(60):
        trip.add(Move("forward", amount=40, started=1.0))
    assert trip.places[0] == (0, 0) and len(trip.places) <= 12
