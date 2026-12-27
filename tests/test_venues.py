"""Venues (issue #806): a venue saves only what is different from the normal values; the switch
while the brain runs; Save as…, Rename and Delete. On fake robots."""

import asyncio
from types import SimpleNamespace

import pytest
from test_hub_server import SRC, make_app
from test_robot_permissions import as_client, until

from lab_os import config, settings, venues
from lab_os.cli import _restart_args
from lab_os.hub import settings_api, venues_api
from lab_os.hub.room import load_layout
from lab_os.hub.server import AI_TASK, BRAIN, PROGRAMS, TOOLS, WAVES
from lab_os.motion_rules import load_rules
from lab_os.permissions import ASK, AUTO, READ_ONLY
from lab_os.personas import current_persona
from lab_os.plugins.base import Program
from lab_os.plugins.raspbot.driver import FakeRaspbot, RaspbotDesk
from lab_os.speeds import LIMITS
from lab_os.stops import ALL, MARKS
from lab_os.teleop.cli import start_place
from lab_os.teleop.server import ARMS, CONTROL, STOP_DESK, driven_robots
from lab_os.theme import load_theme

HALL = "doe-hall-atrium"
CAR = "fake-raspbot"


def use(vid: str) -> None:
    """The switch in the files alone, with no brain."""
    venues.choose(vid)
    config.use_venue(vid)


def new_venue(name: str = "Doe Hall Atrium", text: str = "") -> str:
    """A venue that is not in use, with more in its file."""
    vid = venues.save_as(name)
    with venue_file(vid).open("a") as f:
        f.write(text)
    return vid


def venue_file(vid: str = HALL):
    return config.local_dir() / "venues" / f"{vid}.yaml"


def own(vid: str = HALL) -> dict:
    """What the venue's file holds, without its name."""
    data = config.read_yaml(venue_file(vid))
    data.pop("name", None)
    return data


def row(key: str) -> dict:
    return next(f for s in settings.read() for f in s["fields"] if f["key"] == key)


@pytest.fixture
def hall():
    """Doe Hall Atrium is in use, with nothing different yet."""
    vid = new_venue()
    use(vid)
    return vid


@pytest.fixture
async def lab(aiohttp_client):
    """A brain with the lab's files, the fake arm and the fake car."""
    car = RaspbotDesk(FakeRaspbot(distance_mm=1000))
    app = make_app(rules=load_rules(), robots={"raspbot": [car]})
    client = await aiohttp_client(app)

    async def post(action: str, **body) -> tuple[int, dict]:
        res = await client.post(f"/api/venues/{action}", json=body)
        text = res.headers["Content-Type"].startswith("text/")
        return res.status, {"message": await res.text()} if text else await res.json()

    async def change(key: str, value) -> dict:
        res = await client.post("/api/settings", json={"key": key, "value": value})
        out = await res.json()
        assert res.status == 200, out
        return out

    async def status() -> dict:
        return await (await client.get("/api/status")).json()

    return SimpleNamespace(
        app=app,
        client=client,
        car=car,
        loop=app[ARMS].right,
        tools=app[TOOLS].right,
        brain=app[BRAIN],
        post=post,
        change=change,
        status=status,
    )


# ---------- one normal value, and what is different ----------


def test_every_row_can_differ_in_a_venue_but_the_two_monthly_ones():
    """A new row of ⚙ that can't differ must be a decision."""
    fields = [f for s in settings.sections() for f in s.fields]
    assert {f.key for f in fields if f.every_venue} == {
        "place:ai_budget_usd_month",
        "place:claude_code_usd_month",
    }
    assert {f.file for f in fields} == {"place", "theme"}  # each has its section in a venue
    for f in fields:
        assert ("In every venue" in f.help) is f.every_venue, f.key


def another_value(f: settings.Field, now):
    if f.kind == "bool":
        return not now
    if f.kind == "number":
        return f.min if now != f.min else f.max
    if f.kind == "choice":
        return next((c for c in f.options() if c != now), None)
    if f.kind == "list":
        return list(now or [])[1:] or f.options()[:1]
    return "#123456" if f.kind == "color" else "Another name"


