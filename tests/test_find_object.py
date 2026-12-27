# ruff: noqa: F811 (`desk` is a fixture from test_arm_desk, used as an argument)
"""Issue #568: find_object finds any object by its name (the object detector on a camera's
picture, then the camera's table map). A fake detector finds coloured patches, so no model is
needed. On the fake arm and the fake Raspbot; no hardware. Issue #692: all the arm's cameras at
the same time, and the colour as the second way."""

import io
import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from PIL import Image, ImageDraw
from robots_of import the_car
from test_arm_desk import STAND, desk  # noqa: F401 (desk: a fixture)
from test_hub_server import make_app
from test_table_map import _plain_map

from lab_os.hub.server import BRAIN, ROBOT_TOOLS
from lab_os.object_labels import NO_MODEL
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.tools import colour_search
from lab_os.tools import find_object as finder
from lab_os.tools.mcp_server import create_mcp_server
from lab_os.tools.robot import Refused

BLUE, RED, GREEN = (30, 70, 200), (200, 40, 40), (40, 170, 60)
NAMES = ["blue cube", "red cube", "green cube", "cup", "pen", "person"]
# the fake detector's words and the colour each one is (hue degrees)
COLOURS = {"blue cube": (195, 255), "cup": (345, 15), "pen": (100, 150)}


class ColourDetector:
    """A stand-in for the YOLOE detector: the largest patch of each word's colour is that thing
    (a box as fractions of the picture, as `Detector.detect` gives). `rename`: a word that it
    gives another word, as YOLOE called the blue cube "green cube" (issue #692)."""

    names = NAMES

    def __init__(self, rename: dict | None = None):
        self.pictures = 0
        self.rename = rename or {}

    def detect(self, jpeg: bytes) -> list[dict]:
        self.pictures += 1
        hsv = colour_search.read_hsv(jpeg)
        h, w = hsv.shape[:2]
        out = []
        for name, hue in COLOURS.items():
            found = colour_search.patches(hsv, colour_search.Colour(name, hue), 150)
            if not found:
                continue
            b = found[0].box
            box = {"x": b["x"] / w, "y": b["y"] / h, "w": b["w"] / w, "h": b["h"] / h}
            out.append({"name": self.rename.get(name, name), "score": 0.9, "box": box})
        return out


class NoMatches:
    """A detector that finds nothing: only the colour search finds things."""

    names = NAMES

    def detect(self, jpeg: bytes) -> list[dict]:
        return []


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
    desk.robot.cameras = lambda: [STAND]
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
        assert r["camera"] == STAND and r["count"] == 1, r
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
    desk.shot["jpeg"] = table_picture(CUBE)  # a camera sees it: the search moves nothing
    code = "r = search_for_object('blue cube')\nresult = [r['result'], r['looks']]"
    r = await server.call_tool("run_program", {"code": code})
    assert json.loads(r.content[0].text)["value"] == ["found", 0]
    assert not any(e["tool"] == "move_joints" for e in desk.robot.calls.entries)


# ---------- the Raspbot ----------


async def test_the_raspbot_finds_an_object_in_its_own_picture():
    class Bot(FakeRaspbot):
        host = "fake-camera"

    app = make_app(
        robots={"raspbot": [RaspbotDesk(Bot(distance_mm=500, camera_port=8766), speed=1)]}
    )
    server = app[BRAIN].chat.tools.server
    jpeg = table_picture(CUP)

    async def frames(url):
        yield jpeg

    the_car(app).camera.frames = frames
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


# ---------- all the arm's cameras, and the colour (issue #692) ----------

COLOURS_YAML = colour_search.load()
SIDE_CAM, TOP_CAM = "arm-cam-stand", "arm-cam-wrist"


def views(*pictures) -> list[finder.View]:
    """Two cameras with `_plain_map`'s view (each its own picture)."""
    names = (SIDE_CAM, TOP_CAM)
    return [finder.View(n, jpeg, _plain_map(n)) for n, jpeg in zip(names, pictures, strict=False)]


def find(detector, pictures, label="blue cube", reach=None) -> dict:
    return finder.find(detector, views(*pictures), label, COLOURS_YAML, reach)


def test_a_cube_that_both_cameras_see_is_one_match_with_both_names():
    r = find(ColourDetector(), [table_picture(CUBE), table_picture(CUBE)])
    assert r["count"] == 1 and r["found"][0]["cameras"] == [SIDE_CAM, TOP_CAM], r
    assert r["found"][0]["table_cm"] == pytest.approx({"x": 20, "y": 5}, abs=0.6)
    assert r["found"][0]["also"][0]["camera"] == TOP_CAM and "different" not in r["message"]


def test_a_cube_hidden_from_one_camera_is_that_cameras():
    r = find(ColourDetector(), [table_picture(CUP), table_picture(CUBE)])
    assert r["count"] == 1 and r["found"][0]["cameras"] == [TOP_CAM], r


