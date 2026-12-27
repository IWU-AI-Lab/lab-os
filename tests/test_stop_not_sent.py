"""STOP that does not reach the brain (issues #751 and #772): with no connection, or with no answer
from the brain in 0.5 s, the page says "STOP not sent". It sends that STOP again only in the 5 s
after the press. Every page sends STOP through /web/stop.js. The brain's answer:
`test_stops.py`."""

import json
import re
import shutil
import subprocess

import pytest
from headless import launch
from playwright.async_api import TimeoutError
from test_ros2_plugin import brain

from lab_os import REPO_ROOT
from lab_os.devices import Registry

SRC = REPO_ROOT / "src/lab_os"
STOP_JS = SRC / "web/stop.js"
NODE = shutil.which("node")
WORDS = "STOP not sent: no answer from the brain. Press STOP on another screen."
SENDS_STOP = re.compile(r"""["']?type["']?\s*:\s*["']stop["']""")
needs_node = pytest.mark.skipif(NODE is None, reason="node isn't installed")


def run(steps: str):
    """Run steps with `s` (the page's STOP), `clock.t` (ms) and `sent` (what went out). `tick(ms)`:
    time passes. `renews`: how often it asked for a new connection, which opens at `back()`.
    `answer(n)`: the brain answers the n-th STOP (else the last one)."""
    script = f"""
      import({json.dumps(STOP_JS.as_uri())}).then(({{ createStop, unsent }}) => {{
        const net = {{ open: true }}, clock = {{ t: 100000 }}, sent = [], out = [], timers = [];
        let renews = 0;
        const post = (m) => net.open && !!sent.push(m);
        const later = (fn, ms) => timers.push({{ fn, at: clock.t + ms }});
        const renew = () => {{ renews++; drop(); }};
        const s = createStop(post, {{ renew, later, now: () => clock.t }});
        const tick = (ms) => {{
          clock.t += ms;
          for (const x of timers.filter((x) => x.at <= clock.t)) {{
            timers.splice(timers.indexOf(x), 1);
            x.fn();
          }}
        }};
        const numbers = () => [...new Set(sent.map((m) => m.number))];
        const answer = (n = 0) => s.received(n ? numbers()[n - 1] : sent.at(-1).number);
        const drop = () => {{ net.open = false; s.closed(); }};
        const back = () => {{ net.open = true; return s.opened(); }};
        const look = () => out.push([sent.length, s.notSent, s.closable]);
        s.opened();
        {steps}
        const named = sent.map((m) => ({{ ...m, number: numbers().indexOf(m.number) + 1 }}));
        console.log(JSON.stringify({{ out, renews, sent: named, raw: sent }}));
      }})"""
    done = subprocess.run([NODE, "-e", script], capture_output=True, text=True, timeout=20)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@needs_node
def test_an_answer_in_time_shows_nothing():
    got = run('s.send({ device: "pi7" }); look(); tick(400); answer(); look(); tick(5000); look();')
    assert got["out"] == [[1, False, False]] * 3 and got["renews"] == 0
    assert got["sent"] == [{"type": "stop", "device": "pi7", "number": 1}]


@needs_node
def test_no_answer_in_half_a_second():
    """The browser thinks that the connection is open, but the network is gone (issue #772)."""
    got = run("""s.send({ device: "pi7" }); tick(499); look(); out.push(renews); tick(1); look();
      out.push(renews); tick(1000); back(); look(); answer(); look();""")
    # the message, a new connection at once, and the same STOP again: then the answer
    assert got["out"] == [
        [1, False, False],
        0,
        [1, True, False],
        1,
        [2, True, True],
        [2, False, False],
    ]
    assert got["sent"] == [{"type": "stop", "device": "pi7", "number": 1}] * 2
    assert got["renews"] == 1


@needs_node
def test_a_slow_answer_opens_only_one_new_connection():
    got = run("s.send(); tick(500); back(); tick(700); look(); answer(); look();")
    assert got["out"] == [[2, True, True], [2, False, False]] and got["renews"] == 1


@needs_node
def test_with_no_connection_the_page_says_it():
    got = run("drop(); s.send(); look(); s.dismiss(); look();")
    assert got["out"] == [[0, True, False]] * 2  # it cannot be closed before a connection


