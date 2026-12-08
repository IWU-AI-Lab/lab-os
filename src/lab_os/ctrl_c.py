"""Start a program that Ctrl+C (SIGINT) can end, however lab-os itself was started (issue #651).

A script that starts a program with `&` makes it ignore SIGINT, and every program that it starts
inherits this. Use this for each program that lab-os ends with SIGINT: LeRobot Control, the trained
policy (`lab_os.lerobot_teleop`) and LeLab (`lab_os.green`)."""

import shutil
import signal
import subprocess
import sys

# Runs first in the new process, then becomes the program (the same pid). Not `preexec_fn`: it can
# hang in a program with threads, as the brain is.
_FIRST = (
    "import os, signal, sys; signal.signal(signal.SIGINT, signal.SIG_DFL); "
    "signal.pthread_sigmask(signal.SIG_UNBLOCK, [signal.SIGINT]); "
    "os.execvp(sys.argv[1], sys.argv[1:])"
)


def accept() -> None:
    """This process takes Ctrl+C in the normal way again: call it just before an `os.exec…`."""
    signal.signal(signal.SIGINT, signal.SIG_DFL)


def popen(argv: list[str], **kw) -> subprocess.Popen:
    """`subprocess.Popen(argv, **kw)`, for a program that always gets Ctrl+C."""
    if shutil.which(argv[0]) is None:  # as Popen says it: else only the new process would know
        raise FileNotFoundError(f"No such program: {argv[0]}")
    # blocked until `_FIRST` is ready: a Ctrl+C in that moment waits, and is not lost
    before = signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGINT])
    try:
        return subprocess.Popen([sys.executable, "-I", "-S", "-c", _FIRST, *argv], **kw)
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, before)
