"""Talk to a voice service: hear (speech-to-text) and speak (text-to-speech). Plain aiohttp.

Audio in is what the hub page sends: 16-bit PCM, 16 kHz, mono (`RATE`). Audio out is a WAV file.

- `hearing_for()` starts hearing one utterance: `feed()` audio while the person talks, `finish()`
  when they're done → the words. Gemini hears while the audio streams in (its Live API, a
  transcription model), so `on_words` gets the words so far as they come (dictation shows them);
  OpenAI hears the whole recording after the release. A Gemini hearing can be started before
  anyone talks (`VoiceDesk` keeps one warm while a screen listens for the wake word), and it calls
  `on_pause` when the service hears a pause after words (the wake word's question can end there).
- `speak()` turns a piece of text into a WAV. `Speech` speaks an answer: the setup's voices take
  turns when one can't (`speak_order:`, issue #675). `speak_any()` is one text as one WAV.
"""

import asyncio
import base64
import contextlib
import dataclasses
import io
import json
import logging
import math
import re
import struct
import time
import wave
from collections.abc import AsyncIterator, Callable
from typing import TYPE_CHECKING
from urllib.parse import urlparse

import aiohttp

from lab_os.ai import local_voice
from lab_os.ai.voices import VoiceSetup

if TYPE_CHECKING:
    from lab_os.ai.gpt_live_voice import Reader

log = logging.getLogger(__name__)

RATE = 16_000  # audio from the page: samples per second (16-bit, mono)
CONNECT_TIMEOUT_S = 10.0
SPEAK_TIMEOUT_S = 15.0  # a sentence takes 2–4 s; longer = that model is stuck (the next one tries)
FINISH_TIMEOUT_S = 6.0  # after the release, the longest wait for the last words
NO_SPEECH_WAIT_S = 1.5  # ... when the service hasn't noticed any speech at all
# the transcriber's hint, in the language it expects; {name} = the active persona's name, {words} =
# `LAB_WORDS`. The words help a weak microphone: on 2026-12-01 the projector's small USB microphone
# gave "open the door" for a spoken command (quick job 453).
HEAR_PROMPTS = {
    "en": "The speaker talks English to the lab's assistant, {name}. Lab words: {words}."
}
LAB_WORDS = (
    "SO-101, xArm, Raspbot, Quest, gripper, cube, LeRobot, LeLab, the hub, System Map, "
    "Arm Control, AI Control, Cameras, Training, Monitor, Command Center, visitor mode"
)
# A recording with no speech in it is not sent (quick job 83): a transcriber can answer silence with
# its own hint, which then went to the AI as the question. Loudness of 16-bit PCM, in 0.1 s pieces.
SPEECH_RMS = 300.0  # the loudest piece must reach this (quiet speech near a USB microphone: ~1000+)
SPEECH_OVER_ROOM = 3.0  # ... and be this many times the quietest piece (the room's own noise)
MIN_SPEECH_S = 0.3  # shorter recordings are a tap, not a question
GEMINI_LIVE_PATH = "/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"


class VoiceError(RuntimeError):
    """The voice service didn't do it. The message is a full sentence for the screen."""


class OverLimit(VoiceError):
    """The service's limit for this model is used up for now (HTTP 429): try again after
    `retry_s` seconds, or another model."""

    def __init__(self, message: str, retry_s: float = 60.0):
        super().__init__(message)
        self.retry_s = retry_s


class ModelTrouble(VoiceError):
    """This model is busy (HTTP 5xx) or didn't answer in time: another model may."""


def _retry_s(body: str) -> float:
    """Gemini's 429 says how long to wait ("retryDelay": "53s"); else a minute."""
    try:
        for detail in json.loads(body).get("error", {}).get("details", []):
            if str(detail.get("retryDelay", "")).endswith("s"):
                return float(detail["retryDelay"][:-1])
    except (ValueError, AttributeError, TypeError):
        pass
    return 60.0


def wav_bytes(pcm: bytes, rate: int = RATE) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return out.getvalue()