@needs_node
def test_back_after_2_s_it_is_sent_once():
    got = run("""drop(); s.send({ device: "pi7" }); s.send({ device: "pi7" });
      tick(2000); out.push(back()); look(); answer(); look(); drop(); back(); look();""")
    assert got["out"] == [True, [1, True, True], [1, False, False], [1, False, False]]
    assert got["sent"] == [{"type": "stop", "device": "pi7", "number": 1}]


@needs_node
def test_two_stops_with_other_targets_both_go_out():
    got = run("""s.send({ targets: ["a"] }); tick(100); s.send({ targets: ["b"] }); tick(400);
      back(); answer(1); look(); answer(2); look();""")
    assert [(m["targets"], m["number"]) for m in got["sent"]] == [(["a"], 1), (["b"], 2)] * 2
    assert [x[1] for x in got["out"]] == [False, False]
    got = run("""drop(); s.send({ targets: ["a"] }); s.send({ targets: ["b"] }); back();
      answer(1); look(); answer(2); look();""")
    assert [m["targets"] for m in got["sent"]] == [["a"], ["b"]]
    # the answer to one says nothing of the other
    assert [x[1] for x in got["out"]] == [True, False]


@needs_node
@pytest.mark.parametrize("later", [10_000, -10_000], ids=["10 s", "the clock went back"])
@pytest.mark.parametrize("first", ["drop(); s.send();", "s.send(); tick(500);"])
def test_back_after_10_s_it_is_not_sent(first, later):
    got = run(f"""{first} const n = sent.length; clock.t += {later}; out.push(back());
      out.push(s.notSent, s.closable); drop(); back(); out.push(s.notSent, s.closable);
      s.dismiss(); out.push(s.notSent, sent.length - n);""")
    assert got["out"] == [False, True, True, True, True, False, 0]


@needs_node
@pytest.mark.parametrize(
    ("how", "number"),
    [("s.send()", "sent.at(-1).number"), ("s.sent({ number: 'x' })", "'x'")],
    ids=["the button", "A or X"],
)
def test_the_next_stop_that_is_received_ends_the_message(how, number):
    got = run(f"""drop(); s.send(); tick(10000); back(); look(); {how}; look();
      s.received({number}); look();""")
    assert [x[1] for x in got["out"]] == [True, True, False]


@needs_node
def test_a_or_x_goes_out_again_as_a_stop():
    """In the headset the first one is in `xr_input`; the copy is a `stop` with its number."""
    got = run("""s.sent({ targets: ["all"], device: "quest", number: "x" }); tick(500); look();
      back(); s.received("x"); look();""")
    assert got["out"] == [[0, True, False], [1, False, False]]
    assert got["raw"] == [{"type": "stop", "targets": ["all"], "device": "quest", "number": "x"}]


@needs_node
def test_the_headset_shows_the_stops_of_every_link():
    """The VR hub has two connections: a watcher's, and Arm Control's own."""
    got = run("""const other = createStop(() => true, { now: () => clock.t, later, renew() {} });
      other.opened(); other.send(); tick(500); out.push(unsent.notSent, unsent.closable, s.notSent);
      drop(); s.send(); out.push(unsent.closable); back(); answer(); out.push(unsent.notSent);
      unsent.dismiss(); out.push(unsent.notSent);""")
    assert got["out"] == [True, True, False, False, True, False]