def test_each_row_goes_to_the_venue_and_back(hall):
    for f in (f for s in settings.sections() for f in s.fields if not f.every_venue):
        normal = settings.value_now(f.key)
        other = another_value(f, normal)
        if other is None:  # a choice with one option
            continue
        settings.write(f.key, other)
        assert settings.value_now(f.key) == other, f.key
        assert f.path.split(".")[0] in own()[f.file], f.key
        venues.check(hall)  # the file that ⚙ wrote is right
        got = row(f.key)
        assert (got["value"], got["default"]) == (other, normal), f.key
        assert got["changed"] and got["only_in"] == "Doe Hall Atrium"
        use("")
        assert settings.value_now(f.key) == normal and not row(f.key)["only_in"], f.key
        use(hall)
        assert settings.reset(f.key) == normal, f.key
        assert own() == {}, f.key
    assert not (config.local_dir() / "theme.yaml").exists()  # no normal value changed


def test_the_other_kinds_of_a_venue(hall, ai_modes):
    LIMITS.load()
    LIMITS.set_max("raspbot1", 0.4)
    ai_modes.set_mode("so101-white", READ_ONLY)
    with venue_file().open("a") as f:
        f.write("room: {layout: {newline: monitor}}\n")
    settings.save_value("place", "active_devices", ["fake-arm"], flow=True)
    venues.check(hall)
    assert own() == {
        "max_speed": {"raspbot1": 40},
        "place": {
            "ai_modes": {"robots": {"so101-white": READ_ONLY}},
            "active_devices": ["fake-arm"],
        },
        "room": {"layout": {"newline": "monitor"}},
    }
    assert load_rules().active_devices == ("fake-arm",)
    assert dict(load_layout())["newline"] == "monitor" and dict(load_layout())["pi-1"] == "teleop"
    use("")
    LIMITS.load()
    ai_modes.load()
    assert LIMITS.own("raspbot1") == 1.0 and ai_modes.mode("so101-white") == ASK
    assert len(load_rules().active_devices) == 4 and dict(load_layout())["newline"] == "core"


def test_the_normal_value_takes_the_venues_own_away(hall, ai_modes):
    LIMITS.load()
    LIMITS.set_max("raspbot1", 0.4)
    LIMITS.set_max("raspbot1", 1.0)
    ai_modes.set_mode("raspbot1", READ_ONLY)
    ai_modes.set_mode("raspbot1", AUTO)  # the lab's own mode of this car
    settings.write("place:limits.floor", False)
    settings.write("place:limits.floor", True)
    settings.write("theme:hub.panels.left", [])
    settings.write("theme:hub.panels.left", ["project", "spend"])
    assert own() == {}
    ai_modes.set_mode("raspbot1", "default")  # different from the lab: kept
    assert own()["place"]["ai_modes"]["robots"] == {"raspbot1": "default"}


def test_a_normal_value_that_changes_later_reaches_a_venue_without_its_own(hall):
    other = new_venue("Science Fair")
    settings.write("theme:clock", "12h")
    use(other)
    settings.write("place:master_max_speed", 40)
    use("")
    settings.write("place:master_max_speed", 70)
    settings.write("place:persona", "jarvis")
    values = {}
    for vid in ("", hall, other):
        use(vid)
        values[vid] = (
            settings.value_now("place:master_max_speed"),
            load_theme()["clock"],
            current_persona().id,
        )
    assert values == {
        "": (70, "24h", "jarvis"),
        hall: (70, "12h", "jarvis"),
        other: (40, "24h", "jarvis"),
    }


def test_the_monthly_limits_and_the_command_centers_lists_are_for_every_venue(hall):
    settings.write("place:ai_budget_usd_month", 7)
    settings.write_value("place", "start_off", ["10.0.0.3"], flow=True)
    assert own() == {} and row("place:ai_budget_usd_month")["only_in"] == ""
    use("")
    assert config.ai_budget() == 7 and config.load_place().start_off == ("10.0.0.3",)
    use(hall)
    settings.reset("place:ai_budget_usd_month")
    assert config.ai_budget() == 20


