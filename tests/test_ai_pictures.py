"""Issue #674: the model of an AI task keeps its last pictures, with their time and direction, and
can ask for older ones. The fake Raspbot (its clock jumps) and the fake arm, no internet."""

import asyncio
import base64
import io
import json
import re
from types import SimpleNamespace

import pytest
from PIL import Image
from raspbot_room import Car, play
from test_ai_task import call, ended, scripted, setup_for, task_app
from test_raspbot_goals import Brain, answers, finish

from lab_os import config, settings
from lab_os.ai import pictures
from lab_os.ai.client import PICTURE_TOKENS, estimate
from lab_os.ai.pictures import GET, KEEP_S, LIST, LIST_MAX, PictureStore, TaskPictures, ago
from lab_os.hub import server as hub_server
from lab_os.hub.server import AI_TASK, TOOLS
from lab_os.plugins.raspbot.marks import looks_words
from lab_os.tools import shots

CAMERA = ("raspbot_camera", {})


def seen(sent: list[dict]) -> list[tuple[str, str]]:
    """The pictures of a request: (the label, the picture). They are in the last message only."""
    lists = [m for m in sent if isinstance(m["content"], list)]
    assert not lists or lists == [sent[-1]]
    parts = lists[0]["content"] if lists else []
    return [
        (parts[i - 1]["text"].rstrip(":"), p["image_url"]["url"])
        for i, p in enumerate(parts)
        if p["type"] == "image_url"
    ]


def labels(sent: list[dict]) -> list[str]:
    return [label for label, _ in seen(sent)]


def seconds(label: str) -> int:
    """The time in a label, in seconds."""
    m = re.search(r"(?:(\d+) min )?(\d+) s ago", label)
    return 60 * int(m.group(1) or 0) + int(m.group(2))


def drive(monkeypatch, tmp_path, steps: list, show: int = 3) -> tuple[list, list]:
    """A task on the fake Raspbot whose model makes `steps` (each a list of tool calls, or a
    function of the request). Returns the requests and the calls in the log."""
    requests, entries = [], []

    def model(sent):
        requests.append(sent)
        step = steps[len(requests) - 1] if len(requests) <= len(steps) else finish("done", "Ok.")
        return step(sent) if callable(step) else step

    async def scene():
        clock = asyncio.get_running_loop().time
        monkeypatch.setattr(shots, "time", SimpleNamespace(time=clock))
        async with Car() as car:
            brain = Brain(car, monkeypatch, tmp_path, model)
            brain.loop.settings = lambda: (
                config.AI_TASKS_DEFAULTS | {"on": True, "time_limit_min": 30, "pictures": show}
            )
            brain.loop.store = PictureStore(lambda: tmp_path / "pictures")
            brain.start("Look at the room")
            assert (await brain.end())["message"] == "Ok."
            entries.extend(brain.calls.entries)

    play(monkeypatch, scene)
    return requests, entries


# ---- the pictures in a request ----


@pytest.mark.parametrize("show", [1, 3, 6])
def test_each_request_has_the_last_pictures(monkeypatch, tmp_path, show):
    status = [("raspbot_status", {})]
    requests, _ = drive(monkeypatch, tmp_path, [*[[CAMERA]] * 7, status, status], show)
    assert [len(seen(r)) for r in requests] == [min(n, show) for n in (*range(8), 7, 7)]
    assert labels(requests[7])[-1].startswith("From raspbot_camera, ")
    # the time is new in each request: the model thinks for 2 s each time
    newest = [seconds(labels(r)[-1]) for r in requests[7:]]
    assert newest[0] < newest[1] < newest[2] and newest[2] >= 4
    ages = [seconds(one) for one in labels(requests[-1])]
    assert ages == sorted(ages, reverse=True)  # the oldest first


def test_a_look_around_gives_all_of_its_pictures_once(monkeypatch, tmp_path):
    around = [("raspbot_look_around", {"behind": True})]
    requests, _ = drive(monkeypatch, tmp_path, [[CAMERA], around, [("raspbot_status", {})]])
    assert [len(seen(r)) for r in requests] == [0, 1, 6, 3]
    six = labels(requests[2])
    assert [one.split()[-1] for one in six] == ["left", "ahead", "right"] * 2
    assert seconds(six[0]) > seconds(six[5])  # each has its own time
    assert [url for _, url in seen(requests[3])] == [url for _, url in seen(requests[2])][3:]


def test_the_label_says_where_the_camera_looked_at_that_time(monkeypatch, tmp_path):
    look = ("raspbot_look", {"direction": "left", "degrees": 30})
    turn = ("raspbot_turn", {"direction": "right", "degrees": 90})
    requests, _ = drive(monkeypatch, tmp_path, [[look, CAMERA], [turn], [CAMERA]])
    assert re.fullmatch(
        r"From raspbot_camera, \d+ s ago, the camera looked 30° left", labels(requests[1])[0]
    )
    old, new = labels(requests[3])  # the car turned, and its camera looks ahead again
    assert re.fullmatch(r"\d+ s ago, the camera looked 30° left", old)  # no distance and no place
    assert new.endswith("the camera looked ahead")
    assert looks_words((30, 10)) == "30° left and 10° up" and looks_words((-5, 0)) == "5° right"