def test_two_places_are_two_matches_and_the_answer_says_so():
    other = (26, -8, BLUE, 2.5, 2.5)
    r = find(ColourDetector(), [table_picture(CUBE), table_picture(other)])
    assert r["count"] == 2 and {f["cameras"][0] for f in r["found"]} == {SIDE_CAM, TOP_CAM}
    assert "different places, also between the cameras" in r["message"], r["message"]


def test_a_cube_found_only_by_its_colour():
    r = find(NoMatches(), [table_picture(CUBE, CUP)])
    assert r["count"] == 1 and r["found"][0]["how"] == "colour", r
    assert r["found"][0]["table_cm"] == pytest.approx({"x": 20, "y": 5}, abs=0.6)
    assert "found by its colour" in r["message"]
    r = find(NoMatches(), [table_picture(CUBE)], label="cube")  # each cube's colour
    assert r["count"] == 1 and r["found"][0]["name"] == "blue cube", r
    r = find(ColourDetector(), [table_picture(CUBE, CUP)])
    assert r["found"][0]["how"] == "detector"  # the detector first


def test_a_blue_pen_is_not_a_blue_cube():
    pen = (24, 0, BLUE, 14, 1)
    r = find(NoMatches(), [table_picture(pen)])
    assert r["count"] == 0, r
    assert "does not fit a cube" in r["ignored"][0]["why"] or "too large" in r["ignored"][0]["why"]
    r = find(NoMatches(), [table_picture(pen, CUBE)])  # beside the cube: only the cube
    assert r["count"] == 1 and r["found"][0]["table_cm"]["y"] == pytest.approx(5, abs=0.6)


def test_a_green_robot_part_is_not_a_green_cube():
    """The green arm beside the white one: a large green part, and a piece of it at the picture's
    edge (issue #692: the detector called it "green cube", and an AI task tried to pick it)."""
    part = (12, -10, GREEN, 6, 3)  # too large
    piece = (8, -31.5, GREEN, 2.5, 2.5)  # at the picture's edge (y -31.5 cm: 635 px)
    r = find(NoMatches(), [table_picture(part, piece)], label="cube")
    assert r["count"] == 0 and "out_of_reach" not in r, r
    why = {f["why"] for f in r["ignored"]}
    assert any("too large" in w for w in why) and any("outside the picture" in w for w in why)


def test_the_detectors_wrong_colour_is_corrected():
    """YOLOE called the blue cube "green cube" at 0.93 (2026-12-08): its box's colour counts."""
    r = find(ColourDetector(rename={"blue cube": "green cube"}), [table_picture(CUBE)])
    assert r["count"] == 1 and r["found"][0]["name"] == "blue cube", r
    assert (
        find(
            ColourDetector(rename={"blue cube": "green cube"}),
            [table_picture(CUBE)],
            label="green cube",
        )["count"]
        == 0
    )


def test_what_the_arm_cant_reach_or_lies_on_the_arm_is_not_found():
    far = (40, 20, BLUE, 2.5, 2.5)
    reach = finder.Reach((4.0, 38.0), (-110.0, 110.0))
    r = find(ColourDetector(), [table_picture(far)], reach=reach)
    assert r["count"] == 0 and r["out_of_reach"][0]["table_cm"]["x"] == pytest.approx(40, abs=1)
    assert "can't reach" in r["message"]
    # the stand camera 60 cm above the base, the arm's links along y = 0 from the base to 25 cm out
    m = _plain_map(SIDE_CAM)
    m.stand_cm = (0.0, 0.0, 60.0)
    links = [(0.0, 0.0, 5.0), (12.0, 0.0, 15.0), (25.0, 0.0, 8.0)]
    on_arm = (14, 0.5, BLUE, 2.5, 2.5)
    v = finder.View(SIDE_CAM, table_picture(on_arm), m)
    r = finder.find(
        NoMatches(), [v], "blue cube", COLOURS_YAML, finder.Reach((4, 38), (-110, 110), links)
    )
    assert r["count"] == 0 and r["ignored"][0]["why"] == "it is on the robot arm", r


async def test_find_object_looks_with_every_camera_and_moves_nothing(desk):
    from test_arm_desk import WRIST, look_pose

    det = use_fakes(desk)
    desk.robot.cameras = lambda: [STAND, WRIST]
    desk.robot.arm.joints = desk.robot.arm.read_joints() | look_pose(desk)
    before = desk.robot.arm.read_joints()
    desk.shot["jpeg"] = table_picture(CUP)  # the stand camera sees no cube
    desk.shot["wrist"] = (24.0, 4.0)
    r = await desk.robot.call("find_object", label="blue cube")
    assert r["cameras"] == [STAND, WRIST] and "camera" not in r and det.pictures == 2
    assert r["count"] == 1 and r["found"][0]["cameras"] == [WRIST], r
    assert r["found"][0]["table_cm"] == pytest.approx({"x": 24, "y": 4}, abs=1.0)
    assert desk.robot.arm.read_joints() == before  # nothing moved
    assert "search_for_object" in desk.robot.ai_tools()  # the tool that moves to look
    one = await desk.robot.call("find_object", label="blue cube", camera=STAND)
    assert one["camera"] == STAND and one["count"] == 0
