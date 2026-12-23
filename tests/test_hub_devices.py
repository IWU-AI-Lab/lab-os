"""Devices (focus step 8): named hub pages, the brain's list, "open on…", each device's settings,
the "Start lab-os" icon. No browser: the pages are WebSocket clients here (the browser check with
headless pages: docs/guides/lab-checklist.md and the PR)."""

import asyncio
import http.server
import json
import threading

import pytest
from test_hub_server import SRC, make_app  # same folder (pytest puts it on the path)

from lab_os import cli
from lab_os.hub import hub_devices, launch
from lab_os.hub.hub_devices import DeviceError, DeviceSettings, clean_name


async def page(client, device: str, window: str = "", screen: dict | None = None, **state):
    """A hub page: connects, reads the welcome, says hello."""
    ws = await client.ws_connect(f"/ws/hub-device?device={device}&window={window}")
    welcome = await ws.receive_json(timeout=2)
    assert welcome["type"] == "welcome"
    hello = {"type": "hello", "stage": "hub", "showing": None, **state}
    if screen:
        hello["screen"] = screen
    await ws.send_json(hello)
    await settle(client)
    return ws, welcome


async def settle(client, n: int = 10):
    for _ in range(n):  # let the brain read what the pages sent
        await asyncio.sleep(0.01)


async def next_of(ws, kind: str, until=lambda msg: True) -> dict:
    while True:
        msg = await ws.receive_json(timeout=2)
        if msg["type"] == kind and until(msg):
            return msg


def test_names():
    assert clean_name(" Desk ") == "desk"
    assert clean_name("pi01") == "pi01"
    for bad in ("", "-desk", "the desk", "a" * 33, "desk!"):
        with pytest.raises(DeviceError):
            clean_name(bad)


async def test_the_brain_lists_the_devices_with_the_hub_open(aiohttp_client):
    client = await aiohttp_client(make_app())
    desk, welcome = await page(client, "desk")
    assert welcome["device"] == "desk" and welcome["window"]
    newline, _ = await page(client, "newline")
    # a page with no name: listed by its address (quick job 101: before, it was left out, and the
    # Pi that drives the Newline was not in Open on…)
    nameless, _ = await page(client, "")
    got = await (await client.get("/api/hub-devices")).json()
    assert [d["name"] for d in got["devices"]] == ["addr-127-0-0-1", "desk", "newline"]
    assert got["devices"][0]["title"] == "Unnamed device"  # quick jobs 153, 167: address in card
    assert not got["devices"][0]["named"] and got["devices"][1]["named"]
    assert got["devices"][1]["windows"][0]["stage"] == "hub"
    await newline.close()
    await settle(client)
    got = await (await client.get("/api/hub-devices")).json()
    assert [d["name"] for d in got["devices"]] == ["addr-127-0-0-1", "desk"]
    await desk.close()
    await nameless.close()


async def test_open_on_a_page_without_a_name(aiohttp_client):
    """Quick job 101: a hub opened without ?device= can still show a page sent from elsewhere."""
    client = await aiohttp_client(make_app())
    pi, _ = await page(client, "")
    desk, dw = await page(client, "desk")
    r = await client.post(
        "/api/hub-devices/open",
        json={
            "module": "monitor",
            "device": "addr-127-0-0-1",
            "from": "desk",
            "from_window": dw["window"],
        },
    )
    out = await r.json()
    assert out["ok"] and out["message"] == "Monitor is open on the unnamed device."
    assert (await next_of(pi, "open"))["module"] == "monitor"
    await pi.close()
    await desk.close()


def test_address_keys():
    from lab_os.hub.hub_devices import address_key

    assert address_key("192.168.8.167") == "addr-192-168-8-167"
    assert clean_name(address_key("192.168.8.167")) == "addr-192-168-8-167"
    long = address_key("fe80::1234:5678:9abc:def0:1234:5678")
    assert long.startswith("addr-") and len(long) <= 32 and clean_name(long) == long
    assert address_key("") == "addr-unknown"


async def test_a_copied_tab_gets_its_own_window(aiohttp_client):
    client = await aiohttp_client(make_app())
    a, wa = await page(client, "desk", window="w-same1")
    b, wb = await page(client, "desk", window="w-same1")
    assert wa["window"] == "w-same1" and wb["window"] != "w-same1"
    await a.close()
    await b.close()


async def test_open_and_close_a_module_by_api(aiohttp_client):
    client = await aiohttp_client(make_app())
    desk, _ = await page(client, "desk")
    newline, nw = await page(client, "newline")
    r = await client.post(
        "/api/hub-devices/open",
        json={
            "module": "monitor",
            "device": "desk",
            "from": "newline",
            "from_window": nw["window"],
        },
    )
    out = await r.json()
    assert out["ok"] and out["message"] == "Monitor is open on desk."
    msg = await next_of(desk, "open")
    assert msg == {
        "type": "open",
        "module": "monitor",
        "from": "newline",
        "from_window": nw["window"],
    }
    # the API reports which screen shows the module
    listed = await next_of(newline, "devices", lambda m: m["devices"][0]["windows"][0]["showing"])
    shown = listed["devices"][0]["windows"][0]
    assert shown["showing"] == {"id": "monitor", "title": "Monitor"}
    assert shown["from"] == "newline"
    sent = (await (await client.get("/api/hub-devices")).json())["sent"]
    assert sent[0]["device"] == "desk" and sent[0]["showing"]["id"] == "monitor"
    r = await client.post(
        "/api/hub-devices/close", json={"device": "desk", "window": out["window"]}
    )
    assert (await r.json())["ok"]
    assert (await next_of(desk, "close")) == {"type": "close"}
    assert (await (await client.get("/api/hub-devices")).json())["sent"] == []
    await desk.close()
    await newline.close()