def wav_seconds(data: bytes) -> float:
    """How long a WAV plays (0 if it can't be read). Counted from the bytes really there: a streamed
    WAV (OpenAI's) says "as long as possible" in its header (GOTCHAS)."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            frame = w.getsampwidth() * w.getnchannels()
            return len(w.readframes(w.getnframes())) / frame / float(w.getframerate())
    except (wave.Error, EOFError, ZeroDivisionError):
        return 0.0


def _rewrap(data: bytes) -> bytes:
    """A WAV with a correct header (a streamed one's says it's endless)."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            if w.getsampwidth() != 2 or w.getnchannels() != 1:
                return data
            return wav_bytes(w.readframes(w.getnframes()), w.getframerate())
    except (wave.Error, EOFError):
        return data


# Quiet before and after each spoken piece, and a short fade at its edges (quick job 111). OpenAI's
# audio starts with sound in its first sample and can end in the middle of the last sound: the page
# played the pieces end to end, so the start or end of a word was lost and the sentences ran on.
LEAD_S, TAIL_S, FADE_S = 0.08, 0.22, 0.006


def pad_wav(data: bytes) -> bytes:
    """A 16-bit mono WAV with a fade in and out of `FADE_S`, `LEAD_S` of quiet before it and
    `TAIL_S` after it. Any other audio comes back as it was."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            if w.getsampwidth() != 2 or w.getnchannels() != 1:
                return data
            rate, pcm = w.getframerate(), w.readframes(w.getnframes())
    except (wave.Error, EOFError):
        return data
    n = len(pcm) // 2
    samples = list(struct.unpack(f"<{n}h", pcm[: n * 2]))
    fade = min(int(rate * FADE_S), n // 2)
    for i in range(fade):
        k = i / fade
        samples[i] = int(samples[i] * k)
        samples[n - 1 - i] = int(samples[n - 1 - i] * k)
    quiet = b"\0\0"
    body = struct.pack(f"<{n}h", *samples)
    return wav_bytes(quiet * int(rate * LEAD_S) + body + quiet * int(rate * TAIL_S), rate)


def piece_levels(pcm: bytes, rate: int = RATE) -> list[float]:
    """The loudness (RMS of the 16-bit samples) of each whole 0.1 s piece of a recording."""
    step = rate // 10 * 2  # 0.1 s of 16-bit samples
    n = step // 2
    out = []
    for i in range(0, len(pcm) - step + 1, step):
        samples = struct.unpack(f"<{n}h", pcm[i : i + step])
        out.append(math.sqrt(sum(x * x for x in samples) / n))
    return out


def dbfs(rms: float) -> int:
    """A loudness in dB below the loudest 16-bit sound (0 = full scale, -90 = silence)."""
    return round(20 * math.log10(max(rms, 1.0) / 32768))


def has_speech(pcm: bytes, rate: int = RATE) -> bool:
    """Whether a recording may hold speech: long enough, and some part of it clearly louder than
    the quietest part (silence and a steady hum are not speech)."""
    if len(pcm) < MIN_SPEECH_S * rate * 2:
        return False
    levels = piece_levels(pcm, rate)
    loudest, quietest = max(levels), min(levels)
    return loudest >= SPEECH_RMS and loudest >= SPEECH_OVER_ROOM * max(quietest, 1.0)


def hear_prompt(language: str | None, name: str) -> str:
    """The transcriber's hint for this language and persona ("" = none)."""
    spoken = re.sub(r"(?<=\w)\.(?=\w)|\.$", "", name).strip() or "the assistant"  # J.A.R.V.I.S.
    return HEAR_PROMPTS.get(language or "", "").format(name=spoken, words=LAB_WORDS)


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w ]+", " ", text.lower()).split())


def repeats_hint(text: str, hint: str) -> bool:
    """The transcript is (mostly) the hint itself: the transcriber heard no words. The first
    sentence counts alone; the list of lab words only in a long piece, so a question that is one
    of those words ("The System Map.") stays a question."""
    t, h, lead = _plain(text), _plain(hint), _plain(hint.split(". ")[0])
    if not (t and h):
        return False
    return (
        t == h
        or (len(t) > 12 and t in lead)
        or (len(lead) > 12 and lead in t)
        or (len(t) > 40 and t in h)
    )


def _who(setup: VoiceSetup) -> str:
    return setup.where or setup.name