def test_a_value_of_a_file_that_settings_does_not_change_can_be_reset(tmp_path):
    """The place's own venues/ has a venue with a value: ⚙ says "not different" on top of it."""
    home = config.new_place(tmp_path / "home")
    config.use(home)
    (home / "venues").mkdir()
    mine = home / "venues" / "school.yaml"
    text = "name: School\nplace: {persona: jarvis}\nmax_speed: {raspbot1: 40}\n"
    mine.write_text(text)
    use("school")
    LIMITS.load()
    assert current_persona().id == "jarvis" and LIMITS.own("raspbot1") == 0.4
    assert settings.reset("place:persona") == "lab-assistant"
    LIMITS.set_max("raspbot1", 1.0)
    LIMITS.load()
    assert current_persona().id == "lab-assistant" and LIMITS.own("raspbot1") == 1.0
    assert not row("place:persona")["changed"] and mine.read_text() == text
    use("")
    assert "venues/school.yaml" in venues.delete_why_not("school")


def test_a_locked_limit_stays_on_after_a_reset_too(hall):
    settings.save_value("place", "limits_locked", True)
    settings.save_value("place", "limits.floor", True, default=True)
    use("")
    settings.write("place:limits.floor", False)  # the lab's own floor is off
    use(hall)
    venue_file().write_text(
        "name: Doe Hall Atrium\nplace: {limits_locked: true, limits: {floor: true}}\n"
    )
    with pytest.raises(settings.SettingError, match="limits_locked"):
        settings.reset("place:limits.floor")
    assert load_rules().limits_off == []


# ---------- its file ----------


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("name: [oops\n", "can't be read"),
        ("place: {}\n", "`name` is missing"),
        ("name: X\nplaces: {}\n", "places"),
        ("name: X\nplace: {limits: {flor: false}}\n", "place.limits.flor"),
        ("name: X\nplace: {ai_budget_usd_month: 3}\n", "place.ai_budget_usd_month"),
        ("name: X\nplace: {drive_from: [10.0.0.4]}\n", "place.drive_from"),
        ("name: X\nplace: {motion_allowed: perhaps}\n", "place.motion_allowed"),
        ("name: X\nplace: {ai_tools: {max_move_cm: far}}\n", "place.ai_tools.max_move_cm"),
        ("name: X\ntheme: {hub: {panles: 1}}\n", "theme.hub.panles"),
        ("name: X\nroom: {layuot: {}}\n", "room.layuot"),
        ("name: X\nplace: 3\n", "place must be a section"),
    ],
)
async def test_a_damaged_file_at_a_start_and_at_a_switch(lab, text, said):
    """The brain never uses the normal values in its place without a word."""
    vid = new_venue()
    venue_file().write_text(text)
    before = lab.brain.rules
    code, out = await lab.post("use", id=vid)
    assert code == 409 and said in out["message"] and "doe-hall-atrium.yaml" in out["message"]
    assert lab.brain.rules is before and config.venue() == ""
    for start in (dict(venue=vid), dict(venue=None)):
        if start["venue"] is None:
            settings.write_value("place", "venue", vid)
        config.use_venue(None)
        with pytest.raises(SystemExit, match=said.replace("`", ".")):
            start_place(SimpleNamespace(**start))


def test_a_wrong_speed_or_mode_in_a_venue_is_named(hall, ai_modes):
    venue_file().write_text("name: X\nmax_speed: {raspbot1: fast}\n")
    with pytest.raises(config.ConfigError, match="max_speed.raspbot1"):
        LIMITS.load()
    venue_file().write_text("name: X\nplace: {ai_modes: {robots: {raspbot1: sometimes}}}\n")
    with pytest.raises(config.ConfigError, match="raspbot1"):
        ai_modes.load()


def test_a_missing_file_stops_the_start():
    settings.write_value("place", "venue", "gone")
    with pytest.raises(SystemExit, match="venue 'gone' has no file"):
        start_place(SimpleNamespace(venue=None))


def test_a_place_with_no_venue_at_all(tmp_path):
    config.use(config.new_place(tmp_path / "home"))
    start_place(SimpleNamespace(venue=None))
    assert config.venue() == "" and venues.name_in_use() == ""
    assert [v["name"] for v in venues.listing()] == ["My lab"]


# ---------- the start ----------


