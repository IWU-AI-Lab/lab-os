"""The live mode (issue #756): one open call with a live service. A fake service plays the model
(no internet, no keys); the page is a WebSocket client on /ws/live. The two adapters talk to fake
Google and OpenAI servers."""

import asyncio
import base64
import json
import shutil
import subprocess
from dataclasses import replace

import pytest
from aiohttp import ClientSession, WSMsgType, web
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from lab_os import REPO_ROOT
from lab_os.ai.assistant import Assistant
from lab_os.ai.chat import Conversation
from lab_os.ai.live import Brief, LiveError, LiveEvent, LiveService, LiveSetup, load_live
from lab_os.ai.live_services import gemini, openai
from lab_os.ai.spend import SpendLog
from lab_os.hub import live
from lab_os.hub.live import LIVE_MODE, REFUSED, LiveDesk
from lab_os.tools.mcp_server import MOVE, READ, STOP

ACT = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
JPEG = b"\xff\xd8\xff\xe0picture"
PAGES = {"hub": "the hub", "monitor-so101": "SO-101 Monitor", "command": "Command Center"}


class FakeService(LiveService):
    """The model: the test puts its events in `says`, and reads what it got."""

    made: list["FakeService"] = []

    def __init__(self, setup, session):
        super().__init__(setup, session)
        self.says: asyncio.Queue = asyncio.Queue()
        self.heard, self.pictures, self.told, self.results = [], [], [], []
        self.closed = False
        FakeService.made.append(self)

    async def open(self, brief, offer=""):
        self.brief = brief
        self.started()
        return "answer to " + offer if offer else ""

    async def events(self):
        while (event := await self.says.get()) is not None:
            yield event

    async def audio(self, pcm):
        self.heard.append(pcm)

    async def picture(self, jpeg):
        self.pictures.append(jpeg)

    async def tell(self, text):
        self.told.append(text)

    async def result(self, call_id, name, text, images=(), dropped=False):
        self.results.append((call_id, text, dropped))

    async def close(self):
        self.finished()
        self.closed = True

    def call(self, call_id, name, **args):
        self.says.put_nowait(LiveEvent("call", id=call_id, name=name, arguments=json.dumps(args)))

    def hears(self, text):
        self.says.put_nowait(LiveEvent("heard", text=text))


def make_server(ran: list) -> MCPServer:
    server = MCPServer("test")

    def add(name, annotations):
        async def run() -> str:
            ran.append(name)
            return f"{name} ran"

        server.add_tool(run, name=name, description=name, annotations=annotations)

    for name in ("lab_status", "preview_move"):
        add(name, READ)
    for name in ("go_to_pose", "run_program"):
        add(name, MOVE)
    for name in ("stop", "raspbot_stop"):
        add(name, STOP)
    for name in ("open_on_device", "change_setting", "visitor_mode", "say_aloud", "training_lelab"):
        add(name, ACT)

    async def slow() -> str:
        ran.append("slow starts")
        await asyncio.sleep(30)
        ran.append("slow ends")
        return "slow ran"

    server.add_tool(slow, name="bring_back", description="slow", annotations=ACT)
    return server


FREE = LiveSetup("free", "fake", "m1", title="Free", note="Free key.")
PAID = LiveSetup("paid", "fake", "m2", title="Paid", price_audio=60.0)  # a dollar a second


@pytest.fixture
def desk(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "service_class", lambda setup: FakeService)
    monkeypatch.setattr(live, "TICK_S", 0.02)
    FakeService.made = []
    chat = Conversation(Assistant(), SpendLog(tmp_path, budget_usd=5.0))
    ran: list = []
    made = LiveDesk(make_server(ran), chat, services=lambda: {"free": FREE, "paid": PAID})
    made.ran = ran
    return made


@pytest.fixture
async def hub(desk, aiohttp_client):
    app = web.Application()
    app[LIVE_MODE] = desk
    live.add_routes(app)
    app.on_cleanup.append(lambda a: desk.close())
    return await aiohttp_client(app)


