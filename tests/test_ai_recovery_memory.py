"""Recovery and a memory for each robot in the AI task loop (issue #569), on the fake arm and the
fake Raspbot, with a scripted OpenAI-style service: no internet, no keys."""

import json

import pytest
from test_ai_task import call, ended, scripted, setup_for, task_app

from lab_os import config
from lab_os.ai import recovery
from lab_os.ai.robot_memory import MAX_ENTRIES, RobotMemory
from lab_os.ai.task_loop import _lesson
from lab_os.hub.server import AI_TASK, TOOLS
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk

LOOK = {"arm_status", "camera_snapshot"}
KEEP = {"note": "One program did it.", "keep_program": True}


@pytest.fixture
def started(aiohttp_client):
    async def go(app):
        return await aiohttp_client(app)

    return go


# ---------- the memory ----------


def test_each_robot_has_its_own_folder_of_notes_and_programs(tmp_path):
    memory = RobotMemory(lambda: tmp_path)
    assert memory.entries("so101-white") == []
    assert "No notes" in memory.prompt("so101-white")
    note = memory.add_note("so101-white", "The grip needs 1 cm lower\nfor small bricks.", "Pick")
    assert note["kind"] == "note" and note["text"] == "The grip needs 1 cm lower for small bricks."
    prog = memory.add_program("so101-white", "pick_at(20, 0)", "Picks the brick.", "Pick")
    assert prog["kind"] == "program" and prog["code"] == "pick_at(20, 0)"
    assert memory.add_note("so101-white", "   ") is None
    assert memory.add_program("so101-white", "x" * 5000, "Too long") is None
    # one folder per robot: the Raspbot's notes are its own
    memory.add_note("raspbot1", "Turn slower on the carpet.")
    assert [e["kind"] for e in memory.entries("so101-white")] == ["program", "note"]
    assert [e["text"] for e in memory.entries("raspbot1")] == ["Turn slower on the carpet."]
    assert (tmp_path / "so101-white" / f"{prog['id']}.py").read_text().startswith("# Picks")
    text = memory.prompt("so101-white")
    assert "1 cm lower" in text and "pick_at(20, 0)" in text and "carpet" not in text
    # delete one; a wrong id or robot name deletes nothing
    assert memory.delete("so101-white", note["id"])
    assert not memory.delete("so101-white", note["id"])
    assert not memory.delete("so101-white", "../raspbot1/x")
    assert [e["id"] for e in memory.entries("so101-white")] == [prog["id"]]
    for bad in ("../etc", "", ".hidden"):
        try:
            memory.entries(bad)
        except ValueError:
            continue
        raise AssertionError(f"{bad!r} was taken as a robot name")


def test_the_memory_keeps_the_newest_entries(tmp_path):
    memory = RobotMemory(lambda: tmp_path)
    for n in range(MAX_ENTRIES + 3):
        memory.add_note("fake-arm", f"Note {n}.")
    texts = [e["text"] for e in memory.entries("fake-arm")]
    assert len(texts) == MAX_ENTRIES and texts[0] == f"Note {MAX_ENTRIES + 2}."


def test_the_memory_is_in_the_places_local_folder():
    assert RobotMemory().root() == config.local_dir() / "arm-memory"


# ---------- the checks ----------


def test_the_robots_readings_show_a_failed_step():
    p = recovery.problem_in
    missed = json.dumps({"result": "missed", "message": "closed on nothing (the gripper ...)"})
    assert "closed on nothing" in p("pick_at", missed, LOOK)
    not_placed = json.dumps({"result": "not_placed", "message": "step 2 ended 3.1 cm off, ..."})
    assert p("place_at", not_placed, LOOK).startswith("step 2 ended")  # issue #709
    assert p("move_to", json.dumps({"result": "arrived"}), LOOK) is None
    short = json.dumps({"result": "arrived", "short": True, "message": "the gripper stopped"})
    assert p("gripper", short, LOOK) == "the gripper stopped"
    obstacle = json.dumps({"result": "obstacle"})
    assert p("raspbot_drive", obstacle, LOOK) == "something was in the way"
    assert "floor" in p("move_to", "Error: z -5 cm is below the floor; nothing moved", LOOK)
    # a look tool and a STOP are not failed steps
    assert p("camera_snapshot", "Error: no picture", LOOK) is None
    assert p("move_to", json.dumps({"result": "stopped"}), LOOK) is None
    # a program that ran, but one of its moves missed
    prog = {"result": "done", "calls": [{"call": "pick_at", "result": {"result": "missed"}}]}
    assert p("run_program", json.dumps(prog), LOOK).startswith("pick_at: the gripper closed")
    assert p("run_program", json.dumps({"result": "error", "error": "line 2"}), LOOK) == "line 2"
    # a long answer is cut off: its first result still counts
    assert p("move_to", '{"result": "stopped_short", "joints": {"x": 1', LOOK)
    assert recovery.check_answer('{"ok": true}') is None
    assert recovery.check_answer('{"ok": false, "problem": "The cube did not move."}') == (
        "The cube did not move."
    )
    assert recovery.check_answer("{}") == "the step did not work"


# ---------- the loop ----------


