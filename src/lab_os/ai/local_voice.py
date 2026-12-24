"""Voices that speak on this computer (models.yaml → a voice setup with `service: local`). They
need no key and no internet. Kokoro is the first voice of every assistant (issue #675).

One engine for each kind of model: `speak:` names it, `speaker:` names its voice. To add an engine
(for example Phonon or Ming), write a class with `files()` and `speak()` like `Kokoro`, and add it
to `ENGINES`. The model files go into `downloads/voices/<engine>/` (not in git), so the voice works
offline after that. The brain downloads Kokoro's by itself (`lab_os.downloads`, issue #771); `lab-os
voice get <engine> [voice]` does it by hand.

The engines run in a thread of the brain, on the processor (Kokoro: about 0.5 s for a sentence and
about 0.9 GB of memory, measured for issue #675).
"""

import io
import logging
import re
import threading
import wave
from pathlib import Path

from lab_os import REPO_ROOT, config
from lab_os.downloads import Download, DownloadError, File

log = logging.getLogger(__name__)

FOLDER = REPO_ROOT / "downloads" / "voices"  # gitignored


class LocalVoiceError(RuntimeError):
    """The local voice can't speak (a full sentence for the screen)."""


def _wav(pcm16: bytes, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm16)
    return buf.getvalue()


class Engine:
    """One kind of local model. `speak()` is called from a thread; one sentence at a time."""

    name = ""
    package = ""  # the Python package it needs (in pyproject.toml)
    default_voice = ""

    def __init__(self, folder: Path):
        self.folder = folder / self.name
        self._lock = threading.Lock()

    def files(self, voice: str) -> list[File]:
        """The files that `voice` needs."""
        raise NotImplementedError

    def missing(self, voice: str) -> list[str]:
        return [f.name for f in self.files(voice) if not (self.folder / f.name).is_file()]

    def speak(self, text: str, voice: str, speed: float | None = None) -> bytes:
        """`text` spoken by `voice`, as a WAV file (16-bit, mono)."""
        voice = voice or self.default_voice
        if missing := self.missing(voice):
            raise LocalVoiceError(
                f"The local voice has no model files ({', '.join(missing)}). "
                f"Run: uv run lab-os voice get {self.name} {voice}"
            )
        with self._lock:
            return self._speak(text, voice, speed or 1.0)

    def _speak(self, text: str, voice: str, speed: float) -> bytes:
        raise NotImplementedError


class Kokoro(Engine):
    """Kokoro 82M (model Apache-2.0) through `kokoro-onnx` (MIT). One model file for every voice:
    `bm_fable`, `bm_george` (British men), `bf_emma` (a British woman), `af_nova`, …"""

    name = "kokoro"
    package = "kokoro_onnx"
    default_voice = "bm_fable"
    _URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"
    MODEL = File(
        "kokoro-v1.0.onnx",
        _URL + "kokoro-v1.0.onnx",
        325_505_369,
        "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a",
    )
    VOICES = File(
        "voices-v1.0.bin",
        _URL + "voices-v1.0.bin",
        28_214_398,
        "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
    )
    # the first letter of a voice's name is its language (Kokoro's VOICES.md)
    LANGS = {
        "a": "en-us",
        "b": "en-gb",
        "e": "es",
        "f": "fr-fr",
        "h": "hi",
        "i": "it",
        "p": "pt-br",
    }

    # The voices that an assistant can have (⚙ → Assistant): the English ones, because the
    # assistants speak English. Another language's voice reads English with its own sounds.
    MEN = {
        "bm_fable": "Fable (British man)",
        "bm_george": "George (British man)",
        "bm_daniel": "Daniel (British man)",
        "bm_lewis": "Lewis (British man)",
        "am_adam": "Adam (American man)",
        "am_echo": "Echo (American man)",
        "am_eric": "Eric (American man)",
        "am_fenrir": "Fenrir (American man)",
        "am_liam": "Liam (American man)",
        "am_michael": "Michael (American man)",
        "am_onyx": "Onyx (American man)",
        "am_puck": "Puck (American man)",
        "am_santa": "Santa (American man)",
    }
    WOMEN = {
        "bf_emma": "Emma (British woman)",
        "bf_alice": "Alice (British woman)",
        "bf_isabella": "Isabella (British woman)",
        "bf_lily": "Lily (British woman)",
        "af_nova": "Nova (American woman)",
        "af_alloy": "Alloy (American woman)",
        "af_aoede": "Aoede (American woman)",
        "af_bella": "Bella (American woman)",
        "af_heart": "Heart (American woman)",
        "af_jessica": "Jessica (American woman)",
        "af_kore": "Kore (American woman)",
        "af_nicole": "Nicole (American woman)",
        "af_river": "River (American woman)",
        "af_sarah": "Sarah (American woman)",
        "af_sky": "Sky (American woman)",
    }
    # Kokoro's manner comes from a table with a row for each number of sounds. The rows for very
    # short texts are flat ("Good evening."), so a text of fewer than 80 sounds gets row 80.
    SHORT = 80
    # A greeting is its own sentence, with a pause after it: read together with the next one, it
    # sounds rushed (the builder, 2026-12-23)
    GREETING = re.compile(r"(Good (?:morning|afternoon|evening)\b[^.!?]{0,30}[.!])\s+(?=\S)")
    PAUSE_S = 0.3

    def __init__(self, folder: Path):
        super().__init__(folder)
        self._model = None

    @classmethod
    def choices(cls, only: str = "") -> dict[str, str]:
        """The voices for an assistant, name → title. `only`: "men", "women" or "" (all)."""
        if only == "men":
            return dict(cls.MEN)
        return dict(cls.WOMEN) if only == "women" else cls.WOMEN | cls.MEN

    def files(self, voice: str) -> list[File]:
        return [self.MODEL, self.VOICES]

    def _speak(self, text: str, voice: str, speed: float) -> bytes:
        import numpy as np
        from kokoro_onnx import Kokoro as Model

        if self._model is None:
            # its word library warns "words count mismatch" on each sentence: noise in the log
            logging.getLogger("phonemizer").setLevel(logging.ERROR)
            self._model = Model(
                str(self.folder / self.MODEL.name), str(self.folder / self.VOICES.name)
            )
        if voice not in self._model.get_voices():
            raise LocalVoiceError(f"Kokoro has no voice called {voice!r}.")
        table = np.array(self._model.get_voice_style(voice))
        table[: self.SHORT - 1] = table[self.SHORT]  # a text of n sounds uses the row n - 1
        greeting = self.GREETING.match(text)
        texts = [greeting[1], text[greeting.end() :]] if greeting else [text]
        parts = []
        for t in texts:
            samples, rate = self._model.create(
                t, voice=table, speed=speed, lang=self.LANGS.get(voice[:1], "en-us")
            )
            parts += [samples, np.zeros(int(self.PAUSE_S * rate), dtype=samples.dtype)]
        samples = np.concatenate(parts[:-1])
        pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
        return _wav(pcm, rate)