def test_the_option_wins_for_that_run_and_takes_the_name_or_the_file_name(hall, monkeypatch):
    other = new_venue("Science Fair")
    for given in ("Science Fair", "science fair", "science-fair"):
        assert venues.start(given) == other == config.venue()
    assert venues.start("ai comp lab") == ""  # the place's own name: the normal values
    monkeypatch.setenv("LAB_OS_VENUE", "Science Fair")
    assert venues.start() == other
    monkeypatch.delenv("LAB_OS_VENUE")
    assert venues.start() == hall  # the one in use at the last stop
    with pytest.raises(venues.VenueError, match="no venue 'Moon'"):
        venues.start("Moon")


def test_a_rename_of_the_venue_in_use_then_a_restart(hall, monkeypatch):
    settings.write("theme:clock", "12h")
    venues.rename(hall, "Atrium")
    assert venues.name_in_use() == "Atrium" and venues.start() == hall
    assert load_theme()["clock"] == "12h" and venue_file().is_file()
    # started with the old name: "Restart Now" gives the file name
    venues.start("Atrium")
    venues.rename(hall, "East Wing")
    argv = ["serve", "--venue", "Atrium", "--open", "desk", "--port", "8080"]
    assert _restart_args(argv) == ["serve", "--venue", hall, "--port", "8080"]
    assert _restart_args(["serve", "--venue=Atrium"]) == ["serve", f"--venue={hall}"]
    monkeypatch.setenv("LAB_OS_VENUE", "East Wing")
    venues.start()
    venues.rename(hall, "West Wing")
    assert venues.start() == hall


# ---------- the switch ----------


async def test_a_switch_makes_everything_valid_at_once_and_moves_nothing(lab, ai_modes):
    ai_modes.load()
    vid = new_venue(
        text="place:\n"
        "  persona: jarvis\n  motion_allowed: false\n  one_to_one: false\n"
        "  master_max_speed: 60\n  limits: {per_move: false}\n  ai_tools: {min_z_cm: 3}\n"
        "  ai_modes: {robots: {fake-arm: read-only}}\n"
        "theme: {clock: 12h, hub: {modules: [monitor]}, colors: {primary: '#112233'}}\n"
        f"max_speed: {{{CAR}: 40}}\n"
    )
    lab.car.set_speed(0.9)
    lab.loop.set_speed(0.8)
    where = lab.loop.arm.read_joints()
    assert (await lab.status())["venue"] is None
    code, out = await lab.post("use", id=vid)
    assert code == 200 and out["ok"], out
    assert [v["name"] for v in out["venues"] if v["in_use"]] == ["Doe Hall Atrium"]
    rules = lab.brain.rules
    assert not rules.motion_allowed and lab.tools.rules is rules
    assert lab.tools.limits.max_move_cm == float("inf") and lab.tools.limits.min_z_cm == 3
    assert not lab.loop.one_to_one and lab.loop.mapper.config.floor_m == pytest.approx(0.03)
    assert (lab.car.speed, lab.loop.speed_scale) == (0.4, 0.6)
    assert ai_modes.mode("fake-arm") == READ_ONLY
    st = await lab.status()
    assert st["venue"] == "Doe Hall Atrium" and st["persona"]["id"] == "jarvis"
    hub = await (await lab.client.get("/api/hub")).json()
    assert [m["id"] for m in hub["modules"]] == ["monitor"]
    theme = await (await lab.client.get("/theme.json")).json()
    assert theme["colors"]["primary"] == "#112233"
    assert lab.brain.restart_needed == {}  # none of it waits for a restart
    # back: the limits are the lab's again, and no Speed goes up
    assert (await lab.post("use", id=""))[0] == 200
    assert lab.brain.rules == load_rules() and lab.brain.rules.motion_allowed
    assert (lab.car.speed, lab.loop.speed_scale) == (0.4, 0.6) and lab.car.limit == 1.0
    assert ai_modes.mode("fake-arm") == ASK and (await lab.status())["venue"] is None
    assert lab.loop.last_command is None and lab.loop.arm.read_joints() == where
    assert not lab.car.moving


