"""The place's config folder (rule 9): --config, place files vs. shared files, .env, off limits."""

import os
from pathlib import Path

import pytest

from lab_os import cli, config
from lab_os.devices import PortNotAllowed, default_device, load_registry, serial_port
from lab_os.theme import load_theme
from lab_os.venues import load_venue, venue_names

SRC = Path(__file__).resolve().parents[1] / "src" / "lab_os"


@pytest.fixture
def home(tmp_path):
    """A second place, made with the starter, and switched to."""
    folder = config.new_place(tmp_path / "my-lab-os")
    config.use(folder)
    return folder


@pytest.fixture
def no_run(monkeypatch):
    started = []

    def fake_run(coro):
        started.append(coro)
        coro.close()

    monkeypatch.setattr("asyncio.run", fake_run)
    return started


def test_the_repo_config_is_the_lab():
    assert config.is_default()
    place = config.load_place()
    assert place.name == "AI Comp Lab"
    assert place.domain == "hub.indwesailab.com"
    assert load_venue().name == "lab"


def test_hub_title_left_the_theme():
    assert "title" not in (load_theme().get("hub") or {})


def test_nothing_place_specific_in_code():
    """The lab's name and domain live in config/place.yaml, never in the code or the pages."""
    for path in SRC.rglob("*"):
        if path.suffix in {".py", ".js", ".html", ".css"} and "vendor" not in path.parts:
            text = path.read_text()
            for word in ("AI Comp Lab", "indwesailab"):
                assert word not in text, f"{word!r} in {path.relative_to(SRC)}"


def test_new_place_writes_a_starter(home):
    for name in ("place.yaml", "devices.yaml", "venues/home.yaml", ".env.example"):
        assert (home / name).is_file(), name
    assert config.load_place().name == "My lab"
    assert load_venue().name == "home"
    assert load_venue().active_devices == ("fake-arm",)


def test_new_place_never_copies_keys(tmp_path, monkeypatch):
    """Someone's .env saved in the template (by mistake) must not spread to every new place."""
    import shutil

    template = tmp_path / "template"
    shutil.copytree(config.TEMPLATE_DIR, template)
    (template / ".env").write_text("GEMINI_API_KEY=real-key\n")
    monkeypatch.setattr(config, "TEMPLATE_DIR", template)
    folder = config.new_place(tmp_path / "home")
    assert (folder / ".env.example").is_file() and not (folder / ".env").exists()


def test_a_missing_env_is_named(tmp_path, caplog):
    with caplog.at_level("WARNING"):
        config.use(tmp_path)
    assert f"no {config.env_file()}: no API keys" in caplog.text


def test_new_place_never_overwrites(home):
    with pytest.raises(config.ConfigError, match="already has a place.yaml"):
        config.new_place(home)


def test_place_files_never_come_from_the_lab(tmp_path):
    config.use(tmp_path)
    with pytest.raises(config.ConfigError, match="no place.yaml"):
        config.load_place()
    with pytest.raises(config.ConfigError, match="no devices.yaml"):
        load_registry()
    (tmp_path / "venues").mkdir()
    with pytest.raises(config.ConfigError, match="no venue 'lab'"):
        load_venue("lab")


def test_shared_files_fall_back_to_the_repo(home):
    assert config.shared_path("theme.yaml") == config.DEFAULT_DIR / "theme.yaml"
    assert load_theme()["colors"]["primary"]
    (home / "poses.yaml").write_text("so101: {}\n")
    assert config.shared_path("poses.yaml") == home / "poses.yaml"


# ---------- the place's own changes: local/ ----------


def test_merge_sections_by_key_and_replace_values_and_lists():
    base = {"hub": {"look": "plain", "modules": ["a", "b"], "layout": "launcher"}, "clock": "24h"}
    over = {"hub": {"look": "design", "modules": ["b"]}}
    assert config.merge(base, over) == {
        "hub": {"look": "design", "modules": ["b"], "layout": "launcher"},
        "clock": "24h",
    }
    assert base["hub"]["look"] == "plain"  # the base is not changed