async def test_open_on_refuses_what_it_cant_do(aiohttp_client):
    client = await aiohttp_client(make_app())
    desk, _ = await page(client, "desk")
    for body, words in (
        ({"module": "monitor", "device": "newline"}, "doesn't have the hub open"),
        ({"module": "nonsense", "device": "desk"}, "isn't a page that opens on a device"),
        ({"module": "monitor", "device": "Not A Name"}, "isn't a device name"),
    ):
        r = await client.post("/api/hub-devices/open", json=body)
        assert r.status == 400 and words in (await r.json())["message"], body
    await desk.close()


async def test_a_device_with_two_monitors_picks_the_free_one_or_asks(aiohttp_client):
    client = await aiohttp_client(make_app())
    left, _ = await page(client, "desk", screen={"left": 0, "top": 0, "width": 1920})
    right, rw = await page(client, "desk", screen={"left": 1920, "top": 0, "width": 1920})
    newline, _ = await page(client, "newline")
    r = await (
        await client.post("/api/hub-devices/open", json={"module": "monitor", "device": "desk"})
    ).json()
    assert not r["ok"] and r["message"] == "desk has 2 monitors free: which one?"
    assert [w["label"] for w in r["ask"]] == ["left monitor", "right monitor"]
    # the right one is busy now: the left one is picked without asking
    await right.send_json({"type": "state", "showing": "teleop"})
    await settle(client)
    r = await (
        await client.post("/api/hub-devices/open", json={"module": "monitor", "device": "desk"})
    ).json()
    assert r["ok"] and r["label"] == "left monitor"
    assert (await next_of(left, "open"))["module"] == "monitor"
    # both busy: asked again; picking one replaces what it shows
    r = await (
        await client.post("/api/hub-devices/open", json={"module": "ai", "device": "desk"})
    ).json()
    assert "every monitor" in r["message"]
    r = await (
        await client.post(
            "/api/hub-devices/open",
            json={"module": "ai", "device": "desk", "window": rw["window"]},
        )
    ).json()
    assert r["ok"] and r["label"] == "right monitor"
    for ws in (left, right, newline):
        await ws.close()


async def test_a_device_can_send_to_its_own_other_monitor(aiohttp_client):
    client = await aiohttp_client(make_app())
    left, lw = await page(client, "desk", screen={"left": 0})
    right, _ = await page(client, "desk", screen={"left": 1920})
    r = await (
        await client.post(
            "/api/hub-devices/open",
            json={
                "module": "monitor",
                "device": "desk",
                "from": "desk",
                "from_window": lw["window"],
            },
        )
    ).json()
    assert r["ok"] and r["label"] == "right monitor"  # never the window that sent it
    await left.close()
    await right.close()


async def test_one_busy_monitor_asks_before_replacing(aiohttp_client):
    client = await aiohttp_client(make_app())
    desk, _ = await page(client, "desk", showing="teleop")
    r = await (
        await client.post("/api/hub-devices/open", json={"module": "monitor", "device": "desk"})
    ).json()
    assert not r["ok"] and r["message"] == "desk is showing Arm Control: replace it?"
    assert r["ask"][0]["label"] == "desk"
    await desk.close()


async def test_each_device_keeps_its_settings_under_its_name(aiohttp_client, tmp_path):
    store = DeviceSettings(lambda: tmp_path / "hub-devices.yaml")
    client = await aiohttp_client(make_app(device_settings=store))
    one, _ = await page(client, "newline")
    two, _ = await page(client, "newline", screen={"left": 1920})  # its second monitor
    r = await client.post("/api/hub-devices/newline/settings", json={"res": "0.5", "sound": False})
    assert (await r.json())["settings"] == {"res": "0.5", "sound": False}
    for ws in (one, two):  # every window of the device gets them at once
        assert (await next_of(ws, "settings"))["settings"] == {"res": "0.5", "sound": False}
    # the next page under that name gets them in its welcome, also after a restart (the file)
    _, welcome = await page(client, "newline")
    assert welcome["settings"] == {"res": "0.5", "sound": False}
    assert "newline:" in (tmp_path / "hub-devices.yaml").read_text()
    again = DeviceSettings(lambda: tmp_path / "hub-devices.yaml")
    assert again.get("newline") == {"res": "0.5", "sound": False}
    # back to the default
    r = await client.post("/api/hub-devices/newline/settings", json={"res": ""})
    assert (await r.json())["settings"] == {"sound": False}
    got = await (await client.get("/api/hub-devices/newline/settings")).json()
    assert got["settings"] == {"sound": False}
    for bad in ({"res": "9"}, {"colour": "red"}, {"sound": "yes"}, {}):
        r = await client.post("/api/hub-devices/newline/settings", json=bad)
        assert r.status == 400, bad
    await one.close()
    await two.close()