async def test_a_change_after_the_switch_is_only_for_the_venue(lab):
    vid = new_venue()
    await lab.post("use", id=vid)
    out = await lab.change("place:master_max_speed", 30)
    assert out["changed"] and out["only_in"] == "Doe Hall Atrium" and LIMITS.master == 0.3
    page = await lab.client.post(f"/api/speed/{CAR}", json={"max_speed": 0.2})
    assert page.status == 200
    await lab.post("use", id="")
    assert LIMITS.master == 1.0 and LIMITS.own(CAR) == 1.0
    await lab.post("use", id=vid)
    assert LIMITS.master == 0.3 and LIMITS.own(CAR) == 0.2
    out = await lab.change("place:master_max_speed", 100)  # the normal value
    assert not out["changed"] and out["only_in"] == "" and LIMITS.master == 1.0
    keys = {"keys": ["theme:clock"]}
    await lab.change("theme:clock", "12h")
    assert (await (await lab.client.post("/api/settings/reset", json=keys)).json())["ok"]
    assert load_theme()["clock"] == "24h" and own() == {"max_speed": {CAR: 20}}


async def refused(lab, vid: str, said: str) -> None:
    before = lab.brain.rules, LIMITS.master, config.venue()
    code, out = await lab.post("use", id=vid)
    assert code == 409 and said in out["message"], out
    code, out = await lab.post("save-as", name="Another One")
    assert code == 409 and said in out["message"] and "another-one" not in venues.ids()
    assert (lab.brain.rules, LIMITS.master, config.venue()) == before


async def test_no_switch_while_a_person_drives(lab):
    vid = new_venue()
    ws = await lab.client.ws_connect("/ws")

    async def holds_a_key():
        while True:
            await ws.send_json({"type": "joint_input", "t": 1, "rates": {"gripper": 0.5}})
            await asyncio.sleep(0.02)

    key = asyncio.create_task(holds_a_key())
    await until(lambda: driven_robots(lab.app))
    await refused(lab, vid, "Somebody drives fake-arm")
    key.cancel()
    await ws.close()
    await until(lambda: lab.app[CONTROL]["ws"] is None)
    page = object()
    assert await lab.car.press(page, "forward") == ""
    await refused(lab, vid, f"{CAR} is in use")
    await lab.car.release(page)
    lab.car.reserved = object()  # its calibration, between two moves
    await refused(lab, vid, f"{CAR} is in use")
    lab.car.reserved = None
    assert (await lab.post("use", id=vid))[0] == 200


async def test_no_switch_during_an_ai_task_a_program_a_wave_or_a_move(lab, monkeypatch):
    vid = new_venue()
    waits = asyncio.create_task(asyncio.sleep(60))
    with monkeypatch.context() as m:
        m.setattr(lab.app[AI_TASK], "_task", waits)
        await refused(lab, vid, "An AI task runs")
    with lab.app[PROGRAMS].get("test").busy:
        await refused(lab, vid, "An AI's program runs")
    lab.app[WAVES].add(waits)
    await refused(lab, vid, "An arm waves")
    lab.app[WAVES].discard(waits)
    with lab.app[ARMS].claim("fake-arm"):  # between two moves of one tool
        await refused(lab, vid, "An AI moves fake-arm")
    server = lab.brain.chat.tools.server
    server.moving = 1  # a tool of the car, between two moves
    await refused(lab, vid, "An AI moves a robot")
    server.moving = 0
    with monkeypatch.context() as m:
        m.setattr(lab.app[STOP_DESK], "programs", lambda: [Program("so101-green")])
        await refused(lab, vid, "A program moves so101-green")
    waits.cancel()
    assert (await lab.post("use", id=vid))[0] == 200


async def test_no_switch_away_from_an_open_arm(lab):
    """The brain never lets go of an arm for a switch: an SO-101 goes limp."""
    vid = new_venue(text="place: {active_devices: [fake-arm]}\n")
    lab.loop.arm.name = "so101-white"
    code, out = await lab.post("use", id=vid)
    assert code == 409 and "so101-white is open" in out["message"]
    assert "Doe Hall Atrium" in out["message"] and config.venue() == ""
    lab.loop.arm.name = "fake-xarm1"  # a software arm is at every place
    assert (await lab.post("use", id=vid))[0] == 200


async def test_a_stop_and_visitor_mode_stay_on(lab):
    vid = new_venue()
    lab.app[STOP_DESK].stop([ALL])
    settings.write("place:visitor_mode.hide_settings", False)
    lab.brain.visitor_mode = True
    assert (await lab.post("use", id=vid))[0] == 200
    assert MARKS.stopped("fake-arm") and MARKS.stopped(CAR) and lab.brain.visitor_mode
    settings.write("place:visitor_mode.hide_settings", True)  # now the settings are hidden
    assert (await lab.post("use", id=""))[0] == 403
    assert (await (await lab.client.get("/api/venues")).json())["venues"] == []