def _http_error(setup: VoiceSetup, status: int, body: str) -> VoiceError:
    who = _who(setup)
    if status in (401, 403):
        return VoiceError(f"{who} refused the API key ({setup.key_env}), so voice is off.")
    if status == 429:
        return OverLimit(
            f"{who} says we're sending too much voice (the free key has a limit per minute and "
            "per day). The answer is on the screen.",
            _retry_s(body),
        )
    if status in (500, 502, 503, 504):
        return ModelTrouble(f"{who}'s voice is busy or having trouble right now (HTTP {status}).")
    if status == 404:
        return VoiceError(f"{who} doesn't know the voice model (models.yaml → voices).")
    log.warning("%s voice: HTTP %s: %s", setup.name, status, body[:500])
    return VoiceError(f"{who}'s voice answered with an error (HTTP {status}).")


def _unreachable(setup: VoiceSetup) -> VoiceError:
    where = "is the local voice server running?" if setup.local else "is there internet?"
    return VoiceError(f"I can't reach {_who(setup)} for the voice ({where}).")


# ---------- hearing ----------

Words = Callable[[str], None]


class Hearing:
    """One utterance. `text` is everything heard so far."""

    def __init__(self, session: aiohttp.ClientSession, setup: VoiceSetup, on_words: Words):
        self.session, self.setup, self.on_words = session, setup, on_words
        self.on_pause: Callable[[], None] | None = None  # the service heard a pause after words
        self.audio_bytes = 0  # for the spend log: how much was heard
        self.started_at: float | None = None  # when start() finished (connected)
        # what to expect ("en"; None = any): OpenAI's transcription takes it. Gemini's live
        # transcriber has no such setting (an instruction made no difference, 2026-11-18)
        self.language: str | None = None
        self.assistant_name = ""  # the active persona's name, for the transcriber's hint
        # the microphone's level (quick job 453): the loudest and quietest 0.1 s piece, as RMS
        self.loudest: float | None = None
        self.quietest: float | None = None
        self._piece = bytearray()  # the start of the next 0.1 s piece

    @property
    def seconds(self) -> float:
        return self.audio_bytes / (2 * RATE)

    async def start(self) -> None:
        """Get ready (connect). Audio fed before it's ready is kept and sent after."""
        self.started_at = time.monotonic()

    def alive(self) -> bool:
        """Still connected (a warm one may have been closed by the service meanwhile)."""
        return True

    @property
    def in_speech(self) -> bool:
        """The service hears someone talking right now."""
        return False

    def feed(self, pcm: bytes) -> None:
        self.audio_bytes += len(pcm)
        self._piece += pcm
        step = RATE // 10 * 2
        whole = len(self._piece) // step * step
        if whole:
            for level in piece_levels(bytes(self._piece[:whole])):
                self.loudest = level if self.loudest is None else max(self.loudest, level)
                self.quietest = level if self.quietest is None else min(self.quietest, level)
            del self._piece[:whole]

    def level_words(self) -> str:
        """The microphone's level for the log: "loudest -18 dBFS, quietest -52 dBFS" ("" = no
        whole 0.1 s of audio yet). Clear speech near a microphone is about -30 dBFS or louder."""
        if self.loudest is None or self.quietest is None:
            return ""
        return f"loudest {dbfs(self.loudest)} dBFS, quietest {dbfs(self.quietest)} dBFS"

    async def finish(self) -> str:
        """The person is done: the words (may be empty: nothing was said)."""
        raise NotImplementedError

    async def close(self) -> None:
        """Stop without waiting for the words (cancel)."""


