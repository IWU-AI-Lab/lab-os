# ruff: noqa: F811 (`desk` is a fixture from test_arm_desk, used as an argument)
"""Issue #568: find_object finds any object by its name (the object detector on a camera's
picture, then the camera's table map). A fake detector finds coloured patches, so no model is
needed. On the fake arm and the fake Raspbot; no hardware."""

import io
import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from PIL import Image, ImageDraw
from test_arm_desk import SETUP, desk  # noqa: F401 (desk: a fixture)
from test_hub_server import make_app
from test_table_map import _plain_map

from lab_os.hub import arm_desk
from lab_os.hub.server import BRAIN, ROBOT_TOOLS
from lab_os.object_labels import NO_MODEL
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.plugins.raspbot.page import CAMERA
from lab_os.tools import find_object as finder
from lab_os.tools.mcp_server import create_mcp_server
from lab_os.tools.robot import Refused

BLUE, RED, GREEN = (30, 70, 200), (200, 40, 40), (40, 170, 60)
NAMES = ["blue cube", "red cube", "green cube", "cup", "pen", "person"]
# the fake detector's words and the colour each one is (hue degrees)
COLOURS = {"blue cube": (195, 255), "cup": (345, 15), "pen": (100, 150)}


class ColourDetector:
    """A stand-in for the YOLOE detector: the largest patch of each word's colour is that thing
    (a box as fractions of the picture, as `Detector.detect` gives)."""

    names = NAMES

    def __init__(self):
        self.pictures = 0

    def detect(self, jpeg: bytes) -> list[dict]:
        self.pictures += 1
        out = []
        for name, hue in COLOURS.items():
            found = arm_desk._cube_patch(jpeg, arm_desk.HandOver(**{**_setup(), "hue_deg": hue}))
            if found is None:
                continue
            patch, w, h = found
            s = arm_desk.SCALE
            rows, cols = [r for r, _ in patch], [c for _, c in patch]
            x1, y1 = min(cols) * s, min(rows) * s
            x2, y2 = (max(cols) + 1) * s, (max(rows) + 1) * s
            box = {"x": x1 / w, "y": y1 / h, "w": (x2 - x1) / w, "h": (y2 - y1) / h}
            out.append({"name": name, "score": 0.9, "box": box})
        return out


def _setup() -> dict:
    return {f: getattr(SETUP, f) for f in SETUP.__dataclass_fields__}


def table_picture(*things) -> bytes:
    """`_plain_map`'s camera (10 px = 1 cm, straight down) seeing rectangles: (x, y, colour,
    across_cm, along_cm), the middle at (x, y) cm; `along` is the size away from the arm."""
    img = Image.new("RGB", (640, 480), (120, 120, 115))
    d = ImageDraw.Draw(img)
    for x, y, colour, across, along in things:
        u, v = 320 - y * 10, 460 - x * 10
        d.rectangle([u - across * 5, v - along * 5, u + across * 5, v + along * 5], fill=colour)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=95)
    return out.getvalue()


# a cube, a cup and a pen lying across, as the lab step puts them
CUBE, CUP, PEN = (20, 5, BLUE, 2.5, 2.5), (22, -10, RED, 8, 8), (28, 0, GREEN, 14, 1)


def test_a_label_names_the_detectors_words():
    assert finder.matching_words("cup", NAMES) == ["cup"]
    assert finder.matching_words("The Cups", NAMES) == ["cup"]
    assert finder.matching_words("cube", NAMES) == ["blue cube", "red cube", "green cube"]
    assert finder.matching_words("blue cube", NAMES) == ["blue cube"]
    assert finder.matching_words("a pen", NAMES) == ["pen"]
    assert finder.matching_words("mug", NAMES) == []
    assert finder.matching_words("open", NAMES) == []  # a whole word, not a part of one


def test_each_object_is_found_within_a_centimetre_on_the_table():
    m = _plain_map()
    for x, y, colour, *_ in (CUBE, CUP, PEN):
        name = {BLUE: "blue cube", RED: "cup", GREEN: "pen"}[colour]
        r = finder.look(ColourDetector(), table_picture(CUBE, CUP, PEN), name, "cam", m)
        assert r["count"] == 1 and r["words"] == [name], r
        one = r["found"][0]
        assert one["table_cm"]["x"] == pytest.approx(x, abs=1.0), (name, one)
        assert one["table_cm"]["y"] == pytest.approx(y, abs=1.0), (name, one)
        assert one["picture_px"]["x"] == pytest.approx(320 - y * 10, abs=8)
        assert type(one["table_cm"]["x"]) is float  # never numpy's numbers (GOTCHAS 2026-12-01)
        assert "table map" in r["table"]


def test_a_tall_object_is_found_by_its_width():
    # a cup 8 cm wide whose top shows 20 cm further away (a camera at a slant): the middle is
    # half its width beyond where it touches the table, not half its height in the picture
    near_x = 12.0
    box = {"x": 280, "y": 460 - (near_x + 20) * 10, "w": 80, "h": 200}
    place = finder.table_place(box, _plain_map(), 640)
    assert place["near_edge"] == {"x": near_x, "y": 0.0}
    assert place["x"] == pytest.approx(near_x + 4) and place["width_cm"] == pytest.approx(8)