async def test_a_yes_and_a_waiting_question_end(lab, ai_modes):
    ai_modes.load()
    vid, server = new_venue(), lab.brain.chat.tools.server
    turn = {"joints": {"shoulder_pan": 2}, "relative": True}
    ai = as_client(server, "one")
    move = asyncio.create_task(ai("move_joints", **turn))
    await until(lambda: ai_modes.questions)
    ai_modes.answer(ai_modes.questions[0].id, True, None)
    await move
    await ai("move_joints", **turn)  # the same yes
    assert (await lab.post("use", id=vid))[0] == 200
    again = asyncio.create_task(ai("move_joints", **turn))
    await until(lambda: ai_modes.questions)  # it must ask again
    number = ai_modes.questions[0].id
    assert (await lab.post("use", id=""))[0] == 200  # a question alone moves nothing
    with pytest.raises(Exception, match="The venue changed"):
        await again
    assert ai_modes.answer(number, True, None) == "This question is over."


async def test_an_answer_just_before_the_switch_does_not_count_after_it(lab, ai_modes):
    ai_modes.load()
    vid = new_venue()
    ask = asyncio.create_task(ai_modes.ask("fake-arm", "wave"))
    await until(lambda: ai_modes.questions)
    ai_modes.answer(ai_modes.questions[0].id, True, None)
    await venues_api.switch(lab.app, vid)  # before the asker looked at the answer
    assert "The venue changed" in await ask


async def test_a_setting_that_needs_a_restart_shows_in_the_bar(lab):
    vid = new_venue(text="place: {chat_keep_minutes: 5, motion_allowed: false}\n")
    await lab.post("use", id=vid)
    s = await (await lab.client.get("/api/settings")).json()
    assert s["restart_keys"] == ["place:chat_keep_minutes"] and s["venue"] == "Doe Hall Atrium"
    await lab.post("use", id="")
    s = await (await lab.client.get("/api/settings")).json()
    assert s["restart_keys"] == [] and s["venue"] is None


# ---------- Save as…, Rename, Delete ----------


async def test_save_as_starts_with_nothing_or_with_a_copy(lab):
    code, out = await lab.post("save-as", name="  Doe Hall   Atrium ")
    assert code == 200 and config.venue() == HALL and own() == {}
    assert config.chosen_venue() == HALL  # also after a restart
    await lab.change("theme:clock", "12h")
    assert (await lab.post("save-as", name="Science Fair"))[0] == 200
    assert config.venue() == "science-fair" and own("science-fair") == {"theme": {"clock": "12h"}}
    await lab.change("theme:clock", "24h")
    assert own() == {"theme": {"clock": "12h"}}  # each venue has its own
    names = [v["name"] for v in venues.listing()]
    assert names == ["AI Comp Lab", "Doe Hall Atrium", "Science Fair"]


async def test_refused_names(lab):
    await lab.post("save-as", name="Doe Hall Atrium")
    other = venue_file("science-fair")
    other.write_text("name: Fair\n")
    taken = ("doe hall ATRIUM", HALL, "ai comp lab", "FAIR", "Science-Fair")
    for name in ("", "   ", None, "x" * 61, "a\x00b", *taken):
        code, out = await lab.post("save-as", name=name)
        assert code == 409 and out["message"].endswith("."), name
        assert (await lab.post("rename", id="science-fair", name=name))[0] == (
            200 if name in ("FAIR", "Science-Fair") else 409
        ), name
    assert venues.ids() == [HALL, "science-fair"]
    assert (await lab.post("save-as", name="教室"))[0] == 200  # any letters
    assert (await lab.post("save-as", name="Doe Hall: Atrium"))[0] == 200
    assert config.venue() == f"{HALL}-2" and venues.name_in_use() == "Doe Hall: Atrium"