async def begin(hub, service="free", device="desk", **more):
    ws = await hub.ws_connect(f"/ws/live?device={device}")
    await ws.send_json({"type": "start", "service": service, "pages": PAGES} | more)
    return ws, await ws.receive_json(timeout=3)


async def get(ws, kind):
    """The page's next message of this type (others are skipped)."""
    while True:
        msg = await ws.receive_json(timeout=3)
        if msg["type"] == kind:
            return msg


async def until(check):
    for _ in range(300):
        if check():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("it did not happen in 3 s")


# ---------- the tools: what the brain permits, whatever the model asks for


async def test_only_reading_windows_and_stop_are_offered(hub, desk):
    await begin(hub)
    names = {t["function"]["name"] for t in FakeService.made[0].brief.tools}
    assert names == {
        "lab_status",
        "stop",
        "raspbot_stop",
        "open_on_device",
        "bring_back",
        "open_page",
        "cancel_request",
    }


@pytest.mark.parametrize(
    "name",
    ["go_to_pose", "run_program", "preview_move", "change_setting", "visitor_mode", "say_aloud"]
    + ["training_lelab", "start_robot_task", "no_such_tool"],
)
async def test_the_brain_refuses_a_tool_that_the_model_asks_for_anyway(hub, desk, name):
    await begin(hub)
    model = FakeService.made[0]
    model.call("c1", name)
    await until(lambda: model.results)
    assert model.results == [("c1", REFUSED, False)]
    assert desk.ran == []


async def test_a_robots_stop_runs(hub, desk):
    await begin(hub)
    FakeService.made[0].call("c1", "raspbot_stop")
    await until(lambda: desk.ran == ["raspbot_stop"])


def test_a_new_tool_is_not_permitted():
    """A new tool that changes something is not permitted until it is in WINDOWS."""

    class Tool:
        def __init__(self, name, annotations):
            self.name, self.annotations = name, annotations

    stops = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True)
    assert not live.permitted(Tool("restart_lab_os", stops))
    assert not live.permitted(Tool("new_tool", ACT))
    assert not live.permitted(Tool("new_tool", None))
    assert live.permitted(Tool("ros2_stop", STOP))


# ---------- opening a page, and a correction


async def test_a_page_is_open_only_after_the_screen_says_so(hub):
    ws, _ = await begin(hub)
    model = FakeService.made[0]
    model.call("c1", "open_page", page="monitor-so101")
    asked = await get(ws, "open")
    assert (asked["page"], asked["title"]) == ("monitor-so101", "SO-101 Monitor")
    await asyncio.sleep(0.05)
    assert model.results == []  # not done yet
    await ws.send_json({"type": "opened", "id": asked["id"], "ok": True})
    await until(lambda: model.results)
    assert model.results[0][1] == "SO-101 Monitor is open on this screen."


async def test_a_page_that_does_not_open_is_an_error(hub):
    ws, _ = await begin(hub)
    model = FakeService.made[0]
    model.call("c1", "open_page", page="command")
    asked = await get(ws, "open")
    await ws.send_json({"type": "opened", "id": asked["id"], "ok": False, "why": "no"})
    await until(lambda: model.results)
    assert model.results[0][1].startswith("Error: Command Center did not open")


async def test_a_correction_drops_the_request_that_still_runs(hub, desk):
    ws, _ = await begin(hub)
    model = FakeService.made[0]
    model.hears("Bring back the Monitor.")
    model.call("c1", "bring_back")
    await until(lambda: desk.ran == ["slow starts"])
    model.says.put_nowait(LiveEvent("interrupted"))
    model.hears("No, the Command Center.")
    model.call("c2", "open_page", page="command")
    asked = await get(ws, "open")
    await ws.send_json({"type": "opened", "id": asked["id"], "ok": True})
    await until(lambda: len(model.results) == 2)
    assert model.results[0][0] == "c1" and model.results[0][2] is True
    assert model.results[1] == ("c2", "Command Center is open on this screen.", False)
    assert "slow ends" not in desk.ran


