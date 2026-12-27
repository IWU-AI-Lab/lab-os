"""The Command Center opens with a PIN or a card (issue #785). Each test client says its own address
in its User-Agent ("at/10.0.0.5"), and "tls" for the hub's secure address."""

import asyncio
import json
import logging
import re
import shutil
import stat
import subprocess

import pytest
import yaml
from aiohttp import web
from test_hub_devices import next_of, settle  # same folder (pytest puts it on the path)
from test_hub_server import SRC, make_app

from lab_os import config
from lab_os.hub import center_lock
from lab_os.hub.app_state import HTTPS_PORT
from lab_os.hub.center_lock import CENTER_LOCK, CenterLock, LockError, LockFile
from lab_os.hub.hub_devices import HUB_DEVICES
from lab_os.hub.live_devices_api import _card_reader_task

API = "/api/command-center"
PIN, CARD, OTHER = "4821", "7300451", "9911223"
WIN = "10.0.0.5"  # the computer with the card reader
TLS = {"User-Agent": f"tls at/{WIN}"}
PLAIN = {"User-Agent": f"at/{WIN}"}


@pytest.fixture(autouse=True)
def requests_say_where_they_are(monkeypatch):
    def agent(request):
        return request.headers.get("User-Agent", "")

    def remote(request):
        said = re.search(r"at/([\d.]+)", agent(request))
        return said.group(1) if said else "127.0.0.1"

    monkeypatch.setattr(web.BaseRequest, "remote", property(remote))
    monkeypatch.setattr(web.BaseRequest, "secure", property(lambda r: "tls" in agent(r)))
    monkeypatch.setitem(center_lock.SCRYPT, "n", 2)  # the tests make many hashes


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self) -> float:
        return self.t


async def post(client, path: str, _headers=None, **body):
    r = await client.post(f"{API}/{path}", json=body, headers=_headers)
    return r.status, await r.json()


@pytest.fixture
async def center(aiohttp_client):
    """The brain with a PIN and one card: (the app's lock, a browser that is unlocked, one that is
    not)."""
    app = make_app()
    app[HTTPS_PORT] = 8443
    lock = app[CENTER_LOCK]
    lock.now = lock.clock = Clock()
    mine = await aiohttp_client(app)
    status, _ = await post(mine, "access/pin", pin=PIN)
    assert status == 200
    await add_card(mine)
    other = await aiohttp_client(mine.server)
    return lock, mine, other


async def add_card(client, number: str = CARD, name: str = "Ada", opens: bool = True) -> dict:
    status, r = await post(client, "access/add", id="add-1", card=number)
    assert (status, r["swiped"]) == (200, True), r
    status, r = await post(client, "access/add", id="add-1", name=name, opens=opens)
    assert status == 200, r
    return r


async def is_open(client) -> bool:
    return (await client.get(API)).status == 200


async def wait(client, vid: str = "view-1", on: bool = True) -> dict:
    status, r = await post(client, "unlock/wait", id=vid, on=on)
    assert status == 200
    return r


def file_text() -> str:
    return (config.local_dir() / center_lock.FILE_NAME).read_text()


# ---------- with no PIN, and the first one


async def test_with_no_pin_nothing_changes(aiohttp_client):
    client = await aiohttp_client(make_app())
    page = await client.get("/command-center")
    assert "/hub/command-center.js" in await page.text()
    assert await is_open(client)
    state = await (await client.get(f"{API}/access")).json()
    assert state["pin"] is False and state["lock_after"] == 0 and state["cards"] == []
    status, r = await post(client, "access/add", id="add-1")
    assert (status, r["message"]) == (400, "Set a PIN first.")  # a broken reader locks nobody out
    assert (await post(client, "access/lock-now"))[0] == 400
    assert not (config.local_dir() / center_lock.FILE_NAME).exists()


async def test_a_pin_has_4_to_8_digits(aiohttp_client):
    client = await aiohttp_client(make_app())
    for bad in ("123", "123456789", "12a4", "١٢٣٤", " 1234", 1234, None):
        assert (await post(client, "access/pin", pin=bad))[0] == 400, bad
    assert (await post(client, "access/pin", pin="12345678"))[0] == 200