def test_the_instructions_say_that_the_model_calls_the_camera(monkeypatch, tmp_path):
    requests, _ = drive(monkeypatch, tmp_path, [])
    system = requests[0][0]["content"]
    assert "after picture" not in system and "Call the camera when you need a picture" in system


# ---- the older pictures ----


def test_the_model_asks_for_several_older_pictures_in_one_call(monkeypatch, tmp_path):
    def ask(sent):
        listed = answers(sent)[0]["text"]
        assert 'the task "Look at the room":' in listed
        numbers = [int(n) for n in re.findall(r"Picture (\d+): .* ago, the camera looked", listed)]
        assert numbers == list(range(10, 0, -1))
        return [(GET, {"numbers": [8, 7, 6, 5, 4, 3, 2, 1]})]

    steps = [*[[CAMERA]] * 10, [(LIST, {})], ask, [(GET, {"numbers": list(range(1, 10))})]]
    requests, entries = drive(monkeypatch, tmp_path, steps, show=2)
    assert len(seen(requests[11])) == 2
    got = labels(requests[12])
    assert len(got) == 8 + 2  # all 8 together, and the last 2
    assert [int(re.match(r"Picture (\d+), ", one).group(1)) for one in got[:8]] == [*range(1, 9)]
    assert all("the camera looked ahead" in one for one in got)
    assert len(seen(requests[13])) == 2  # they come once, and 9 in one call are refused
    assert "1 to 8" in answers(requests[13])[0]["text"]
    log = [(e["tool"], e["outcome"]) for e in entries if e["tool"] in (LIST, GET)]
    assert log == [(LIST, "ok"), (GET, "ok"), (GET, "refused")]
    assert not [e for e in entries if e["tool"] == "ai_check"]  # not a failed step of the robot


def jpeg(n: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (64, 48), (n, 0, 0)).save(buffer, "JPEG")
    return buffer.getvalue()


def url(n: int) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(jpeg(n)).decode()


@pytest.fixture
def clock(monkeypatch):
    at = SimpleNamespace(now=1_800_000_000.0)
    monkeypatch.setattr(shots, "time", SimpleNamespace(time=lambda: at.now))
    return at


def take(task: TaskPictures, n: int, direction: str = "ahead") -> list[dict]:
    """The task takes a picture; returns the next request's parts."""
    about = {"camera": "raspbot1", "direction": direction, "taken": shots.now()}
    task.add([about | {"tool": "raspbot_camera", "url": url(n)}])
    return task.next_parts()


def test_a_picture_from_an_earlier_task_also_after_a_restart(clock, tmp_path):
    first = TaskPictures(PictureStore(lambda: tmp_path), "raspbot1", "Look for a cup", 3)
    take(first, 1, "30° left")
    clock.now += 30 * 60
    second = TaskPictures(PictureStore(lambda: tmp_path), "so101-white", "Wave", 3)
    take(second, 2)
    _, text = second.call(LIST, {"older_than_min": 20})
    assert text == (
        'raspbot1, the task "Look for a cup":\n- Picture 1: 30 min ago, the camera looked 30° left'
    )
    _, text = second.call(LIST, {})
    assert text.splitlines()[1].startswith("- Picture 2: 0 s ago")
    logged, text = second.call(GET, {"numbers": [1, 99]})
    assert logged == {"numbers": "1, 99"} and "you see: 1." in text and "Not there: 99" in text
    parts = second.next_parts()
    assert parts[1]["text"] == "Picture 1, 30 min ago, the camera looked 30° left, from raspbot1:"
    assert parts[2]["image_url"]["url"] == url(1)
    # a picture that the request has anyway comes once
    second.call(GET, {"numbers": [2]})
    assert [p["type"] for p in second.next_parts()].count("image_url") == 1
    for wrong in ({}, {"numbers": "1"}, {"numbers": [1.5]}, {"numbers": []}, {"numbers": [99]}):
        assert second.call(GET, wrong)[1].startswith("Error:")


def test_a_picture_is_deleted_after_1_hour(clock, tmp_path):
    store = PictureStore(lambda: tmp_path)
    task = TaskPictures(store, "raspbot1", "Look", 3)
    take(task, 1)
    clock.now += KEEP_S / 2
    take(task, 2)
    clock.now += KEEP_S / 2 - 1
    store.clean()
    assert len(list(tmp_path.iterdir())) == 4
    clock.now += 1
    store.clean()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2.jpeg", "2.json"]
    assert store.get(1) is None and [d["number"] for d in store.entries()] == [2]
    clock.now += KEEP_S  # the brain was off: its next start deletes them
    (tmp_path / "7.jpeg").write_bytes(b"half of a picture")
    (tmp_path / "8.json").write_text("[]")
    (tmp_path / "notes.txt").write_text("not a picture")
    PictureStore(lambda: tmp_path).clean()
    assert [p.name for p in tmp_path.iterdir()] == ["notes.txt"]


