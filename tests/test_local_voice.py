"""Issue #675: the order of the voices. Kokoro speaks first, on this computer; the next voice speaks
when the one before it can't. Each local engine is one class (Kokoro, Piper)."""

import hashlib
import io
import sys
import types
import wave
from dataclasses import replace

import aiohttp
import pytest
from aiohttp import web

from lab_os.ai import local_voice
from lab_os.ai.speech import Speech, VoiceError, hearing_for, speak_any
from lab_os.ai.voices import NoVoice, VoiceSetup, load_voices, pick_voice
from lab_os.hub.voice import VoiceDesk
from lab_os.personas import current_persona


def a_wav(seconds: float = 0.5, rate: int = 24_000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x10\x00" * int(seconds * rate))
    return buf.getvalue()


LOCAL = VoiceSetup(name="local", service="local", base_url="", hear="", speak="kokoro")


def ordered(server, local_first: bool = True) -> VoiceSetup:
    """A service with two models, and the local voice before it (or after it)."""
    main = VoiceSetup(
        name="main",
        service="openai",
        base_url=str(server.make_url("/v1")),
        hear="h",
        speak="tts-a",
        speak_more=("tts-b",),
        speaker="fable",
    )
    return replace(main, order=(LOCAL, main) if local_first else (main, LOCAL))


def tts_server(status: int, seen: list):
    async def speech(request):
        seen.append((await request.json())["model"])
        if status != 200:
            return web.Response(status=status, text='{"error": {"message": "no"}}')
        return web.Response(body=a_wav(), content_type="audio/wav")

    app = web.Application()
    app.router.add_post("/v1/audio/speech", speech)
    return app


@pytest.fixture
def local_spoken(monkeypatch):
    """The local engine replaced: each call is recorded, and it answers with a WAV."""
    calls = []

    def fake(engine, voice, text, speed=None):
        calls.append((engine, voice, text))
        return a_wav()

    monkeypatch.setattr(local_voice, "speak", fake)
    return calls


# ---------- the setups ----------


def test_models_yaml_has_the_order(monkeypatch):
    voices = load_voices()
    local = voices["local"]
    assert local.service == "local" and local.speak == "kokoro" and local.speaker == "bm_fable"
    assert local.local and local.usable and not local.hear
    for name in ("main", "backup"):
        assert [v.name for v in voices[name].order] == ["local", "main", "backup"]
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    assert [v.name for v in voices["backup"].speaks] == ["local", "backup"]  # no key: left out


def test_the_local_voice_is_not_a_persona_voice():
    with pytest.raises(NoVoice, match="only speaks"):
        pick_voice("local", load_voices())
    with pytest.raises(VoiceError, match="only speaks"):
        hearing_for(None, LOCAL, lambda words: None)


def test_an_unknown_name_in_the_order_is_left_out(tmp_path, caplog):
    path = tmp_path / "models.yaml"
    path.write_text(
        "voices:\n"
        "  a: {service: openai, base_url: http://x, hear: h, speak: s, speak_order: [nope, a]}\n"
        "  b: {service: openai, base_url: http://x, hear: h, speak: s}\n"
    )
    voices = load_voices(path)
    assert [v.name for v in voices["a"].speaks] == ["a"]
    assert voices["b"].speaks == (voices["b"],)  # without an order: itself
    assert "no voice setup 'nope'" in caplog.text


def test_each_voice_in_the_order_is_the_personas_own(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    voices = load_voices()

    def speakers(persona: str, voices=voices) -> list[str]:
        desk = VoiceDesk(None, None, lambda: current_persona(persona), voices=lambda: voices)
        return [v.speaker for v in desk.setup().speaks]

    assert speakers("jarvis") == ["bm_fable", "vesper", "Charon"]
    assert speakers("lab-assistant") == ["af_nova", "willow", "Kore"]
    piper = replace(voices["local"], speak="piper")
    swapped = {**voices, "main": replace(voices["main"], order=(piper,))}
    assert speakers("jarvis", swapped) == ["en_GB-alan-medium"]  # by engine


# ---------- speaking ----------


async def test_the_local_voice_speaks_first_and_costs_nothing(aiohttp_server, local_spoken):
    seen, used, bill = [], [], []
    server = await aiohttp_server(tts_server(200, seen))
    async with aiohttp.ClientSession() as session:
        wav = await speak_any(session, ordered(server), "Hello.", {}, used=used, bill=bill)
    assert wav[:4] == b"RIFF" and used == ["kokoro"]
    assert local_spoken == [("kokoro", "", "Hello.")] and seen == [] and bill == []


async def test_the_service_speaks_when_the_local_voice_cannot(aiohttp_server, monkeypatch):
    tries = []

    def broken(*a, **kw):
        tries.append(a)
        raise local_voice.LocalVoiceError("The local voice has no model files.")

    monkeypatch.setattr(local_voice, "speak", broken)
    seen = []
    server = await aiohttp_server(tts_server(200, seen))
    async with aiohttp.ClientSession() as session:
        speech = Speech(session, ordered(server), {})
        for text in ("One.", "Two."):
            assert [part async for part, _ in speech.pieces(text)] == [text]
        await speech.close()
    assert speech.used == ["tts-a", "tts-a"] and len(tries) == 1  # one voice for the whole answer
    [(voice, seconds)] = speech.bill()
    assert voice.name == "main" and seconds > 1.0


@pytest.mark.parametrize(("status", "asked"), [(503, ["tts-a", "tts-b"]), (404, ["tts-a"])])
async def test_the_next_voice_speaks_after_an_error(aiohttp_server, local_spoken, status, asked):
    seen, used = [], []
    server = await aiohttp_server(tts_server(status, seen))
    async with aiohttp.ClientSession() as session:
        await speak_any(session, ordered(server, local_first=False), "Hello.", {}, used=used)
    assert seen == asked and used == ["kokoro"] and len(local_spoken) == 1


async def test_when_no_voice_can_speak_there_is_a_sentence(aiohttp_server, monkeypatch):
    def broken(*a, **kw):
        raise local_voice.LocalVoiceError("The local voice has no model files.")

    monkeypatch.setattr(local_voice, "speak", broken)
    server = await aiohttp_server(tts_server(503, []))
    async with aiohttp.ClientSession() as session:
        with pytest.raises(VoiceError, match="^No voice can speak now"):
            await speak_any(session, ordered(server), "Hello.", {})


# ---------- the engines ----------


def test_an_unknown_engine_or_missing_files_is_a_sentence(tmp_path, monkeypatch):
    with pytest.raises(local_voice.LocalVoiceError, match="no local voice called 'nope'"):
        local_voice.engine("nope", tmp_path)
    eng = local_voice.engine("kokoro", tmp_path)
    with pytest.raises(local_voice.LocalVoiceError, match="lab-os voice get kokoro bm_fable"):
        eng.speak("Hello.", "")


def test_piper_voices_come_from_their_model_names(tmp_path):
    eng = local_voice.engine("piper", tmp_path)
    files = eng.files("en_GB-alan-medium")
    assert [f for f, _, _ in files] == ["en_GB-alan-medium.onnx", "en_GB-alan-medium.onnx.json"]
    assert files[0][1].endswith("/en/en_GB/alan/medium/en_GB-alan-medium.onnx")
    with pytest.raises(local_voice.LocalVoiceError, match="isn't a Piper voice"):
        eng.files("alan")


def test_kokoro_speaks_british_for_a_british_voice(tmp_path, monkeypatch):
    np = pytest.importorskip("numpy")
    asked = {}

    class Model:
        def __init__(self, model, voices):
            asked["files"] = (model, voices)

        def get_voices(self):
            return ["bm_fable", "af_nova"]

        def get_voice_style(self, name):
            return np.arange(510, dtype=np.float32).reshape(510, 1, 1)

        def create(self, text, voice, speed, lang):
            asked.update(voice=voice, speed=speed, lang=lang)
            asked.setdefault("texts", []).append(text)
            return np.full(2400, 0.5, dtype=np.float32), 24_000

    monkeypatch.setitem(sys.modules, "kokoro_onnx", types.SimpleNamespace(Kokoro=Model))
    eng = local_voice.Kokoro(tmp_path)
    eng.folder.mkdir(parents=True)
    for name, _, _ in eng.files(""):
        (eng.folder / name).write_bytes(b"x")
    wav = eng.speak("Good evening.", "bm_fable", 1.1)
    assert asked["lang"] == "en-gb" and asked["speed"] == 1.1
    with wave.open(io.BytesIO(wav)) as w:
        assert w.getframerate() == 24_000 and w.getnframes() == 2400
    rows = asked["voice"][:, 0, 0]  # a text of n sounds uses the row n - 1
    assert set(rows[:79]) == {80.0} and list(rows[79:82]) == [79.0, 80.0, 81.0]
    asked["texts"].clear()
    wav = eng.speak("Good evening. You can talk to me: hold the mic.", "bm_fable")
    assert asked["texts"] == ["Good evening.", "You can talk to me: hold the mic."]
    with wave.open(io.BytesIO(wav)) as w:  # its own sentence, with a pause after it
        assert w.getnframes() == 2 * 2400 + int(eng.PAUSE_S * 24_000)
    eng.speak("Hi.", "af_nova")
    assert asked["lang"] == "en-us" and asked["speed"] == 1.0
    with pytest.raises(local_voice.LocalVoiceError, match="no voice called 'xx'"):
        eng.speak("Hi.", "xx")


class Tiny(local_voice.Engine):
    name = "tiny"
    default_voice = "v"
    data = b"model bytes"

    def files(self, voice):
        return [("m.bin", "https://example.invalid/m.bin", hashlib.sha256(self.data).hexdigest())]


def test_get_downloads_once_and_checks_the_checksum(tmp_path, monkeypatch):
    opened = []

    def urlopen(url, timeout):
        opened.append(url)
        return io.BytesIO(Tiny.data)

    monkeypatch.setitem(local_voice.ENGINES, "tiny", Tiny)
    monkeypatch.setattr(local_voice.urllib.request, "urlopen", urlopen)
    assert "Downloaded m.bin" in local_voice.get("tiny", folder=tmp_path)
    assert (tmp_path / "tiny" / "m.bin").read_bytes() == Tiny.data
    assert "is ready" in local_voice.get("tiny", folder=tmp_path) and len(opened) == 1

    monkeypatch.setattr(Tiny, "data", b"changed")  # the checksum no longer matches
    (tmp_path / "tiny" / "m.bin").unlink()
    monkeypatch.setattr(
        local_voice.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(b"other")
    )
    with pytest.raises(local_voice.LocalVoiceError, match="checksum"):
        local_voice.get("tiny", folder=tmp_path)
    assert list((tmp_path / "tiny").iterdir()) == []  # nothing half-kept