@needs_node
def test_the_link_opens_a_new_connection_at_once():
    """link.js with a browser whose old connection never says that it is closed."""
    js = (SRC / "teleop/web/link.js").read_text("utf-8")
    code = js[js.index("const links = {}") :].replace("export ", "")
    script = f"""import({json.dumps(STOP_JS.as_uri())}).then(({{ createStop }}) => {{
      const sockets = [], timers = [], backOn = () => {{}}, showOff = () => {{}};
      globalThis.location = {{ protocol: "http:", host: "x" }};
      globalThis.setTimeout = (fn, ms) => timers.push([fn, ms]);
      globalThis.clearTimeout = () => {{}};
      globalThis.WebSocket = class {{
        static CONNECTING = 0; static OPEN = 1; static CLOSING = 2; static CLOSED = 3;
        readyState = 0; sent = []; constructor() {{ sockets.push(this); }}
        send(m) {{ this.sent.push(JSON.parse(m)); }} close() {{ this.readyState = 2; }}
        open() {{ this.readyState = 1; this.onopen(); }}
      }};
      {code}
      const link = getLink("monitor"), seen = [];
      link.on("close", () => seen.push("close")); link.on("open", () => seen.push("open"));
      sockets[0].open(); link.stops.send({{ targets: ["a"] }});
      timers.shift()[0]();  // 0.5 s, no answer
      const opened = sockets.length, late = timers.length;
      sockets[1].open(); sockets[0].onclose();  // the old one says it only now: nothing happens
      const stops = sockets.map((w) => w.sent.filter((m) => m.type === "stop"));
      const before = link.stops.notSent, number = stops[1][0].number;
      sockets[1].onmessage({{ data: JSON.stringify({{ type: "stop_received", number }}) }});
      console.log(JSON.stringify([opened, late, seen, stops[0], stops[1], before,
        link.stops.notSent, sockets.length, timers.length]));
    }})"""
    done = subprocess.run([NODE, "-e", script], capture_output=True, text=True, timeout=20)
    assert done.returncode == 0, done.stderr
    opened, late, seen, first, again, before, after, sockets, timers = json.loads(done.stdout)
    assert opened == sockets == 2 and late == timers == 0 and seen == ["open", "close", "open"]
    assert first == again and first[0]["targets"] == ["a"] and first[0]["number"]
    assert before and not after


@needs_node
def test_a_and_x_have_a_number_on_arm_control():
    """Each press has its own number, in each frame while the same buttons are down."""
    js = (SRC / "teleop/web/xr.js").read_text("utf-8")
    code = js[js.index("    const down = new Set(") : js.index("    xrScene.updateHands(hands")]
    script = f"""let n = 0, up = true;
      const ALL = "all", out = [], t = 0, source = "controllers", sent = {{}}, feed = {{}};
      const stopNumber = () => `n${{++n}}`, armNames = () => ["arm"];
      const link = {{ send: (m) => (out.push(m.stop || ""), up) }};
      const sentStop = (_link, targets, number) => out.push(["sent", ...targets, number]);
      const pressStop = (targets, number) => out.push(["press", ...targets, number]);
      const step = function (right, left) {{
        const hand = (a) => ({{ buttons: {{ a }} }});
        const hands = {{ right: hand(right), left: hand(left) }};
        {code}
      }}.bind({{ aWas: new Set(), stopNo: "" }});
      step(false, false); step(true, false); step(true, false); step(true, true);
      step(false, true); step(true, false); step(false, false);
      up = false; step(false, true);
      console.log(JSON.stringify(out));"""
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [
        "",
        *["n1", ["sent", "arm", "n1"]],
        "n1",  # held
        *["n2", ["sent", "all", "n2"]],
        "",  # X stays down: no longer the press of both
        *["n3", ["sent", "arm", "n3"]],
        "",
        *["n4", ["press", "arm", "n4"]],  # no connection: as the STOP button
    ]


def test_every_page_sends_stop_through_the_shared_function():
    files = [p for p in SRC.rglob("*") if p.suffix in (".js", ".html") and "vendor" not in p.parts]
    found = {
        p.relative_to(SRC).as_posix() for p in files if SENDS_STOP.search(p.read_text("utf-8"))
    }
    # voice.js: the "stop" of /ws/voice ends the assistant's answer, not a robot; live.js: the
    # "stop" of /ws/live ends the call of the live mode
    assert found == {"web/stop.js", "web/voice.js", "web/live.js"}


@needs_node
@pytest.mark.parametrize("closable", [False, True])
def test_arm_controls_status_box_in_the_headset_says_it(closable):
    script = f"""Promise.all([import({json.dumps((SRC / "web/words.js").as_uri())}),
        import({json.dumps((SRC / "teleop/web/status-text.js").as_uri())})]).then(([w, m]) => {{
      const note = {{ rows: w.STOP_NOT_SENT_ROWS, closable: {json.dumps(closable)} }};
      console.log(JSON.stringify([w.STOP_NOT_SENT,
        m.panelText(null, false, "controllers", false, null, note)])); }})"""
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True)
    words, box = json.loads(out.stdout)
    assert words == WORDS and f"{box['state']} {box['hint'][0]}" == WORDS
    assert box["level"] == "problem"
    assert box["hint"][1:] == (["Press here to close"] if closable else [])


