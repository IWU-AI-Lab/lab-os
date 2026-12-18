"""Issue #675: the local backup voice. It speaks on this computer when the voice service doesn't
(an error, a limit, a refused model, no internet), and each engine is one class (Kokoro, Piper)."""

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
from lab_os.ai.speech import VoiceError, backup_name, hearing_for, speak_any
from lab_os.ai.voices import NoVoice, VoiceSetup, load_voices, pick_voice
from lab_os.hub.voice import VoiceDesk, paid_seconds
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


def with_backup(server, status: int = 503) -> VoiceSetup:
    return VoiceSetup(
        name="main",
        service="openai",
        base_url=str(server.make_url("/v1")),
        hear="h",
        speak="tts-a",
        speak_more=("tts-b",),
        speaker="fable",
        backup=LOCAL,
    )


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


def test_models_yaml_has_the_local_backup():
    voices = load_voices()
    local = voices["local"]
    assert local.service == "local" and local.speak == "kokoro" and local.speaker == "bm_fable"
    assert local.local and local.usable and not local.hear
    assert voices["main"].backup == local  # OpenAI stays the main voice
    assert voices["backup"].backup == local  # ... and Gemini its fallback
    assert voices["main"].speak == "tts-1-hd"


def test_the_local_voice_is_not_a_persona_voice():
    with pytest.raises(NoVoice, match="only speaks"):
        pick_voice("local", load_voices())
    with pytest.raises(VoiceError, match="only speaks"):
        hearing_for(None, LOCAL, lambda words: None)


def test_a_backup_must_be_a_local_voice(tmp_path, caplog):
    path = tmp_path / "models.yaml"
    path.write_text(
        "voices:\n"
        "  a: {service: openai, base_url: http://x, hear: h, speak: s, speak_backup: b}\n"
        "  b: {service: openai, base_url: http://x, hear: h, speak: s}\n"
        "  c: {service: openai, base_url: http://x, hear: h, speak: s, speak_backup: nope}\n"
    )
    voices = load_voices(path)
    assert voices["a"].backup is None and voices["c"].backup is None
    assert "isn't a local voice" in caplog.text


def test_the_backup_speaks_with_the_personas_voice(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")  # the main voice is usable
    voices = load_voices()

    def desk(persona: str, voices=voices) -> VoiceDesk:
        return VoiceDesk(None, None, lambda: current_persona(persona), voices=lambda: voices)

    assert desk("jarvis").setup().speaker == "fable"  # the service's voice is unchanged
    assert desk("jarvis").setup().backup.speaker == "bm_fable"
    assert desk("lab-assistant").setup().backup.speaker == "af_nova"
    piper = replace(voices["local"], speak="piper")
    swapped = {**voices, "main": replace(voices["main"], backup=piper)}
    assert desk("jarvis", swapped).setup().backup.speaker == "en_GB-alan-medium"  # by engine


# ---------- speaking ----------


async def test_the_backup_speaks_when_the_service_does_not(aiohttp_server, local_spoken):
    seen = []
    server = await aiohttp_server(tts_server(503, seen))
    setup = with_backup(server)
    used = []
    async with aiohttp.ClientSession() as session:
        wav = await speak_any(session, setup, "Hello.", {}, used=used)
        assert wav[:4] == b"RIFF"
        assert seen == ["tts-a", "tts-b"]  # both service models first
        assert used == ["local:kokoro"] == [backup_name(setup)]
        assert local_spoken == [("kokoro", "", "Hello.")]
        # the rest of that answer stays in the local voice: the service isn't asked again
        await speak_any(session, setup, "More.", {}, prefer=used[-1], used=used)
        assert seen == ["tts-a", "tts-b"] and len(local_spoken) == 2


async def test_a_refused_model_also_goes_to_the_backup(aiohttp_server, local_spoken):
    seen = []
    server = await aiohttp_server(tts_server(404, seen))  # a removed model: not a ModelTrouble
    async with aiohttp.ClientSession() as session:
        await speak_any(session, with_backup(server), "Hello.", {})
    assert seen == ["tts-a"] and len(local_spoken) == 1


async def test_the_service_speaks_first(aiohttp_server, local_spoken):
    seen = []
    server = await aiohttp_server(tts_server(200, seen))
    used = []
    async with aiohttp.ClientSession() as session:
        await speak_any(session, with_backup(server), "Hello.", {}, used=used)
    assert used == ["tts-a"] and local_spoken == []


async def test_when_the_backup_fails_too_the_services_error_stays(aiohttp_server, monkeypatch):
    def broken(*a, **kw):
        raise local_voice.LocalVoiceError("The local voice has no model files.")

    monkeypatch.setattr(local_voice, "speak", broken)
    server = await aiohttp_server(tts_server(503, []))
    async with aiohttp.ClientSession() as session:
        with pytest.raises(VoiceError, match="busy|didn't|answer") as got:
            await speak_any(session, with_backup(server), "Hello.", {})
    assert "model files" not in str(got.value)


def test_the_local_voice_costs_nothing():
    setup = VoiceSetup(name="m", service="openai", base_url="", hear="", speak="t", backup=LOCAL)
    wav = a_wav(2.0)
    assert paid_seconds(setup, ["t"], wav) == pytest.approx(2.0)
    assert paid_seconds(setup, ["local:kokoro"], wav) == 0.0
    assert paid_seconds(setup, [], wav) == pytest.approx(2.0)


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

        def create(self, text, voice, speed, lang):
            asked.update(text=text, voice=voice, speed=speed, lang=lang)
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
