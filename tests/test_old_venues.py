"""The move of the saved files from before issue #806 (`lab_os.old_venues`), once, at a start."""

# HACK: goes away with lab_os.old_venues, after 2027-02-28 (issue #806)

import contextlib
from types import SimpleNamespace

import pytest

from lab_os import config, old_venues, settings, venues
from lab_os.devices import Device, Registry
from lab_os.motion_rules import load_rules
from lab_os.personas import current_persona
from lab_os.speeds import LIMITS
from lab_os.teleop.cli import start_place
from lab_os.theme import load_theme


def start(venue=None) -> None:
    config.use_venue(None)
    LIMITS.__init__()
    start_place(SimpleNamespace(venue=venue))
    LIMITS.load()


def write(name: str, text: str):
    path = config.local_dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def files(folder) -> dict:
    return {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}


@pytest.fixture
def home(tmp_path):
    """Another place, with its own venue in the old form."""
    folder = config.new_place(tmp_path / "home")
    (folder / "place.yaml").write_text("version: 1\nname: My lab\nvenue: home\n")
    (folder / "venues").mkdir()
    (folder / "venues" / "home.yaml").write_text(
        "name: home\nactive_devices: [fake-arm, my-arm]\nmotion_allowed: true\n"
        "persona: default\nwake_word: default\none_to_one: true\n"
    )
    config.use(folder)
    return folder


def test_the_labs_values_become_the_normal_ones(caplog):
    write("place.yaml", "persona: lab-assistant\nchat_keep_minutes: 45\n")
    write(
        "venues/lab.yaml",
        "persona: jarvis\nwake_word: off\nreset_after_s: 600\nmotion_allowed: false\n"
        "limits:\n  floor: false\n  speed_cap: false\nai_tools:\n  max_move_cm: 4\n"
        "max_speed_scale: 0.3\n",
    )
    write("speed.yaml", "max_speed:\n  lab: {raspbot1: 60, so101-white: 35.5}\n  hall: {r: 10}\n")
    write("venues/visit-day.yaml", "persona: jarvis\nai_tools: {max_move_cm: 2}\n")
    with caplog.at_level("INFO"):
        start()
    assert config.venue() == "" and venues.ids() == []
    rules = load_rules()
    assert rules.limits_off == ["floor"] and not rules.motion_allowed
    assert rules.ai_tools["max_move_cm"] == 4 and rules.ai_tools["max_joint_change_deg"] == 30
    assert rules.active_devices == ("fake-arm", "xarm1", "so101-white", "so101-green")
    assert current_persona().id == "jarvis"  # the brain used the venue's
    assert not config.wake_word_on() and load_theme()["hub"]["reset_after_s"] == 600
    assert config.load_place().chat_keep_minutes == 45
    assert (LIMITS.own("raspbot1"), LIMITS.own("so101-white"), LIMITS.own("r")) == (0.6, 0.355, 1)
    for dropped in ("visit-day: persona", "visit-day: ai_tools.max_move_cm", "hall.r = 10"):
        assert dropped in caplog.text
    # a second start moves nothing
    before = files(config.local_dir())
    caplog.clear()
    start()
    assert files(config.local_dir()) == before and "806" not in caplog.text


def test_default_is_dropped_and_an_empty_file_goes():
    write("place.yaml", "persona: jarvis\n")
    write("venues/lab.yaml", "persona: default\nwake_word: default\n")
    start()
    assert current_persona().id == "jarvis" and config.wake_word_on() and venues.ids() == []
    old = write("venues/lab.yaml", "# every value was reset\n")
    start()
    assert not old.exists() and load_rules().limits_off == []


def test_a_venue_line_that_names_the_labs_old_venue_goes():
    write("place.yaml", "venue: lab\nchat_keep_minutes: 45\n")
    start()
    assert config.venue() == "" and config.chosen_venue() == ""


def test_an_old_name_in_the_env_does_not_stop_the_start(monkeypatch, caplog):
    """.env.example had `LAB_OS_VENUE=lab`."""
    monkeypatch.setenv("LAB_OS_VENUE", "lab")
    start()
    assert config.venue() == "" and "Delete it from .env" in caplog.text
    vid = venues.save_as("Lab Annex")
    venues.choose(vid)
    monkeypatch.setenv("LAB_OS_VENUE", "lab")
    start()
    assert config.venue() == vid  # the venue in use last, as with no such line
    monkeypatch.setenv("LAB_OS_VENUE", "nowhere")
    with pytest.raises(SystemExit, match="no venue 'nowhere'"):
        start()


def test_a_new_venue_is_never_taken_for_an_old_one():
    vid = venues.save_as("Lab Annex")
    venues.choose(vid)
    write("venues/broken.yaml", "name: [oops\n")  # not in use: it stops no start
    before = files(config.local_dir())
    start()
    assert config.venue() == vid and files(config.local_dir()) == before


def test_the_raspbots_own_file(monkeypatch):
    registry = Registry({"raspbot1": Device("raspbot1", "raspbot", host="10.0.0.5")})
    monkeypatch.setattr("lab_os.devices.load_registry", lambda: registry)
    old = write("raspbot.yaml", "max_speed: 0.35\n")
    start()
    assert LIMITS.own("raspbot1") == 0.35 and not old.exists()
    old = write("raspbot.yaml", "max_speed: 0.9\n")
    start()  # a newer value is there: that one stays
    assert LIMITS.own("raspbot1") == 0.35 and not old.exists()


