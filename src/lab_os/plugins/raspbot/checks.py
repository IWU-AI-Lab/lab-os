"""The Raspbot's `lab-os setup` lines (issue #477, from lab_os.brain_setup): `ssh <name>` reaches
the car without a password."""

from collections.abc import Callable
from pathlib import Path

from lab_os.brain_setup import DONE, OK, TODO, Line, ssh_answers, ssh_hostname


def check_raspbot_ssh(
    name: str,
    host: str,
    ssh_config: Path | None = None,
    hostname: Callable[[str], str] = ssh_hostname,
    answers: Callable[[str], str] = ssh_answers,
    home: Path | None = None,
) -> list[Line]:
    """`ssh <name>` reaches the Raspbot: its ssh name (added to ~/.ssh/config when missing), a
    key, and the key on the Raspbot."""
    home = home or Path.home()
    ssh_config = ssh_config or home / ".ssh" / "config"
    part = f"ssh {name}"
    lines = []
    if hostname(name) == name and host:
        ssh_config.parent.mkdir(mode=0o700, exist_ok=True)
        with ssh_config.open("a") as f:
            f.write(f"\n# lab-os setup: the Raspbot (config/devices.yaml)\nHost {name}\n")
            f.write(f"    HostName {host}\n    User pi\n")
        lines.append(Line(DONE, part, f"added {name} → pi@{host} to ~/.ssh/config"))
    if not any((home / ".ssh" / k).is_file() for k in ("id_ed25519", "id_ecdsa", "id_rsa")):
        lines.append(Line(TODO, part, "this computer has no ssh key", run="ssh-keygen -t ed25519"))
        return lines
    answer = answers(name)
    if answer == "yes":
        lines.append(Line(OK, part, "answers without a password"))
    elif answer == "key":
        lines.append(
            Line(
                TODO,
                part,
                "the Raspbot does not know this computer's key",
                run=f"ssh-copy-id {name}",
            )
        )
    else:
        lines.append(
            Line(
                TODO,
                part,
                f"no answer: switch the Raspbot on, then run this again. If it asks for a "
                f"password, run: ssh-copy-id {name}",
            )
        )
    return lines
