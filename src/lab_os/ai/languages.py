"""The assistant's languages (quick job 33): what speech-to-text should expect, and what the answers
are in. "" = any (the services decide). What it expects is a lab setting (⚙ → Assistant →
"Assistant Expects", English by default, quick job 453) that a device may change for itself (⚙ →
This device → "Assistant Language"); what it answers in is set per device."""

LANGUAGES = {"en": "English"}  # code (ISO 639-1, as the speech services take it) → name; more later


def clean_language(code) -> str | None:
    """A language code this brain knows, or None (= any)."""
    code = str(code or "").strip().lower()
    return code if code in LANGUAGES else None


ANY = "any"  # a device's or the lab's choice of "any language" (a device's "" = the lab's setting)


def expected_language(device: object, lab: object) -> str | None:
    """What speech-to-text expects on a device: the device's own choice ("en", or "any" = None),
    else the lab's setting (the same codes)."""
    mine = str(device or "").strip().lower()
    if mine == ANY:
        return None
    return clean_language(mine) or clean_language(lab)
