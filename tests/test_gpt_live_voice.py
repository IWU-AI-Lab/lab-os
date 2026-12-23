"""Issue #675: GPT-Live reads the answer word for word (a fake service: no key, no cost)."""

import base64
import struct
from dataclasses import replace

import aiohttp
import pytest
from aiohttp import web

from lab_os.ai import gpt_live_voice
from lab_os.ai.gpt_live_voice import MIN_PAID_S, Reader, strays
from lab_os.ai.speech import ModelTrouble, Speech, wav_seconds
from lab_os.ai.voices import VoiceSetup

LOUD = struct.pack("<2400h", *([5000, -5000] * 1200))  # 0.1 s
STILL = bytes(4800)


def gpt_live(seen: list, says=lambda text: text):
    async def live(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        async for msg in ws:
            data = msg.json()
            seen.append(data)
            if data["type"] == "session.start":
                await ws.send_json({"type": "session.started"})
            elif data["type"] == "session.instructions.append":
                text = data["content"].split("<say>")[1].split("</say>")[0]
                for word in says(text).split():
                    await ws.send_json(
                        {"type": "session.output_transcript.delta", "delta": f" {word}"}
                    )
                    for pcm in (LOUD, LOUD, LOUD, STILL):
                        delta = base64.b64encode(pcm).decode()
                        await ws.send_json({"type": "session.output_audio.delta", "delta": delta})
                for _ in range(25):
                    delta = base64.b64encode(STILL).decode()
                    await ws.send_json({"type": "session.output_audio.delta", "delta": delta})
        return ws

    app = web.Application()
    app.router.add_get("/v1/live/sessions", live)
    return app


def setup_for(server) -> VoiceSetup:
    return VoiceSetup(
        name="main",
        service="openai",
        base_url=str(server.make_url("/v1")),
        hear="h",
        speak="gpt-live-1.2",
        speaker="vesper",
        price_spoken=0.05,
    )


async def test_it_reads_in_one_session_and_the_session_is_billed(aiohttp_server):
    seen = []
    server = await aiohttp_server(gpt_live(seen))
    texts = ["Good evening.", "The green arm is ready and its gripper is open now."]
    async with aiohttp.ClientSession() as session:
        speech = Speech(session, setup_for(server), {})
        for text in texts:
            pieces = [p async for p in speech.pieces(text)]
            assert "".join(part for part, _ in pieces) == text
            assert all(wav_seconds(wav) > 0 for _, wav in pieces)
        assert len(pieces) > 1  # a long text comes while it is spoken
        await speech.close()
    kinds = [d["type"] for d in seen]
    assert kinds.count("session.start") == 1 and kinds.count("session.instructions.append") == 2
    start = next(d for d in seen if d["type"] == "session.start")["session"]
    assert start["audio"]["output"]["voice"] == "vesper" and "tools" not in start
    mic = [d["audio"] for d in seen if d["type"] == "session.input_audio.append"]
    assert all(not any(base64.b64decode(a)) for a in mic)  # it hears only silence
    [(voice, seconds)] = speech.bill()
    assert seconds == pytest.approx(MIN_PAID_S) and voice.cost(0, 60) == pytest.approx(0.05)


async def test_when_it_answers_the_text_the_next_voice_reads_it(aiohttp_server, monkeypatch):
    from lab_os.ai import local_voice
    from lab_os.ai.speech import wav_bytes

    monkeypatch.setattr(local_voice, "speak", lambda *a, **k: wav_bytes(LOUD, 24_000))
    server = await aiohttp_server(gpt_live([], says=lambda t: "Sure, two plus two equals four!"))
    main = setup_for(server)
    local = VoiceSetup(name="local", service="local", base_url="", hear="", speak="kokoro")
    async with aiohttp.ClientSession() as session:
        speech = Speech(session, replace(main, order=(main, local)), {})
        parts = [part async for part, _ in speech.pieces("The Raspbot found a red cup nearby.")]
        await speech.close()
    assert "".join(parts) == "The Raspbot found a red cup nearby." and speech.used == ["kokoro"]


async def test_no_sound_in_time_is_trouble(aiohttp_server, monkeypatch):
    monkeypatch.setattr(gpt_live_voice, "FIRST_SOUND_S", 0.2)
    server = await aiohttp_server(gpt_live([], says=lambda t: ""))
    async with aiohttp.ClientSession() as session:
        reader = Reader(session, setup_for(server))
        with pytest.raises(ModelTrouble):
            [p async for p in reader.read("Hello there.")]
        await reader.close()


def test_strays():
    texts = ("S O one-oh-one white is ready.", "so101-white is ready.")
    assert not strays("SO-101 white is ready.", texts)  # as it is written
    assert not strays("S O one oh one white", texts)
    assert strays("I can help you with that request.", texts)
    assert strays("SO-101 white is ready. Is there anything else that I can do?", texts)
