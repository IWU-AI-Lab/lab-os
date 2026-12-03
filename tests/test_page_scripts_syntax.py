"""Every page script parses (issue #523): `node --check` on each JavaScript file of the pages.

A syntax error breaks its page in the browser, and no other test sees it. A script with an
`import` or `export` statement is checked as a module. The vendored libraries are left out.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src" / "lab_os"
WEB_DIRS = [SRC / "web", SRC / "hub" / "web", SRC / "teleop" / "web"]
VENDOR = SRC / "web" / "vendor"
NODE = shutil.which("node")

# An import or export statement at the start of a line (not `import(` or a word in a comment).
MODULE_LINE = re.compile(r"^\s*(import\s*[\w{*'\"]|export\s)", re.MULTILINE)


def page_scripts() -> list[Path]:
    """Every .js/.mjs file under the page folders, without the vendored libraries."""
    files = []
    for folder in WEB_DIRS:
        for path in sorted(folder.rglob("*")):
            if path.suffix in (".js", ".mjs") and VENDOR not in path.parents:
                files.append(path)
    return files


def test_there_are_page_scripts():
    assert len(page_scripts()) > 20


@pytest.mark.skipif(NODE is None, reason="Node isn't installed, so the script check can't run.")
@pytest.mark.parametrize("path", page_scripts(), ids=lambda p: str(p.relative_to(SRC)))
def test_page_script_parses(path: Path, tmp_path: Path):
    target = path
    if path.suffix == ".js" and MODULE_LINE.search(path.read_text(encoding="utf-8")):
        # node --check reads a .js file as CommonJS; an .mjs copy makes it parse as a module.
        target = tmp_path / (path.stem + ".mjs")
        shutil.copyfile(path, target)
    result = subprocess.run([NODE, "--check", str(target)], capture_output=True, text=True)
    assert result.returncode == 0, f"{path.relative_to(SRC)}:\n{result.stderr}"
