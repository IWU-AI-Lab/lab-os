"""STOP with no connection to the brain (issue #751): the page says "STOP not sent", and it sends
that STOP only when the connection comes back within 5 s. Every page sends STOP
through /web/stop.js."""

import json
import re
import shutil
import subprocess

import pytest
from headless import launch
from test_ros2_plugin import brain

from lab_os import REPO_ROOT
from lab_os.devices import Registry

SRC = REPO_ROOT / "src/lab_os"
STOP_JS = SRC / "web/stop.js"
NODE = shutil.which("node")
WORDS = "STOP not sent: no connection to the brain. Press STOP on another screen."
SENDS_STOP = re.compile(r"""["']?type["']?\s*:\s*["']stop["']""")
needs_node = pytest.mark.skipif(NODE is None, reason="node isn't installed")


def run(steps: str):
    """Run steps with `s` (the page's STOP), `clock.t` (ms) and `sent` (what went out)."""
    script = f"""
      import({json.dumps(STOP_JS.as_uri())}).then(({{ createStop }}) => {{
        const net = {{ open: true }}, clock = {{ t: 1000 }}, sent = [], out = [];
        const post = (m) => net.open && !!sent.push(m);
        const s = createStop(post, {{ now: () => clock.t }});
        const drop = () => {{ net.open = false; s.closed(); }};
        const back = () => {{ net.open = true; return s.opened(); }};
        const look = () => out.push([sent.length, s.notSent, s.closable]);
        s.opened();
        {steps}
        console.log(JSON.stringify({{ out, sent }}));
      }})"""
    done = subprocess.run([NODE, "-e", script], capture_output=True, text=True, timeout=20)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@needs_node
def test_with_a_connection_stop_goes_out():
    got = run('s.send({ device: "pi7" }); look();')
    assert got == {"out": [[1, False, False]], "sent": [{"type": "stop", "device": "pi7"}]}


@needs_node
def test_with_no_connection_the_page_says_it():
    got = run("drop(); s.send(); look(); s.dismiss(); look();")
    assert got["out"] == [[0, True, False]] * 2  # it cannot be closed before a connection


@needs_node
def test_back_after_2_s_it_is_sent_once():
    got = run("""drop(); s.send({ device: "pi7" }); s.send({ device: "pi7" });
      clock.t += 2000; out.push(back()); look(); drop(); back(); look();""")
    assert got["out"] == [True, [1, False, False], [1, False, False]]
    assert got["sent"] == [{"type": "stop", "device": "pi7"}]


@needs_node
@pytest.mark.parametrize("later", [10_000, -10_000], ids=["10 s", "the clock went back"])
def test_back_after_10_s_it_is_not_sent(later):
    got = run(f"""drop(); s.send(); clock.t += {later}; out.push(back()); look();
      drop(); back(); look(); s.dismiss(); look();""")
    assert got["out"] == [False, [0, True, True], [0, True, True], [0, False, False]]


@needs_node
@pytest.mark.parametrize("how", ["s.send()", "s.went()"], ids=["the button", "A or X"])
def test_the_next_stop_that_goes_out_ends_the_message(how):
    got = run(f"drop(); s.send(); clock.t += 10000; back(); look(); {how}; look();")
    assert [x[1] for x in got["out"]] == [True, False]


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


# the page's connections to the brain, held here: no new one opens while `down` is true
SOCKETS = """(() => {
  const Real = WebSocket, all = [];
  window.net = { down: false, sent: [],
    drop() { this.down = true; for (const w of all) w.close(); } };
  window.WebSocket = class extends Real {
    constructor(url) { super(net.down ? "ws://127.0.0.1:9/" : url); all.push(this); }
    send(m) { if (String(m).includes('"stop"')) net.sent.push(JSON.parse(m)); super.send(m); }
  };
})()"""
NOTE = """(text) => { const n = document.querySelector('#stop-note');
  const r = n?.getBoundingClientRect();
  return !!r && r.width > 0 && r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight
    && n.querySelector('span').textContent === text; }"""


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
        page = await browser.new_page(viewport={"width": 800, "height": 480})
        await page.add_init_script(SOCKETS)
        await page.goto(f"http://127.0.0.1:{server.port}{path}", wait_until="load")
        await page.wait_for_timeout(500)  # its scripts have run
        await page.evaluate("net.drop()")
        await page.wait_for_timeout(300)
        await page.evaluate("document.querySelector('#stop, .stop-all').click()")
        assert await page.evaluate(NOTE, WORDS)
        assert await page.evaluate("net.sent.length") == 0
        await page.evaluate("net.down = false")  # back within 5 s
        await page.wait_for_function(
            "() => document.querySelector('#stop-note').hidden", timeout=10_000
        )
        assert await page.evaluate("net.sent.length") == 1
    finally:
        await browser.close()
        await p.stop()
