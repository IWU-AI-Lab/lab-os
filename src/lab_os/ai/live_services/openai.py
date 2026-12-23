"""OpenAI's GPT-Live (issue #756). The page and OpenAI send the sound and camera to each other over
WebRTC: GPT-Live takes video only that way. The brain makes the connection with its key (the page
gives an offer and gets the answer), and it holds a second connection to the same session, the
sideband: the words, the tool calls and the use come there. The page's own data channel may send
and read nothing.

GPT-Live hands the work with tools to a second model (`backend:` in models.yaml). That model's calls
come as function calls of OpenAI's Responses API.

https://developers.openai.com/api/docs/guides/live-delegation (checked 2026-12-23)
"""

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator

import aiohttp

from lab_os.ai.live import WEBRTC, Brief, LiveError, LiveEvent, LiveService, http_problem

log = logging.getLogger(__name__)

START_S = 20.0
CLOSE_S = 8.0  # wait this long for the session's last use
TELL_CHARS = 1500  # a note has at most 500 tokens
DELEGATE = """

Your backend has the tools. Delegate each request that needs a tool to it at once: a page, a window,
a screen, the project, a device, a robot's state or camera, a robot's stop, and a correction of such
a request. You see the person's camera yourself: answer questions about that view yourself.
A promise to do something does not start it: only the backend does it. Wait for its result before
you say that something is done."""
BACKEND = """

You are the backend of this call: another model speaks with the person and gives you the requests.
Call the tool at once. Do only the newest request: when the person corrected one, do the corrected
one only. Then give the result in one short sentence."""