class GeminiHearing(Hearing):
    """Gemini's Live API with a transcription model: the words come while the audio streams in.
    Each pause ends a segment with its final text; the next segment's words start fresh."""

    def __init__(self, session, setup, on_words):
        super().__init__(session, setup, on_words)
        self._queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._tasks: list[asyncio.Task] = []
        self._finals: list[str] = []
        self._interim = ""
        self._speech = False  # the service noticed speech
        self._in_activity = False
        self._changed = asyncio.Event()
        self._failed: VoiceError | None = None

    @property
    def text(self) -> str:
        return " ".join(t for t in (*self._finals, self._interim) if t).strip()

    def _url(self) -> str:
        u = urlparse(self.setup.base_url)
        scheme = "wss" if u.scheme == "https" else "ws"
        return f"{scheme}://{u.netloc}{GEMINI_LIVE_PATH}"

    async def start(self) -> None:
        try:
            self._ws = await self.session.ws_connect(
                self._url(),
                headers={"x-goog-api-key": self.setup.key or ""},
                timeout=aiohttp.ClientWSTimeout(ws_close=5),
                heartbeat=20,
            )
            await self._ws.send_json({"setup": {"model": f"models/{self.setup.hear}"}})
            msg = await asyncio.wait_for(self._ws.receive(), CONNECT_TIMEOUT_S)
        except (aiohttp.ClientError, TimeoutError, OSError) as e:
            log.warning("%s hearing: %s", self.setup.name, e)
            await self.close()
            raise _unreachable(self.setup) from None
        if "setupComplete" not in _json(msg):
            await self.close()
            raise self._closed(msg)
        self.started_at = time.monotonic()
        self._tasks = [asyncio.create_task(self._send()), asyncio.create_task(self._receive())]

    def _closed(self, msg) -> VoiceError:
        reason = (getattr(msg, "extra", None) or "") if msg is not None else ""
        log.warning("%s hearing closed: %s %s", self.setup.name, getattr(msg, "data", ""), reason)
        low = str(reason).lower()
        if "quota" in low or "exceed" in low or "rate" in low:
            return _http_error(self.setup, 429, str(reason))
        if "key" in low or "permission" in low or "auth" in low:
            return _http_error(self.setup, 401, str(reason))
        if "model" in low and "not found" in low:
            return _http_error(self.setup, 404, str(reason))
        return VoiceError(f"{_who(self.setup)} stopped listening ({reason or 'no reason given'}).")

    def alive(self) -> bool:
        return self._ws is not None and not self._ws.closed and self._failed is None

    @property
    def in_speech(self) -> bool:
        return self._in_activity or bool(self._interim)

    def feed(self, pcm: bytes) -> None:
        super().feed(pcm)
        self._queue.put_nowait(pcm)

    def _paused(self) -> None:
        if self.on_pause and self._finals and not self.in_speech:
            self.on_pause()

    async def _send(self) -> None:
        assert self._ws is not None
        try:
            while (pcm := await self._queue.get()) is not None:
                data = base64.b64encode(pcm).decode()
                audio = {"data": data, "mimeType": f"audio/pcm;rate={RATE}"}
                await self._ws.send_json({"realtimeInput": {"audio": audio}})
            await self._ws.send_json({"realtimeInput": {"audioStreamEnd": True}})
        except (aiohttp.ClientError, ConnectionResetError, RuntimeError) as e:
            log.info("%s hearing: send stopped (%s)", self.setup.name, e)

    async def _receive(self) -> None:
        assert self._ws is not None
        async for msg in self._ws:
            if msg.type not in (aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY):
                break
            data = _json(msg)
            content = data.get("serverContent") or {}
            activity = (data.get("voiceActivity") or {}).get("type")
            if activity == "ACTIVITY_START":
                self._speech = self._in_activity = True
            elif activity == "ACTIVITY_END":
                self._in_activity = False
                self._paused()
            if "interimInputTranscription" in content:
                self._interim = (content["interimInputTranscription"].get("text") or "").strip()
                self.on_words(self.text)
            if "inputTranscription" in content:
                final = (content["inputTranscription"].get("text") or "").strip()
                if final:
                    self._finals.append(final)
                    self._speech = True
                self._interim = ""
                self.on_words(self.text)
                if final:
                    self._paused()
            self._changed.set()
        if self._ws.close_code not in (None, 1000):
            self._failed = self._closed(
                aiohttp.WSMessage(aiohttp.WSMsgType.CLOSE, self._ws.close_code, None)
            )
        self._changed.set()

    def _settled(self, ended_at: float) -> bool:
        if self._failed or self._ws is None or self._ws.closed:
            return True
        if self._in_activity or self._interim:
            return False  # words still on their way
        return self._speech or time.monotonic() - ended_at > NO_SPEECH_WAIT_S

    async def finish(self) -> str:
        self._queue.put_nowait(None)
        ended = time.monotonic()
        while time.monotonic() - ended < FINISH_TIMEOUT_S and not self._settled(ended):
            self._changed.clear()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._changed.wait(), 0.1)
        text = self.text
        await self.close()
        if self._failed and not text:
            raise self._failed
        return text

    async def close(self) -> None:
        for t in self._tasks:
            t.cancel()
        # let the cancelled reader leave the socket first: closing while it still waits in
        # receive() can hang until the server goes away
        await asyncio.gather(*self._tasks, return_exceptions=True)
        if self._ws is not None and not self._ws.closed:
            with contextlib.suppress(asyncio.TimeoutError, aiohttp.ClientError, OSError):
                await asyncio.wait_for(self._ws.close(), 3)


