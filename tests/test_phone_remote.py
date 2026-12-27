"""The phone as a remote for the assistant (quick job 124): the remote page for phones, the hub over
HTTPS with the brain's own certificate, and the assistant's tool that shows a page on the screens
someone names (else on the brain's own computer)."""

import json
import shutil
import ssl
import subprocess
from types import SimpleNamespace

import pytest
from cryptography import x509
from test_hub_devices import next_of, page, settle  # same folder (pytest puts it on the path)
from test_hub_server import make_app

from lab_os import REPO_ROOT, cli, startup_summary
from lab_os.hub import live_devices_api, tls
from lab_os.hub.screens import SHOW, ScreensDesk
from lab_os.hub.server import BRAIN, HUB_DEVICES, PAGES

IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like "
    "Gecko) Version/18.6 Mobile/15E148 Safari/604.1"
)
ANDROID = (
    "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/141.0 Mobile Safari/537.36"
)
TABLET = (
    "Mozilla/5.0 (Linux; Android 13; SM-X200) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/141.0 Safari/537.36"
)
QUEST = (
    "Mozilla/5.0 (X11; Linux x86_64; Quest 3) AppleWebKit/537.36 (KHTML, like Gecko) "
    "OculusBrowser/40.0 Chrome/138.0 Mobile VR Safari/537.36"
)


# ---------- the certificate ----------


def _san(path):
    cert = x509.load_pem_x509_certificate(path.read_bytes())
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    return (
        cert,
        set(san.get_values_for_type(x509.DNSName)),
        {str(a) for a in san.get_values_for_type(x509.IPAddress)},
    )


def test_the_brain_makes_a_certificate_for_its_addresses(tmp_path):
    crt, key = tls.ensure_certificate(tmp_path, ["localhost", "brain"], ["127.0.0.1", "10.0.0.5"])
    cert, names, ips = _san(crt)
    assert names == {"localhost", "brain"} and ips == {"127.0.0.1", "10.0.0.5"}
    ca = x509.load_pem_x509_certificate((tmp_path / tls.CA_CERT).read_bytes())
    cert.verify_directly_issued_by(ca)  # signed by the place's authority
    days = (cert.not_valid_after_utc - cert.not_valid_before_utc).days
    assert days <= 825  # an iPhone trusts no longer one
    assert oct(key.stat().st_mode & 0o777) == "0o600"
    # the same addresses: the same certificate
    before = crt.read_bytes()
    tls.ensure_certificate(tmp_path, ["localhost", "brain"], ["127.0.0.1"])
    assert crt.read_bytes() == before
    # a new address: a new certificate, from the same authority (a phone keeps trusting it)
    ca_before = (tmp_path / tls.CA_CERT).read_bytes()
    tls.ensure_certificate(tmp_path, ["localhost", "brain"], ["127.0.0.1", "10.0.0.9"])
    cert, _, ips = _san(crt)
    assert "10.0.0.9" in ips and crt.read_bytes() != before
    assert (tmp_path / tls.CA_CERT).read_bytes() == ca_before
    cert.verify_directly_issued_by(ca)


def test_the_https_settings_load(tmp_path):
    assert isinstance(tls.server_context(tmp_path), ssl.SSLContext)
    names, ips = tls.this_computer()
    assert "localhost" in names and "127.0.0.1" in ips


def test_https_only_when_other_computers_can_reach_the_brain(monkeypatch):
    monkeypatch.setattr(tls, "server_context", lambda: "ctx")
    args = SimpleNamespace(https_port=8443, host="127.0.0.1")
    assert cli._https(args) is None
    args.host = "0.0.0.0"
    assert cli._https(args) == (8443, "ctx")
    args.https_port = 0
    assert cli._https(args) is None
    monkeypatch.setattr(startup_summary, "lan_address", lambda: "192.168.7.10")
    phones = startup_summary.addresses(8080, "0.0.0.0", 0, 8443)
    assert any(line.text.startswith("https://192.168.7.10:8443/") for line in phones)


# ---------- the page ----------