def test_a_camera_with_no_table_map_gives_picture_places_only():
    r = finder.look(ColourDetector(), table_picture(CUP), "cup", "raspbot1", None)
    assert r["count"] == 1 and "table_cm" not in r["found"][0]
    assert "no table map" in r["table"] and r["found"][0]["box_px"]["w"] == pytest.approx(80, 8)
    r = finder.look(ColourDetector(), table_picture(CUP), "pen", "raspbot1", None)
    assert r["count"] == 0 and r["message"] == "no pen in raspbot1's picture"


def test_a_name_with_no_word_is_refused_with_the_words():
    with pytest.raises(finder.NotFound, match="no word for 'mug'.*blue cube.*labels build"):
        finder.look(ColourDetector(), table_picture(CUP), "mug", "cam", None)
    with pytest.raises(finder.NotFound, match="object's name"):
        finder.check_label("  ")


# ---------- the arm's tool, and a program ----------


def use_fakes(desk, detector=None):
    """The desk's stand camera as the arm's camera, and the fake detector."""
    det = detector or ColourDetector()
    desk.robot.detector = lambda: det
    desk.robot.cameras = lambda: [SETUP.camera]
    return det


async def call(server, tool, args):
    r = await server.call_tool(tool, args)
    assert not r.is_error, r
    return r.structured_content or json.loads(r.content[0].text)


async def test_find_object_on_the_arm_finds_each_by_its_name(desk):
    use_fakes(desk)
    desk.shot["jpeg"] = table_picture(CUBE, CUP, PEN)
    server = create_mcp_server(desk.robot)
    for (x, y, *_), label in ((CUBE, "cube"), (CUP, "cup"), (PEN, "pen")):
        r = await call(server, "find_object", {"label": label})
        assert r["camera"] == SETUP.camera and r["count"] == 1, r
        assert r["found"][0]["table_cm"] == pytest.approx({"x": x, "y": y}, abs=1.0)
    entries = [e for e in desk.robot.calls.entries if e["tool"] == "find_object"]
    assert len(entries) == 3 and entries[0]["outcome"] == "ok"  # on AI Control
    assert "find_object" in desk.robot.ai_tools()  # an AI task offers it (issue #567)
    with pytest.raises(ToolError, match="no word for 'mug'"):
        await server.call_tool("find_object", {"label": "mug"})


async def test_find_object_says_when_the_model_is_not_built(desk):
    def missing():
        raise FileNotFoundError(NO_MODEL)

    use_fakes(desk)
    desk.robot.detector = missing
    with pytest.raises(Refused, match="labels build"):
        await desk.robot.find_object("cup")
    desk.robot.cameras = list
    with pytest.raises(Refused, match="no camera"):
        await desk.robot.find_object("cup")


async def test_find_cube_in_a_program_calls_find_object(desk):
    det = use_fakes(desk)
    desk.shot["jpeg"] = table_picture(CUBE, CUP)
    server = create_mcp_server(desk.robot)
    code = (
        "cube = find_cube()\ncup = find_object('cup')['found'][0]['table_cm']\nresult = [cube, cup]"
    )
    r = await server.call_tool("run_program", {"code": code})
    out = json.loads(r.content[0].text)
    assert out["result"] == "done", out
    cube, cup = out["value"]
    assert cube == pytest.approx({"x_cm": CUBE[0], "y_cm": CUBE[1]}, abs=1.0)
    assert cup == pytest.approx({"x": CUP[0], "y": CUP[1]}, abs=1.0)
    assert det.pictures == 2 and [c["call"] for c in out["calls"]] == ["find_object"] * 2
    desk.shot["jpeg"] = table_picture(CUP)  # no cube: None, as before
    r = await server.call_tool("run_program", {"code": "result = find_cube()"})
    assert json.loads(r.content[0].text)["value"] is None


# ---------- the Raspbot ----------


async def test_the_raspbot_finds_an_object_in_its_own_picture():
    class Bot(FakeRaspbot):
        host = "fake-camera"

    app = make_app(robots={"raspbot": RaspbotDesk(Bot(distance_mm=500, camera_port=8766), speed=1)})
    server = app[BRAIN].chat.tools.server
    jpeg = table_picture(CUP)

    async def frames(url):
        yield jpeg

    app[CAMERA].frames = frames
    car = app[ROBOT_TOOLS][0]
    car.detector = ColourDetector
    assert "raspbot_find_object" in car.ai_tools()
    r = await call(server, "raspbot_find_object", {"label": "cup"})
    assert r["camera"] == car.name and r["count"] == 1 and "no table map" in r["table"]
    assert "table_cm" not in r["found"][0]
    r = await server.call_tool(
        "run_program", {"code": f"result = find_object('cup', robot={car.name!r})['count']"}
    )
    assert json.loads(r.content[0].text)["value"] == 1
