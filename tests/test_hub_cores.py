"""The Cores (issues #755, #778): the list, the setting, the interfaces, the fallback, and 3D."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from lab_os.hub.hub_devices import SETTINGS, DeviceError, DeviceSettings

WEB = Path(__file__).resolve().parents[1] / "src/lab_os/hub/web"
CORES = WEB / "cores"
LIST = json.loads((CORES / "cores.json").read_text())
METHODS = ("start", "state", "loudness", "size", "level", "frame", "stop")
METHODS_3D = ("setRingsOn", "lockRing", "lockOn", "ignite", "step", "persona", "face")
node = pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")


def test_the_list_has_classic_first_and_a_file_for_each_core():
    assert [c["id"] for c in LIST] == ["classic", "helios"]
    for c in LIST:
        code = (CORES / f"{c['id']}.js").read_text()
        assert "export default class" in code
        for m in METHODS:
            assert re.search(rf"^  {m}\(", code, re.M), f"{c['id']} has no {m}()"


def test_the_hubs_own_code_names_no_core():
    for name in ("design.html", "settings.js", "cores/cores.js"):
        text = (WEB / name).read_text().lower()
        for c in LIST:
            assert c["id"] not in text, f"{name} names {c['id']}"


def test_the_setting_takes_each_core_and_nothing_else(tmp_path):
    assert SETTINGS["core"] == ("", *(c["id"] for c in LIST))
    store = DeviceSettings(lambda: tmp_path / "d.yaml")
    assert store.update("newline", {"core": "helios"})["core"] == "helios"
    assert "core" not in store.update("desk", {"quality": "full"})  # each device has its own
    with pytest.raises(DeviceError):
        store.update("newline", {"core": "vesper"})
    assert "core" not in store.update("newline", {"core": ""})


def test_the_setting_is_directly_under_level_of_detail():
    js = (WEB / "settings.js").read_text()
    local = js[js.index("const LOCAL = [") :]
    keys = re.findall(r'\{ key: "(\w+)"', local[: local.index("\n];")])
    assert keys[:2] == ["quality", "core"]


def test_helios_loads_nothing_from_the_internet_and_no_robot():
    code = (CORES / "helios.js").read_text()
    assert "http" not in code and "fetch(" not in code and "import " not in code
    assert "meshes" not in code and "AudioContext" not in code


def _node(tmp_path, script: str) -> str:
    """Run a script beside a copy of cores.js, with two small Cores: the second cannot start."""
    (tmp_path / "package.json").write_text('{"type": "module"}')
    shutil.copy(CORES / "cores.js", tmp_path / "cores.js")
    (tmp_path / "one.js").write_text("export default class { constructor(b, o) { this.o = o; } }")
    (tmp_path / "two.js").write_text(
        "export const whyNot = () => 'no graphics';\n"
        "export default class { constructor() { throw new Error('no graphics'); } }"
    )
    (tmp_path / "run.js").write_text(
        'globalThis.fetch = async () => ({ json: async () => [{ id: "one", title: "One" },'
        ' { id: "two", title: "Two" }] });\nconsole.warn = () => {};\n'
        'const { startCore, whyNot } = await import("./cores.js");\n' + script
    )
    run = subprocess.run(
        ["node", "run.js"], cwd=tmp_path, capture_output=True, text=True, timeout=30
    )
    assert run.returncode == 0, run.stderr
    return run.stdout.strip()


@node
def test_a_core_that_cannot_start_gives_the_first_one_and_says_why(tmp_path):
    out = _node(
        tmp_path,
        'const r = await startCore({}, "two", () => ({ quality: "full" }));\n'
        "console.log(JSON.stringify([r.id, r.why, r.core.o.quality]));",
    )
    why = "Two cannot start: no graphics. This device shows One."
    assert json.loads(out) == ["one", why, "full"]


@node
def test_the_setting_knows_why_a_core_cannot_show(tmp_path):
    out = _node(
        tmp_path,
        'console.log(JSON.stringify([await whyNot("one"), await whyNot("two"),'
        ' (await startCore({}, "gone", () => ({}))).id]));',
    )
    assert json.loads(out) == ["", "Two cannot start: no graphics. This device shows One.", "one"]


# ---------- in 3D: the 3D System Map and the headset (issue #778) ----------


def test_each_3d_version_has_the_interface():
    for c in LIST:
        code = (WEB / c["in_3d"].removeprefix("/hub/")).read_text()
        assert "export default" in code
        for m in METHODS_3D:
            assert re.search(rf"^  {m}\(", code, re.M), f"{c['id']} has no {m}() in 3D"


def test_the_map_and_the_headset_show_the_chosen_core_and_name_none():
    scene = (WEB / "system-map-scene.js").read_text()
    main = (WEB / "xr-hub.js").read_text()
    for code in (scene, main):
        assert "new ChosenCore(" in code and "prefs().core" in code and "loadPrefs()" in code
        assert "helios" not in code.lower()
    assert "chosen.want(coreNow, quality)" in scene  # read again while the map is open
    assert 'addEventListener("storage", again)' in scene  # also on minimal, where nothing draws
    assert "this.chosen.want(prefs().core, look.q)" in main  # changed in the headset's ⚙


def test_the_headsets_settings_have_the_core_from_the_one_list():
    code = (WEB / "xr/settings.js").read_text()
    row = code[code.index('key: "core"') :].split("key: ", 2)[1]
    assert "CORES.map(" in row and 'setPref("core"' in row and "why3d(" in row
    assert "why3d(" in (WEB / "settings.js").read_text()


def test_helios_in_3d_uses_the_hubs_shapes_shaders_and_movements():
    code = (CORES / "helios-3d.js").read_text()
    used = re.search(r"import \{([^}]+)\} from \"\./helios\.js\"", code).group(1)
    for name in ("ORBITAL", "GRAINS", "RIBBON", "GAS", "STAR", "LEVELS", "Motion", "heliosShape"):
        assert re.search(rf"\b{name}\b", used), name


def _node_3d(tmp_path, script: str) -> dict:
    """Run a script with a ChosenCore and four small Cores: the second starts, the third
    cannot start, the fourth has no 3D version. `shown` lists each Core that the page got."""
    (tmp_path / "package.json").write_text('{"type": "module"}')
    for name in ("cores.js", "cores-3d.js"):
        shutil.copy(CORES / name, tmp_path / name)
    group = "this.group = { removeFromParent() { freed.push(id); }, traverse() {} };"
    for name in ("one", "two"):
        (tmp_path / f"{name}.js").write_text(
            f"const id = '{name}'; export default class {{ constructor(unit, quality, o) {{"
            f" this.id = id; this.quality = quality; this.fail = o.fail; {group} }} }}"
        )
    (tmp_path / "three.js").write_text(
        "export default class { constructor() { throw new Error('no graphics'); } }"
    )
    cores = [
        {"id": "one", "title": "One", "in_3d": "./one.js"},
        {"id": "two", "title": "Two", "in_3d": "./two.js"},
        {"id": "three", "title": "Three", "in_3d": "./three.js"},
        {"id": "four", "title": "Four"},
    ]
    (tmp_path / "run.js").write_text(
        f"globalThis.fetch = async () => ({{ json: async () => {json.dumps(cores)} }});\n"
        "console.warn = () => {}; globalThis.freed = []; const kept = {};\n"
        "globalThis.localStorage = { getItem: (k) => kept[k] ?? null,"
        " setItem: (k, v) => { kept[k] = v; }, removeItem: (k) => { delete kept[k]; } };\n"
        'const { ChosenCore, why3d } = await import("./cores-3d.js");\n'
        "const shown = [], chosen = new ChosenCore(1, (c) => shown.push(c.id));\n"
        + script
        + "\nconsole.log(JSON.stringify({ shown, freed, why: why3d(ask) }));"
    )
    run = subprocess.run(
        ["node", "run.js"], cwd=tmp_path, capture_output=True, text=True, timeout=30
    )
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


@node
def test_a_change_of_the_choice_changes_the_3d_core_once(tmp_path):
    out = _node_3d(
        tmp_path,
        'const ask = "two"; await chosen.want("", "full"); await chosen.want("two", "full");\n'
        'await chosen.want("two", "full"); await chosen.want("one", "full");',
    )
    assert out == {"shown": ["one", "two", "one"], "freed": ["one", "two"], "why": ""}


@node
def test_only_the_last_of_two_fast_choices_shows(tmp_path):
    out = _node_3d(
        tmp_path,
        'const ask = "two";\n'
        'await Promise.all([chosen.want("two", "full"), chosen.want("one", "full")]);',
    )
    assert out["shown"] == ["one"]


@node
def test_a_core_that_cannot_start_in_3d_gives_the_first_one_and_says_why(tmp_path):
    out = _node_3d(tmp_path, 'const ask = "three"; await chosen.want("three", "full");')
    assert out["shown"] == ["one"]
    assert out["why"] == (
        "Three cannot start in 3D: no graphics. The 3D System Map and the headset show One."
    )


@node
def test_a_3d_core_that_stops_later_gives_the_first_one(tmp_path):
    out = _node_3d(
        tmp_path,
        'const ask = "two"; await chosen.want("two", "full"); chosen.core.fail("it stopped");\n'
        "await new Promise((r) => setTimeout(r, 50));",
    )
    assert out["shown"] == ["two", "one"] and out["freed"] == ["two"]
    assert "it stopped" in out["why"]


@node
def test_a_core_with_no_3d_version_shows_the_first_one(tmp_path):
    out = _node_3d(tmp_path, 'const ask = "four"; await chosen.want("four", "full");')
    assert out == {"shown": ["one"], "freed": [], "why": ""}