async def test_rename_changes_only_the_name(lab):
    await lab.post("save-as", name="Doe Hall Atrium")
    await lab.change("theme:clock", "12h")
    before = own(), lab.brain.rules
    code, out = await lab.post("rename", id=HALL, name="Atrium")
    assert code == 200 and (own(), lab.brain.rules) == before and config.venue() == HALL
    assert (await lab.status())["venue"] == "Atrium"
    code, out = await lab.post("rename", id="", name="Lab")
    assert code == 409 and "The Lab → Name" in out["message"]


async def test_delete(lab):
    await lab.post("save-as", name="Science Fair")
    await lab.post("save-as", name="Doe Hall Atrium")
    code, out = await lab.post("delete", id=HALL)
    assert code == 409 and out["message"] == "Switch to another venue first."
    await lab.change("theme:clock", "12h")
    await lab.post("use", id="")
    code, out = await lab.post("delete", id=HALL)
    assert code == 200 and not venue_file().exists() and venues.ids() == ["science-fair"]
    assert load_theme()["clock"] == "24h" and lab.loop.last_command is None
    assert (await lab.post("delete", id=HALL))[0] == 409  # gone already
    assert (await lab.post("delete", id=""))[0] == 409
    assert (await lab.post("delete", id="../place"))[0] == 409


async def test_the_venue_of_the_next_start_is_not_deleted(lab):
    vid, other = new_venue(), new_venue("Science Fair")
    venues.start("Science Fair")  # as with --venue
    venues.choose(vid)  # what place.yaml says
    use("")
    venues.choose(vid)
    listed = {v["id"]: v.get("delete_why_not") for v in venues.listing()}
    assert "next start" in listed[vid] and "next start" in listed[other]
    assert (await lab.post("delete", id=other))[0] == 409


async def test_only_a_person_on_the_brains_computer(lab, monkeypatch):
    vid = new_venue()
    server = lab.brain.chat.tools.server
    tools = {t.name for t in await server.list_tools()}
    assert not [t for t in tools if "venue" in t]
    for key in ("venue", "place:venue", "venues:doe"):
        code, out = await settings_api.change_setting(lab.app, key, vid, by="an AI")
        assert code == 403 and "Only a person" in out["message"]
    code, _ = await settings_api.change_setting(lab.app, "place:venue", vid)
    assert code == 400  # no row of ⚙ either
    out = await as_client(server, "one")("list_settings")
    assert out["venue"] is None
    monkeypatch.setattr(venues_api, "is_local", lambda request: False)  # a hallway screen
    got = await (await lab.client.get("/api/venues")).json()
    assert len(got["venues"]) == 2 and not got["writable"] and got["why_not"]
    for action in ("use", "save-as", "rename", "delete"):
        assert (await lab.post(action, id=vid, name="Mine"))[0] == 403
    assert venues.ids() == [vid] and config.venue() == ""


# ---------- the test mode ----------


def test_the_test_mode_writes_nothing_in_local(tmp_path):
    home = config.new_place(tmp_path / "home")
    config.use(home)
    hall = new_venue()
    use(hall)
    settings.write("theme:clock", "12h")
    use("")
    files = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
    config.start_simulation()
    start_place(SimpleNamespace(venue=None))
    use(hall)
    assert load_theme()["clock"] == "12h"
    assert settings.reset("theme:clock") == "24h" and load_theme()["clock"] == "24h"
    settings.write("place:persona", "jarvis")
    LIMITS.load()
    LIMITS.set_max("raspbot1", 0.3)
    venues.rename(hall, "Test Hall")
    new = venues.save_as("Only a Test")
    use(new)
    assert "does not change" in venues.delete_why_not(hall)  # it is in local/
    use("")
    venues.delete(new)
    assert config.venue() == "" and venues.name_of(hall) == "Test Hall"
    now = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
    assert {p: b for p, b in now.items() if home / "simulation" not in p.parents} == files


# ---------- the pages ----------


def test_the_pages_show_the_venue():
    web = SRC / "hub" / "web"
    js, hub = (web / "settings.js").read_text(), (web / "design.html").read_text()
    assert "Its settings are also deleted." in js and "`Only in ${r.reset.onlyIn}`" in js
    assert "ctl.replaceChildren(q, go, cancel)" in js  # Delete and Cancel; Cancel changes nothing
    assert "The normal values stay as they are." in js  # Reset All in a venue
    assert 'id="f-venue"' in hub and "if (other) { reapply(); refreshFacts(); }" in hub
