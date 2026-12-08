"""The tests on GitHub (issue #697): the parts together are all tests, and only a change of only
documents runs fewer."""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
JOBS = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text())["jobs"]

_spec = importlib.util.spec_from_file_location("ci_scope", REPO / "scripts/ci_scope.py")
ci_scope = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ci_scope)


def collect(new_file: Path, *args: str) -> list[str]:
    """The tests that pytest would run: the repo's, and the ones in `new_file`."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
    cmd = [sys.executable, "-m", "pytest", "-c", "pyproject.toml", "--collect-only", "-q"]
    cmd += ["-p", "no:cacheprovider", *args, "tests", str(new_file)]
    run = subprocess.run(cmd, cwd=REPO, env=env, capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    return [line for line in run.stdout.splitlines() if "::" in line]


def test_every_test_is_in_exactly_one_part(tmp_path):
    tests = JOBS["tests"]
    parts = tests["strategy"]["matrix"]["part"]
    assert parts == list(range(1, len(parts) + 1))
    assert any(
        "--splits ${{ strategy.job-total }} --group ${{ matrix.part }}" in step.get("run", "")
        for step in tests["steps"]
    )
    new = tmp_path / "test_a_new_file.py"  # no time is stored for it in .test_durations
    new.write_text(
        "def test_in_a_new_file_1():\n    pass\n\n\ndef test_in_a_new_file_2():\n    pass\n"
    )
    every = collect(new)
    assert sum("::test_in_a_new_file_" in t for t in every) == 2 and len(every) > 1000
    each = [collect(new, "--splits", str(len(parts)), "--group", str(p)) for p in parts]
    assert all(each)
    assert sorted(t for part in each for t in part) == sorted(every)


def test_check_waits_for_every_other_job():
    """`gh pr checks` is right only then. No other job waits: GitHub lists a waiting job late."""
    assert set(JOBS["check"]["needs"]) == set(JOBS) - {"check"}
    assert JOBS["check"]["if"] == "always()"
    assert not any("needs" in job for name, job in JOBS.items() if name != "check")


@pytest.mark.parametrize(
    ("paths", "scope"),
    [
        (["docs/plan/log.md", "README.md", "docs/design/x.png"], "documents"),
        (["docs/design/hub-concept.html"], "documents"),
        (["docs/plan/log.md", "src/lab_os/cli.py"], "all"),
        (["config/personas/jarvis.md"], "all"),
        (["models/README.md"], "all"),
        ([".github/README.md"], "all"),
        ([".claude/notes.md"], "all"),
        (["src/lab_os/web/vendor/README.md"], "all"),
        (["docs/archive/old/script.js"], "all"),  # code in docs/: not clear
        (["pyproject.toml"], "all"),
        ([], "all"),  # git can't tell
    ],
)
def test_what_is_a_change_of_only_documents(paths, scope):
    assert ci_scope.scope(paths) == scope


def test_a_file_moved_out_of_the_code_is_not_only_documents(tmp_path, monkeypatch):
    def git(*args):
        who = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", *who, *args], cwd=tmp_path, check=True, capture_output=True)

    def merge_of(branch):
        git("checkout", "-q", "main")
        git("merge", "-q", "--no-ff", "-m", "merge", branch)

    monkeypatch.chdir(tmp_path)
    git("init", "-q", "-b", "main")
    (tmp_path / "src").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "src/page.html").write_text("a page\n" * 20)
    git("add", ".")
    git("commit", "-q", "-m", "one")
    assert ci_scope.changed_paths() == []  # not a merge commit: all tests
    git("checkout", "-q", "-b", "words")
    (tmp_path / "docs/ä.md").write_text("words\n")
    git("add", ".")
    git("commit", "-q", "-m", "words")
    merge_of("words")
    assert ci_scope.changed_paths() == ["docs/ä.md"]
    git("checkout", "-q", "-b", "move")
    git("mv", "src/page.html", "docs/page.html")
    git("commit", "-q", "-m", "move")
    merge_of("move")
    assert sorted(ci_scope.changed_paths()) == ["docs/page.html", "src/page.html"]
    assert ci_scope.scope(ci_scope.changed_paths()) == "all"