# the page's connections to the brain, held here: no new one opens while `down` is true. `lose()`:
# the network is gone, and the browser still thinks that the connections of now are open. The times
# are the page's own `Date.now()`, the clock of stop.js: `pressed` (each STOP), `opened` (the shared
# connection: link.js sends its first `watch` in `onopen`, just before stop.js sends the STOPs
# again; no other connection sends one), `sent` (`live`: not into a lost network) and `answers`
SOCKETS = """(() => {
  const Real = WebSocket, all = [], dead = new Set(), told = new Set();
  window.net = { down: false, pressed: [], opened: [], sent: [], answers: [],
    drop() { this.down = true; for (const w of all) w.close(); },
    lose() { this.down = true; for (const w of all) dead.add(w); },
    press(selector) { this.pressed.push(Date.now()); document.querySelector(selector).click(); } };
  window.WebSocket = class extends Real {
    constructor(url) {
      super(net.down ? "ws://127.0.0.1:9/" : url);
      all.push(this);
      this.addEventListener("message", (e) => {
        if (String(e.data).includes('"stop_received"'))
          net.answers.push({ at: Date.now(), number: JSON.parse(e.data).number });
      });
    }
    send(m) {
      const at = Date.now(), live = !dead.has(this), text = String(m);
      if (text.includes('"watch"') && !told.has(this)) { told.add(this); net.opened.push(at); }
      if (text.includes('"stop"')) net.sent.push({ at, live, msg: JSON.parse(m) });
      if (live) super.send(m);
    }
  };
})()"""
NOTE = """(text) => { const n = document.querySelector('#stop-note');
  const r = n?.getBoundingClientRect();
  return !!r && r.width > 0 && r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight
    && n.querySelector('span').textContent === text; }"""
HIDDEN = "() => document.querySelector('#stop-note').hidden"
CLOSABLE = """() => !document.querySelector('#stop-note').hidden
  && !document.querySelector('#stop-note button').hidden"""
BACK = "() => net.opened.some((at) => at >= net.pressed[0])"
PRESS = "net.press('#stop, .stop-all')"
# press STOP with no connection; the network is back after `ms`. How many STOPs went out at once?
PRESS_AND_BACK = f"""(ms) => {{ {PRESS}; setTimeout(() => {{ net.down = false; }}, ms);
  return net.sent.length; }}"""
RESEND_MS = 5000  # as in stop.js
# The page reads the clock some ms after `pressed` and after `opened`. So between 4.75 s and 5.25 s
# both results are right, and what the page did says which one the test must see.
SLACK_MS = 250
SLOW_MS = 60_000  # a slow computer reads the brain's answer many seconds late (docs/dev/GOTCHAS.md)


async def times(page) -> str:
    """What happened in the page and when, for the message of a test that fails."""
    net = await page.evaluate("JSON.parse(JSON.stringify(net))")
    start = net["pressed"][0] if net["pressed"] else 0
    now = await page.evaluate("Date.now()")

    def ms(ats):
        return ", ".join(f"{at - start} ms" for at in ats) or "never"

    lost = [x["at"] for x in net["sent"] if not x["live"]]
    return (
        f"from the first press: presses {ms(net['pressed'])}; connection {ms(net['opened'])}; "
        f"STOP out {ms(x['at'] for x in net['sent'] if x['live'])}; STOP lost {ms(lost)}; "
        f"answers {ms(x['at'] for x in net['answers'])}; now {now - start} ms"
    )


async def wait(page, js: str, what: str, timeout: int = SLOW_MS) -> None:
    try:
        await page.wait_for_function(js, timeout=timeout)
    except TimeoutError:
        pytest.fail(f"not in {timeout / 1000:g} s: {what}. {await times(page)}")


async def stops_out(page) -> list[dict]:
    """The STOPs that went out to the brain."""
    return await page.evaluate("net.sent.filter((x) => x.live).map((x) => x.msg)")


async def open_page(browser, server, path):
    page = await browser.new_page(viewport={"width": 800, "height": 480})
    await page.add_init_script(SOCKETS)
    await page.goto(f"http://127.0.0.1:{server.port}{path}", wait_until="load")
    await wait(page, "() => net.opened.length > 0", "the page's first connection")
    await page.wait_for_timeout(500)  # its scripts have run
    return page


async def stays_unsent(page) -> None:
    """The connection came back too late: no STOP goes out, and the note stays with its ×."""
    for _ in range(2):
        assert await stops_out(page) == [], await times(page)
        assert await page.evaluate(NOTE, WORDS), await times(page)
        assert await page.evaluate(CLOSABLE), await times(page)
        await page.wait_for_timeout(1000)