async def test_every_address_of_the_command_center_needs_the_unlock(center):
    lock, mine, other = center
    app = mine.server.app
    seen = set()
    for route in app.router.routes():
        path = route.resource.canonical if route.resource else ""
        if path.startswith(API) and route.method in ("GET", "POST"):
            seen.add(path)
            if path in (center_lock.UNLOCK, center_lock.WAIT):
                continue
            r = await other.request(route.method, path, json={} if route.method == "POST" else None)
            assert r.status == 403 and (await r.json())["locked"] is True, path
    for part in ("drive", "start", "lock", "layout", "activity", "access", "access/pin"):
        assert f"{API}/{part}" in seen
    # a new address (#777) needs it too, and one that does not exist says nothing else
    assert (await other.get(f"{API}/robots")).status == 403
    assert (await other.get("/api/activity")).status == 200  # read-only, for every screen
    page = await other.get("/command-center")
    assert "command-center-unlock.js" in await page.text()
    assert page.headers["Cache-Control"] == "no-store"
    assert "/hub/command-center.js" in await (await mine.get("/command-center")).text()


async def test_the_command_center_stays_on_the_brains_computer(center):
    lock, mine, other = center
    for path in ("unlock", "unlock/wait", "access/pin", "access/reader"):
        r = await mine.post(f"{API}/{path}", json={"pin": PIN}, headers=TLS)
        assert r.status == 403 and "only on the brain's own computer" in (await r.json())["message"]
    assert (await mine.get("/command-center", headers=TLS)).status == 403


# ---------- the PIN, the card and the tries


async def test_the_right_pin_opens_every_window_of_that_browser(center):
    lock, mine, other = center
    status, r = await post(other, "unlock", pin="0000")
    assert (status, r["message"], r["left"]) == (403, "Wrong PIN.", 0)
    assert not await is_open(other)
    assert (await post(other, "unlock", pin=PIN))[0] == 200
    assert await is_open(other)
    assert (await wait(other, "another-window"))["open"] is True


async def test_a_card_opens_it_and_another_one_does_not(center):
    lock, mine, other = center
    status, r = await post(other, "unlock", card=OTHER)
    assert (status, r["message"]) == (403, "This card cannot open the Command Center.")
    # a card of the list with its switch off
    await add_card(mine, OTHER, "Bo", opens=False)
    assert (await post(other, "unlock", card=OTHER))[0] == 403
    assert (await post(other, "unlock", card=f";{CARD}?"))[0] == 200
    assert await is_open(other)


async def test_five_wrong_tries_wait_and_each_next_one_doubles_it(center):
    lock, mine, other = center
    for i in range(4):
        body = {"pin": "0000"} if i % 2 else {"card": OTHER}  # PIN and card together
        assert (await post(other, "unlock", **body))[1]["left"] == 0
    for seconds in (30, 60, 120, 240, 300, 300):
        assert (await post(other, "unlock", pin="0000"))[1]["left"] == seconds
        lock.now.t += 1
        status, r = await post(other, "unlock", pin=PIN)  # the right one has to wait too
        assert (status, r["left"]) == (403, seconds - 1)
        assert (await wait(other))["left"] == seconds - 1
        lock.now.t += seconds - 1
    # a restart of the brain does not end a wait
    await post(other, "unlock", pin="0000")
    again = CenterLock(lock.hub, now=lock.now)
    assert (await again.attempt(pin=PIN))["left"] == 300
    lock.now.t += 300
    assert (await post(other, "unlock", pin=PIN))[0] == 200
    assert (await post(other, "unlock", pin="0000"))[1]["left"] == 0  # the count starts again


async def test_two_tries_at_the_same_time_count_as_two(center):
    lock, mine, other = center
    for _ in range(3):
        await post(other, "unlock", pin="0000")
    got = await asyncio.gather(*(post(other, "unlock", pin="0000") for _ in range(6)))
    assert [r["message"] for _, r in got].count("Wrong PIN.") == 2  # the 4th and the 5th
    assert lock.file.read().wrong == 5


async def test_a_full_disk_does_not_end_the_wait(center, monkeypatch):
    lock, mine, other = center

    def full(kept):
        raise LockError("Not saved: No space left on device.")

    monkeypatch.setattr(lock.file, "_write", full)
    for _ in range(5):
        await post(other, "unlock", pin="0000")
    assert (await post(other, "unlock", pin=PIN))[1]["left"] == 30


# ---------- locked again