async def test_a_phone_gets_the_remote(aiohttp_client):
    client = await aiohttp_client(make_app())

    async def front(agent, path="/"):
        return await (await client.get(path, headers={"User-Agent": agent})).text()

    assert "/hub/remote.js" in await front(IPHONE)
    assert "/hub/remote.js" in await front(ANDROID)
    assert "/hub/remote.js" not in await front(TABLET)  # a tablet gets the hub
    assert "/hub/remote.js" not in await front(IPHONE, "/?hub=1")  # the whole hub, asked for
    assert "/hub/remote.js" not in await front(QUEST)  # the headset's start page
    assert "/hub/remote.js" in await front(TABLET, "/remote")
    js = await (await client.get("/hub/remote.js")).text()
    assert "pages: null" in js  # the phone shows no pages: they open on a screen
    assert (await (await client.get("/api/remote")).json()) == {"https_port": 0}
    assert "/remote" in {p[0] for p in PAGES}


async def test_the_certificate_authority_downloads(aiohttp_client, monkeypatch, tmp_path):
    monkeypatch.setattr(tls, "tls_dir", lambda: tmp_path)
    client = await aiohttp_client(make_app())
    r = await client.get("/lab-os-ca.crt")
    assert r.status == 200 and r.headers["Content-Type"] == "application/x-x509-ca-cert"
    body = await r.read()
    assert b"BEGIN CERTIFICATE" in body and b"PRIVATE" not in body


# ---------- the assistant shows a page on the named screens ----------


async def test_the_assistant_opens_a_page_on_the_screen_named(aiohttp_client):
    app = make_app()
    client = await aiohttp_client(app)
    desk, _ = await page(client, "desk")  # on the brain's computer (the test client is local)
    newline, _ = await page(client, "newline")
    names = {t["function"]["name"] for t in app[BRAIN].chat.actions.tools(False)}
    assert SHOW in names  # from every screen, also a phone
    tool = next(t for t in app[BRAIN].chat.actions.tools(False) if t["function"]["name"] == SHOW)
    assert "newline" in tool["function"]["description"]
    desk_tools = ScreensDesk(lambda: app[HUB_DEVICES])

    async def call(**args):
        out, events = await app[BRAIN].chat.actions.call(SHOW, False, json.dumps(args))
        assert events == []
        return json.loads(out)["result"]

    said = await call(page="system", screens=["newline"])
    assert said == "System Diagram is open on newline."
    msg = await next_of(newline, "open")
    assert msg["module"] == "system" and msg["from"] == "assistant"
    # two screens at once
    said = await call(page="spend", screens=["desk", "newline"])
    assert "AI Spend is open on desk." in said
    assert (await next_of(desk, "open"))["module"] == "spend"
    assert (await next_of(newline, "open"))["module"] == "spend"
    # no screen named: the brain's own computer
    await desk_tools.show("hub", "desk")
    await next_of(desk, "close")
    await settle(client)
    said = await call(page="monitor")
    assert said == "Monitor is open on desk."
    assert (await next_of(desk, "open"))["module"] == "monitor"
    # back to the hub; a screen that isn't there; a page that doesn't open on a screen
    assert await call(page="hub", screens=["newline"]) == "Back to the hub on newline."
    assert (await next_of(newline, "close")) == {"type": "close"}
    assert "Error: not on quest" in await call(page="system", screens=["quest"])
    assert "isn't a page" in await call(page="nope", screens=["newline"])
    await desk.close()
    await newline.close()


# ---------- a device in the Command Center, the hub's assistant (issue #542) ----------


async def remote(client, device: str):
    """The Phone Remote's device connection (remote.js → connectDevice with kind "remote")."""
    ws = await client.ws_connect(f"/ws/hub-device?device={device}&kind=remote")
    welcome = await ws.receive_json(timeout=2)
    assert welcome["type"] == "welcome"
    # a page that says something else: the brain keeps it as the Phone Remote
    await ws.send_json({"type": "hello", "stage": "start", "showing": "monitor"})
    await settle(client)
    return ws