def test_tests_never_write_the_repos_device_settings():
    from lab_os import config

    assert config.DEFAULT_DIR not in hub_devices.settings_file().parents  # conftest's temporary
    assert hub_devices.settings_file().parent == config.local_dir()


async def test_pages_reconnect_after_the_brain_restarts(aiohttp_client):
    """The list lives in the pages: a new brain knows a device again as soon as its page is back."""
    first = await aiohttp_client(make_app())
    desk, welcome = await page(first, "desk", showing="monitor", **{"from": "newline"})
    await first.close()  # the brain stops
    second = await aiohttp_client(make_app())  # and starts again, empty
    assert (await (await second.get("/api/hub-devices")).json())["devices"] == []
    back, again = await page(
        second, "desk", window=welcome["window"], showing="monitor", **{"from": "newline"}
    )
    assert again["window"] == welcome["window"]  # the same window after reconnecting
    got = await (await second.get("/api/hub-devices")).json()
    assert got["sent"][0]["from"] == "newline"
    await back.close()


def test_the_hub_pages_join_as_devices():

    web = SRC / "hub" / "web"
    text = (web / "design.html").read_text()
    assert "connectDevice(" in text and "fillOpenOn(" in text
    assert "fillSent(" not in text and "Bring it back" not in text
    device = (SRC / "web" / "device.js").read_text()
    assert "/ws/hub-device" in device and "setTimeout(open, retry)" in device  # reconnects
    settings = (web / "settings.js").read_text()
    assert "setPref" in settings
    assert "This device" in (web / "settings.html").read_text()
    for name in ("screen.js", "voice.js"):  # the readers use the device's settings
        assert 'from "/web/device.js"' in (SRC / "web" / name).read_text(), name


def test_start_icon(tmp_path, monkeypatch):
    path = launch.write_icon("desk", ["--arm", "so101-white"], folder=tmp_path)
    text = path.read_text()
    assert "Name=Start lab-os" in text
    assert "serve --open desk --host 0.0.0.0 --arm so101-white" in text
    assert launch.start_command("desk", ["--host", "127.0.0.1"])[-2:] == ["--host", "127.0.0.1"]
    assert launch.hub_url(8080, "desk") == "http://localhost:8080/?device=desk"


def test_serve_open_only_opens_when_a_brain_already_runs(monkeypatch, capsys):
    opened = []
    monkeypatch.setattr(launch, "running_mode", lambda port: "real")
    monkeypatch.setattr(launch, "bring_to_front", lambda device, port: None)  # no window yet
    monkeypatch.setattr(launch, "open_hub", lambda url: opened.append(url) or f"opened {url}")
    cli.main(["serve", "--open", "Desk", "--port", "8095"])
    assert opened == ["http://localhost:8095/?device=desk"]
    assert "already runs" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="isn't a device name"):
        cli.main(["serve", "--open", "the desk"])


class _FakeBrain(http.server.BaseHTTPRequestHandler):
    """A running brain, as its /api/status answers."""

    body: bytes = b"{}"

    def do_GET(self):  # noqa: N802 (the http.server name)
        self.send_response(200 if self.path == "/api/status" else 404)
        self.end_headers()
        self.wfile.write(self.body)

    def log_message(self, *args):
        pass


@pytest.fixture
def fake_brain(monkeypatch):
    """Start a brain that answers `body`; returns its port."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FakeBrain)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def answer(body: bytes) -> int:
        monkeypatch.setattr(_FakeBrain, "body", body)
        return server.server_port

    yield answer
    server.shutdown()
    server.server_close()


REAL = b'{"venue": "lab", "simulated": false}'
SIMULATED = b'{"venue": "lab", "simulated": true}'
OLDER = b'{"venue": "lab"}'  # a version from before the test mode: treated as real


@pytest.mark.parametrize(
    ("body", "simulate", "refused"),
    [
        (REAL, False, None),
        (SIMULATED, True, None),
        (REAL, True, "A brain with the real robots already runs here"),
        (SIMULATED, False, "A brain in the test mode already runs here"),
        (OLDER, False, None),
        (OLDER, True, "A brain with the real robots already runs here"),
        (b"not json", True, "A brain with the real robots already runs here"),
    ],
)
def test_serve_open_never_opens_a_brain_in_the_other_mode(
    fake_brain, monkeypatch, capsys, body, simulate, refused
):
    """Issue #753: the test mode never opens a brain with real robots, nor the reverse."""
    port = fake_brain(body)
    shown = []
    monkeypatch.setattr(launch, "bring_to_front", lambda *a: shown.append("front") or "front")
    monkeypatch.setattr(launch, "open_hub", lambda url: shown.append("open") or "open")

    def no_start(*args, **kwargs):
        raise AssertionError("a second brain started")

    monkeypatch.setattr(cli, "use_config", no_start)
    argv = ["serve", "--open", "desk", "--port", str(port)] + ["--simulate"] * simulate
    if refused:
        with pytest.raises(SystemExit, match=refused):
            cli.main(argv)
        assert shown == []  # not even its window to the front
    else:
        cli.main(argv)
        assert shown == ["front"]
        assert "already runs here" in capsys.readouterr().out