async def test_lock_now_locks_every_window(center):
    lock, mine, other = center
    await post(other, "unlock", pin=PIN)
    assert (await post(mine, "access/lock-now"))[0] == 200
    assert not await is_open(mine) and not await is_open(other)


async def test_never_locks_by_itself(center):
    """The default: no time, no reload and no closed window locks it."""
    lock, mine, other = center
    r = await other.post(f"{API}/unlock", json={"pin": PIN})
    cookie = r.cookies[center_lock.COOKIE]
    assert int(cookie["max-age"]) > 30 * 24 * 3600  # the browser keeps it when it closes
    assert cookie["httponly"] and cookie["samesite"] == "Lax"
    lock.clock.t += 90 * 24 * 3600
    assert "/hub/command-center.js" in await (await other.get("/command-center")).text()
    assert await is_open(other)


@pytest.mark.parametrize("minutes", [5, 10, 30, 60])
async def test_lock_after_a_time_with_no_input(center, minutes):
    lock, mine, other = center
    status, r = await post(mine, "access/lock-after", minutes=minutes)
    assert status == 200 and r["lock_after"] == minutes
    lock.clock.t += minutes * 60 - 1
    assert (await post(mine, "access/input"))[0] == 200
    lock.clock.t += minutes * 60 - 1
    assert await is_open(mine)  # what the page asks by itself is no input
    lock.clock.t += 1
    assert not await is_open(mine)
    assert (await post(mine, "access/input"))[0] == 403


async def test_lock_after_takes_only_its_choices(center):
    lock, mine, other = center
    for bad in (1, -5, True, "5", None):
        assert (await post(mine, "access/lock-after", minutes=bad))[0] == 400
    assert (await post(mine, "access/lock-after", minutes=0))[0] == 200


async def test_a_new_start_of_the_brain_locks(center, aiohttp_client):
    lock, mine, other = center
    again = await aiohttp_client(make_app())
    key = next(iter(lock.open))
    r = await again.get(API, headers={"Cookie": f"{center_lock.COOKIE}={key}"})
    assert r.status == 403


# ---------- the PIN goes


async def test_the_pin_is_removed_while_cards_exist(center):
    lock, mine, other = center
    status, r = await post(mine, "access/pin", pin="")
    assert status == 200 and r["pin"] is False and [c["name"] for c in r["cards"]] == ["Ada"]
    assert await is_open(other)
    # a new PIN: the card opens it again, and only the browser that set the PIN is open
    assert (await post(other, "access/pin", pin="9999"))[0] == 200
    assert await is_open(other) and not await is_open(mine)
    assert (await post(mine, "unlock", card=CARD))[0] == 200


async def test_reset_pin_on_the_command_line(center, capsys, monkeypatch):
    monkeypatch.setattr(config, "SIMULATION", "no-test-mode")  # not this computer's own
    from lab_os.cli import main

    lock, mine, other = center
    for _ in range(5):
        await post(other, "unlock", pin="0000")
    main(["command-center", "reset-pin"])
    assert "The PIN is removed." in capsys.readouterr().out
    # the running brain sees it: open, and the cards are still in the list
    state = await (await other.get(f"{API}/access")).json()
    assert state["pin"] is False and len(state["cards"]) == 1
    main(["command-center", "reset-pin"])
    assert "There is no PIN." in capsys.readouterr().out


async def test_a_damaged_file_stays_locked(center, caplog):
    lock, mine, other = center
    path = config.local_dir() / center_lock.FILE_NAME
    path.write_text("pin: [48215097")
    assert not await is_open(mine)
    assert "reset-pin" in (await wait(other))["said"]
    assert (await post(other, "unlock", pin=PIN))[0] == 400
    assert "48215097" not in caplog.text
    assert "The PIN is removed" in LockFile().reset_pin()
    assert await is_open(other)


async def test_a_lost_key_says_so(center, monkeypatch):
    lock, mine, other = center
    monkeypatch.setenv(center_lock.KEY_NAME, "")
    status, r = await post(other, "unlock", pin=PIN)
    assert status == 400 and "reset-pin" in r["message"]


# ---------- the cards


