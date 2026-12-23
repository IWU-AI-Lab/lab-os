"""How the lab's words sound (issue #675): one list of spoken forms, for every voice service. A
voice reads "xarm1" as "zarm one", "SO-101" as "so one hundred and one" and "1.5 s" as "one point
five ess". Only the sound changes: the pages show the text as it is.

To add a word, look at how Kokoro says it (its sound symbols), then add a line to `WORDS`:

    uv run python -c "from kokoro_onnx.tokenizer import Tokenizer as T; \\
        print(T().phonemize('Raspbot', 'en-gb'))"
"""

import re

DIGITS = {"1": "one", "2": "two", "3": "three", "4": "four"}


def _numbered(word: str):
    """raspbot1 → "Rasp-bot one", Raspbots → "Rasp-bots"."""

    def say(m: re.Match) -> str:
        n = m[1]
        return word + (n if n in ("", "s") else f" {DIGITS.get(n, n)}")

    return say


def _so10x(m: re.Match) -> str:
    """so101-white-cam-wrist → "S O one-oh-one white cam wrist"."""
    last = "one" if m[1] == "1" else "oh"
    return f"S O one-oh-{last}{m[2]}" + m[3].replace("-", " ")


# (pattern, how it sounds), in this order. Each one was wrong in Kokoro (2026-12-23), except STOP:
# Gemini spelled it.
WORDS: tuple[tuple[re.Pattern, object], ...] = tuple(
    (re.compile(pattern), form)
    for pattern, form in (
        # the robots and the devices
        (r"\b[Rr]aspbot(\d|s|)\b", _numbered("Rasp-bot")),
        (r"\b(?:SO|so)-?10([01])(s?)((?:-[a-z]+)*)\b", _so10x),
        (r"\b[xX][Aa]rm ?1S\b", "X-arm one S"),
        (r"\b[xX][Aa]rm(\d|s|)\b", _numbered("X-arm")),
        (r"\bQuest 3S\b", "Quest three S"),
        (r"\b(win|ubuntu)-(\d{5})\b", lambda m: f"{m[1]} {' '.join(m[2])}"),
        (r"\bJ\.A\.R\.V\.I\.S\.(?=$|\s+[A-Z])", "Jarvis."),  # the last dot ends the sentence too
        (r"\bJ\.A\.R\.V\.I\.S\.", "Jarvis"),
        # technical words
        (r"\b(?:ROS|ros) ?2\b", "Ross two"),
        (r"\bROS\b", "Ross"),
        (r"\b([Tt])eleop\b", r"\1ele-op"),
        (r"\b([Tt])eleoperation\b", r"\1ele-operation"),
        (r"\bSTOP\b", "Stop"),
        (r"\b(?:E-?STOP|e-?stop)\b", "E-stop"),
        (r"\bURDF\b", "U R D F"),
        (r"\bIMU\b", "I M U"),
        (r"\bIWU\b", "I W U"),
        (r"\bIK\b", "I K"),
        (r"\bPID\b", "P I D"),
        (r"\b(Smol)?VLA\b", lambda m: "Smol V L A" if m[1] else "V L A"),
        (r"\bGR00T\b", "Groot"),
        (r"\bONNX\b", "Onyx"),
        (r"\bDo[Ff]\b|\bDOF\b", "degrees of freedom"),
        (r"\b1:1\b", "one to one"),
        (r"~ ?(?=\d)", "about "),
    )
)

UNITS = {
    "°": "degree",
    "deg": "degree",
    "ms": "millisecond",
    "s": "second",
    "min": "minute",
    "h": "hour",
    "mm": "millimetre",
    "cm": "centimetre",
    "km": "kilometre",
    "m": "metre",
    "kg": "kilogram",
    "g": "gram",
    "V": "volt",
    "mA": "milliamp",
    "W": "watt",
    "kHz": "kilohertz",
    "Hz": "hertz",
}
# "1.5 s", "20cm", "30°/s". One letter needs the space or a decimal: "the 90s" has no unit.
_UNIT = re.compile(
    r"(?<![\w.])(\d+(?:\.\d+)?)"
    r"(?: ?(°|deg|ms|min|mm|cm|km|kg|mA|kHz|Hz)|(?: |(?<=\.\d)|(?<=\.\d\d))(s|h|m|g|V|W))"
    r"(/s)?(?![\w°/])(?! ?[CF]\b)"
)
_FEET = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?) ?ft\b")


def _unit(m: re.Match) -> str:
    name = UNITS[m[2] or m[3]]
    if m[1] != "1" and not name.endswith("hertz"):
        name += "s"
    return f"{m[1]} {name}" + (" per second" if m[4] else "")


def spoken_forms(text: str) -> str:
    """`text` with the lab's words and units as they sound."""
    for pattern, form in WORDS:
        text = pattern.sub(form, text)
    text = _FEET.sub(lambda m: f"{m[1]} {'foot' if m[1] == '1' else 'feet'}", text)
    return _UNIT.sub(_unit, text)