async def test_the_loop_tries_again_a_few_times_then_stops_and_says_why(aiohttp_server, started):
    seen = []
    steps = [call("check_step", ok=False, problem="The cube did not move.")]
    server = await aiohttp_server(scripted(steps, seen))
    app, task = task_app(setup_for(server))
    await started(app)
    arm = app[TOOLS].right.name
    task.start("Push the cube", "arm", arm)
    out = await ended(task)
    assert out["result"] == "failed" and out["rounds"] == recovery.RETRIES + 1
    assert out["message"] == recovery.gave_up("The cube did not move.")
    assert out["retries"] == recovery.RETRIES
    # the model was told to try again in another way after each failed step
    said = [m["content"] for m in seen[1]["messages"] if m["role"] == "tool"]
    assert "Try again in another way (try 1 of" in said[-1]
    offered = {t["function"]["name"] for t in seen[0]["tools"]}
    assert {"check_step", "finish"} <= offered
    # AI Control shows each check; a failed try is no fact about the robot (issue #706)
    checks = [e for e in app[TOOLS].right.calls.entries if e["tool"] == "ai_check"]
    assert len(checks) == recovery.RETRIES + 1 and checks[0]["outcome"] == "error"
    assert task.memory.entries(arm) == []


def test_a_model_that_writes_none_gives_no_note():
    for text in ("none", "None.", "", "n/a"):
        assert _lesson(json.dumps({"note": text}))["note"] == ""
    assert _lesson('{"note": "It turns too far."}')["note"] == "It turns too far."


async def test_a_refused_move_counts_as_a_failed_step(aiohttp_server, started):
    seen = []
    steps = [
        call("move_to", x_cm=20, y_cm=0, z_cm=-40),
        call("finish", result="failed", summary="Too low."),
    ]
    server = await aiohttp_server(scripted(steps, seen))
    app, task = task_app(setup_for(server))
    await started(app)
    task.start("Touch the floor", "arm", app[TOOLS].right.name)
    out = await ended(task)
    assert out["result"] == "failed" and out["retries"] == 1
    tool = next(m["content"] for m in seen[1]["messages"] if m["role"] == "tool")
    assert tool.startswith("Error:") and "Try again in another way (try 1 of" in tool


async def test_a_program_that_worked_is_kept_and_the_next_task_reads_it(aiohttp_server, started):
    seen = []
    code = "print('picked')"
    steps = [
        call("run_program", code=code),
        call("check_step", ok=True),
        call("finish", result="done", summary="Done.", **KEEP),
    ]
    server = await aiohttp_server(scripted(steps, seen))
    app, task = task_app(setup_for(server))
    await started(app)
    arm = app[TOOLS].right.name
    task.start("Pick up the cube", "arm", arm)
    out = await ended(task)
    assert out["result"] == "done" and out["retries"] == 0
    [kept] = task.memory.entries(arm)
    assert kept["kind"] == "program" and kept["code"] == code
    assert kept["text"] == "One program did it." and kept["task"] == "Pick up the cube"
    assert any(e["tool"] == "ai_memory" for e in app[TOOLS].right.calls.entries)
    # the next task on this robot starts with the program in its instructions
    seen.clear()
    task.start("Pick up the cube", "arm", arm)
    await ended(task)
    system = seen[0]["messages"][0]["content"]
    assert code in system and "One program did it." in system


async def test_a_stopped_task_keeps_no_note_and_the_raspbot_learns_on_its_own(
    aiohttp_server, started
):
    steps = [call("finish", result="done", summary="Ok.", note="Drive slower near walls.")]
    server = await aiohttp_server(scripted(steps, []))
    app, task = task_app(setup_for(server), raspbot=RaspbotDesk(FakeRaspbot()))
    await started(app)
    car = next(r for r in task.robots() if r.profile.kind == "car")
    task.start("Look around", "arm", car.name)
    assert (await ended(task))["result"] == "done"
    assert [e["text"] for e in task.memory.entries(car.name)] == ["Drive slower near walls."]
    assert task.memory.entries(app[TOOLS].right.name) == []
    task._learn(car.name, "Look", "stopped", "", {"note": "Not kept.", "program": ""})
    assert len(task.memory.entries(car.name)) == 1


async def test_ai_control_shows_and_deletes_a_robots_notes(aiohttp_server, started):
    server = await aiohttp_server(scripted(["Hi"], []))
    app, task = task_app(setup_for(server))
    client = await started(app)
    arm = app[TOOLS].right.name
    note = app[AI_TASK].memory.add_note(arm, "The grip needs 1 cm lower.")
    d = await (await client.get(f"/api/ai-memory?robot={arm}")).json()
    assert d["may_delete"] and [e["text"] for e in d["entries"]] == ["The grip needs 1 cm lower."]
    assert (await (await client.get("/api/ai-memory?robot=../x")).json())["entries"] == []
    r = await client.post("/api/ai-memory/delete", json={"robot": arm, "id": "nope"})
    assert r.status == 404
    r = await client.post("/api/ai-memory/delete", json={"robot": arm, "id": note["id"]})
    assert r.status == 200 and (await r.json())["entries"] == []