def test_no_brain_has_no_mode():
    with http.server.HTTPServer(("127.0.0.1", 0), _FakeBrain) as server:
        port = server.server_port
    assert launch.running_mode(port) is None  # closed: nothing answers there


def test_device_settings_reject_junk_in_the_file(tmp_path):
    f = tmp_path / "hub-devices.yaml"
    f.write_text("devices: [not, a, map]\n")
    assert DeviceSettings(lambda: f).get("desk") == {}
    f.write_text(": : :\n")
    assert DeviceSettings(lambda: f).get("desk") == {}
    json.dumps(DeviceSettings(lambda: f).update("desk", {"quality": "minimal"}))
    assert "minimal" in f.read_text()


def test_the_wake_word_sensitivity_is_a_device_setting(tmp_path):
    s = DeviceSettings(lambda: tmp_path / "hub-devices.yaml")
    assert s.update("quest", {"wake_sensitivity": 8}) == {"wake_sensitivity": 8}
    for junk in (True, 10, 0, "8"):
        with pytest.raises(DeviceError, match="wake_sensitivity can be 1, 2"):
            s.update("quest", {"wake_sensitivity": junk})
    assert s.update("quest", {"wake_sensitivity": ""}) == {}  # back to the default (5)


def test_the_assistant_languages_are_device_settings(tmp_path):
    s = DeviceSettings(lambda: tmp_path / "hub-devices.yaml")
    assert s.update("desk", {"hear_in": "en", "answer_in": "en"}) == {
        "hear_in": "en",
        "answer_in": "en",
    }
    with pytest.raises(DeviceError, match="hear_in can be"):
        s.update("desk", {"hear_in": "fr"})
    assert s.update("desk", {"hear_in": "any"}) == {"hear_in": "any", "answer_in": "en"}
    with pytest.raises(DeviceError, match="answer_in can be"):
        s.update("desk", {"answer_in": "any"})  # an answer has no "any" (its "" is any)
    # back to the lab's setting (hear_in, quick job 453) and to any (answer_in)
    assert s.update("desk", {"hear_in": "", "answer_in": ""}) == {}


class _FakeDevTools(http.server.BaseHTTPRequestHandler):
    """lab-os's own browser, as its DevTools port answers."""

    targets: list = []
    activated: list = []
    closed: list = []

    def do_GET(self):  # noqa: N802 (the http.server name)
        if self.path == "/json/list":
            body = json.dumps(self.targets).encode()
        elif self.path.startswith("/json/activate/"):
            self.activated.append(self.path.rsplit("/", 1)[1])
            body = b"Target activated"
        elif self.path.startswith("/json/close/"):
            self.closed.append(self.path.rsplit("/", 1)[1])
            body = b"Target is closing"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def test_a_second_tap_brings_the_one_hub_window_to_the_front(tmp_path, monkeypatch, capsys):
    """Quick job 59: the icon opens no second window while lab-os's own one is open."""
    cmd = launch.browser_command("http://localhost:8080/?device=desk", profile=tmp_path)
    if cmd:  # a Chromium browser on this computer: lab-os's own profile, DevTools on any free port
        assert f"--user-data-dir={tmp_path}" in cmd and "--remote-debugging-port=0" in cmd
    assert launch.bring_to_front("desk", 8080, profile=tmp_path) is None  # no browser runs
    (tmp_path / "DevToolsActivePort").write_text("1\n/devtools/browser/x\n")  # left behind
    assert launch.bring_to_front("desk", 8080, profile=tmp_path) is None

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FakeDevTools)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    (tmp_path / "DevToolsActivePort").write_text(f"{server.server_port}\n/devtools/browser/x\n")
    _FakeDevTools.targets = [
        {"id": "other", "type": "page", "url": "https://example.com/?device=desk"},
        {"id": "sent", "type": "page", "url": "http://localhost:8080/monitor?device=newline"},
        {"id": "hub", "type": "page", "url": "http://localhost:8080/design?device=desk"},
        {"id": "worker", "type": "service_worker", "url": "http://localhost:8080/sw.js"},
    ]
    try:
        assert [t["id"] for t in launch.hub_windows("desk", 8080, profile=tmp_path)] == [
            "hub",
            "sent",
        ]
        assert "front" in launch.bring_to_front("desk", 8080, profile=tmp_path)
        assert _FakeDevTools.activated == ["hub"]

        opened = []
        monkeypatch.setattr(launch, "PROFILE", tmp_path)
        monkeypatch.setattr(launch, "running_mode", lambda port: "real")
        monkeypatch.setattr(launch, "open_hub", lambda url: opened.append(url) or "opened")
        cli.main(["serve", "--open", "desk", "--port", "8080"])
        assert opened == [] and "to the front" in capsys.readouterr().out
        assert _FakeDevTools.activated == ["hub", "hub"]

        # quick job 64: Shut down and Ctrl+C close lab-os's own windows for this brain only
        assert launch.close_hub_windows(8080, profile=tmp_path) == 2
        assert sorted(_FakeDevTools.closed) == ["hub", "sent"]
        assert launch.close_hub_windows(8099, profile=tmp_path) == 0
    finally:
        server.shutdown()


