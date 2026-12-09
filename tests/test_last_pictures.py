"""Issue #707, follow-up: how many of its last pictures a model sees in an AI task, from 0 to all
(models.yaml → a setup's `last_pictures`, else place.yaml → ai_tasks.pictures). No internet."""

import io
from dataclasses import replace

from PIL import Image
from test_ai_pictures import clock, url  # noqa: F401
from test_ai_task import ended, setup_for, started, task_app  # noqa: F401
from test_thinking_task import DONE, thinking

from lab_os.ai.models import load_setups
from lab_os.ai.pictures import GONE, PictureStore, TaskPictures, drop_older, how_many
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.plugins.raspbot.page import CAMERA


class CameraBot(FakeRaspbot):
    host = "fake-camera"


def car_app(setup, **settings):
    """The fake Raspbot with a camera: each picture is another JPEG."""
    bot = CameraBot(distance_mm=1000, camera_port=8766)
    app, task = task_app(setup, raspbot=RaspbotDesk(bot), **settings)
    count = [0]

    async def frames(_url):
        count[0] += 1
        image = io.BytesIO()
        Image.new("RGB", (16, 12), (count[0] * 40 % 256, 0, 0)).save(image, format="JPEG")
        yield image.getvalue()

    app[CAMERA].frames = frames
    return app, task, bot


def images(parts: list[dict]) -> list[str]:
    return [p["image_url"]["url"] for p in parts if p["type"] == "image_url"]


def steps(show, tmp_path, n: int = 4) -> list[list[str]]:
    """The pictures in each request when each step takes one picture."""
    task = TaskPictures(PictureStore(lambda: tmp_path), "raspbot1", "Look", show)
    out = []
    for i in range(1, n + 1):
        task.add([{"camera": "raspbot1", "tool": "raspbot_camera", "url": url(i)}])
        out.append(images(task.next_parts()))
    return out


def test_from_none_to_all(clock, tmp_path):  # noqa: F811
    assert steps(0, tmp_path) == [[url(1)], [url(2)], [url(3)], [url(4)]]  # the new one, once
    assert steps(2, tmp_path)[-1] == [url(3), url(4)]
    assert steps(None, tmp_path)[-1] == [url(1), url(2), url(3), url(4)]


def test_the_setup_wins_over_the_place():
    assert how_many("", 3) == 3
    assert how_many("0", 3) == 0 and how_many("12", 3) == 12
    assert how_many("all", 3) is None


def test_models_yaml(tmp_path):
    setups = load_setups()
    assert {setups[n].last_pictures for n in ("sol", "astra", "strong")} == {"all"}
    assert setups["arm"].last_pictures == ""  # the place's setting
    path = tmp_path / "models.yaml"
    path.write_text(
        "setups:\n"
        "  a: {base_url: http://x, model: m, last_pictures: 0}\n"
        "  b: {base_url: http://x, model: m, last_pictures: ALL}\n"
        "  c: {base_url: http://x, model: m, last_pictures: -1}\n"
        "  d: {base_url: http://x, model: m, last_pictures: many}\n"
        "  e: {program: claude-code, model: m, last_pictures: 2}\n"
    )
    got = {name: s.last_pictures for name, s in load_setups(path).items()}
    assert got == {"a": "0", "b": "all", "c": "", "d": "", "e": ""}


def test_older_pictures_become_a_short_text():
    def picture(n):
        return {"type": "image_url", "image_url": {"url": f"p{n}"}}

    messages = [
        {"role": "system", "content": "Rules"},
        {"role": "tool", "content": [{"type": "text", "text": "a"}, picture(1), picture(2)]},
        {"role": "tool", "content": [{"type": "text", "text": "b"}, picture(3)]},
    ]
    drop_older(messages, None, 1)
    assert images(messages[1]["content"]) == ["p1", "p2"]  # all: nothing changes
    drop_older(messages, 1, 1)
    assert messages[1]["content"][1:] == [{"type": "text", "text": GONE}] * 2
    assert images(messages[2]["content"]) == ["p3"]
    messages[2]["content"].append(picture(4))
    drop_older(messages, 0, 2)  # 0: the newest step's pictures still go in once
    assert images(messages[2]["content"]) == ["p3", "p4"]


async def test_a_model_that_thinks_with_a_number(aiohttp_server, started):  # noqa: F811
    seen = []
    script = [{"tool": "raspbot_camera", "args": {}}] * 3 + [DONE]
    server = await aiohttp_server(thinking(script, seen))
    setup = replace(setup_for(server), responses=True, last_pictures="1")
    app, task, bot = car_app(setup)
    await started(app)
    task.start("Look three times", "arm", bot.name)
    assert (await ended(task))["result"] == "done"
    last = seen[-1]["input"]
    shown = [p for i in last for p in i.get("output") or [] if p["type"] == "input_image"]
    gone = [p for i in last for p in i.get("output") or [] if p.get("text") == GONE]
    assert len(shown) == 1 and len(gone) == 2
    assert "Only your last 1 stay" in last[0]["content"][0]["text"]


async def test_the_place_setting_counts_for_a_setup_with_no_number(aiohttp_server, started):  # noqa: F811
    from test_ai_task import scripted

    seen = []
    script = [{"tool": "raspbot_camera", "args": {}}] * 3 + [DONE]
    server = await aiohttp_server(scripted(script, seen))
    app, task, bot = car_app(setup_for(server), pictures=1)
    await started(app)
    task.start("Look three times", "arm", bot.name)
    assert (await ended(task))["result"] == "done"
    parts = seen[-1]["messages"][-1]["content"]
    assert len([p for p in parts if p["type"] == "image_url"]) == 1