async def test_two_requests_in_one_sentence_both_run(hub):
    ws, _ = await begin(hub)
    model = FakeService.made[0]
    model.hears("Open the Monitor, then the Command Center.")
    model.call("c1", "open_page", page="monitor-so101")
    model.call("c2", "open_page", page="command")
    for page in ("monitor-so101", "command"):  # in order, one at a time
        asked = await get(ws, "open")
        assert asked["page"] == page
        await ws.send_json({"type": "opened", "id": asked["id"], "ok": True})
    await until(lambda: len(model.results) == 2)
    assert not any(dropped for _, _, dropped in model.results)


async def test_cancel_request_ends_what_runs(hub, desk):
    await begin(hub)
    model = FakeService.made[0]
    model.call("c1", "bring_back")
    await until(lambda: desk.ran == ["slow starts"])
    model.call("c2", "cancel_request")
    await until(lambda: len(model.results) == 2)
    assert [r[0] for r in model.results] == ["c1", "c2"]
    assert model.results[1][1] == "Cancelled."


# ---------- one session, its end, the cost


async def test_one_session_for_the_brain(hub, desk, monkeypatch):
    first, _ = await begin(hub)
    _, answer = await begin(hub, device="wall")
    assert answer == {"type": "refused", "why": "Live is on at desk."}
    assert desk.status()["on"] == {"device": "desk", "title": "desk"}
    await first.send_json({"type": "stop"})
    assert (await get(first, "ended"))["why"] == ""
    _, answer = await begin(hub, device="wall")
    assert answer["type"] == "ready"


async def test_the_page_closes_and_the_service_too(hub, desk):
    ws, _ = await begin(hub)
    await ws.close()
    await until(lambda: FakeService.made[0].closed)
    assert desk.on is None


async def test_nobody_speaks_for_three_minutes(hub, monkeypatch):
    assert live.QUIET_END_S == 180
    monkeypatch.setattr(live, "QUIET_END_S", 0.1)
    ws, _ = await begin(hub)
    assert "Nobody spoke for 3 minutes" in (await get(ws, "ended"))["why"]


async def test_the_budget_ends_a_paid_session(hub, desk):
    desk.chat.spend.budget_usd = 0.1
    ws, _ = await begin(hub, "paid")
    assert "budget is used up" in (await get(ws, "ended"))["why"]
    await until(lambda: desk.chat.spend.month()["spent_usd"] >= 0.1)
    entry = desk.chat.spend.entries()[-1]
    assert (entry["kind"], entry["setup"]) == ("live", "live-paid")
    _, answer = await begin(hub, "paid")
    assert answer == {"type": "refused", "why": "This month's AI budget is used up."}
    status = desk.status()
    assert status["why"] == ""  # the free one can start
    assert [bool(s["why"]) for s in status["services"]] == [False, True]


async def test_the_cost_shows_but_not_while_it_is_hidden(hub, desk):
    ws, _ = await begin(hub, "paid")
    assert (await get(ws, "cost"))["usd"] > 0
    await ws.send_json({"type": "stop"})
    await get(ws, "ended")
    desk.hides_cost = lambda: True
    ws, _ = await begin(hub, "paid")
    await asyncio.sleep(0.1)
    await ws.send_json({"type": "stop"})
    assert (await ws.receive_json(timeout=3))["type"] == "ended"  # no cost came before it


async def test_no_internet_and_no_key(hub, desk):
    desk.internet = lambda: False
    assert desk.status()["why"] == "Live needs the internet, and there is none now."
    _, answer = await begin(hub)
    assert answer["type"] == "refused"
    desk.internet = lambda: True
    desk.services = lambda: {"free": replace(FREE, key_env="LAB_OS_NO_SUCH_KEY")}
    assert "LAB_OS_NO_SUCH_KEY" in desk.status()["why"]


# ---------- the words, the pictures