async def test_the_brain_puts_its_own_windows_full_screen(aiohttp_client, monkeypatch, tmp_path):
    """Quick job 74: a page sent to another monitor, and the hub that sent it, full screen without
    a press: the brain asks lab-os's own browser. Elsewhere it says why, and the page asks."""
    from lab_os.hub import server as hub_server

    monkeypatch.setattr(launch, "PROFILE", tmp_path)  # no lab-os browser runs
    client = await aiohttp_client(make_app())
    url = "http://localhost:8080/monitor?screen=1"
    got = await (await client.post("/api/window-state", json={"url": url})).json()
    assert not got["ok"] and "lab-os's own browser" in got["why"]
    assert (await client.post("/api/window-state", json={"state": "normal"})).status == 400
    assert "Unknown" in await launch.set_window_state(url, "maximized", tmp_path)
    asked = []

    async def fake_state(u, state, profile=None, bounds=None):
        asked.append((u, state))
        return ""

    monkeypatch.setattr(launch, "set_window_state", fake_state)
    got = await (await client.post("/api/window-state", json={"url": url})).json()
    assert got == {"ok": True, "why": ""} and asked == [(url, "fullscreen")]
    monkeypatch.setattr(hub_server, "is_local", lambda request: False)  # another computer
    got = await (await client.post("/api/window-state", json={"url": url})).json()
    assert not got["ok"] and len(asked) == 1