async def test_a_card_is_renamed_switched_off_and_removed(center):
    lock, mine, other = center
    cid = (await (await mine.get(f"{API}/access")).json())["cards"][0]["id"]
    _, r = await post(mine, "access/card", id=cid, name="  Ada  L. ")
    assert r["cards"] == [{"id": cid, "name": "Ada L.", "opens": True}]
    assert (await post(mine, "access/card", id=cid, name=""))[0] == 400
    await post(mine, "access/card", id=cid, opens=False)
    assert (await post(other, "unlock", card=CARD))[0] == 403
    _, r = await post(mine, "access/card", id=cid, remove=True)
    assert r["cards"] == []
    assert (await post(mine, "access/card", id=cid, remove=True))[0] == 400


async def test_add_a_card_waits_for_a_swipe_and_a_name(center):
    lock, mine, other = center
    status, r = await post(mine, "access/add", id="add-2")
    assert (r["swiped"], lock.waiting) == (False, True)
    assert (await post(mine, "access/add", id="add-2", name="Bo"))[0] == 400  # no card yet
    assert (await post(mine, "access/add", id="add-3"))[0] == 400  # another window
    assert await lock.swipe(CARD)  # the brain's own reader
    _, r = await post(mine, "access/add", id="add-2")
    assert r["swiped"] is False and r["message"] == "This card is already in the list: Ada."
    assert await lock.swipe(OTHER) and not lock.waiting
    assert (await post(mine, "access/add", id="add-2"))[1]["swiped"] is True
    _, r = await post(mine, "access/add", id="add-2", name="Bo", opens=True)
    assert [c["name"] for c in r["cards"]] == ["Ada", "Bo"]
    assert (await post(other, "unlock", card=OTHER))[0] == 200
    # Cancel
    await post(mine, "access/add", id="add-4")
    await post(mine, "access/add", id="add-4", on=False)
    assert not lock.waiting


# ---------- where the swipe comes from


async def test_the_brains_reader_opens_only_a_view_that_waits(center, monkeypatch):
    """A swipe on the start screen with a permitted card only starts the hub."""
    lock, mine, other = center
    app, started, run = mine.server.app, [], {}

    async def fake_run(registry, on_swipe, readers=None):
        run["swipe"] = on_swipe
        readers.reading = {"event5"}
        await asyncio.Event().wait()

    async def hub_swipe():
        started.append(1)

    monkeypatch.setattr("lab_os.hub.live_devices_api.sys.platform", "linux")
    monkeypatch.setattr("lab_os.hub.live_devices_api.card_reader.run", fake_run)
    monkeypatch.setattr(app[HUB_DEVICES], "swipe", hub_swipe)
    task = _card_reader_task(app)
    await anext(task)
    await asyncio.sleep(0)
    await run["swipe"](CARD)
    assert started == [1] and not (await wait(other))["open"]
    # the view waits now
    assert (await wait(other))["card"]["ready"] is True
    await run["swipe"](OTHER)
    r = await wait(other)
    assert not r["open"] and r["said"] == "This card cannot open the Command Center."
    await run["swipe"](CARD)
    assert started == [1] and (await wait(other))["open"] is True
    assert await is_open(other)
    # a view that closed, or that the brain has not heard for some seconds, does not wait
    await post(mine, "access/lock-now")
    await wait(other)
    await wait(other, on=False)
    await run["swipe"](CARD)
    await wait(other)
    lock.clock.t += center_lock.WAITS_S
    await run["swipe"](CARD)
    assert started == [1, 1, 1] and not (await wait(other))["open"]
    with pytest.raises(StopAsyncIteration):
        await anext(task)


async def permit(client, allowed: bool = True) -> dict:
    status, r = await post(client, "access/reader", addresses=[WIN], allowed=allowed)
    assert status == 200
    return r