async def test_the_phone_remote_is_a_device_in_the_command_center(aiohttp_client, tmp_path):
    from lab_os.hub.hub_devices import DeviceSettings

    store = DeviceSettings(lambda: tmp_path / "hub-devices.yaml")
    app = make_app(device_settings=store)
    client = await aiohttp_client(app)
    phone = await remote(client, "josh-phone")
    desk, _ = await page(client, "desk", stage="start")
    by = {d["name"]: d for d in (await (await client.get("/api/hub-devices")).json())["devices"]}
    assert by["josh-phone"]["remote"] and not by["desk"]["remote"]
    win = by["josh-phone"]["windows"][0]
    assert win["remote"] and win["stage"] == "hub" and win["showing"]["id"] == "remote"
    # its sound and microphone buttons, as on every device
    r = await client.post(
        "/api/hub-devices/josh-phone/settings", json={"plays_on": ["desk"], "mic": False}
    )
    assert (await r.json())["ok"]
    by = {d["name"]: d for d in (await (await client.get("/api/hub-devices")).json())["devices"]}
    assert by["josh-phone"]["plays_on"] == ["desk"] and by["josh-phone"]["mic"] is False
    # it shows no pages: Open on, Back to the hub and the assistant's screens leave it out
    r = await client.post(
        "/api/hub-devices/open", json={"module": "monitor", "device": "josh-phone"}
    )
    assert r.status == 400 and "Phone Remote" in (await r.json())["message"]
    r = await client.post(
        "/api/hub-devices/close", json={"device": "josh-phone", "window": win["id"]}
    )
    assert r.status == 400
    tool = next(t for t in app[BRAIN].chat.actions.tools(False) if t["function"]["name"] == SHOW)
    assert "josh-phone" not in tool["function"]["description"]
    said = await ScreensDesk(lambda: app[HUB_DEVICES]).show("monitor", "josh-phone")
    assert said.startswith("Error") and "Phone Remote" in said
    # no start screen: Start All and Back to the start screen leave it out, and it is not a start
    # that runs (a start press on a hub still greets)
    r = await client.post("/api/hub-devices/start", json={})
    assert (await r.json())["started"] == 1  # the desk only
    r = await client.post("/api/hub-devices/idle", json={"windows": [win["id"]]})
    assert (await r.json())["idle"] == 0
    assert not app[HUB_DEVICES].on_hub(besides=by["desk"]["windows"][0]["id"])
    await phone.close()
    await desk.close()


async def test_the_assistant_knows_what_each_screen_shows(aiohttp_client):
    """Issue #542: asked on the Phone Remote, the assistant did not know that rp-09 showed
    Diagnostics. Every turn's instructions now list what each screen shows, and who asks."""
    app = make_app()
    client = await aiohttp_client(app)
    rp, _ = await page(client, "rp-09", showing="diagnostics")
    desk, _ = await page(client, "desk", stage="start")
    phone = await remote(client, "josh-phone")
    chat = app[BRAIN].chat
    prompt = chat.system_prompt(None, None, "josh-phone")
    assert "- rp-09: Diagnostics" in prompt
    assert "- desk: the start screen" in prompt
    assert "- josh-phone: the Phone Remote" in prompt
    assert "The person asks from josh-phone." in prompt
    # the same list for a question asked on a hub page
    assert "- rp-09: Diagnostics" in chat.system_prompt({"monitor": "Monitor"}, None, "desk")
    for ws in (rp, desk, phone):
        await ws.close()


async def test_a_page_a_phone_opens_by_its_address_is_a_device(aiohttp_client):
    """Lab step AI.25 (2026-12-08): a phone on /ai was not in the Command Center, so its May drive
    could not be changed."""
    app = make_app()
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws/hub-device?device=josh-phone&kind=page&page=/ai")
    assert (await ws.receive_json(timeout=2))["type"] == "welcome"
    await ws.send_json({"type": "hello", "stage": "hub"})
    await settle(client)
    (phone,) = (await (await client.get("/api/hub-devices")).json())["devices"]
    assert phone["name"] == "josh-phone" and phone["address"] and phone["remote"]
    assert phone["windows"][0]["showing"] == {"id": "ai", "title": "AI Control"}
    assert "- josh-phone: AI Control (a phone" in app[BRAIN].chat.system_prompt(None, None, "")
    await live_devices_api.look_at_devices(app)  # (the brain's own look may come later)
    live = (await (await client.get("/api/live-devices")).json())["devices"]
    assert any(d["what"].startswith("AI Control is open in 1 window") for d in live)
    # no page opens on it, as on the Phone Remote
    r = await client.post(
        "/api/hub-devices/open", json={"module": "monitor", "device": "josh-phone"}
    )
    assert r.status == 400
    await ws.close()


