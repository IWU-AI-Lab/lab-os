"""Colours in the terminal (quick job 40): only on a terminal, never with NO_COLOR, never in a
pipe or a file; the words of each line stay the same."""

import io
import logging
import re

import pytest

from lab_os import logparts, term

TIME = r"\d\d:\d\d:\d\d"
ESC = "\x1b["


class Tty(io.StringIO):
    def isatty(self) -> bool:
        return True


@pytest.fixture(autouse=True)
def plain_env(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)


def log_to(stream, name: str = "lab_os.plugins.so101.driver", **kw) -> logging.Logger:
    """A logger with its own terminal handler (a lab-os module's name: its part's tag)."""
    logger = logging.getLogger(f"{name}.test{id(stream)}")
    logger.handlers = [term.TerminalHandler(stream, **kw)]
    logger.propagate = False
    logger.setLevel(logging.INFO)
    return logger


def test_a_pipe_or_file_gets_no_colour_and_the_same_words():
    out = io.StringIO()
    log = log_to(out)
    log.info("so101-white reconnected")
    log.warning("voice timing: 1.2 s")
    text = out.getvalue()
    assert ESC not in text
    assert re.search(rf"^{TIME} ARM      so101-white reconnected$", text, re.M)
    assert re.search(rf"^{TIME} ARM      WARNING voice timing: 1.2 s$", text, re.M)


def test_a_terminal_gets_amber_warnings_red_errors_and_plain_info():
    out = Tty()
    log = log_to(out)
    log.info("so101-white reconnected")
    log.warning("careful")
    log.error("broken")
    lines = [line for line in out.getvalue().splitlines() if line]
    assert re.search(r"ARM\s*\x1b\[0m so101-white reconnected$", lines[0])  # no colour: info
    assert "\x1b[33mWARNING careful" in lines[1]  # amber (the terminal's yellow)
    assert "\x1b[31mERROR broken" in lines[2]


# ---------- issue #593: tags, repeats, quieter, the summary ----------


def test_each_line_has_its_part_s_tag_in_a_column():
    import lab_os.plugins.raspbot.driver  # noqa: F401 (the Raspbot adds its part in its own file)

    out = io.StringIO()
    for name in (
        "lab_os.hub.voice",
        "lab_os.plugins.raspbot.driver",
        "lab_os.hub.internet",
        "mcp.x",
    ):
        log_to(out, name).warning("x: one")  # a library's info stays out (below)
    tags = [line[9:18] for line in out.getvalue().splitlines()]
    assert tags == ["VOICE    ", "RASPBOT  ", "HUB      ", "MCP      "]


def test_the_part_s_own_word_is_not_said_twice():
    out = io.StringIO()
    log_to(out, "lab_os.hub.voice").info("voice: desk listens for the wake word (sensitivity 5)")
    assert out.getvalue().endswith("VOICE    desk listens for the wake word (sensitivity 5)\n")


def test_routine_lines_and_library_info_stay_out_of_the_terminal_unless_verbose():
    out = io.StringIO()
    log = log_to(out)
    log.info("voice timing (desk): 1.2 s", extra=term.ROUTINE)
    log_to(out, "aiohttp.access").info("GET /api/status")
    log_to(out, "aiohttp.access").warning("a library's warning shows")
    log.info("so101-white connected")
    text = out.getvalue()
    assert "voice timing" not in text and "GET /api/status" not in text
    assert "a library's warning shows" in text and "so101-white connected" in text
    loud = io.StringIO()
    log_to(loud, verbose=True).info("voice timing (desk): 1.2 s", extra=term.ROUTINE)
    log_to(loud, "aiohttp.access", verbose=True).info("GET /api/status")
    assert "voice timing" in loud.getvalue() and "GET /api/status" in loud.getvalue()


def test_the_same_line_again_is_counted_and_a_changed_line_shows():
    out = io.StringIO()
    now = [0.0]
    log = log_to(out, clock=lambda: now[0])
    handler = log.handlers[0]
    for t in range(12):
        now[0] = t * 2.0
        log.info("raspbot: control taken by a page")
        log.info("distance %d mm", 800 - t)  # a new value each time: each shows
    text = out.getvalue()
    assert text.count("control taken by a page") == 1
    assert text.count("distance") == 12
    now[0] = 31.0
    handler.flush_repeats()  # the window is over: one line with the count
    last = out.getvalue().splitlines()[-1]
    assert last.endswith("control taken by a page  ×11 in 22 s")
    log.info("raspbot: control taken by a page")  # a new window: it shows again
    assert out.getvalue().count("control taken by a page") == 3


def test_counts_not_said_yet_are_said_at_the_end():
    out = io.StringIO()
    log = log_to(out)
    log.info("again")
    log.info("again")
    log.handlers[0].close()
    assert out.getvalue().splitlines()[-1].endswith("again  ×1 in 1 s")


def test_the_start_s_lines_wait_for_the_summary():
    out = io.StringIO()
    log = log_to(out, hold=True)
    log.warning("no .env: no API keys")
    log.info("TEST MODE", extra=term.ROUTINE)  # the summary says it: the file only
    assert out.getvalue() == ""
    hub = [logparts.Line("ok", "Hub", "http://localhost:8080/")]
    term.show_summary(hub, "lab-os", "", log.handlers[0])
    text = out.getvalue()
    assert text.index("Hub") < text.index("no .env") and "TEST MODE" not in text
    log.info("so101-white connected")  # after the summary: at once
    assert out.getvalue().endswith("so101-white connected\n")


