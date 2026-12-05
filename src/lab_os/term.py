"""The brain's terminal (quick job 40, issue #593), after clig.dev and no-color.org: colour only
when the output is a terminal, never in a log file or a pipe; `NO_COLOR` set (not empty) = no
colour; `FORCE_COLOR` set = colour anyway. The words of each line stay the same: lab checks copy
them.

Each log line: a short time, the tag of its part in a column (`lab_os.logparts`), the message.
Warnings amber, errors red. The same line again within `REPEAT_WINDOW_S` is counted, not shown:
one line "×12 in 30 s" says how often it came. The terminal shows lab-os's events, every warning
and every error; a line logged with `extra=ROUTINE` (timing, each page connecting, each poll) and
the libraries' own info lines go to the log file only, unless `--verbose`. `lab-os serve` holds
the lines of its start until its startup summary (`show_summary`) is printed.

The colours come from `colorlog` (small, maintained; it also makes them work in Windows' old
console through colorama, which knows the 8 basic colours only: there they are used)."""

import atexit
import logging
import os
import shutil
import sys
import textwrap
import threading
import time
from dataclasses import dataclass
from typing import TextIO

from colorlog.escape_codes import escape_codes

from lab_os import logparts

TIME_FORMAT = "%H:%M:%S"
LOG_COLOURS = {"WARNING": "yellow", "ERROR": "red", "CRITICAL": "bold_red"}
ROUTINE = {"routine": True}  # log.info(..., extra=ROUTINE): the log file only, unless --verbose
REPEAT_WINDOW_S = 30.0
WIDTH = 80  # the startup summary's width at most
LABEL_WIDTH = 15
BASIC = sys.platform == "win32"  # the 8 basic colours only (colorama on the old console)

# The theme's feel in a terminal (config/theme.yaml): (256 colours, 8 basic colours)
STYLE = {
    "time": ("fg_66", ""),  # text_dim
    "rule": ("fg_24", "blue"),  # line
    "title": ("bold_fg_45", "bold_cyan"),  # primary
    "label": ("fg_152", ""),  # text
    "dim": ("fg_66", ""),
    "ok": ("fg_78", "green"),  # ok
    "warn": ("fg_214", "yellow"),  # accent (amber)
    "missing": ("fg_197", "red"),  # danger
    "off": ("fg_59", ""),  # offline
}
MARKS = {"ok": "✓", "warn": "!", "missing": "✗", "off": "–"}
PLAIN_MARKS = {"ok": "+", "warn": "!", "missing": "x", "off": "-"}  # an output that can't show ✓


def use_colour(stream: TextIO) -> bool:
    """True when `stream` may get colour codes."""
    if os.environ.get("FORCE_COLOR"):
        return True
    if os.environ.get("NO_COLOR"):
        return False
    isatty = getattr(stream, "isatty", None)
    return bool(isatty and isatty())


def _code(colour: str) -> str:
    """The escape code of a colorlog colour name ("bold_fg_45": bold, then colour 45)."""
    if colour.startswith("bold_fg_"):
        return escape_codes["bold"] + escape_codes[colour.removeprefix("bold_")]
    return escape_codes.get(colour, "")


def _style(name: str) -> str:
    rich, basic = STYLE[name]
    return basic if BASIC else rich


def _part_colour(part: logparts.Part | None) -> str:
    if part is None:
        return _style("dim")
    return part.basic if BASIC else part.colour


def _fits(text: str, stream: TextIO) -> bool:
    """`text` can be written to `stream` (a Windows pipe in cp1252 has no ✓)."""
    try:
        text.encode(getattr(stream, "encoding", None) or "utf-8")
    except (UnicodeEncodeError, LookupError):
        return False
    return True


@dataclass
class _Seen:
    first: float  # when it was shown
    last: float = 0.0
    count: int = 0  # how often it came again since
    record: logging.LogRecord | None = None