async def test_the_words_go_in_the_hubs_conversation(hub, desk):
    ws, _ = await begin(hub)
    model = FakeService.made[0]
    model.hears("Which devices ")
    model.hears("do we have?")
    model.says.put_nowait(LiveEvent("said", text="Two arms."))
    model.says.put_nowait(LiveEvent("turn_done"))
    model.hears("Thanks.")
    msgs = [await ws.receive_json(timeout=3) for _ in range(4)]
    assert [(m["type"], m["turn"], m["text"]) for m in msgs] == [
        ("heard", 1, "Which devices"),
        ("heard", 1, "Which devices do we have?"),
        ("said", 1, "Two arms."),
        ("heard", 2, "Thanks."),
    ]
    await until(lambda: len(desk.chat.messages) == 2)
    desk.chat.busy = True  # a typed question is answered: its question must stay the last message
    await ws.send_json({"type": "stop"})
    await get(ws, "ended")
    assert len(desk.chat.messages) == 2
    desk.chat.busy = False
    await until(lambda: len(desk.chat.messages) == 3)
    assert desk.chat.messages == [
        {"role": "user", "content": "Which devices do we have?"},
        {"role": "assistant", "content": "Two arms."},
        {"role": "user", "content": "Thanks."},
    ]


async def test_sound_and_pictures_reach_the_service(hub):
    ws, _ = await begin(hub)
    model = FakeService.made[0]
    await ws.send_bytes(b"\x00" + b"\x01\x02")
    await ws.send_json({"type": "camera", "on": True})
    await ws.send_bytes(b"\x01" + JPEG)
    await ws.send_bytes(b"\x01not a picture")
    await ws.send_json({"type": "camera", "on": False})
    await ws.send_bytes(b"\x02" + JPEG)
    await until(lambda: len(model.told) == 3)
    assert model.heard == [b"\x01\x02"]
    assert model.pictures == [JPEG, JPEG]
    assert "camera is on" in model.told[0] and "camera is off" in model.told[1]


async def test_the_answer_for_a_page_with_its_own_connection(hub):
    _, ready = await begin(hub, offer="v=0")
    assert ready == {"type": "ready", "answer": "answer to v=0"}


# ---------- the two adapters


def test_the_live_block_of_models_yaml():
    setups = load_live(REPO_ROOT / "config/models.yaml")
    assert list(setups) == ["gemini", "openai"]  # the first one is the default
    assert not setups["gemini"].costs_money and setups["openai"].costs_money
    assert setups["openai"].voice == "vesper"
    assert setups["gemini"].note == "Free key: Google may use what it hears and sees."


BRIEF = Brief(
    "Be brief.",
    [{"type": "function", "function": {"name": "lab_status", "description": "d"}}],
)


async def test_gemini(aiohttp_server):
    got: list = []

    async def socket(request):
        assert request.headers["x-goog-api-key"] == ""
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        got.append(await ws.receive_json())
        await ws.send_bytes(b'{"setupComplete": {}}')
        pcm = base64.b64encode(b"\x01\x00").decode()
        part = {"inlineData": {"mimeType": "audio/pcm;rate=24000", "data": pcm}}
        for m in (
            {"serverContent": {"inputTranscription": {"text": "Hi"}}},
            {"serverContent": {"modelTurn": {"parts": [part]}}},
            {"toolCall": {"functionCalls": [{"id": "1", "name": "lab_status", "args": {}}]}},
            {"serverContent": {"interrupted": True}},
            {"serverContent": {"turnComplete": True}},
        ):
            await ws.send_json(m)
        async for msg in ws:
            got.append(json.loads(msg.data))
        return ws

    app = web.Application()
    app.router.add_get(gemini.PATH, socket)
    server = await aiohttp_server(app)
    setup = LiveSetup("g", "gemini", "gemini-live-1", base_url=str(server.make_url("")).rstrip("/"))
    async with ClientSession() as http:
        service = gemini.Service(setup, http)
        await service.open(BRIEF)
        kinds = []
        async for event in service.events():
            kinds.append(event.type)
            if event.type == "turn_done":
                break
        assert kinds == ["heard", "audio", "call", "interrupted", "turn_done"]
        await service.result("1", "lab_status", "fine")
        await service.result("2", "lab_status", "old", dropped=True)
        await until(lambda: len(got) == 3)
        await service.close()
    assert got[0]["setup"]["tools"][0]["functionDeclarations"][0]["behavior"] == "NON_BLOCKING"
    answers = [m["toolResponse"]["functionResponses"][0] for m in got[1:]]
    assert [a["scheduling"] for a in answers] == ["WHEN_IDLE", "SILENT"]


