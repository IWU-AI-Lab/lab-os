"""AI Control's Moves facts (issue #695): Robots May Move and this screen in two chips, so that a
phone without May drive never looks as if it may drive. The words run with node (else skipped)."""

import json
import shutil
import subprocess

import pytest

from lab_os import REPO_ROOT

WEB = REPO_ROOT / "src/lab_os/hub/web"
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node isn't installed")
@pytest.mark.parametrize(
    ("robots", "screen", "words"),
    [
        (True, True, [["Permits moves", "on"], ["May drive", "on"]]),
        (True, False, [["Permits moves", "on"], ["View only", "warn"]]),
        (False, True, [["No moves", "warn"], ["May drive", "on"]]),
        (False, False, [["No moves", "warn"], ["View only", "warn"]]),
    ],
)
def test_the_four_cases(robots, screen, words):
    module = (WEB / "moves-status.js").as_uri()
    call = f"m.movesStatus({json.dumps(robots)}, {json.dumps(screen)})"
    script = f"import({json.dumps(module)}).then(m => console.log(JSON.stringify({call})))"
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True)
    got = json.loads(out.stdout)
    assert [got["robots"], got["screen"]] == words


def test_the_page_shows_both_chips():
    html = (WEB / "ai.html").read_text()
    js = (WEB / "ai.js").read_text()
    assert "<b>Robots</b>" in html and "<b>This screen</b>" in html and 'id="c-screen"' in html
    assert "Allowed here" not in js and "movesStatus(d.motion_allowed, d.may_drive)" in js