def test_a_new_field_in_the_repo_reaches_a_place_with_its_own_changes(home, tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "theme.yaml").write_text("hub:\n  look: plain\n  layout: launcher\nclock: 24h\n")
    monkeypatch.setattr(config, "DEFAULT_DIR", repo)
    (home / "local").mkdir()
    (home / "local" / "theme.yaml").write_text("hub:\n  look: design\n")
    assert load_theme() == {"hub": {"look": "design", "layout": "launcher"}, "clock": "24h"}
    (repo / "theme.yaml").write_text(
        "hub:\n  look: plain\n  layout: launcher\n  new: 1\nclock: 24h\n"
    )
    assert load_theme()["hub"] == {"look": "design", "layout": "launcher", "new": 1}
    (home / "theme.yaml").write_text("clock: 12h\n")  # a place's own theme.yaml: in between
    assert load_theme()["clock"] == "12h" and load_theme()["hub"]["look"] == "design"


def test_local_changes_win_in_place_yaml_and_the_venue(home):
    (home / "local" / "venues").mkdir(parents=True)
    (home / "local" / "place.yaml").write_text("chat_keep_minutes: 45\n")
    (home / "local" / "venues" / "home.yaml").write_text("limits:\n  speed_cap: off\n")
    place = config.load_place()
    assert place.chat_keep_minutes == 45 and place.name == "My lab"  # the rest: the place's file
    venue = load_venue("home")
    assert venue.limits_off == ["speed_cap"] and venue.motion_allowed  # the rest: the venue's file
    assert venue_names() == ["home"]  # a local file is no venue of its own


def test_a_broken_local_file_is_named(home):
    (home / "local").mkdir()
    (home / "local" / "place.yaml").write_text("name: [oops\n")
    with pytest.raises(config.ConfigError, match=r"local/place.yaml, line \d+ can.t be read"):
        config.load_place()


def test_local_is_not_in_git():
    from lab_os import REPO_ROOT

    assert "/config/local/" in (REPO_ROOT / ".gitignore").read_text().splitlines()


def test_the_lab_borrowed_devices_stay_borrowed_at_every_place(home):
    (home / "devices.yaml").write_text(
        "devices:\n"
        "  fake-arm: {kind: fake}\n"
        "  so101-green: {kind: so101, ports: [/dev/serial/by-id/usb-1a86_x-if00]}\n"
    )
    reg = load_registry()
    green = reg.devices["so101-green"]
    assert green.borrowed and green.training_calibration  # the home entry can't drop the rules
    assert green.ports[0].endswith("5B41533501-if00")
    assert reg.devices["so101-green-cam-wrist"].borrowed
    assert "so101-white" not in reg.devices  # the lab's other devices don't come along


def test_the_repos_off_limits_devices_stay_off_limits_at_every_place(home, tmp_path, monkeypatch):
    repo = tmp_path / "repo-config"
    repo.mkdir()
    (repo / "devices.yaml").write_text(
        "devices:\n  locked-arm: {kind: so101, off_limits: true, "
        "ports: [/dev/serial/by-id/usb-1a86_LOCKED-if00]}\n"
    )
    monkeypatch.setattr(config, "DEFAULT_DIR", repo)
    (home / "devices.yaml").write_text(
        "devices:\n  locked-arm: {kind: so101, ports: [/dev/serial/by-id/usb-1a86_x-if00]}\n"
    )
    reg = load_registry()
    assert reg.devices["locked-arm"].off_limits  # the home entry can't make it openable
    with pytest.raises(PortNotAllowed):
        serial_port("locked-arm", reg)


def test_default_device_is_the_only_usable_one():
    assert default_device(("so101",)) == "so101-white"  # green is borrowed: name it
    assert default_device(("xarm1s",)) == "xarm1"  # xarm2 has no port or USB entry
    with pytest.raises(LookupError, match="which camera"):
        default_device(("camera",))


