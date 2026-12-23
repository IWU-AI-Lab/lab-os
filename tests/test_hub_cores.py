"""The hub's Cores (issue #755): the list, the setting, the interface and the fallback."""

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