class TerminalHandler(logging.Handler):
    """The brain's log lines on `stream`, as the module's docstring says."""

    def __init__(
        self,
        stream: TextIO,
        verbose: bool = False,
        hold: bool = False,
        clock=time.monotonic,
    ) -> None:
        super().__init__()
        self.stream = stream
        self.verbose = verbose
        self.holding = hold and not verbose  # --verbose: every line at once
        self.held: list[logging.LogRecord] = []
        self.recent: dict[tuple, _Seen] = {}
        self.clock = clock
        self.colour = use_colour(stream)
        self._flusher: threading.Thread | None = None

    def shows(self, record: logging.LogRecord) -> bool:
        """The terminal shows it (the log file gets every line anyway)."""
        if self.verbose or record.levelno >= logging.WARNING:
            return True
        if getattr(record, "routine", False):
            return False
        return record.name == "lab_os" or record.name.startswith("lab_os.")

    def emit(self, record: logging.LogRecord) -> None:
        try:
            if not self.shows(record):
                return
            if self.holding:
                self.held.append(record)
                return
            self._show(record)
        except Exception:
            self.handleError(record)

    def show_held(self) -> None:
        """Stop holding: show the lines held since the start (after the startup summary)."""
        self.acquire()
        try:
            self.holding = False
            held, self.held = self.held, []
            for record in held:
                self._show(record)
        finally:
            self.release()

    def flush_repeats(self, now: float | None = None, every: bool = False) -> None:
        """Say how often each repeated line came: those whose window is over (or `every`)."""
        now = self.clock() if now is None else now
        for key, seen in list(self.recent.items()):
            if every or now - seen.first >= REPEAT_WINDOW_S:
                if seen.count and seen.record is not None:
                    self._write(self.line(seen.record, (seen.count, seen.last - seen.first)))
                del self.recent[key]

    def start_flusher(self) -> None:
        """A repeat count shows when its window ends, even when no other line comes."""
        if self._flusher:
            return

        def run() -> None:
            while True:
                time.sleep(1.0)
                self.acquire()
                try:
                    self.flush_repeats()
                except Exception:  # the terminal went away: nothing to say it on
                    pass
                finally:
                    self.release()

        self._flusher = threading.Thread(target=run, name="log-repeats", daemon=True)
        self._flusher.start()

    def close(self) -> None:
        """Say the counts not said yet. (A library's logging setup closes every handler and
        goes on using them: uvicorn does. So the held lines wait for `show_held`.)"""
        self.acquire()
        try:
            self.flush_repeats(every=True)
        finally:
            self.release()
        super().close()

    def _show(self, record: logging.LogRecord) -> None:
        now = self.clock()
        self.flush_repeats(now)
        key = (record.name, record.levelno, record.getMessage())
        seen = self.recent.get(key) if record.exc_info is None else None
        if seen is not None:
            seen.count += 1
            seen.last, seen.record = now, record
            return
        self._write(self.line(record))
        if record.exc_info is None:
            self.recent[key] = _Seen(first=now)

    def _write(self, text: str) -> None:
        if not _fits(text, self.stream):
            text = text.replace("×", "x").encode("ascii", "replace").decode()
        if self.colour and getattr(self.stream, "isatty", lambda: False)():
            text = "\r\033[K" + text  # over Arm Control's status line (--status-line)
        self.stream.write(text + "\n")
        self.stream.flush()

    def paint(self, text: str, colour: str) -> str:
        if not self.colour or not colour:
            return text
        return f"{_code(colour)}{text}{escape_codes['reset']}"

    def line(self, record: logging.LogRecord, repeats: tuple[int, float] | None = None) -> str:
        """`13:22:20 VOICE    desk listens for the wake word (sensitivity 5)`."""
        part = logparts.part_of(record.name)
        tag = logparts.tag_of(record.name)
        message = record.getMessage()
        if message.lower().startswith(tag.lower() + ": "):  # "voice: …" under VOICE
            message = message[len(tag) + 2 :]
        if record.levelno >= logging.WARNING:
            message = f"{record.levelname} {message}"
        if record.exc_info:
            message += "\n" + logging.Formatter().formatException(record.exc_info)
        out = (
            self.paint(time.strftime(TIME_FORMAT, time.localtime(record.created)), _style("time"))
            + " "
            + self.paint(tag.ljust(logparts.TAG_WIDTH), _part_colour(part))
            + " "
            + self.paint(message, LOG_COLOURS.get(record.levelname, ""))
        )
        if repeats:
            count, span = repeats
            out += "  " + self.paint(f"×{count} in {max(1, round(span))} s", _style("dim"))
        return out


def log_handler(stream: TextIO, verbose: bool = True) -> TerminalHandler:
    """Log lines on `stream`: "12:04:31 HUB      …", coloured when `stream` may get colour."""
    return TerminalHandler(stream, verbose=verbose)