def test_env_file(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text(
        "# comment\n\nLAB_TEST_A=one\nexport LAB_TEST_B='two words'\nLAB_TEST_C=new\nnot a line\n"
    )
    monkeypatch.setenv("LAB_TEST_C", "already set")
    for key in ("LAB_TEST_A", "LAB_TEST_B"):
        monkeypatch.delenv(key, raising=False)
    assert config.load_env(env) == ["LAB_TEST_A", "LAB_TEST_B"]
    assert os.environ["LAB_TEST_A"] == "one"
    assert os.environ["LAB_TEST_B"] == "two words"
    assert os.environ["LAB_TEST_C"] == "already set"  # the real environment wins
    for key in ("LAB_TEST_A", "LAB_TEST_B"):
        monkeypatch.delenv(key)


def test_the_place_env_file_is_in_its_folder(home, monkeypatch):
    monkeypatch.undo()  # the real env_file(), not the tests' "nowhere"
    config.use(home)
    assert config.env_file() == home / ".env"


def test_unknown_place_fields_are_kept_with_a_warning(home, caplog):
    (home / "place.yaml").write_text("version: 1\nname: Garage\nfavourite_color: green\n")
    place = config.load_place()
    assert place.name == "Garage"
    assert place.extra == {"favourite_color": "green"}
    assert "favourite_color" in caplog.text


def test_the_lab_place_yaml_has_no_unknown_fields():
    """Every field of the lab's own place.yaml (in git) is known: no warning on any device."""
    import yaml

    raw = yaml.safe_load((config.REPO_ROOT / "config/place.yaml").read_text())
    assert set(raw) <= config.PLACE_FIELDS


def test_serve_with_another_config_folder(tmp_path, no_run, capsys):
    folder = tmp_path / "home-config"
    cli.main(["new-place", str(folder)])
    assert "Wrote" in capsys.readouterr().out
    cli.main(["serve", "--config", str(folder), "--quiet", "--mcp-port", "0"])
    assert len(no_run) == 1
    assert config.active_dir() == folder.resolve()


def test_serve_refuses_an_unknown_persona(home, no_run):
    at_home = ["serve", "--config", str(home), "--quiet", "--mcp-port", "0"]
    with pytest.raises(SystemExit, match="no persona 'jarvsi'"):
        cli.main([*at_home, "--persona", "jarvsi"])
    cli.main([*at_home, "--persona", "jarvis"])
    assert len(no_run) == 1


def test_serve_refuses_a_missing_folder(tmp_path, no_run):
    with pytest.raises(SystemExit, match="doesn't exist"):
        cli.main(["serve", "--config", str(tmp_path / "nope"), "--quiet"])


def test_arm_must_be_in_the_device_list(home, no_run, monkeypatch):
    """Both refusals happen before any driver is made, so nothing real is ever opened here."""

    def no_driver(*a, **kw):
        raise AssertionError("a real driver was made")

    monkeypatch.setattr("lab_os.plugins.so101.driver.SO101Arm", no_driver)
    monkeypatch.setattr("lab_os.plugins.xarm.driver.XArm", no_driver)
    at_home = ["serve", "--config", str(home), "--quiet"]
    with pytest.raises(SystemExit, match="fake, fake-xarm1 or an arm from devices.yaml: none"):
        cli.main([*at_home, "--arm", "so101-white"])  # the lab's arm isn't at this place
    with pytest.raises(SystemExit, match="so101-green is not active in venue 'home'"):
        cli.main([*at_home, "--arm", "so101-green"])  # the lab's green arm isn't here either
    assert no_run == []


def test_the_green_follower_is_driven_like_the_white_one_at_the_lab(no_run, monkeypatch):
    made = []

    def driver(**kw):
        made.append(kw)
        raise RuntimeError("stop here: no real arm in tests")

    monkeypatch.setattr("lab_os.plugins.so101.driver.SO101Arm", driver)
    with pytest.raises(RuntimeError, match="stop here"):
        cli.main(["serve", "--quiet", "--arm", "so101-green"])
    assert made == [{"name": "so101-green", "allow_motion": True}]
    with pytest.raises(SystemExit, match="not an arm lab-os can drive"):
        cli.main(["serve", "--quiet", "--arm", "so101-green-leader"])  # a leader isn't driven
    assert no_run == []


async def test_the_hub_title_is_the_place_name(aiohttp_client, home):
    from lab_os.hub.server import create_brain_app
    from lab_os.robots.fake import FakeArm
    from lab_os.teleop.loop import InputState, TeleopLoop

    arm = FakeArm()
    arm.connect()
    app = create_brain_app(TeleopLoop(arm=arm, inputs=InputState()), load_venue())
    client = await aiohttp_client(app)
    assert (await (await client.get("/api/hub")).json())["title"] == "My lab"
    page = (SRC / "hub" / "web" / "design.html").read_text()
    assert 'S.title = hub?.title || "Hub"' in page and "hubCfg.title" not in page


def test_one_to_one_speed_per_venue():
    from lab_os.venues import one_to_one_speed

    assert one_to_one_speed(180) == 180.0
    assert one_to_one_speed("240") == 240.0
    assert one_to_one_speed(None) == one_to_one_speed("off") == one_to_one_speed(0) == 0.0
    assert one_to_one_speed("none") == float("inf")
    with pytest.raises(config.ConfigError):
        one_to_one_speed(-5)
    assert load_venue("lab", config.DEFAULT_DIR).one_to_one_deg_per_s == 180.0
    assert load_venue("visit-day", config.DEFAULT_DIR).one_to_one_deg_per_s == 180.0  # 2026-11-18


def test_a_port_in_use_stops_serve_with_a_sentence(no_run, monkeypatch):
    from lab_os.devices import InUse

    class Busy:
        name = "so101-green"

        def __init__(self, **kw):
            pass

        def connect(self):
            raise InUse("so101-green is in use by lelab (pid 42): one program per port. …")

    monkeypatch.setattr("lab_os.plugins.so101.driver.SO101Arm", Busy)
    with pytest.raises(SystemExit, match="--arm so101-green: not opened. so101-green is in use"):
        cli.main(["serve", "--quiet", "--arm", "so101-green"])
    assert no_run == []


def test_devices_that_may_drive_come_from_place_yaml(home, no_run, monkeypatch, caplog):
    """Quick job 95: place.yaml's `drive_from` (names or addresses) is read at start and added to
    --drive-from. A name that isn't found now (that device is off) is said; the brain still
    starts."""
    (home / "local").mkdir()
    (home / "local" / "place.yaml").write_text("drive_from: [192.168.8.180, quest-off.lan]\n")
    assert config.load_place().drive_from == ("192.168.8.180", "quest-off.lan")
    seen = []
    real = cli.create_brain_app
    monkeypatch.setattr(
        cli, "create_brain_app", lambda *a, **kw: seen.append(kw["drive_from"]) or real(*a, **kw)
    )

    def lookup(name):
        if name == "quest-off.lan":
            raise OSError("not found")
        return name

    monkeypatch.setattr(cli.socket, "gethostbyname", lookup)
    cli.main(["serve", "--config", str(home), "--drive-from", "10.0.0.9"])
    assert seen == [frozenset({"192.168.8.180", "10.0.0.9"})]
    assert "quest-off.lan is not found now" in caplog.text  # a warning (issue #593)


def test_a_changed_yaml_file_is_read_again_and_each_caller_gets_its_own_copy(tmp_path):
    """Issue #454: the parsed YAML is remembered by its text (/api/status read the same files for
    every screen). A change to the file shows at once; a caller's change stays its own."""
    f = tmp_path / "x.yaml"
    f.write_text("a: 1\nb: [1, 2]\n")
    first = config.read_yaml(f)
    first["b"].append(3)
    assert config.read_yaml(f) == {"a": 1, "b": [1, 2]}
    f.write_text("a: 2\nb: [1, 2]\n")  # same size, same moment: still read again
    assert config.read_yaml(f)["a"] == 2