async def test_openai(aiohttp_server):
    got: list = []
    made: list = []

    async def sessions(request):
        made.append(await request.json())
        return web.json_response(
            {"session": {"id": "s1"}, "transport": {"sdp": "their answer"}}, status=201
        )

    def response(kind, **more):
        event = {"type": kind} | more
        return {"type": "response.event", "delegation_id": "d1", "event": event}

    def call(n):
        return {"type": "function_call", "call_id": n, "name": "lab_status", "arguments": "{}"}

    async def attach(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        usage = {"input_tokens": 1_000_000, "output_tokens": 0}
        for m in (
            {"type": "session.input_transcript.delta", "delta": "Hi"},
            response("response.created"),
            response("response.output_item.done", item=call("c1")),
            response("response.output_item.done", item=call("c2")),
            response("response.completed", response={"usage": usage}),
        ):
            await ws.send_json(m)
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            got.append(json.loads(msg.data))
            if got[-1]["type"] == "session.close":
                await ws.send_json({"type": "session.closed", "usage": {"seconds": 60}})
        return ws

    app = web.Application()
    app.router.add_post("/v1/live/sessions", sessions)
    app.router.add_get("/v1/live/sessions/s1/attach", attach)
    server = await aiohttp_server(app)
    setup = LiveSetup(
        "o",
        "openai",
        "gpt-live-1.2",
        base_url=str(server.make_url("/v1")),
        price_audio=0.05,
        backend={"model": "small", "price_per_mtok": {"input": 0.1}},
    )
    async with ClientSession() as http:
        service = openai.Service(setup, http)
        assert await service.open(BRIEF, "our offer") == "their answer"
        events = service.events()
        assert [(await anext(events)).type for _ in range(3)] == ["heard", "call", "call"]
        await service.result("c1", "lab_status", "one")
        await asyncio.sleep(0.05)
        assert [m["type"] for m in got] == ["response.item.create"]  # c2 has no result yet
        await service.result("c2", "lab_status", "two")
        await until(lambda: len(got) == 3)
        assert got[-1] == {"type": "response.create"}
        await service.close()
        assert service.cost_usd == pytest.approx(0.05 + 0.1)  # OpenAI's own minute + the tokens
    assert made[0]["transport"] == {"type": "webrtc", "sdp": "our offer"}
    # the page's data channel can change nothing
    assert made[0]["session"]["client"]["data_channel"]["allowed_client_events"] == []


async def test_a_refused_key_is_a_sentence(aiohttp_server):
    async def sessions(request):
        return web.json_response({"error": {}}, status=401)

    app = web.Application()
    app.router.add_post("/v1/live/sessions", sessions)
    server = await aiohttp_server(app)
    setup = LiveSetup("o", "openai", "m", "OpenAI", base_url=str(server.make_url("/v1")))
    async with ClientSession() as http:
        with pytest.raises(LiveError, match="OpenAI refused the key"):
            await openai.Service(setup, http).open(BRIEF, "offer")


# ---------- the page


@pytest.mark.skipif(shutil.which("node") is None, reason="node isn't installed")
def test_talking_over_the_voice_silences_it_at_once():
    module = (REPO_ROOT / "src/lab_os/web/live.js").as_uri()
    script = f"""import({json.dumps(module)}).then((m) => {{
      let t = 0; const over = m.talkOver(() => t);
      const run = (l, n) => {{ let on; for (let i = 0; i < n; i++) {{ t += 50; on = over(l); }} return on; }};
      console.log(JSON.stringify([run(0.005, 20), run(0.1, 2), run(0.1, 1), run(0.005, 2), run(0.005, 8)]));
    }})"""  # noqa: E501
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    # quiet; a knock of 100 ms is no voice; 150 ms is; a short pause stays; then quiet again
    assert json.loads(out.stdout) == [False, False, True, True, False]


def test_the_button_and_the_panel_are_in_the_hub():
    page = (REPO_ROOT / "src/lab_os/hub/web/design.html").read_text()
    for part in ('id="live-btn"', 'id="live-panel"', 'id="live-cam"', 'id="live-add"'):
        assert part in page