class RecordedHearing(Hearing):
    """OpenAI-style /audio/transcriptions: the whole recording after the release."""

    def __init__(self, session, setup, on_words):
        super().__init__(session, setup, on_words)
        self._pcm = bytearray()

    def feed(self, pcm: bytes) -> None:
        super().feed(pcm)
        self._pcm += pcm

    async def finish(self) -> str:
        if not has_speech(bytes(self._pcm)):
            log.info(
                "%s hearing: no speech in %.1f s of audio: not sent", self.setup.name, self.seconds
            )
            return ""
        form = aiohttp.FormData()
        form.add_field("model", self.setup.hear)
        hint = hear_prompt(self.language, self.assistant_name)
        if self.language:
            form.add_field("language", self.language)
            # the code alone let "test" come back in Cyrillic a few times (lab check 9.14): the
            # prompt says it again, in the language itself
            if hint:
                form.add_field("prompt", hint)
        form.add_field(
            "file", wav_bytes(bytes(self._pcm)), filename="speech.wav", content_type="audio/wav"
        )
        try:
            async with self.session.post(
                f"{self.setup.base_url}/audio/transcriptions",
                data=form,
                headers={"Authorization": f"Bearer {self.setup.key}"} if self.setup.key else {},
                timeout=aiohttp.ClientTimeout(sock_connect=CONNECT_TIMEOUT_S, total=30),
            ) as resp:
                if resp.status != 200:
                    raise _http_error(self.setup, resp.status, await resp.text())
                text = str((await resp.json()).get("text") or "").strip()
        except (aiohttp.ClientError, TimeoutError):
            raise _unreachable(self.setup) from None
        if hint and repeats_hint(text, hint):
            log.info("%s hearing: the transcript was its own hint: no words", self.setup.name)
            text = ""
        self.on_words(text)
        return text


def hearing_for(
    session: aiohttp.ClientSession, setup: VoiceSetup, on_words: Words, language: str | None = None
) -> Hearing:
    if setup.service == "local":
        raise VoiceError("The local voice only speaks. Choose a voice setup that hears too.")
    cls = GeminiHearing if setup.service == "gemini" else RecordedHearing
    h = cls(session, setup, on_words)
    h.language = language
    return h


def _json(msg) -> dict:
    try:
        if msg.type == aiohttp.WSMsgType.TEXT:
            return json.loads(msg.data)
        if msg.type == aiohttp.WSMsgType.BINARY:
            return json.loads(msg.data.decode())
    except (ValueError, UnicodeDecodeError):
        pass
    return {}


# ---------- speaking ----------


def _pcm_rate(mime: str) -> int | None:
    """`audio/L16;codec=pcm;rate=24000` → 24000 (raw samples to wrap); a WAV → None."""
    if "wav" in mime:
        return None
    for part in mime.split(";"):
        if part.strip().startswith("rate="):
            return int(part.split("=", 1)[1])
    return 24_000


