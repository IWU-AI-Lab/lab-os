"""The conversation's endpoints (/api/greeting, /api/personas, /api/chat, /ws/voice): the hub's
assistant, typed and spoken.
"""

import asyncio
import contextlib
import json
import logging

from aiohttp import web

from lab_os import config
from lab_os.ai.chat import Conversation
from lab_os.ai.languages import LANGUAGES, clean_language
from lab_os.ai.speech import VoiceError
from lab_os.ai.voices import NoVoice
from lab_os.asker import asked_by
from lab_os.hub.app_state import BRAIN, Brain
from lab_os.hub.greeting import greeting
from lab_os.hub.hub_devices import HUB_DEVICES, DeviceError, clean_name
from lab_os.hub.voice import preview_text, voice_ws
from lab_os.personas import load_persona, persona_ids, with_place_choices
from lab_os.teleop.server import asker_of, is_local, screen_may_drive

log = logging.getLogger(__name__)


MAX_QUESTION_CHARS = 2000


def _opening(chat: Conversation) -> str:
    """The greeting the conversation started with (the start press), for the spoken greeting."""
    first = chat.messages[0] if chat.messages else None
    return first["content"] if first and first["role"] == "assistant" else ""


def _greeting(brain: Brain) -> dict:
    line = brain.persona().lines.get("greeting", "")
    return greeting(line, brain.focus_file, brain.repo, list(brain.place.calendar))


async def api_greeting(request: web.Request) -> web.Response:
    return web.json_response(await asyncio.to_thread(_greeting, request.app[BRAIN]))


def _personas(brain: Brain) -> dict:
    out = []
    for pid in persona_ids():
        try:
            p = load_persona(pid)
        except config.ConfigError as e:
            log.warning("personas: %s", e)
            continue
        out.append(p.public() | {"greeting": preview_text(p)})
    return {"active": brain.persona().id, "personas": out}


async def api_personas(request: web.Request) -> web.Response:
    return web.json_response(await asyncio.to_thread(_personas, request.app[BRAIN]))


async def api_persona_preview(request: web.Request) -> web.Response:
    """The persona's greeting in its own voice (quick job 151). 503 + a sentence when there's no
    voice for it now."""
    pid = request.match_info["id"]
    if pid not in persona_ids():
        raise web.HTTPNotFound(text=f"There's no persona called {pid!r}.")
    try:
        persona = await asyncio.to_thread(lambda: with_place_choices(load_persona(pid)))
        text, wav = await request.app[BRAIN].voice.preview(persona)
    except (NoVoice, VoiceError, config.ConfigError) as e:
        detail = getattr(e, "detail", str(e))  # the key names and the file (quick job 153)
        return web.json_response({"ok": False, "message": str(e), "detail": detail}, status=503)
    return web.Response(body=wav, content_type="audio/wav", headers={"Cache-Control": "no-store"})


async def api_chat_start(request: web.Request) -> web.Response:
    """The start press: a fresh conversation whose first message is the greeting. When another
    screen has shown the hub for a while (a reloaded page, a screen started later), the press joins
    that start instead (issue #443): the same conversation, `joined` true, no spoken greeting."""
    brain = request.app[BRAIN]
    hello = await asyncio.to_thread(_greeting, brain)
    if request.app[HUB_DEVICES].running():
        log.info("chat: a start press joined the start that runs (no new greeting)")
        return web.json_response(hello | {"joined": True, "previous": None})
    brain.chat.clear(opening=hello["text"])
    return web.json_response(hello | {"joined": False, "previous": brain.chat.previous()})


async def api_chat_get(request: web.Request) -> web.Response:
    chat = request.app[BRAIN].chat
    return web.json_response(
        {"messages": chat.messages, "status": chat.status(), "previous": chat.previous()}
    )


async def api_chat_post(request: web.Request) -> web.StreamResponse:
    """One turn, streamed as JSON lines: state / text / open / done / error events. `pages`: what
    the asking page can show ({id: title}), for the assistant's open_page tool."""
    try:
        body = await request.json()
        text = str(body.get("text", ""))[:MAX_QUESTION_CHARS]
        pages = body.get("pages")
        answer_in = clean_language((body.get("lang") or {}).get("answer"))
        device = str(body.get("device") or "")
    except (ValueError, AttributeError):
        raise web.HTTPBadRequest(text='send {"text": "..."}') from None
    try:
        device = clean_name(device) if device else ""
    except DeviceError:
        device = ""
    resp = web.StreamResponse(headers={"Content-Type": "application/x-ndjson"})
    await resp.prepare(request)
    chat = request.app[BRAIN].chat
    log.info(  # quick job 46: the language setting with each question (not the words)
        "chat: typed question on %s: answers %s",
        device or "a screen",
        LANGUAGES.get(answer_in or "", "any language"),
    )
    # the page may stop the answer (the Phone Remote's stop button, issue #543): it closes the
    # request, the next write fails, and the turn ends here
    asking = contextlib.aclosing(
        chat.ask(
            text,
            pages,
            answer_in,
            local=is_local(request),
            device=device,
            may_drive=lambda robot="": screen_may_drive(request, robot),
            address=request.remote or "",
        )
    )
    with asked_by(asker_of(request)):  # its moves end if the screen loses May drive (issue #653)
        async with asking as events:
            try:
                async for event in events:
                    await resp.write((json.dumps(event) + "\n").encode())
            except ConnectionResetError:
                log.info("chat: %s stopped the answer", device or "a screen")
                return resp
    await resp.write_eof()
    return resp


async def api_chat_clear(request: web.Request) -> web.Response:
    """Back to the start screen: the conversation is put aside, but only when no other screen
    shows the hub (issue #498; before, Back on one screen put it aside for the whole room)."""
    try:
        body = await request.json() if request.can_read_body else {}
        window = str(body.get("window") or "") if isinstance(body, dict) else ""
    except ValueError:
        window = ""
    if request.app[HUB_DEVICES].on_hub(besides=window):
        log.info("chat: back to the start screen; another screen shows the hub: the chat stays")
        return web.json_response({"ok": True, "kept": True})
    request.app[BRAIN].chat.clear()
    return web.json_response({"ok": True, "kept": False})


async def api_chat_restore(request: web.Request) -> web.Response:
    chat = request.app[BRAIN].chat
    ok = chat.restore()
    return web.json_response({"ok": ok, "messages": chat.messages, "previous": chat.previous()})


async def api_voice_ws(request: web.Request) -> web.WebSocketResponse:
    return await voice_ws(request, request.app[BRAIN].voice)


async def api_voice_timings(request: web.Request) -> web.Response:
    return web.json_response({"timings": list(request.app[BRAIN].voice.timings)})


def add_routes(app: web.Application) -> None:
    app.router.add_get("/api/greeting", api_greeting)
    app.router.add_get("/api/personas", api_personas)
    app.router.add_get("/api/personas/{id}/preview", api_persona_preview)
    app.router.add_post("/api/chat/start", api_chat_start)
    app.router.add_get("/api/chat", api_chat_get)
    app.router.add_post("/api/chat", api_chat_post)
    app.router.add_post("/api/chat/clear", api_chat_clear)
    app.router.add_post("/api/chat/restore", api_chat_restore)
    app.router.add_get("/ws/voice", api_voice_ws)
    app.router.add_get("/api/voice/timings", api_voice_timings)