def test_the_storage_has_a_limit(clock, tmp_path):
    store = PictureStore(lambda: tmp_path, max_bytes=3 * len(jpeg(0)) + 100)
    task = TaskPictures(store, "raspbot1", "Look", 3)
    for _ in range(6):
        clock.now += 1
        take(task, 0)
    assert [d["number"] for d in store.entries()] == [6, 5, 4]
    assert len(list(tmp_path.iterdir())) == 6


def test_a_picture_that_cannot_be_kept_still_goes_to_the_model(clock, tmp_path):
    (tmp_path / "file").write_text("")
    task = TaskPictures(PictureStore(lambda: tmp_path / "file" / "x"), "raspbot1", "Look", 3)
    assert [p["type"] for p in take(task, 1)] == ["text", "text", "image_url"]


def test_a_long_list_goes_on_in_a_second_call(clock, tmp_path):
    task = TaskPictures(PictureStore(lambda: tmp_path), "raspbot1", "Look", 3)
    for n in range(LIST_MAX + 10):
        clock.now += 12
        take(task, n)
    _, text = task.call(LIST, {})
    more = re.search(r"10 more: give older_than_min ([\d.]+)\.$", text)
    _, rest = task.call(LIST, {"older_than_min": float(more.group(1))})
    assert "- Picture 10:" in rest and "- Picture 1:" in rest and "more:" not in rest


def test_the_time_in_words():
    words = [ago(s) for s in (-1, 12.4, 59.6, 200, 1830)]
    assert words == ["0 s ago", "12 s ago", "1 min 0 s ago", "3 min 20 s ago", "30 min ago"]


# ---- the arm, the brain and the setting ----


async def test_an_arms_label_has_the_time_and_the_cameras_name(
    aiohttp_server, aiohttp_client, monkeypatch
):
    requests = []
    code = "p = snapshot('so101-white-cam-wrist')\ncrop(p, 0, 0, 32, 32)"
    steps = [
        call("camera_snapshot", camera="so101-white-cam-stand"),
        call("run_program", code=code),
        call("finish", result="done", summary="Ok."),
    ]
    server = await aiohttp_server(scripted(steps, requests))
    app, task = task_app(setup_for(server))

    async def camera_snapshot(camera, **_):
        return {"camera": camera, "width_px": 64, "image_jpeg": jpeg(1)}

    monkeypatch.setattr(app[TOOLS].right, "camera_snapshot", camera_snapshot)
    await aiohttp_client(app)
    task.start("Look at the table", "arm", app[TOOLS].right.name)
    assert (await ended(task))["result"] == "done"
    [one] = labels(requests[1]["messages"])
    assert re.fullmatch(r"From camera_snapshot, \d s ago, the camera so101-white-cam-stand", one)
    stand, wrist, part = labels(requests[2]["messages"])
    assert re.fullmatch(r"\d s ago, the camera so101-white-cam-stand", stand)
    assert wrist.endswith("the camera so101-white-cam-wrist")
    assert part.endswith("the camera so101-white-cam-wrist, a part of the picture")
    assert {LIST, GET} <= {t["function"]["name"] for t in requests[0]["tools"]}
    assert "the after picture" not in json.dumps(requests[0])  # the instructions and the tools
    assert len(list((config.local_dir() / pictures.FOLDER).glob("*.jpeg"))) == 3


async def test_the_brain_deletes_old_pictures_when_no_task_runs(aiohttp_client, monkeypatch, clock):
    monkeypatch.setattr(hub_server, "OLD_PICTURES_EVERY_S", 0.01)
    app, _ = task_app(SimpleNamespace(name="arm"))
    take(TaskPictures(app[AI_TASK].store, "raspbot1", "Look", 3), 1)
    await aiohttp_client(app)
    folder = config.local_dir() / pictures.FOLDER
    assert len(list(folder.iterdir())) == 2
    clock.now += KEEP_S
    async with asyncio.timeout(5):
        while list(folder.iterdir()):
            await asyncio.sleep(0.01)


def test_the_setting_for_the_number():
    key = "place:ai_tasks.pictures"
    f = settings.find(key)
    assert (f.min, f.max, f.default) == (1, 8, 3)
    assert "cost more" in f.help and config.ai_tasks()["pictures"] == 3
    settings.write(key, 6, "lab")
    assert config.ai_tasks()["pictures"] == 6
    for wrong, right in (("0", 1), ("99", 8), ("many", 3), (".inf", 3)):
        (config.local_dir() / "place.yaml").write_text(f"ai_tasks:\n  pictures: {wrong}\n")
        assert config.ai_tasks()["pictures"] == right


def test_an_estimate_does_not_count_a_picture_as_text():
    picture = {"type": "image_url", "image_url": {"url": "x" * 100_000}}
    message = {"role": "user", "content": [{"type": "text", "text": "Hi"}, picture]}
    assert PICTURE_TOKENS < estimate([message], "").tokens_in < PICTURE_TOKENS + 30