async def back_in_time_or_too_late(page, press: str) -> None:
    """The network is back. The page has only two right results: its connection came back within
    5 s of the press, or later (issue #807)."""
    await wait(page, BACK, "the page's connection after the press")
    age = await page.evaluate("net.opened.find((at) => at >= net.pressed[0]) - net.pressed[0]")
    at_the_limit = abs(age - RESEND_MS) <= SLACK_MS
    in_time = bool(await stops_out(page)) if at_the_limit else age < RESEND_MS
    if in_time:
        await wait(page, HIDDEN, "the note goes away")
        assert len(await stops_out(page)) == 1, await times(page)
        return
    await stays_unsent(page)
    old = await page.evaluate("net.sent.map((x) => x.msg.number)")
    await page.evaluate(press)
    await wait(page, HIDDEN, "the note goes away after the second press")
    out = await stops_out(page)
    # one STOP has one number. With no answer in 0.5 s the page sends that STOP one more time, and
    # the brain counts it once: a computer that is slow enough to come here can need it
    assert len({m["number"] for m in out}) == 1 and len(out) <= 2, await times(page)
    assert out[0]["number"] not in old, await times(page)


@pytest.mark.parametrize(
    "path",
    [
        "/arm-control",
        "/webcam",
        "/monitor",
        "/monitor/so101",
        "/ai",
        "/remote",
        "/raspbot",
        "/monitor/raspbot",
        "/ros2",
    ],
)
async def test_every_page_with_stop_says_it(aiohttp_server, path):
    server = await aiohttp_server(brain(Registry({}), ("so101", "raspbot", "ros2")))
    p, browser = await launch("--enable-unsafe-swiftshader")
    try:
        page = await open_page(browser, server, path)
        await page.evaluate("net.drop()")
        await page.wait_for_timeout(300)
        # the network is back 0.6 s after the press: the page has then asked for its one new
        # connection (0.5 s), so the STOP goes out only one time, also on a slow computer
        assert await page.evaluate(PRESS_AND_BACK, 600) == 0, await times(page)
        assert await page.evaluate(NOTE, WORDS), await times(page)
        await back_in_time_or_too_late(page, PRESS)
    finally:
        await browser.close()
        await p.stop()


async def test_a_connection_back_after_6_s_sends_no_stop(aiohttp_server):
    """An old STOP must not surprise a person: the note stays until a person closes it."""
    server = await aiohttp_server(brain(Registry({}), ("so101", "raspbot", "ros2")))
    p, browser = await launch("--enable-unsafe-swiftshader")
    try:
        page = await open_page(browser, server, "/raspbot")
        await page.evaluate("net.drop()")
        await page.wait_for_timeout(300)
        assert await page.evaluate(PRESS_AND_BACK, 6000) == 0, await times(page)
        assert await page.evaluate(NOTE, WORDS), await times(page)
        await wait(page, BACK, "the page's connection after the press")
        await stays_unsent(page)
        await page.click("#stop-note button")
        assert await page.evaluate(HIDDEN), await times(page)
        assert await stops_out(page) == [], await times(page)
    finally:
        await browser.close()
        await p.stop()


async def test_a_page_whose_network_is_gone_says_it_in_half_a_second(aiohttp_server):
    """The Wi-Fi drops and the browser does not know it yet (issue #772)."""
    server = await aiohttp_server(brain(Registry({}), ("so101", "raspbot", "ros2")))
    p, browser = await launch("--enable-unsafe-swiftshader")
    try:
        page = await open_page(browser, server, "/monitor/raspbot")
        await page.evaluate("net.lose()")
        press = "net.press('.stop-all')"
        # the press and the look in one step: a slow computer can need 0.5 s between two steps
        shown = await page.evaluate(f"(text) => {{ {press}; return ({NOTE})(text); }}", WORDS)
        assert not shown, await times(page)
        await wait(page, f"() => ({NOTE})({json.dumps(WORDS)})", "the note appears", 2_000)
        await page.evaluate("net.down = false")  # the network is back
        first = await page.evaluate("net.sent[0].msg")
        assert first["number"]
        await back_in_time_or_too_late(page, press)
        if await page.evaluate("net.pressed.length") == 1:  # in time: the same STOP again
            assert await stops_out(page) == [first], await times(page)
    finally:
        await browser.close()
        await p.stop()