def test_the_remote_page_connects_as_a_device():
    js = (REPO_ROOT / "src/lab_os/hub/web/remote.js").read_text()
    assert 'connectDevice({ kind: "remote"' in js
    device = (REPO_ROOT / "src/lab_os/web/device.js").read_text()
    assert "&kind=" in device and "!w.remote" in device  # never a place for Open on


# ---------- the redesigned page (quick job 173) ----------


def test_addresses_leave_the_public_activity_lines():
    from lab_os.activity import public_text

    assert public_text("192.168.8.50 opened the hub") == "Unnamed device opened the hub"
    assert public_text("quest:10.0.0.5 connected") == "Unnamed device connected"
    assert public_text("fe80::1c2a:3bff:fe4d opened Arm Control") == (
        "Unnamed device opened Arm Control"
    )
    # names, times and words with colons stay
    for keep in ("so101-white connected", "pi7 opened Arm Control (from desk)", "STOP at 14:05"):
        assert public_text(keep) == keep


async def test_any_computer_reads_the_recent_actions(aiohttp_client, monkeypatch):
    from lab_os.activity import ACTIVITY
    from lab_os.hub import command_center

    app = make_app()
    client = await aiohttp_client(app)
    monkeypatch.setattr(command_center, "on_this_computer", lambda request: False)  # a phone
    for i in range(25):
        app[ACTIVITY].add(f"pi{i} connected")
    app[ACTIVITY].add("192.168.8.50 opened the hub", "page")
    got = (await (await client.get("/api/activity")).json())["events"]
    assert len(got) == 20  # the newest 20
    assert got[0]["text"] == "Unnamed device opened the hub" and got[0]["kind"] == "page"
    assert got[1]["text"] == "pi24 connected"
    assert app[ACTIVITY].recent()[0]["text"] == "192.168.8.50 opened the hub"  # kept as it was
    assert (await client.get("/api/command-center/activity")).status == 403  # the full list stays


async def test_the_remote_page_has_its_parts(aiohttp_client):
    client = await aiohttp_client(make_app())
    html = await (await client.get("/remote")).text()
    assert 'data-hub-link="off"' in html  # no ← Hub: a phone has no hub
    assert "interactive-widget=resizes-content" in html and "viewport-fit=cover" in html
    for part in ('id="core"', 'id="acts-list"', 'id="log"', 'id="stop"', 'id="mic"', 'id="secure"'):
        assert part in html
    js = await (await client.get("/hub/remote.js")).text()
    assert "/api/activity" in js and "visualViewport" in js
    assert 'data-stop-all="off"' in html  # its STOP is Stop All (issue #750): no second one
    assert (await client.get("/hub/remote-core.js")).status == 200
    kit = await (await client.get("/web/design/kit.js")).text()
    assert 'dataset.hubLink !== "off"' in kit


# ---------- the core's states (issue #486): the hub's 2D and 3D forms ----------

NODE = shutil.which("node")
GYRO = REPO_ROOT / "src/lab_os/web/core-gyro.js"
REMOTE_CORE = REPO_ROOT / "src/lab_os/hub/web/remote-core.js"
needs_node = pytest.mark.skipif(NODE is None, reason="node isn't installed")