def setup_logging(
    level: int = logging.INFO, verbose: bool = True, hold: bool = False
) -> TerminalHandler:
    """The commands' log on stderr. `lab-os serve`: verbose=False (events, warnings and errors)
    and hold=True (the start's lines wait for the startup summary)."""
    handler = TerminalHandler(sys.stderr, verbose=verbose, hold=hold)
    if handler.holding:  # a stop before the summary: the held lines still show
        atexit.register(handler.show_held)
    logging.basicConfig(level=level, handlers=[handler])  # no-op when the root has handlers (tests)
    if handler in logging.getLogger().handlers:
        handler.start_flusher()
    return handler


def _wrap(text: str, width: int) -> list[str]:
    """Lines of at most `width`; a path or an address is not cut at its hyphens."""
    return textwrap.wrap(text, width, break_on_hyphens=False) or [""]


def summary(
    lines: list[logparts.Line],
    title: str,
    footer: str = "",
    stream: TextIO | None = None,
    width: int | None = None,
) -> str:
    """The startup summary: a title, one line for each part with its mark, aligned, in at most
    80 columns. Plain text (no colour) when `stream` is not a terminal or NO_COLOR is set."""
    stream = stream or sys.stderr
    colour = use_colour(stream)
    width = width or min(WIDTH, shutil.get_terminal_size((WIDTH, 24)).columns)
    fancy = _fits("✓✗–─×", stream)
    marks = MARKS if fancy else PLAIN_MARKS
    rule_char = "─" if fancy else "-"

    def paint(text: str, style: str) -> str:
        code = _code(_style(style))
        return f"{code}{text}{escape_codes['reset']}" if colour and code else text

    inner = width - 4  # two spaces each side
    clock = time.strftime(TIME_FORMAT)
    head = title.upper()
    gap = max(2, inner - len(head) - len(clock))
    out = ["", "  " + paint(head, "title") + " " * gap + paint(clock, "dim")]
    rule = "  " + paint(rule_char * inner, "rule")
    out.append(rule)
    text_width = inner - 2 - LABEL_WIDTH
    for line in lines:
        mark = marks.get(line.mark, marks["off"])
        wrapped = _wrap(line.text, text_width)
        label = line.label[: LABEL_WIDTH - 1].ljust(LABEL_WIDTH)
        out.append(f"  {paint(mark, line.mark)} {paint(label, 'label')}{wrapped[0]}")
        out += [" " * (4 + LABEL_WIDTH) + more for more in wrapped[1:]]
    out.append(rule)
    for text in _wrap(footer, inner):
        out.append("  " + paint(text, "dim"))
    return "\n".join(out) + "\n"


def show_summary(
    lines: list[logparts.Line], title: str, footer: str = "", handler: TerminalHandler | None = None
) -> None:
    """Print the startup summary on the log's terminal, then the lines held since the start."""
    stream = handler.stream if handler else sys.stderr
    if handler:
        handler.acquire()
    try:
        stream.write(summary(lines, title, footer, stream))
        stream.flush()
    finally:
        if handler:
            handler.release()
    if handler:
        handler.show_held()


def _paint(text: str, colour: str, stream: TextIO | None) -> str:
    if not use_colour(stream or sys.stdout):
        return text
    return f"{escape_codes[colour]}{text}{escape_codes['reset']}"


def warning(text: str, stream: TextIO | None = None) -> str:
    """`text` in amber when it goes to a terminal (`stream`, default stdout), else unchanged."""
    return _paint(text, LOG_COLOURS["WARNING"], stream)


def error(text: str, stream: TextIO | None = None) -> str:
    """`text` in red when it goes to a terminal (`stream`, default stdout), else unchanged."""
    return _paint(text, LOG_COLOURS["ERROR"], stream)


def exit_in_red(main):
    """Wrap a command's `main`: a `SystemExit("message")` prints the same message, red on a
    terminal, and exits with 1 (as Python does)."""

    def run(*args, **kwargs):
        try:
            return main(*args, **kwargs)
        except SystemExit as e:
            if isinstance(e.code, str):
                print(error(e.code, sys.stderr), file=sys.stderr)
                raise SystemExit(1) from None
            raise

    run.__doc__ = main.__doc__
    return run
