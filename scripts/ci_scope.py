"""Which tests GitHub runs for a pull request (issue #697): `tests=documents` when the change has
only documents, else `tests=all`. When it is not clear, the answer is `all`.

.github/workflows/ci.yml runs it on the pull request's merge commit, with Python only (no
environment): the difference to the commit's first parent (main) is the pull request's change."""

import subprocess
from pathlib import PurePosixPath

DOCUMENT_TYPES = {".md", ".html", ".pdf", ".png", ".jpg", ".jpeg", ".svg", ".webp"}


def is_document(path: str) -> bool:
    """A text or picture in docs/, or a .md file at the top of the repo."""
    p = PurePosixPath(path)
    if len(p.parts) == 1:
        return p.suffix == ".md"
    return p.parts[0] == "docs" and p.suffix in DOCUMENT_TYPES


def scope(paths: list[str]) -> str:
    return "documents" if paths and all(map(is_document, paths)) else "all"


def changed_paths() -> list[str]:
    """The pull request's files, the old name of a moved file too. Empty when git can't tell."""
    merge = subprocess.run(["git", "rev-parse", "--verify", "-q", "HEAD^2"], capture_output=True)
    diff = subprocess.run(
        ["git", "diff", "--name-only", "--no-renames", "-z", "HEAD^1", "HEAD"],
        capture_output=True,
        text=True,
    )
    if merge.returncode or diff.returncode:
        return []
    return [p for p in diff.stdout.split("\0") if p]


if __name__ == "__main__":
    print(f"tests={scope(changed_paths())}")
