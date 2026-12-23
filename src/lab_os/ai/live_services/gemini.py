"""Google's Gemini Live (issue #756), its Live API: one WebSocket (`BidiGenerateContent`) from the
brain. The page's microphone and pictures go in, the voice comes out, all through the brain.

https://ai.google.dev/gemini-api/docs/live-api (checked 2026-12-23)
"""

import asyncio
import base64
import contextlib
import json
import logging
from collections.abc import AsyncIterator
from urllib.parse import urlparse

import aiohttp

from lab_os.ai.live import HEARS_HZ, RELAY, Brief, LiveError, LiveEvent, LiveService, http_problem

log = logging.getLogger(__name__)

PATH = "/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
START_S = 15.0


def declarations(tools: list[dict]) -> list[dict]:
    """The OpenAI-style tools as Gemini's; each runs while the model goes on talking."""
    return [
        {
            "name": t["function"]["name"],
            "description": t["function"].get("description", ""),
            "parametersJsonSchema": t["function"].get("parameters") or {"type": "object"},
            "behavior": "NON_BLOCKING",
        }
        for t in tools
    ]


def why_closed(service: "Service", code, reason: str) -> LiveError:
    """The sentence for a closed socket: Google gives the reason in the close message."""
    low = reason.lower()
    log.warning("live: %s closed: %s %s", service.setup.name, code, reason)
    if "quota" in low or "exceed" in low or "exhausted" in low:
        return http_problem(service.setup, 429)
    if "api key" in low or "permission" in low:
        return http_problem(service.setup, 401)
    if "not found" in low:
        return http_problem(service.setup, 404)
    return LiveError(f"{service.setup.title} ended the live session.")


class Service(LiveService):
    transport = RELAY

    def __init__(self, setup, session):
        super().__init__(setup, session)
        self._ws: aiohttp.ClientWebSocketResponse | None = None

    def _url(self) -> str:
        u = urlparse(self.setup.base_url)
        return f"{'wss' if u.scheme == 'https' else 'ws'}://{u.netloc}{PATH}"

    def _setup(self, brief: Brief) -> dict:
        speech = {"languageCode": "en-GB"}
        if self.setup.voice:
            speech["voiceConfig"] = {"prebuiltVoiceConfig": {"voiceName": self.setup.voice}}
        return {
            "model": f"models/{self.setup.model}",
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": speech},
            "systemInstruction": {"parts": [{"text": brief.instructions}]},
            "tools": [{"functionDeclarations": declarations(brief.tools)}],
            "inputAudioTranscription": {},
            "outputAudioTranscription": {},
            # without it, a session with pictures ends after 2 minutes
            "contextWindowCompression": {"slidingWindow": {}},
        }

    async def open(self, brief: Brief, offer: str = "") -> str:
        try:
            self._ws = await self.session.ws_connect(
                self._url(),
                headers={"x-goog-api-key": self.setup.key or ""},
                timeout=aiohttp.ClientWSTimeout(ws_close=5),
                heartbeat=20,
                max_msg_size=0,
            )
            await self._ws.send_json({"setup": self._setup(brief)})
            msg = await asyncio.wait_for(self._ws.receive(), START_S)
        except aiohttp.WSServerHandshakeError as e:
            raise http_problem(self.setup, e.status) from None
        except (aiohttp.ClientError, TimeoutError, OSError) as e:
            log.warning("live: %s: %r", self.setup.name, e)
            await self.close()
            raise LiveError(f"{self.setup.title} did not answer. Try again.") from None
        if "setupComplete" not in self._read(msg):
            code, reason = getattr(msg, "data", ""), str(getattr(msg, "extra", "") or "")
            await self.close()
            raise why_closed(self, code, reason)
        self.started()
        return ""

    @staticmethod
    def _read(msg: aiohttp.WSMessage) -> dict:
        if msg.type not in (aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY):
            return {}
        try:
            data = json.loads(msg.data)
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    async def events(self) -> AsyncIterator[LiveEvent]:
        ws = self._ws
        async for msg in ws:
            data = self._read(msg)
            for event in self._events_of(data):
                yield event
            if "goAway" in data:  # about an hour: Google closes the connection
                yield LiveEvent("ended", text=f"{self.setup.title} ends a session after one hour.")
                return
        if self._closed_at is None:  # not our own close
            why = why_closed(self, ws.close_code, str(getattr(ws, "_close_reason", "") or ""))
            yield LiveEvent("ended", text=str(why))

    def _events_of(self, data: dict) -> list[LiveEvent]:
        out = []
        content = data.get("serverContent") or {}
        if content.get("interrupted"):
            out.append(LiveEvent("interrupted"))
        for part in (content.get("modelTurn") or {}).get("parts") or []:
            blob = part.get("inlineData") or {}
            if str(blob.get("mimeType", "")).startswith("audio/pcm"):
                out.append(LiveEvent("audio", pcm=base64.b64decode(blob.get("data") or "")))
        for key, kind in (("inputTranscription", "heard"), ("outputTranscription", "said")):
            text = (content.get(key) or {}).get("text")
            if text:
                out.append(LiveEvent(kind, text=text))
        for call in (data.get("toolCall") or {}).get("functionCalls") or []:
            args = json.dumps(call.get("args") or {})
            out.append(LiveEvent("call", id=call["id"], name=call["name"], arguments=args))
        if data.get("toolCallCancellation"):
            ids = tuple(data["toolCallCancellation"].get("ids") or ())
            out.append(LiveEvent("cancel", ids=ids))
        if content.get("turnComplete"):
            out.append(LiveEvent("turn_done"))
        return out

    async def _send(self, message: dict) -> None:
        if self._ws is None or self._ws.closed:
            return
        with contextlib.suppress(ConnectionError, aiohttp.ClientError):
            await self._ws.send_json(message)  # closed meanwhile: events() says so

    async def _input(self, kind: str, data: bytes, mime: str) -> None:
        blob = {"data": base64.b64encode(data).decode(), "mimeType": mime}
        await self._send({"realtimeInput": {kind: blob}})

    async def audio(self, pcm: bytes) -> None:
        await self._input("audio", pcm, f"audio/pcm;rate={HEARS_HZ}")

    async def picture(self, jpeg: bytes) -> None:
        await self._input("video", jpeg, "image/jpeg")

    async def tell(self, text: str) -> None:
        turn = {"role": "user", "parts": [{"text": f"(Note from lab-os, do not answer: {text})"}]}
        await self._send({"clientContent": {"turns": [turn], "turnComplete": False}})

    async def result(self, call_id, name, text, images=(), dropped=False) -> None:
        for im in images:  # before the result, so that the model has it when it answers
            await self.picture(base64.b64decode(im["url"].split(",", 1)[1]))
        answer = {
            "id": call_id,
            "name": name,
            "response": {"result": text},
            "scheduling": "SILENT" if dropped else "WHEN_IDLE",
        }
        await self._send({"toolResponse": {"functionResponses": [answer]}})

    async def close(self) -> None:
        self.finished()
        if self._ws is not None and not self._ws.closed:
            await self._ws.close()