def gyro_js(body: str):
    """Run body with g (the Lab Assistant's gimbals), run(state, seconds, still) and flat(ring)."""
    script = (
        f"import({json.dumps(GYRO.as_uri())}).then(({{ Gyro }}) => {{"
        " const g = new Gyro('lab-assistant');"
        " const run = (s, sec, still) => { for (let i = 0; i < sec * 30; i++) {"
        " if (still) g.turn = 0; g.step(1 / 30, s); } };"
        " const one = [1, 0, 0, 0, 1, 0, 0, 0, 1];"
        " const flat = (id) => g.mat(id).every((v, i) => Math.abs(v - one[i]) < 0.01);"
        f" console.log(JSON.stringify({body})); }})"
    )
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@needs_node
def test_the_core_is_flat_to_listen_and_3d_to_think_and_answer():
    got = gyro_js(
        "(() => { const out = {}; run('thinking', 2); out.thinking = flat('seg');"
        " run('listening', 2);"
        " out.listening = ['bars', 'ticks', 'merid', 'seg', 'arcs', 'thin'].every(flat);"
        " run('speaking', 3); out.speaking = flat('seg'); return out; })()"
    )
    assert got == {"thinking": False, "listening": True, "speaking": False}


@needs_node
def test_the_still_core_changes_its_form_but_does_not_turn():
    # the minimal look: the gimbals keep their angles; only the form changes (flat, then 3D)
    got = gyro_js(
        "(() => { const a = { ...g.ang }; run('listening', 2, true); const f = flat('seg');"
        " run('offline', 3, true);"
        " const drift = Math.max(...Object.keys(a).map((k) => Math.abs(a[k] - g.ang[k])));"
        " return { flat: f, back: !flat('seg'), drift }; })()"
    )
    assert got["flat"] and got["back"] and got["drift"] < 1


def test_the_phone_core_has_the_hubs_parts():
    js = REMOTE_CORE.read_text()
    assert 'from "/web/core-gyro.js"' in js  # the hub's gimbals, not a second set
    assert 'group("bars")' in js  # the outer bar ring that moves with the voice
    assert "quick job 171" in js  # the voice does not move the rings
    assert "SLOW" in js and "svg.dataset.level" in js  # a slow phone takes a lower level
    html = (REPO_ROOT / "src/lab_os/hub/web/remote.html").read_text()
    assert "#core.lite" in html and '#core[data-level="2"]' in html


# ---------- the new look (issue #543): like the ChatGPT app, with the core ----------

REMOTE_HTML = REPO_ROOT / "src/lab_os/hub/web/remote.html"
REMOTE_JS = REPO_ROOT / "src/lab_os/hub/web/remote.js"


def test_the_top_bar_has_stop_the_name_and_the_menu():
    html = REMOTE_HTML.read_text()
    bar = html[html.index('<header class="bar">') : html.index("</header>")]
    assert bar.index('id="stop"') < bar.index("Phone Remote") < bar.index('id="more"')
    assert "Brain connected" not in html and 'id="brain"' not in html
    assert "#fs-btn, #win-btn { display: none !important; }" in html  # full screen is in the menu
    start = html.index('<div id="menu"')
    menu = html[start : html.index('<section id="win-conv"')]
    for item in ("Full screen", "Wake word", "Conversation mode", "Recent Actions"):
        assert item in menu
    icons = (REPO_ROOT / "src/lab_os/web/design/icons.svg").read_text()
    for icon in ("i-more", "i-talk", "i-close", "i-square"):
        assert f'id="{icon}"' in icons


def test_the_menu_opens_all_pages_and_all_pages_comes_back():
    """Issue #695: on a phone the hub's address opens the Phone Remote, so its menu has All Pages
    (/pages), and the pages' ← link on a phone says Phone Remote and goes to the hub's address."""
    html = REMOTE_HTML.read_text()
    menu = html[html.index('<div id="menu"') : html.index('<section id="win-conv"')]
    assert 'id="m-pages"' in menu and "All Pages" in menu and "#i-apps" in menu
    # issue #782: not while the phone is locked
    click = 'if (!refuse(e)) location.href = "/pages"; });'
    assert '$("#m-pages").addEventListener("click", (e) => { openMenu(false); ' + click in (
        REMOTE_JS.read_text()
    )
    pages = (REPO_ROOT / "src/lab_os/hub/web/pages.html").read_text()
    assert "/web/design/kit.js" in pages and 'data-hub-link="off"' not in pages
    kit = (REPO_ROOT / "src/lab_os/web/design/kit.js").read_text()
    assert 'onPhone ? "Phone Remote" : "Hub"' in kit
    assert kit.index("const onPhone") < kit.index("toHub.innerHTML")