async def test_a_reader_on_another_computer(center):
    lock, mine, other = center
    ws = await other.ws_connect("/ws/hub-device?device=win-76359", headers=TLS)
    await next_of(ws, "welcome")
    # not permitted (the switch is off at first): it is not asked, and its number is refused
    await wait(other)
    await ws.send_json({"type": "card", "number": CARD})
    await settle(other)
    assert not (await wait(other))["open"] and lock.file.read().wrong == 0
    assert (await permit(mine))["readers"] == [WIN]
    assert (await next_of(ws, "card_wait"))["on"] is True
    assert (await wait(other))["card"]["ready"] is True
    await ws.send_json({"type": "card", "number": OTHER})
    for _ in range(100):
        if (r := await wait(other))["said"]:
            break
        await asyncio.sleep(0.01)
    assert r["said"] == "This card cannot open the Command Center."
    await ws.send_json({"type": "card", "number": CARD})
    assert (await next_of(ws, "card_wait"))["on"] is False  # nothing waits now
    assert (await wait(other))["open"] is True
    # it opens on the brain's computer, not on the computer with the reader
    assert (await other.get(API, headers=TLS)).status == 403
    # nothing waits: the number is refused, and it is no try
    await ws.send_json({"type": "card", "number": OTHER})
    await settle(other)
    assert lock.file.read().wrong == 0
    # the switch goes off while something waits
    await post(mine, "access/lock-now")
    await wait(other)
    assert (await next_of(ws, "card_wait"))["on"] is True
    await post(mine, "unlock", pin=PIN)
    await permit(mine, False)
    assert (await next_of(ws, "card_wait"))["on"] is False
    await ws.close()


async def test_no_number_over_plain_http(center):
    lock, mine, other = center
    await permit(mine)
    ws = await other.ws_connect("/ws/hub-device?device=win-76359", headers=PLAIN)
    await next_of(ws, "welcome")
    assert (await wait(other))["card"]["ready"] is False
    await ws.send_json({"type": "card", "number": CARD})
    await settle(other)
    assert not (await wait(other))["open"]
    state = await (await mine.get(f"{API}/access")).json()  # the switch says how to open https
    assert state["plain"] == {WIN: "https://127.0.0.1:8443/?device=win-76359"}
    await ws.close()


async def test_a_page_that_opens_later_hears_that_something_waits(center):
    lock, mine, other = center
    await permit(mine)
    await wait(other)
    ws = await other.ws_connect("/ws/hub-device?device=win-76359", headers=TLS)
    assert (await next_of(ws, "card_wait"))["on"] is True
    await ws.close()


async def test_a_view_that_closes_ends_the_wait(center, monkeypatch):
    lock, mine, other = center
    monkeypatch.setattr(center_lock, "WAITS_S", 0.05)
    lock.clock = asyncio.get_running_loop().time
    await permit(mine)
    ws = await other.ws_connect("/ws/hub-device?device=win-76359", headers=TLS)
    await next_of(ws, "welcome")
    await wait(other)
    assert (await next_of(ws, "card_wait"))["on"] is True
    assert (await next_of(ws, "card_wait"))["on"] is False
    await ws.close()


# ---------- private data, and the assistant


async def test_no_number_and_no_pin_in_the_log_the_file_or_an_answer(aiohttp_client, caplog):
    caplog.set_level(logging.DEBUG)
    client = await aiohttp_client(make_app())
    said = []
    pin = "48215097"  # long: four digits can be in a port or a hash by chance

    async def send(path, **body):
        said.append(json.dumps((await post(client, path, **body))[1]))

    await send("access/pin", pin=pin)
    await send("access/add", id="add-1", card=CARD)
    await send("access/add", id="add-1", name="Ada")
    await send("access/reader", addresses=[WIN], allowed=True)
    ws = await client.ws_connect("/ws/hub-device?device=win-76359", headers=TLS)
    await ws.send_json({"type": "card", "number": CARD})
    await send("access/lock-now")
    await send("unlock", pin=OTHER)
    await send("unlock", card=OTHER)
    await send("unlock/wait", id="view-1", on=True)
    await ws.send_json({"type": "card", "number": CARD})
    await settle(client)
    await send("unlock/wait", id="view-1", on=True)
    for path in (f"{API}/access", API, f"{API}/activity", "/api/activity", "/api/hub-devices"):
        said.append(await (await client.get(path)).text())
    text = "\n".join([*said, caplog.text, file_text()])
    for secret in (pin, CARD, OTHER):
        assert secret not in text
    kept = yaml.safe_load(file_text())
    assert "hash" not in "".join(said) and kept["pin"].split("$")[1] not in "".join(said)
    await ws.close()


async def test_the_file_is_only_for_the_owner_and_needs_the_key(center, monkeypatch):
    path = config.local_dir() / center_lock.FILE_NAME
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    env = config.env_file().read_text()
    assert center_lock.KEY_NAME in env and center_lock.lock_key() in env
    kept = yaml.safe_load(file_text())
    assert center_lock.fits(f"pin:{PIN}", kept["pin"])
    assert center_lock.make_hash("card:1") != center_lock.make_hash("card:1")  # its own salt
    monkeypatch.setenv(center_lock.KEY_NAME, "another-key")
    assert not center_lock.fits(f"pin:{PIN}", kept["pin"])