async def test_the_brain_moves_a_sent_page_to_the_other_monitor(
    aiohttp_server, monkeypatch, tmp_path
):
    """Quick job 138: "Another monitor of this computer" opened the window on the same monitor. With
    bounds, the brain moves lab-os's own window there first (from "normal"), then full screen again
    only if it was; a page whose address grew a hash still matches."""
    from aiohttp import web

    calls, state = [], {"now": "fullscreen"}

    async def devtools(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        async for msg in ws:
            m = json.loads(msg.data)
            calls.append((m["method"], m["params"].get("bounds")))
            result = {}
            if m["method"] == "Browser.getWindowForTarget":
                result = {"windowId": 7, "bounds": {"windowState": state["now"]}}
            await ws.send_json({"id": m["id"], "result": result})
        return ws

    app = web.Application()
    app.router.add_get("/devtools/browser/x", devtools)
    server = await aiohttp_server(app)
    (tmp_path / "DevToolsActivePort").write_text(f"{server.port}\n/devtools/browser/x\n")
    url = "http://localhost:8080/monitor?screen=1"
    monkeypatch.setattr(
        launch, "hub_windows", lambda d, p, profile=None: [{"id": "sent", "url": url + "#x"}]
    )
    to = {"left": 1920, "top": 0, "width": 1600, "height": 900}
    assert await launch.set_window_state(url, "keep", tmp_path, bounds=to) == ""
    assert [b for _, b in calls[1:]] == [
        {"windowState": "normal"},
        to,
        {"windowState": "fullscreen"},
    ]
    calls.clear()
    state["now"] = "normal"  # the person chose Window: it moves and stays a window
    assert await launch.set_window_state(url, "keep", tmp_path, bounds=to) == ""
    assert [b for _, b in calls[1:]] == [to]
    assert "Bounds" in await launch.set_window_state(url, "keep", tmp_path, bounds={"left": 1})
    page = (SRC / "web" / "device.js").read_text()
    assert 'state: "keep", bounds' in page and "w.moveTo(" in page


def test_pages_choose_full_screen_or_a_window():
    """Quick job 74: an app window is not full screen (it matched "standalone", so the button never
    showed); module pages on their own screen choose Full screen or Window."""
    fs = (SRC / "web" / "fullscreen.js").read_text()
    full_by_other = fs.split("export const fullByOther")[1].split(";")[0]
    assert "standalone" not in full_by_other and "/api/window-state" in fs
    kit = (SRC / "web" / "design" / "kit.js").read_text()
    assert (
        "lab-os.window:" in kit and 'brainWindow("fullscreen")' in kit and "i-window" in kit
    )  # an icon, no word (issue #447)
    design = (SRC / "hub" / "web" / "design.html").read_text()
    assert "wasFull" in design and 'brainWindow("fullscreen")' in design


def test_a_start_without_a_press_goes_full_screen_where_it_can():
    """Issue 441: a start from another device or from the brain's card reader has no press here,
    so the browser refuses full screen. The brain's own window goes full screen through the
    DevTools; elsewhere the next tap does, and the "Lab Hub" icon opens the browser full screen."""
    design = (SRC / "hub" / "web" / "design.html").read_text()
    assert "if (remote || !tell) fullWithoutPress(); else goFull();" in design
    no_press = design.split("async function fullWithoutPress()")[1].split("\n}\n")[0]
    assert 'brainWindow("fullscreen")' in no_press and "refull = true" in no_press
    assert "isFull()" in no_press  # a screen full screen already (its icon) stays as it is
    icons = (SRC / "hub" / "web" / "settings.js").read_text()
    flags = icons.split("function iconFlags")[1].split("\n}\n")[0]
    assert "--start-fullscreen" in flags and "--unsafely-treat-insecure-origin-as-secure" in flags
    # a browser of its own: one that runs already would ignore the start flags
    assert icons.count("--user-data-dir=") == 2
    assert '"brave-browser"' in icons and "msedge" in icons and "chrome.exe" in icons


async def test_set_up_the_room(aiohttp_client, monkeypatch, tmp_path):
    """Quick job 71: room.yaml says which device shows which page; one call opens each on its
    device, as "Open on…" does, and skips and names a device that isn't connected."""
    from lab_os import config
    from lab_os.hub import room

    layout = tmp_path / "room.yaml"
    layout.write_text(
        "layout:\n  newline: core\n  pi-1: monitor\n  pi-2: teleop\n  win-1: nonsense\n"
    )
    real = config.layers
    monkeypatch.setattr(
        config,
        "layers",
        lambda name, *a, **k: [layout] if name == "room.yaml" else real(name, *a, **k),
    )
    client = await aiohttp_client(make_app())
    newline, _ = await page(client, "newline", showing="teleop")
    pi1, _ = await page(client, "pi-1")
    win1, _ = await page(client, "win-1")
    got = await (await client.post("/api/room/setup")).json()
    assert [o["device"] for o in got["opened"]] == ["newline", "pi-1"]
    assert {s["device"]: s["why"] for s in got["skipped"]} == {
        "pi-2": "not connected (its hub isn't open)",
        "win-1": "'nonsense' isn't a page that opens on a device",
    }
    assert "Monitor on pi-1" in got["message"] and "Skipped: pi-2" in got["message"]
    assert (await next_of(pi1, "open"))["module"] == "monitor"
    assert (await next_of(newline, "close"))["type"] == "close"  # the core: nothing opened
    # the assistant's tool does the same
    desk = room.RoomDesk(lambda: client.app[hub_devices_key()])
    assert desk.tools(False)[0]["function"]["name"] == "set_up_room"
    said, _ = await desk.call("set_up_room", False)
    assert "Set up the room" in said
    for ws in (newline, pi1, win1):
        await ws.close()


def hub_devices_key():
    from lab_os.hub.server import HUB_DEVICES

    return HUB_DEVICES


def test_the_room_layout_file_and_the_ways_in():
    from lab_os.hub import room

    pairs = room.load_layout()  # the repo's config/room.yaml: the recommended layout
    assert ("newline", "core") in pairs and all(p for _, p in pairs)
    assert "roomRow()" in (SRC / "hub" / "web" / "settings.js").read_text()
    with pytest.raises(SystemExit, match="didn't answer on port 1"):
        cli.main(["room", "--port", "1"])


def test_device_settings_save_without_a_local_folder(tmp_path):
    """Quick job 60 found it: in a fresh copy of lab-os there's no config/local/ yet, and the first
    device setting failed ("No such file or directory"). The folder is made on the first save."""
    store = DeviceSettings(lambda: tmp_path / "local" / "hub-devices.yaml")
    store.update("quest-a", {"sound": False})
    assert (tmp_path / "local" / "hub-devices.yaml").exists()


async def test_every_view_opens_on_a_device(aiohttp_client):
    """The builder, 2026-11-21: "all the pages should be able to open on a device": not only the
    module buttons, also webcam teleop, the details pages, the system diagram, the conversation."""
    from lab_os.hub.server import DEVICE_VIEWS

    client = await aiohttp_client(make_app())
    views = {v["id"]: v for v in (await (await client.get("/api/hub")).json())["views"]}
    assert {"webcam", "spend", "commits", "project", "devices", "system", "chat", "xr"} <= set(
        views
    )
    assert views["webcam"]["page"] == "/webcam" and views["spend"]["page"] == ""
    newline, welcome = await page(client, "newline")
    for view in ("spend", "system", "webcam", "chat"):
        ask = {"module": view, "device": "newline", "window": welcome["window"]}
        r = await (await client.post("/api/hub-devices/open", json=ask)).json()
        assert r["ok"] and DEVICE_VIEWS[view][0] in r["message"], view
        assert (await next_of(newline, "open"))["module"] == view
    await newline.close()
    design = (SRC / "hub" / "web" / "design.html").read_text()
    assert "function viewEl(id)" in design and "setViews(hub?.views" in design


def test_the_cameras_page_keeps_its_hidden_cameras_for_each_device(tmp_path):
    """Quick job 93: each device's own list of hidden cameras (the stand camera on one screen, the
    wrist camera on another)."""
    s = DeviceSettings(lambda: tmp_path / "hub-devices.yaml")
    hide = ["so101-white-cam-wrist", "so101-white-cam-stand", "so101-white-cam-wrist"]
    assert s.update("newline", {"cameras_hidden": hide}) == {
        "cameras_hidden": ["so101-white-cam-stand", "so101-white-cam-wrist"]
    }
    s.update("desk", {"cameras_hidden": ["so101-white-cam-stand"]})
    assert s.get("desk") == {"cameras_hidden": ["so101-white-cam-stand"]}
    assert s.update("newline", {"cameras_hidden": []}) == {}  # every camera shown: the default
    for junk in ("so101-white-cam-wrist", [1], ["../x"], [True], ["c"] * 33):
        with pytest.raises(DeviceError, match="cameras_hidden can be a list"):
            s.update("quest", {"cameras_hidden": junk})


async def test_display_names_show_in_the_lists_and_open_on_takes_them(aiohttp_client, tmp_path):
    """Quick job 132: a name that is easy to read; the device name stays the ID."""
    store = DeviceSettings(lambda: tmp_path / "hub-devices.yaml")
    client = await aiohttp_client(make_app(device_settings=store))
    desk, dw = await page(client, "desk")
    newline, _ = await page(client, "newline")
    r = await client.post(
        "/api/hub-devices/newline/settings", json={"display_name": "  The  Newline "}
    )
    assert (await r.json())["settings"] == {"display_name": "The Newline"}
    got = await (await client.get("/api/hub-devices")).json()
    nl = next(d for d in got["devices"] if d["name"] == "newline")
    assert nl["title"] == nl["display_name"] == "The Newline"
    # another device can't take the same display name (the assistant could not tell them apart)
    r = await client.post("/api/hub-devices/desk/settings", json={"display_name": "the newline"})
    assert r.status == 400 and "newline already has" in (await r.json())["message"]
    # Open on… and the assistant may give the display name
    r = await client.post(
        "/api/hub-devices/open",
        json={"module": "monitor", "device": "the newline", "from_window": dw["window"]},
    )
    out = await r.json()
    assert out["ok"] and out["device"] == "newline"
    assert out["message"] == "Monitor is open on The Newline."
    # the Devices panel lists the hub page by its display name
    from lab_os.hub import live_devices_api

    live = live_devices_api.live_entries(client.app, [], [], [], set())
    assert next(d for d in live if d["id"] == "screen:newline")["name"] == "The Newline"
    await desk.close()
    await newline.close()


async def test_a_device_gets_its_name_from_its_address(aiohttp_client, tmp_path, monkeypatch):
    """Quick job 132: the brain remembers the name an address used; a page opened there without
    ?device= gets it. Never on the brain's own computer (tests connect from it: pretend not)."""
    store = DeviceSettings(lambda: tmp_path / "hub-devices.yaml")
    client = await aiohttp_client(make_app(device_settings=store))
    _, welcome = await page(client, "")
    assert welcome["device"] == "" and not welcome["found"]  # on the brain's computer: no guess
    monkeypatch.setattr(hub_devices, "on_this_computer", lambda request: False)
    first, _ = await page(client, "desk-3")
    assert store.name_for("127.0.0.1") == "desk-3"
    await first.close()
    again, welcome = await page(client, "")
    assert welcome["device"] == "desk-3" and welcome["found"]
    await again.close()


async def test_a_device_changes_its_device_name(aiohttp_client, tmp_path, monkeypatch):
    store = DeviceSettings(lambda: tmp_path / "hub-devices.yaml")
    client = await aiohttp_client(make_app(device_settings=store))
    monkeypatch.setattr(hub_devices, "on_this_computer", lambda request: False)
    one, _ = await page(client, "desk")
    two, _ = await page(client, "desk", screen={"left": 1920})
    store.update("desk", {"sound": False, "display_name": "Windows desktop 3"})
    r = await client.post("/api/hub-devices/desk/rename", json={"to": "desk-3"})
    assert (await r.json())["settings"] == {"sound": False, "display_name": "Windows desktop 3"}
    for ws in (one, two):  # every window opens again under the new name
        assert (await next_of(ws, "renamed"))["device"] == "desk-3"
    assert store.get("desk") == {} and store.name_for("127.0.0.1") == "desk-3"
    # a name that already has settings keeps its own
    store.update("desk-4", {"quality": "minimal", "display_name": "Desk 4"})
    r = await client.post("/api/hub-devices/desk-3/rename", json={"to": "desk-4"})
    assert (await r.json())["settings"] == {
        "quality": "minimal",
        "display_name": "Desk 4",
        "sound": False,
    }
    r = await client.post("/api/hub-devices/desk-4/rename", json={"to": "Not a name!"})
    assert r.status == 400
    await one.close()
    await two.close()


def test_display_names_are_checked(tmp_path):
    s = DeviceSettings(lambda: tmp_path / "hub-devices.yaml")
    for junk in (3, True, "x" * 41, ["a"]):
        with pytest.raises(DeviceError, match="display_name can be a name of up to 40"):
            s.update("desk", {"display_name": junk})
    assert s.update("desk", {"display_name": "Desk\n\t3"}) == {"display_name": "Desk 3"}
    assert s.update("desk", {"display_name": "   "}) == {}  # back to the device name


async def test_one_start_starts_every_start_screen(aiohttp_client):
    """Quick job 139: a person's start on one device starts every start screen, the brain's too;
    a device that has already started does not change."""
    client = await aiohttp_client(make_app())
    desk, dw = await page(client, "desk", stage="start")
    newline, nw = await page(client, "newline", stage="start")
    quest, _ = await page(client, "quest", stage="hub")  # already started
    await newline.send_json({"type": "start", "how": "card"})
    got = await next_of(desk, "start")
    assert got == {"type": "start", "how": "card", "from": "newline"}
    listed = (await (await client.get("/api/hub-devices")).json())["devices"]
    stage = {d["name"]: d["windows"][0]["stage"] for d in listed}
    assert stage == {"desk": "hub", "newline": "start", "quest": "hub"}  # the sender says so itself
    await settle(client)
    for ws in (newline, quest):  # neither the sender nor a started device gets it
        while True:
            try:
                msg = await ws.receive_json(timeout=0.1)
            except TimeoutError:
                break
            assert msg["type"] != "start"
    # junk "how" is a tap
    await desk.send_json({"type": "state", "stage": "start"})
    await quest.send_json({"type": "start", "how": "<script>"})
    assert (await next_of(desk, "start"))["how"] == "tap"
    for ws in (desk, newline, quest):
        await ws.close()


async def test_the_command_center_starts_all_or_the_ones_selected(aiohttp_client):
    client = await aiohttp_client(make_app())
    desk, dw = await page(client, "desk", stage="start")
    newline, nw = await page(client, "newline", stage="start")
    r = await (await client.post("/api/hub-devices/start", json={"windows": [nw["window"]]})).json()
    assert r == {"ok": True, "started": 1, "message": "Started 1 screen."}
    assert (await next_of(newline, "start"))["from"] == "the Command Center"
    r = await (await client.post("/api/hub-devices/start", json={})).json()
    assert r["started"] == 1  # only the desk still showed the start screen
    r = await (await client.post("/api/hub-devices/start", json={})).json()
    assert r == {"ok": True, "started": 0, "message": "No screen shows the start screen."}
    await desk.close()
    await newline.close()


async def test_the_command_center_puts_screens_back_on_the_start_screen(aiohttp_client):
    """Quick job 168: `idle` goes to the given windows that have started; the list shows it."""
    client = await aiohttp_client(make_app())
    desk, dw = await page(client, "desk", stage="hub")
    newline, nw = await page(client, "newline", stage="start")
    ids = [dw["window"], nw["window"]]
    r = await (await client.post("/api/hub-devices/idle", json={"windows": ids})).json()
    assert r == {"ok": True, "idle": 1, "message": "1 screen on the start screen."}
    assert (await next_of(desk, "idle"))["from"] == "the Command Center"
    got = (await (await client.get("/api/hub-devices")).json())["devices"]
    assert all(w["stage"] == "start" for d in got for w in d["windows"])
    r = await (await client.post("/api/hub-devices/idle", json={"windows": ids})).json()
    assert r["idle"] == 0
    assert (await client.post("/api/hub-devices/idle", json={})).status == 400
    await desk.close()
    await newline.close()


async def test_a_swipe_on_the_brain_starts_the_other_devices_too():
    from lab_os.hub.hub_devices import HubDevices, Window

    class Ws:
        def __init__(self):
            self.got = []

        async def send_str(self, s):
            self.got.append(json.loads(s))

    devices = HubDevices(lambda: {})
    here, there, busy = Ws(), Ws(), Ws()
    devices.windows = {
        "a": Window("a", "desk", here, "127.0.0.1", here=True),
        "b": Window("b", "newline", there, "192.168.8.50"),
        "c": Window("c", "quest", busy, "192.168.8.51", stage="hub"),
    }
    await devices.swipe()
    assert {"type": "card"} in here.got and not any(m["type"] == "start" for m in here.got)
    assert {"type": "start", "how": "card", "from": "the card reader"} in there.got
    assert not any(m["type"] in ("start", "card") for m in busy.got)


@pytest.mark.documents
async def test_a_start_press_joins_the_start_that_runs(aiohttp_client, monkeypatch):
    """Issue #443: a reloaded page or a screen started later joins the start that runs: the same
    conversation and no second greeting. Screens of one start count as one start."""
    client = await aiohttp_client(make_app())
    first = await (await client.post("/api/chat/start")).json()
    assert first["joined"] is False
    opening = (await (await client.get("/api/chat")).json())["messages"]
    desk, _ = await page(client, "desk", stage="hub")  # left its start screen just now
    again = await (await client.post("/api/chat/start")).json()
    assert again["joined"] is False  # the same start (within SAME_START_S): a fresh one
    monkeypatch.setattr(hub_devices, "SAME_START_S", 0.0)
    joined = await (await client.post("/api/chat/start")).json()
    assert joined["joined"] is True and joined["previous"] is None
    assert joined["text"].startswith("Good ")  # shown on the page, not spoken
    assert (await (await client.get("/api/chat")).json())["messages"] == opening
    await desk.send_json({"type": "state", "stage": "start"})  # back on its start screen
    await settle(client)
    assert (await (await client.post("/api/chat/start")).json())["joined"] is False
    await desk.close()