class Piper(Engine):
    """Piper through `piper-tts` (GPL-3.0). One model file for each voice, named as in
    https://huggingface.co/rhasspy/piper-voices: `en_GB-alan-medium`, … Each voice has its own
    license (its MODEL_CARD): `alan` is not for commercial use."""

    name = "piper"
    package = "piper_tts"
    default_voice = "en_GB-alan-medium"
    _URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"

    def __init__(self, folder: Path):
        super().__init__(folder)
        self._voices: dict = {}

    def files(self, voice: str) -> list[File]:
        try:
            lang, name, quality = voice.split("-", 2)
        except ValueError:
            raise LocalVoiceError(
                f"{voice!r} isn't a Piper voice name (like en_GB-alan-medium)."
            ) from None
        path = f"{self._URL}{lang.split('_')[0]}/{lang}/{name}/{quality}/{voice}"
        return [
            File(f"{voice}.onnx", f"{path}.onnx"),
            File(f"{voice}.onnx.json", f"{path}.onnx.json"),
        ]

    def _speak(self, text: str, voice: str, speed: float) -> bytes:
        from piper_tts import PiperVoice, SynthesisConfig

        model = self._voices.get(voice)
        if model is None:
            model = self._voices[voice] = PiperVoice.load(str(self.folder / f"{voice}.onnx"))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            model.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=1 / speed))
        return buf.getvalue()


ENGINES: dict[str, type[Engine]] = {"kokoro": Kokoro, "piper": Piper}
_loaded: dict[str, Engine] = {}
_loaded_lock = threading.Lock()


def engine(name: str, folder: Path | None = None) -> Engine:
    """The engine `name`, loaded once (its model stays in memory for the next sentence)."""
    if name not in ENGINES:
        raise LocalVoiceError(
            f"There's no local voice called {name!r}. Local voices: {', '.join(ENGINES)}."
        )
    folder = folder or FOLDER
    with _loaded_lock:
        key = f"{folder}/{name}"
        if key not in _loaded:
            _loaded[key] = ENGINES[name](folder)
        return _loaded[key]


def speak(name: str, voice: str, text: str, speed: float | None = None) -> bytes:
    """`text` spoken by the local engine `name` with `voice`, as a WAV. Blocks: call it in a
    thread. Raises LocalVoiceError with a sentence for the screen."""
    eng = engine(name)
    try:
        return eng.speak(text, voice, speed)
    except LocalVoiceError:
        raise
    except ImportError:
        raise LocalVoiceError(
            f"The local voice {name} isn't installed ({eng.package}). Run: uv sync"
        ) from None
    except Exception as e:  # the engine's own errors: one sentence, the rest in the log
        log.exception("local voice %s (%s) failed", name, voice)
        raise LocalVoiceError(f"The local voice {name} didn't speak ({type(e).__name__}).") from e


def download(name: str, voice: str = "", folder: Path | None = None) -> Download:
    """The files that the engine `name` needs for `voice`, as an entry for `lab_os.downloads`."""
    eng = engine(name, folder)
    voice = voice or eng.default_voice
    command = f"uv run lab-os voice get {name}"
    return Download(
        name=f"the {name.capitalize()} voice",
        folder=eng.folder,
        files=tuple(eng.files(voice)),
        command=command if voice == eng.default_voice else f"{command} {voice}",
    )


def needed_downloads() -> list[Download]:
    """Kokoro, when a voice of models.yaml speaks with it (`speak_order:`). Piper stays by hand."""
    from lab_os.ai.voices import load_voices

    speaking = [v for setup in load_voices().values() for v in setup.order]
    uses = any(v.service == "local" and v.speak == Kokoro.name for v in speaking)
    return [download(Kokoro.name)] if uses else []


def get(name: str, voice: str = "", folder: Path | None = None) -> str:
    """Download the files that the engine `name` needs for `voice` (`lab-os voice get`). Returns
    a sentence for the terminal."""
    entry = download(name, voice, folder)
    voice = voice or engine(name, folder).default_voice
    where = config.shown_path(entry.folder)
    if entry.found():
        return f"The {name} voice {voice} is ready in {where}."
    print(f"Downloading {entry.name} ({entry.size()}) …", flush=True)
    try:
        got = entry.get()
    except DownloadError as e:
        raise LocalVoiceError(f"{entry.title} did not download ({e}).") from e
    return f"Downloaded {', '.join(got)} into {where}. The {name} voice {voice} is ready."