class Service(LiveService):
    transport = WEBRTC

    def __init__(self, setup, session):
        super().__init__(setup, session)
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._id = ""
        self._reported = {"seconds": 0.0, "video_seconds": 0.0}
        self._final = False
        self._backend_usd = 0.0
        self._events: asyncio.Queue[LiveEvent | None] = asyncio.Queue()
        self._reader: asyncio.Task | None = None
        self._closed = asyncio.Event()
        self._waiting: dict[str, str] = {}  # call id → its delegation: no result yet
        self._answered: set[str] = set()  # delegations with a result that the backend needs
        self._running: set[str] = set()  # delegations whose response runs

    @property
    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.setup.key or ''}"}

    def _session(self, brief: Brief) -> dict:
        tools = [
            {
                "type": "function",
                "name": t["function"]["name"],
                "description": t["function"].get("description", ""),
                "parameters": t["function"].get("parameters") or {"type": "object"},
                "strict": False,
            }
            for t in brief.tools
        ]
        backend = self.setup.backend
        return {
            "model": self.setup.model,
            "instructions": brief.instructions + DELEGATE,
            "audio": {"output": {"voice": self.setup.voice or "marin"}},
            "client": {"data_channel": {"allowed_client_events": [], "allowed_server_events": []}},
            "delegation": {
                "type": "responses",
                "responses": {
                    "model": str(backend.get("model") or "gpt-6-luna"),
                    "instructions": brief.instructions + BACKEND,
                    "tools": tools,
                    "tool_choice": "auto",
                    **(backend.get("options") or {}),
                },
            },
        }

    async def open(self, brief: Brief, offer: str = "") -> str:
        body = {
            "session": self._session(brief),
            "transport": {"type": "webrtc", "sdp": offer},
        }
        url = f"{self.setup.base_url}/live/sessions"
        limit = aiohttp.ClientTimeout(total=START_S)
        try:
            async with self.session.post(
                url, json=body, headers=self._headers, timeout=limit
            ) as resp:
                if resp.status >= 400:
                    log.warning("live: %s: %s", resp.status, (await resp.text())[:500])
                    raise http_problem(self.setup, resp.status)
                made = await resp.json()
            self._id = made["session"]["id"]
            self.started()  # it counts from here, also when the sideband fails
            self._ws = await asyncio.wait_for(self._attach(), START_S)
        except (aiohttp.ClientError, TimeoutError, OSError, KeyError, ValueError) as e:
            log.warning("live: %s: %r", self.setup.name, e)
            await self.close()
            raise LiveError(f"{self.setup.title} did not answer. Try again.") from None
        self._reader = asyncio.create_task(self._read())
        return made["transport"]["sdp"]

    async def _attach(self) -> aiohttp.ClientWebSocketResponse:
        url = f"{self.setup.base_url}/live/sessions/{self._id}/attach".replace("http", "ws", 1)
        for wait in (0.2, 0.5, 1.0, None):
            try:
                return await self.session.ws_connect(
                    url,
                    headers=self._headers,
                    timeout=aiohttp.ClientWSTimeout(ws_close=5),
                    heartbeat=20,
                    max_msg_size=0,
                )
            except aiohttp.WSServerHandshakeError as e:
                if wait is None or e.status not in (404, 409, 503):
                    raise
            await asyncio.sleep(wait)
        raise LiveError(f"{self.setup.title} did not answer. Try again.")

    async def _read(self) -> None:
        """The sideband, until it closes: also during close(), for the last use."""
        why = f"{self.setup.title} ended the live session."
        try:
            async for msg in self._ws:
                if msg.type != aiohttp.WSMsgType.TEXT:
                    continue
                data = json.loads(msg.data)
                for event in await self._events_of(data):
                    self._events.put_nowait(event)
                if data.get("type") == "session.closed":
                    self._final = True
                    if data.get("reason") == "expired":
                        why = f"{self.setup.title}'s time limit for one session is over."
                    break
        except Exception as e:  # a broken message must not leave the page waiting
            log.warning("live: %s: %r", self.setup.name, e)
        finally:
            self._closed.set()
            self._events.put_nowait(LiveEvent("ended", text=why))
            self._events.put_nowait(None)

    async def events(self) -> AsyncIterator[LiveEvent]:
        while (event := await self._events.get()) is not None:
            yield event

    async def _events_of(self, data: dict) -> list[LiveEvent]:
        kind = data.get("type")
        if data.get("usage"):  # session.usage.updated, session.closed
            for key in self._reported:
                self._reported[key] = float(data["usage"].get(key) or self._reported[key])
        if kind == "session.input_transcript.delta":
            return [LiveEvent("heard", text=data.get("delta") or "")]
        if kind == "session.output_transcript.delta":
            return [LiveEvent("said", text=data.get("delta") or "")]
        if kind == "error":
            log.warning("live: %s: %s", self.setup.name, str(data.get("error"))[:500])
            return [LiveEvent("problem", text=str((data.get("error") or {}).get("message")))]
        if kind == "response.event":
            return await self._backend_event(data.get("delegation_id") or "", data["event"])
        return []

    async def _backend_event(self, delegation: str, event: dict) -> list[LiveEvent]:
        kind = event.get("type")
        if kind == "response.created":
            self._running.add(delegation)
        elif kind == "response.output_item.done":
            item = event.get("item") or {}
            if item.get("type") == "function_call":
                self._waiting[item["call_id"]] = delegation
                args = item.get("arguments") or "{}"
                return [LiveEvent("call", id=item["call_id"], name=item["name"], arguments=args)]
        elif kind in ("response.completed", "response.incomplete", "response.failed"):
            self._running.discard(delegation)
            self._count((event.get("response") or {}).get("usage") or {})
            await self._go_on(delegation)
        return []

    def _count(self, usage: dict) -> None:
        price = self.setup.backend.get("price_per_mtok") or {}
        cached = (usage.get("input_tokens_details") or {}).get("cached_tokens") or 0
        fresh = max(0, (usage.get("input_tokens") or 0) - cached)
        out = usage.get("output_tokens") or 0
        self._backend_usd += (
            fresh * float(price.get("input", 0))
            + cached * float(price.get("cached_input", price.get("input", 0)))
            + out * float(price.get("output", 0))
        ) / 1_000_000

    async def _go_on(self, delegation: str) -> None:
        """The backend continues when its response is over and each of its calls has a result."""
        if delegation in self._running or delegation in self._waiting.values():
            return
        if delegation in self._answered:
            self._answered.discard(delegation)
            await self._send({"type": "response.create"})

    async def _send(self, message: dict) -> None:
        if self._ws is None or self._ws.closed:
            return
        with contextlib.suppress(ConnectionError, aiohttp.ClientError):
            await self._ws.send_json(message)

    async def tell(self, text: str) -> None:
        await self._send(
            {
                "type": "session.instructions.append",
                "delegation_id": None,
                "content": f"{text[:TELL_CHARS]} Do not announce this.",
            }
        )

    async def result(self, call_id, name, text, images=(), dropped=False) -> None:
        delegation = self._waiting.pop(call_id, None)
        if delegation is None:
            return
        output: str | list = text
        if images:
            output = [{"type": "input_text", "text": text}]
            output += [{"type": "input_image", "image_url": im["url"]} for im in images]
        item = {"type": "function_call_output", "call_id": call_id, "output": output}
        await self._send({"type": "response.item.create", "item": item})
        self._answered.add(delegation)
        await self._go_on(delegation)

    async def close(self) -> None:
        if self._ws is not None and not self._ws.closed and not self._closed.is_set():
            await self._send({"type": "session.close"})
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._closed.wait(), CLOSE_S)
        self.finished()
        if self._ws is not None and not self._ws.closed:
            await self._ws.close()
        if self._reader:
            self._reader.cancel()

    # ---------- the use: OpenAI's own count; until it comes, the clock

    @property
    def seconds(self) -> float:
        own = self._reported["seconds"]
        return own if self._final else max(own, super().seconds)

    @property
    def video_seconds(self) -> float:
        own = self._reported["video_seconds"]
        return own if self._final else max(own, super().video_seconds)

    @property
    def cost_usd(self) -> float:
        return super().cost_usd + self._backend_usd
