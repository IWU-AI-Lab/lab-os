"""The hub's Module Buttons (issue #607): a name too long for one line goes on two lines at the
same size; only a name that still does not fit gets smaller text, just enough. The button's size
does not change. The VR hub's fitting runs with node and a canvas whose letters have a fixed width
(the tests have no browser to measure the real font); the screen hub's is checked in its source."""

import json
import shutil
import subprocess

import pytest

from lab_os import REPO_ROOT
from lab_os import plugins as robot_plugins
from lab_os.hub.server import modules

WEB = REPO_ROOT / "src/lab_os/hub/web"
NODE = shutil.which("node")
# the VR button's name box (xr/modules.js): 0.72 m wide, 900 px a metre, 0.058 m a rem
REM = 0.058 * 900
MAX_W = 0.72 * 900 - 4.1 * REM - 0.9 * REM
SIZE = 1.05 * REM
MADE_UP = "Raspbot Camera Control Center"


def longest_name() -> str:
    every = modules(list(robot_plugins.discover().values()))
    return max((title for title, _ in every.values()), key=len)


def fit(text: str) -> dict:
    """fitSize on a canvas whose letters are 0.62 em wide, with the button's 0.12 em spacing."""
    script = f"""
import({json.dumps((WEB / "xr/fit.js").as_uri())}).then(({{ fitSize, lineBreak }}) => {{
  let px = 0;
  const g = {{ measureText: (t) => ({{ width: t.length * px * (0.62 + 0.12) }}) }};
  const text = {json.dumps(text.upper())}, maxW = {MAX_W}, setFont = (s) => {{ px = s; }};
  const size = fitSize(g, text, maxW, setFont, {SIZE});
  const lines = lineBreak(g, text, maxW);
  console.log(JSON.stringify({{ size, lines, widths: lines.map((l) => g.measureText(l).width),
    bigger: (setFont(size / 0.95), lineBreak(g, text, maxW)) }}));
}});"""
    out = subprocess.run(
        [NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True
    )
    return json.loads(out.stdout)


@pytest.mark.skipif(NODE is None, reason="node isn't installed")
def test_a_short_name_stays_on_one_line_at_full_size():
    r = fit("Monitor")
    assert r["size"] == pytest.approx(SIZE) and len(r["lines"]) == 1


@pytest.mark.skipif(NODE is None, reason="node isn't installed")
def test_the_longest_module_name_goes_on_two_lines_at_full_size():
    name = longest_name()
    assert len(name) >= len("Raspbot Control")
    r = fit(name)
    assert len(r["lines"]) == 2  # too long for one line
    assert r["size"] == pytest.approx(SIZE)  # two lines are enough: the same size
    assert all(w <= MAX_W for w in r["widths"])


@pytest.mark.skipif(NODE is None, reason="node isn't installed")
def test_a_longer_name_gets_just_enough_smaller():
    r = fit(MADE_UP)
    assert r["size"] < SIZE and len(r["lines"]) <= 2 and all(w <= MAX_W for w in r["widths"])
    # one step larger (5 %) does not fit: the text is only as small as it must be
    assert len(r["bigger"]) > 2


def test_the_vr_button_uses_it():
    mods = (WEB / "xr/modules.js").read_text()
    button = mods.split("export class ModuleButton", 1)[1].split("\n}\n", 1)[0]
    assert "fitSize(g, name, maxW, font, 1.05 * 0.058 * PX)" in button
    assert "this.w = 0.72; this.h = 0.2;" in button  # the button's size does not change


def test_the_screen_hub_wraps_then_shrinks():
    design = (WEB / "design.html").read_text()
    name_css = next(line for line in design.splitlines() if line.startswith(".mod .name {"))
    assert (
        "-webkit-line-clamp: 2" in name_css
        and "nowrap" not in name_css
        and "ellipsis" not in name_css
    )
    assert (
        "line-height" not in name_css and "/1.1 " in name_css
    )  # two lines (2.31em) < the 3em icon
    assert ".mod svg { width: 3em; height: 3em;" in design
    fn = design.split("function fitModNames() {", 1)[1].split("\n}\n", 1)[0]
    assert "k > 0.49" in fn and "k -= 0.05" in fn
    # after every layout of the buttons (both columns, the upright row) and when the fonts arrive
    lay = design.split("function layoutMods() {", 1)[1].split("\n}\n", 1)[0]
    assert lay.count("fitModNames()") == 2
    assert "setMoney(); fitModNames();" in design