def test_verbose_holds_nothing():
    out = io.StringIO()
    log_to(out, hold=True, verbose=True).info("mapping: joint space", extra=term.ROUTINE)
    assert "mapping: joint space" in out.getvalue()


LINES = [
    logparts.Line("ok", "Hub", "http://localhost:8080/"),
    logparts.Line("warn", "Test mode", "Simulated robots and cameras. " * 4),
    logparts.Line("missing", "AI", "The AI isn't set up here yet: add OPENAI_API_KEY to .env."),
    logparts.Line("off", "Other devices", "This computer only."),
]


def test_the_summary_is_aligned_in_80_columns_and_plain_in_a_pipe():
    text = term.summary(LINES, "lab-os  AI Comp Lab", "Ctrl+C stops lab-os.", io.StringIO())
    lines = text.splitlines()
    assert ESC not in text
    assert all(len(line) <= 80 for line in lines)
    assert lines[1].startswith("  LAB-OS  AI COMP LAB")
    rows = [line for line in lines if line[4:].split(" ")[0] in ("Hub", "Test", "AI", "Other")]
    assert [row[2] for row in rows] == ["✓", "!", "✗", "–"]
    words = ["http", "Simulated", "The AI", "This"]
    columns = {row.index(word) for row, word in zip(rows, words, strict=True)}
    assert columns == {4 + term.LABEL_WIDTH}  # every text starts in the same column
    under = " " * (4 + term.LABEL_WIDTH)
    wrapped = [line for line in lines if line.startswith(under + "Simulated")]
    assert wrapped  # the long line goes on under its text, not under the label


def test_the_summary_on_a_terminal_has_the_theme_s_colours(monkeypatch):
    monkeypatch.setattr(term, "BASIC", False)
    text = term.summary(LINES, "lab-os", "", Tty())
    assert "\x1b[38;5;78m✓" in text  # ok: the theme's green
    assert "\x1b[38;5;214m!" in text  # accent: amber
    assert "\x1b[38;5;197m✗" in text  # danger: red
    monkeypatch.setattr(term, "BASIC", True)  # Windows' old console: the 8 basic colours
    assert "\x1b[32m✓" in term.summary(LINES, "lab-os", "", Tty())


def test_no_color_gives_a_plain_summary(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert ESC not in term.summary(LINES, "lab-os", "", Tty())


def test_an_output_without_unicode_gets_plain_marks():
    out = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
    text = term.summary(LINES, "lab-os", "", out)
    assert "✓" not in text and "  + Hub" in text and "---" in text


def test_a_new_module_adds_its_tag_colour_and_summary_line_in_one_place(monkeypatch):
    monkeypatch.setattr(logparts, "PARTS", dict(logparts.PARTS))
    monkeypatch.setattr(logparts, "_by_logger", dict(logparts._by_logger))
    logparts.add_part(
        "GRIPPY",
        "fg_141",
        "lab_os.robots.grippy",
        basic="purple",
        summary=lambda start: logparts.Line("ok", "Grippy", f"on port {start.args}"),
    )
    out = io.StringIO()
    log_to(out, "lab_os.robots.grippy.driver").info("connected")
    assert "GRIPPY   connected" in out.getvalue()
    lines = logparts.summary_lines(logparts.Start(app=None, args=7))
    assert logparts.Line("ok", "Grippy", "on port 7") in lines


def test_a_failing_summary_line_does_not_stop_the_start(monkeypatch):
    monkeypatch.setattr(logparts, "PARTS", {})
    monkeypatch.setattr(logparts, "_by_logger", {})
    logparts.add_part("BROKEN", "red", "lab_os.broken", summary=lambda start: 1 / 0)
    assert logparts.summary_lines(logparts.Start()) == [
        logparts.Line("warn", "Broken", "No summary (see the log).")
    ]


def test_no_color_wins_on_a_terminal(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    out = Tty()
    log_to(out).warning("careful")
    assert ESC not in out.getvalue()
    assert term.warning("careful", Tty()) == "careful"
    assert term.error("broken", Tty()) == "broken"


def test_an_empty_no_color_is_not_set(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "")  # no-color.org: only when not empty
    assert term.use_colour(Tty())


def test_force_color_colours_a_pipe(monkeypatch):
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert term.use_colour(io.StringIO())


def test_printed_warnings_and_errors():
    assert term.warning("LIMITS OFF", io.StringIO()) == "LIMITS OFF"
    assert term.warning("LIMITS OFF", Tty()) == "\x1b[33mLIMITS OFF\x1b[0m"
    assert term.error("NO  port", Tty()) == "\x1b[31mNO  port\x1b[0m"


def test_a_command_s_exit_message_is_the_same_words_and_exit_code(capsys):
    def main():
        raise SystemExit("--arm so101-green: not opened.")

    with pytest.raises(SystemExit) as e:
        term.exit_in_red(main)()
    assert e.value.code == 1
    assert capsys.readouterr().err == "--arm so101-green: not opened.\n"  # captured: not a terminal

    def ends_well():
        raise SystemExit(0)

    with pytest.raises(SystemExit) as e:
        term.exit_in_red(ends_well)()
    assert e.value.code == 0