class Speech:
    """Speaks the texts of one answer. `pieces()` gives the sound of a text; `close()` at the end.

    The setup's voices (`speak_order:` in models.yaml) take turns: when one can't speak (no model
    files, a limit, an error, a refused model, no internet), the next one goes on, and it keeps the
    rest of the answer: another voice sounds like another person (quick job 47).
    `say_as`: how a text sounds (`speakable`); the pieces come back with the text as it is written.
    `resting`: model → time.monotonic() when it may be used again (over its limit), kept by the
    caller across answers. `used`: the model of each spoken piece."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        setup: VoiceSetup,
        resting: dict[str, float],
        say_as: Callable[[str], str] = lambda text: text,
    ):
        self.session, self.resting, self.say_as = session, resting, say_as
        self.left = list(setup.speaks)  # the voices that didn't fail, the one that speaks first
        self.used: list[str] = []
        self._paid: dict[str, float] = {}  # setup name → seconds of speech from an HTTP service
        self._setups = {s.name: s for s in setup.speaks}
        self._several = len(self.left) > 1
        self._readers: dict[str, Reader] = {}  # setup name → GPT-Live's session

    def bill(self) -> list[tuple[VoiceSetup, float]]:
        """The seconds that each service charges for, so far. A local voice costs nothing."""
        paid = dict(self._paid)
        for name, reader in self._readers.items():
            paid[name] = paid.get(name, 0.0) + reader.paid_s
        return [(self._setups[name], seconds) for name, seconds in paid.items() if seconds > 0]

    async def pieces(self, text: str) -> AsyncIterator[tuple[str, bytes]]:
        """`text` as (a part of it, its sound as a WAV), in order: one piece, or more when the
        service speaks while the page plays. Raises VoiceError when no voice can speak."""
        last: VoiceError | None = None
        while self.left:
            voice = self.left[0]
            try:
                async for part, wav in self._from(voice, text):
                    text = text[len(part) :]
                    yield part, wav
                return
            except VoiceError as e:
                last = e
                if self._several:
                    log.warning("%s voice (%s) can't speak: %s", voice.name, voice.speak, e)
                    self.left.pop(0)
            if not self._several:
                break
            if not text.strip():
                return  # it failed after the last word
        if self._several or last is None:
            raise VoiceError(f"No voice can speak now. {last or ''}".strip()) from None
        raise last

    async def _from(self, voice: VoiceSetup, text: str) -> AsyncIterator[tuple[str, bytes]]:
        from lab_os.ai.gpt_live_voice import HZ, Reader, is_gpt_live

        spoken = self.say_as(text)
        if not is_gpt_live(voice):
            prefer = self.used[-1] if self.used else None
            wav = await _speak_models(self.session, voice, spoken, self.resting, prefer, self.used)
            if voice.service != "local":
                self._paid[voice.name] = self._paid.get(voice.name, 0.0) + wav_seconds(wav)
            yield text, wav
            return
        if (left := self.resting.get(voice.speak, 0) - time.monotonic()) > 0:
            raise OverLimit(f"{_who(voice)} is over its limit for the voice now.", left)
        reader = self._readers.setdefault(voice.name, Reader(self.session, voice))
        done = 0
        try:
            async for part, pcm in reader.read(spoken, text):
                end = _word_end(text, max(done, round(part * len(text))))
                self.used.append(voice.speak)
                yield text[done:end], wav_bytes(pcm, HZ)
                done = end
        except OverLimit as e:
            self.resting[voice.speak] = time.monotonic() + e.retry_s
            raise

    async def close(self) -> None:
        for reader in self._readers.values():
            await reader.close()


def _word_end(text: str, at: int) -> int:
    """The end of the word at `at`."""
    space = text.find(" ", at)
    return len(text) if space < 0 else space


def join_wavs(wavs: list[bytes]) -> bytes:
    """One WAV of several (16-bit mono, the same rate: GPT-Live's and Gemini's are 24 kHz)."""
    if len(wavs) == 1:
        return wavs[0]
    pcm, rate = b"", RATE
    for data in wavs:
        with wave.open(io.BytesIO(data)) as w:
            rate = w.getframerate()
            pcm += w.readframes(w.getnframes())
    return wav_bytes(pcm, rate)


async def speak_any(
    session: aiohttp.ClientSession,
    setup: VoiceSetup,
    text: str,
    resting: dict[str, float],
    prefer: str | None = None,
    used: list[str] | None = None,
    say_as: Callable[[str], str] = lambda text: text,
    bill: list[tuple[VoiceSetup, float]] | None = None,
) -> bytes:
    """One text as one WAV, by the first of the setup's voices that can (`Speech`). `prefer`: the
    model to try first. `used` gets the models that spoke, `bill` what the services charge for."""
    speech = Speech(session, setup, resting, say_as)
    if prefer:
        speech.used.append(prefer)
        speech.left.sort(key=lambda s: prefer not in s.speak_models)
    try:
        wavs = [wav async for _, wav in speech.pieces(text)]
    finally:
        if bill is not None:
            bill += speech.bill()
        if used is not None:
            used += speech.used[1 if prefer else 0 :]
        await speech.close()
    return join_wavs(wavs)


async def _speak_models(
    session: aiohttp.ClientSession,
    setup: VoiceSetup,
    text: str,
    resting: dict[str, float],
    prefer: str | None,
    used: list[str] | None,
) -> bytes:
    last: VoiceError | None = None
    models = list(setup.speak_models)
    if prefer in models:
        models.remove(prefer)
        models.insert(0, prefer)
    for model in models:
        if resting.get(model, 0) > time.monotonic():
            continue
        try:
            wav = await speak(session, dataclasses.replace(setup, speak=model), text)
            if used is not None:
                used.append(model)
            return wav
        except OverLimit as e:
            log.info("%s voice: %s is over its limit for %.0f s", setup.name, model, e.retry_s)
            resting[model] = time.monotonic() + e.retry_s
            last = e
        except ModelTrouble as e:
            log.info("%s voice: %s: %s", setup.name, model, e)
            last = e
    raise last or _http_error(setup, 429, "")


async def speak(session: aiohttp.ClientSession | None, setup: VoiceSetup, text: str) -> bytes:
    """`text` spoken, as a WAV file (with the setup's first TTS model). A `local` setup speaks
    on this computer (in a thread) and needs no session."""
    if setup.service == "local":
        try:
            wav = await asyncio.to_thread(
                local_voice.speak, setup.speak, setup.speaker, text, setup.speed
            )
        except local_voice.LocalVoiceError as e:
            raise VoiceError(str(e)) from None
        return pad_wav(wav)
    timeout = aiohttp.ClientTimeout(sock_connect=CONNECT_TIMEOUT_S, total=SPEAK_TIMEOUT_S)
    try:
        if setup.service == "gemini":
            body = {
                "contents": [{"parts": [{"text": text}]}],
                "generationConfig": {"responseModalities": ["AUDIO"]},
            }
            if setup.speaker:
                body["generationConfig"]["speechConfig"] = {
                    "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": setup.speaker}}
                }
            async with session.post(
                f"{setup.base_url}/models/{setup.speak}:generateContent",
                json=body,
                headers={"x-goog-api-key": setup.key or ""},
                timeout=timeout,
            ) as resp:
                if resp.status != 200:
                    raise _http_error(setup, resp.status, await resp.text())
                data = await resp.json()
            try:
                inline = data["candidates"][0]["content"]["parts"][0]["inlineData"]
            except (KeyError, IndexError, TypeError):
                raise VoiceError(f"{_who(setup)} sent no audio for that.") from None
            audio = base64.b64decode(inline["data"])
            rate = _pcm_rate(str(inline.get("mimeType", "")))
            return pad_wav(wav_bytes(audio, rate) if rate else audio)
        body = {"model": setup.speak, "input": text, "response_format": "wav"}
        if setup.speaker:
            body["voice"] = setup.speaker
        if setup.style:
            body["instructions"] = setup.style  # accent, mood (gpt-4o-mini-tts and newer)
        if setup.speed:
            body["speed"] = setup.speed
        async with session.post(
            f"{setup.base_url}/audio/speech",
            json=body,
            headers={"Authorization": f"Bearer {setup.key}"} if setup.key else {},
            timeout=timeout,
        ) as resp:
            if resp.status != 200:
                raise _http_error(setup, resp.status, await resp.text())
            return pad_wav(_rewrap(await resp.read()))
    except VoiceError:
        raise
    except TimeoutError:
        raise ModelTrouble(f"{_who(setup)}'s voice didn't answer in time.") from None
    except aiohttp.ClientError:
        raise _unreachable(setup) from None