@pytest.mark.parametrize(
    ("name", "text", "said"),
    [
        ("venues/lab.yaml", "limits: {floor: perhaps}\n", "limits.floor"),
        ("venues/lab.yaml", "limits: {joints: off}\n", "unknown limit joints"),
        ("venues/lab.yaml", "ai_tools: {max_move_cm: far}\n", "ai_tools.max_move_cm"),
        ("venues/lab.yaml", "motion_allowed: perhaps\n", "motion_allowed"),
        ("venues/lab.yaml", "reset_after_s: soon\n", "reset_after_s"),
        ("venues/lab.yaml", "persona: [oops\n", "can't be read"),
        ("speed.yaml", "max_speed: {lab: {raspbot1: fast}}\n", "max_speed.lab.raspbot1"),
        ("speed.yaml", "max_speed: {lab: {raspbot1: 40}, hall: 3}\n", "max_speed.hall"),
        ("raspbot.yaml", "max_speed: fast\n", "raspbot.yaml: max_speed"),
    ],
)
def test_a_value_that_cannot_be_read_stops_the_start(name, text, said):
    """No limit becomes looser, and nothing is written or deleted."""
    write(name, text)
    write("place.yaml", "chat_keep_minutes: 45\n")
    before = files(config.local_dir())
    with pytest.raises(SystemExit) as e:
        start()
    assert said in str(e.value) and files(config.local_dir()) == before


def test_another_places_own_venue_file(home):
    write("venues/home.yaml", "limits: {floor: off}\npersona: jarvis\n")
    start()
    rules = load_rules()
    assert rules.active_devices == ("fake-arm", "my-arm") and rules.one_to_one
    assert rules.motion_allowed and rules.limits_off == ["floor"]
    assert current_persona().id == "jarvis" and config.venue() == ""
    assert (home / "venues" / "home.yaml.old").is_file() and venues.ids() == []
    assert (home / "place.yaml").read_text().endswith("venue: home\n")  # the person's file stays
    before = files(home)
    start()
    assert files(home) == before


def test_a_place_whose_only_venue_was_used_without_a_line(home):
    (home / "place.yaml").write_text("name: My lab\n")
    start()
    assert load_rules().active_devices == ("fake-arm", "my-arm") and venues.ids() == []


class PowerLoss(BaseException):
    pass


@pytest.mark.parametrize("step", range(1, 15))
def test_a_power_loss_at_each_step_loses_nothing(home, monkeypatch, step):
    """Each write and each delete in turn is the last thing that happens. The next start ends with
    the same files as a start that nothing stopped."""
    old = {
        "place.yaml": "persona: lab-assistant\n",
        "venues/home.yaml": "limits: {floor: off}\npersona: jarvis\nreset_after_s: 600\n"
        "motion_allowed: false\n",
        "venues/visit-day.yaml": "persona: jarvis\n",
        "speed.yaml": "max_speed: {home: {raspbot1: 60}, hall: {raspbot1: 90}}\n",
    }
    for name, text in old.items():
        write(name, text)
    done = [0]
    path_type = type(home)

    def after(real):
        def run(*args, **kw):
            out = real(*args, **kw)
            done[0] += 1
            if done[0] == step:
                raise PowerLoss
            return out

        return run

    with monkeypatch.context() as m:
        m.setattr(config, "save_text", after(config.save_text))
        m.setattr(path_type, "unlink", after(path_type.unlink))
        m.setattr(path_type, "rename", after(path_type.rename))
        with contextlib.suppress(PowerLoss):
            start()
    start()
    assert load_rules().limits_off == ["floor"] and load_rules().one_to_one
    assert load_rules().active_devices == ("fake-arm", "my-arm")
    assert not load_rules().motion_allowed  # local/ said no, over the place's own file
    assert current_persona().id == "jarvis" and load_theme()["hub"]["reset_after_s"] == 600
    assert LIMITS.own("raspbot1") == 0.6 and config.venue() == "" and venues.ids() == []


# ---------- the test mode ----------


def test_the_test_mode_takes_the_old_values_and_leaves_local_alone(home):
    write("venues/home.yaml", "limits: {floor: off}\npersona: jarvis\n")
    write("speed.yaml", "max_speed: {home: {raspbot1: 60}, hall: {raspbot1: 90}}\n")
    real = files(home)
    config.start_simulation()
    write("venues/home.yaml", "ai_tools: {max_move_cm: 3}\n")
    write("speed.yaml", "max_speed: {home: {raspbot1: 40}}\n")
    start()

    def left() -> dict:
        now = files(home)
        return {p: b for p, b in now.items() if home / "simulation" not in p.parents}

    assert left() == real  # also the place's own venue file has its name
    assert load_rules().limits_off == ["floor"] and load_rules().ai_tools["max_move_cm"] == 3
    assert LIMITS.own("raspbot1") == 0.4 and LIMITS.own("hall") == 1.0
    assert current_persona().id == "jarvis" and config.venue() == ""
    assert not (home / "simulation" / "venues" / "home.yaml").exists()
    # local/ still has its old files: a second start does not take them again
    settings.write("place:persona", "lab-assistant")
    vid = venues.save_as("Hall")
    venues.choose(vid)
    start()
    assert current_persona().id == "lab-assistant" and config.venue() == vid
    venues.choose("")
    start()
    assert current_persona().id == "lab-assistant" and config.venue() == "" and left() == real
    # then the first start without the test mode moves them
    config.stop_simulation()
    start()
    assert load_rules().limits_off == ["floor"] and LIMITS.own("raspbot1") == 0.6
    assert (home / "venues" / "home.yaml.old").is_file()


def test_nothing_to_move_writes_nothing(tmp_path):
    folder = config.new_place(tmp_path / "home")
    config.use(folder)
    before = files(folder)
    old_venues.move()
    config.start_simulation()
    old_venues.move()
    now = files(folder)
    assert {p: b for p, b in now.items() if "simulation" not in p.parts} == before
    assert not (folder / "simulation" / "place.yaml").exists()