async def test_no_ai_tool_unlocks(center):
    from lab_os.hub.server import BRAIN

    lock, mine, other = center
    tools = {t.name for t in mine.server.app[BRAIN].chat.tools.server._tool_manager.list_tools()}
    assert "change_setting" in tools
    assert not [t for t in tools if re.search(r"unlock|pin$|_pin|card", t)]
    # asked to open the Command Center, the assistant opens its page: the unlock view
    views = await (await other.get("/api/hub")).json()
    assert {"id": "command", "title": "Command Center", "page": "/command-center"} in views["views"]


async def test_a_new_name_takes_no_fully_locked_off(aiohttp_client):
    """Any page may rename a device, so it must not change another device's screen lock."""
    from lab_os.hub.screen_locks import FULL, VISITOR, Lock

    hub = make_app()[HUB_DEVICES]
    hub.locks.locks.update(pi=Lock("pi", FULL), desk=Lock("desk", VISITOR))
    await hub.rename("desk", "pi")
    assert hub.locks.locks["pi"].mode == FULL


# ---------- the pages


def swipes(*keys) -> dict:
    """card-keys.js in node: [ms since the last key, key], …; what the page got of them."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node isn't installed")
    module = (SRC / "hub" / "web" / "card-keys.js").as_uri()
    script = f"""import({json.dumps(module)}).then((m) => {{
      let t = 0, timer = null, text = "", got = [];
      const h = m.swipeKeys({{ active: () => true, onSwipe: (n) => got.push(n), now: () => t,
        insert: (s) => (text += s), undo: (c) => text.endsWith(c) && (text = text.slice(0, -1)),
        later: (f, ms) => (timer = {{ f, at: t + ms }}), cancel: () => (timer = null) }});
      const run = (to) => {{ if (timer && timer.at <= to) {{ const f = timer.f; timer = null; f(); }} t = to; }};
      for (const [ms, key] of {json.dumps(keys)}) {{
        run(t + ms);
        let stopped = false;
        h({{ key, preventDefault() {{}}, stopImmediatePropagation() {{ stopped = true; }} }});
        if (!stopped) text += key === "Enter" ? "|" : key.length === 1 ? key : "";
      }}
      run(t + 1000);
      console.log(JSON.stringify({{ text, got }}));
    }})"""  # noqa: E501
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_the_page_tells_a_swipe_from_a_person():
    fast = [[5, k] for k in ";7300451?"]
    assert swipes(*fast, [5, "Enter"]) == {"text": "", "got": ["7300451"]}
    slow = [[200, k] for k in "4821"]
    assert swipes(*slow, [200, "Enter"]) == {"text": "4821|", "got": []}
    # two keys of a person close together: nothing is lost
    assert swipes([200, "4"], [20, "8"], [200, "2"]) == {"text": "482", "got": []}
    # a bank card's data is no plain number, and a word is never held
    assert swipes(*[[5, k] for k in "%B4821=99"], [5, "Enter"])["got"] == []
    assert swipes(*[[5, k] for k in "hello"], [5, "Enter"])["text"] == "hello|"


def test_the_pages_have_the_parts():
    web_dir = SRC / "hub" / "web"
    unlock = (web_dir / "command-center-unlock.html").read_text()
    assert "/web/design/kit.js" in unlock and "data-stop-all" not in unlock  # Stop All stays
    assert '"Or swipe your card"' in (web_dir / "command-center-unlock.js").read_text()
    cc = (web_dir / "command-center.js").read_text()
    for words in (
        "Its Card Reader Opens the Command Center",
        "Set PIN",
        "Change PIN",
        "Remove PIN",
        "Lock After",
        "Add a Card",
    ):
        assert words in cc, words
    assert "Lock Now" in (web_dir / "command-center.html").read_text()
    design = (web_dir / "design.html").read_text()
    # a number leaves the hub's page only while something waits; else the swipe starts the hub
    assert "else if (ok && S.cardWait) D?.card(" in design
    assert "active: () => S.cardWait && " in design
    for page in ("command-center.js", "command-center-unlock.js", "card-keys.js"):
        text = (web_dir / page).read_text()
        assert "console." not in text