async def test_a_phone_gets_all_pages_and_the_phone_remote_back(aiohttp_client):
    client = await aiohttp_client(make_app())
    pages = await client.get("/pages", headers={"User-Agent": IPHONE})
    assert pages.status == 200 and "All Pages" in await pages.text()
    back = await client.get("/?device=phone", headers={"User-Agent": IPHONE})
    assert 'id="m-pages"' in await back.text()  # the Phone Remote


def test_the_core_has_no_state_word_and_opens_the_conversation():
    html = REMOTE_HTML.read_text()
    js = REMOTE_JS.read_text()
    assert 'id="state"' not in html and "WORDS[" not in js  # the core's look shows the state
    assert '<button id="core-btn"' in html and 'id="win-conv"' in html and 'id="win-acts"' in html
    assert '$("#core-btn").addEventListener("click", () => openWin("conv"));' in js
    # the core's size follows only the view, so nothing under it moves it
    assert "--core: clamp(5rem, min(62vw, calc(var(--vh, 100dvh) * 0.33)), 17rem)" in html
    assert 'id="last"' in html and "function lastPair()" in js


def test_the_mic_dictates_into_the_text_box_and_send_becomes_stop():
    js = REMOTE_JS.read_text()
    assert 'voice.press("dictate")' in js and 'press("ask")' not in js  # never sent by itself
    assert '$("#ask").value = [S.dict.base, ev.text].filter(Boolean).join(" ");' in js
    assert "btn.hidden = !stop && !text;" in js  # send only with text; stop while an answer runs
    assert "signal: ctrl.signal" in js and "S.ctrl?.abort();" in js
    assert "voice.stopAnswer();" in js and "voice.converse(!voice.conversing);" in js
    assert "chime" not in js  # voice.js has none (it threw on each wake word)
    voice = (REPO_ROOT / "src/lab_os/web/voice.js").read_text()
    assert 'send({ type: "stop" });' in voice


async def test_a_typed_answer_stops_when_the_page_closes_it(
    aiohttp_client, aiohttp_server, monkeypatch, tmp_path
):
    monkeypatch.setenv("LAB_TEST_KEY", "test-key")
    import asyncio

    from test_chat import conversation, fake_service, setup_for
    from test_chat import make_app as chat_app

    words = tuple(f"word{i} " for i in range(40))
    server = await aiohttp_server(fake_service(words=words, delay=0.1))
    conv = conversation(setup_for(server), tmp_path)
    client = await aiohttp_client(chat_app(conv))
    resp = await client.post("/api/chat", json={"text": "Tell me a long story."})
    await resp.content.readline()  # the first event: the answer runs
    assert conv.busy
    resp.close()  # the stop button
    for _ in range(100):
        if not conv.busy:
            break
        await asyncio.sleep(0.05)
    assert not conv.busy  # the turn ended long before its 40 words
    assert conv.messages == []  # the stopped question is not kept


async def test_the_stop_button_stops_a_spoken_answer(
    aiohttp_client, aiohttp_server, monkeypatch, tmp_path
):
    monkeypatch.setenv("LAB_TEST_KEY", "test-key")
    from test_voice import SECOND, until, voice_app

    words = tuple(f"Sentence {i}. " for i in range(30))
    app, _, _ = await voice_app(aiohttp_server, tmp_path, words=words, ai_delay=0.1)
    client = await aiohttp_client(app)
    ws = await client.ws_connect("/ws/voice?device=phone")
    await ws.send_json({"type": "listen", "mode": "ask"})
    events = []
    await until(ws, "listening", events)
    await ws.send_bytes(SECOND)
    await ws.send_json({"type": "end"})
    await until(ws, "text", events)  # the answer runs
    await ws.send_json({"type": "stop"})
    await until(ws, "stopped", events)
    assert "done" not in [e["type"] for e in events]
    (link,) = [lk for lk in app[BRAIN].voice.links if lk.device == "phone"]
    assert link.task.done() and link.playing_until == 0.0
    await ws.close()
