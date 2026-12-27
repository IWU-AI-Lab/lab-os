"""The hub in VR (/xr): its JavaScript modules are all served, and nothing comes from the internet.

The scene itself is tested in a browser with Meta's emulated Quest (iwer; docs/guides/quest-setup.md
→ "Testing without a headset"). These checks catch a broken import or a CDN link before that.
"""

import json
import re

from test_hub_server import SRC, make_app

IMPORT = re.compile(
    r"""(?:import|export)\s[^;]*?from\s+["']([^"']+)["']|import\(\s*["']([^"']+)["']\s*\)"""
)


async def _module_graph(client, entry: str) -> dict[str, str]:
    """Every module reachable from `entry` by static or dynamic imports: url → source."""
    seen: dict[str, str] = {}
    todo = [entry]
    while todo:
        url = todo.pop()
        if url in seen:
            continue
        res = await client.get(url)
        assert res.status == 200, f"{url} is imported but not served"
        seen[url] = await res.text()
        for a, b in IMPORT.findall(seen[url]):
            spec = a or b
            if spec == "three" or spec.startswith("three/"):  # the import map in xr.html: vendored
                continue
            if spec.startswith("."):
                base = url.rsplit("/", 1)[0]
                parts = []
                for p in f"{base}/{spec}".split("/"):
                    if p == "..":
                        parts.pop()
                    elif p != ".":
                        parts.append(p)
                spec = "/".join(parts)
            if not spec.startswith("/web/vendor/three/"):  # three's own files: vendored, not ours
                todo.append(spec)
    return seen


async def test_the_vr_hub_loads_only_its_own_files(aiohttp_client):
    client = await aiohttp_client(make_app())
    page = await (await client.get("/xr")).text()
    assert '<script type="module" src="/hub/xr-hub.js">' in page
    assert '"three": "/web/vendor/three/three.module.js"' in page
    graph = await _module_graph(client, "/hub/xr-hub.js")
    ours = ("stars", "core", "hub", "panels", "pointer", "modules", "ask")
    parts = {f"/hub/xr/{m}.js" for m in ours}
    parts |= {"/static/arm/arm-model.js", "/web/voice.js"}  # the holograms' arm, voice
    assert parts <= set(graph)
    for url, src in [("/xr", page), *graph.items()]:  # works offline: no internet-loaded code
        assert not re.search(r"""["'](https?:)?//""", src), f"{url} loads from the internet"


async def test_the_vr_jump_follows_the_theme_and_keeps_its_stars(aiohttp_client):
    """The jump's timings come from the theme (as on the screen), and the waiting stars are the ones
    that jump: starting it must not re-deal the field, or the lines don't grow out of the stars you
    were looking at (the builder, 2026-11-12)."""
    client = await aiohttp_client(make_app())
    hub = await (await client.get("/hub/xr-hub.js")).text()
    assert "theme.startup?.hyperspace" in hub and "HY.ramp_s" in hub and "HY.brake_s" in hub
    start_jump = hub.split("startJump(now) {", 1)[1].split("\n  }", 1)[0]
    assert "spawn" not in start_jump
    stars = await (await client.get("/hub/xr/stars.js")).text()
    assert "pow(along, 1.8)" in stars  # faint tail → bright head, like design.html's drawStars


async def test_the_trigger_presses_what_you_point_at(aiohttp_client):
    """On the hub the trigger no longer replays the jump (the builder, 2026-11-12): it presses what
    the controller or hand points at; only ⏻ goes back to the start screen."""
    client = await aiohttp_client(make_app())
    hub = await (await client.get("/hub/xr-hub.js")).text()
    press = hub.split("press(now, hit) {", 1)[1].split("\n  }", 1)[0]
    # ⏻'s menu → "Back to the start screen"
    assert 'r === "power") this.toIgnite();' in press
    assert 'r === "exit") this.leave()' in press  # ⏻'s menu → Exit
    assert press.count("this.toIgnite()") == 1
    assert "e.inputSource.handedness" in hub  # each controller presses what its own ray is on


async def test_the_vr_callouts_read_the_same_facts_as_the_screen(aiohttp_client):
    client = await aiohttp_client(make_app())
    hub = await (await client.get("/hub/xr-hub.js")).text()
    # the live device list, as the flat hub (quick job 157)
    for api in ("/api/project", "/api/spend", "/api/commits?days=30", "/api/live-devices"):
        assert api in hub, api
    panels = await (await client.get("/hub/xr/panels.js")).text()
    for title in ("Current Project", "AI Spend", "Commits", "Devices"):
        assert title in (await (await client.get("/hub/xr/hub.js")).text()), title
    assert "get available()" in panels  # hidden when the brain has no facts


async def test_the_vr_modules(aiohttp_client):
    """Arm Control runs the Arm Control page's own XR session code inside the hub's session (one
    copy of the controller handling): it opens as a module, like Monitor and AI Control (quick job
    97; from 2026-11-21 to 11-23 it left VR for the teleop page). Monitor and AI Control are
    watch-only holograms with STOP; Training (LeLab on the desktop) has no VR version, so no button
    (decision 2026-11-12, the builder)."""
    client = await aiohttp_client(make_app())
    teleop = await (await client.get("/static/xr.js")).text()
    assert "export class TeleopSession" in teleop and "export function armStyle" in teleop
    mods = await (await client.get("/hub/xr/modules.js")).text()
    module = mods.split("export class TeleopModule", 1)[1].split("\n}\n", 1)[0]
    assert 'import("/static/xr.js")' in module and 'getLink("input")' in module
    assert "new TeleopSession(link" in module and "this.style = armStyle()" in module
    assert 'type: "hello"' in module and "deviceName()" in module  # who has control, by name
    assert "this.tele?.end()" in module  # closing it: session_end, the arm freezes
    vr_list = mods.split("export const VR_MODULES = {", 1)[1].split("};", 1)[0]
    assert "teleop" in vr_list and "monitor" in vr_list and "ai:" in vr_list
    assert "training" not in vr_list
    hub = await (await client.get("/hub/xr/hub.js")).text()
    assert "new TeleopModule({ ar: this.ar, refType: this.refType })" in hub
    assert "onTeleop" not in hub
    assert 'getLink("monitor")' in mods and "resumePlane(" in mods  # STOP and Resume (issue #750)
    page = await (await client.get("/xr")).text()
    assert '"three/examples/jsm/"' in page  # the arm's URDF loader needs it
    assert 'id="teleop"' not in page  # the teleop page no longer opens over the VR hub
    main = await (await client.get("/hub/xr-hub.js")).text()
    assert "openTeleop" not in main
    assert "show.hub.module.view.frame(performance.now(), frame, ref)" in main
    assert 'show.hub.module?.id === "teleop" && key === "left") return' in main  # the clutch
    assert "show.hub.closeModule(clockNow())" in main  # leaving VR: the arm freezes


async def test_asking_in_vr(aiohttp_client):
    """Push-to-talk on the ask line (hold the trigger), the wake word on the headset's microphone,
    and turns heard by another screen shown too (decision 2026-11-12, the builder)."""
    client = await aiohttp_client(make_app())
    hub = await (await client.get("/hub/xr-hub.js")).text()
    assert '"selectstart"' in hub and '"selectend"' in hub and "ask.pressStart(" in hub
    ask = await (await client.get("/hub/xr/ask.js")).text()
    assert 'import("/web/voice.js")' in ask and 'V.press("ask")' in ask
    assert "this.V.wake(" in ask and 'fetch("/api/chat"' in ask
    # the microphone is asked for on the page, not in VR (a prompt there is easy to miss) and not
    # right before requestSession (it would use up the click that enters VR)
    before = hub.split("navigator.xr.requestSession(", 1)[0].rsplit("async function start(", 1)[1]
    assert "getUserMedia" not in before
    assert "Allow the microphone" in hub


def test_glows_never_cover_the_room_in_ar():
    """Quick job 10: additive blending also wrote opacity, so in AR a dim or black glow (the
    network's links waiting before the jump, faint stars) covered the room as a dark clump. Every
    glow uses GLOW (xr/draw.js), which adds light and leaves the opacity alone."""
    xr = SRC / "hub/web/xr"
    draw = (xr / "draw.js").read_text()
    assert "blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor" in draw
    for f in sorted(xr.glob("*.js")):
        assert "AdditiveBlending" not in f.read_text(), f"{f.name}: use GLOW from draw.js"


async def test_the_vr_hub_turns_off_when_the_brain_does_not_answer(aiohttp_client):
    """Quick job 78 (lab check S.4): a Quest that missed the "brain_off" message could still
    start the startup and open an empty hub. The hub in VR now also turns off when the brain
    doesn't answer: when you enter VR or AR, at a press after a quiet time, and after two failed
    status reads."""
    client = await aiohttp_client(make_app())
    hub = await (await client.get("/hub/xr-hub.js")).text()
    press = hub.split("press(now, hit) {", 1)[1].split("\n  }\n", 1)[0]
    # Exit works even when lab-os is off; nothing else does; an unsure press asks the brain first
    assert press.index('"exit"') < press.index("if (this.off) return")
    assert press.index("this.unsure()") < press.index('this.phase === "ignite"')
    assert 'getJSON("/api/status")' in press and "turnOff({ lost: true })" in press
    assert "++show.misses >= LOST_READS" in hub  # the background check, in poll()
    assert "if (!show.facts.status) show.turnOff({ lost: true })" in hub  # entering with no brain
    assert "AbortSignal.timeout(" in hub  # a read can't hang
    off = await (await client.get("/hub/xr/off.js")).text()
    assert "lab-os is not reachable" in off and "new ExitButton()" in off


async def test_exit_is_on_every_page_of_the_vr_hub(aiohttp_client):
    """Quick job 78: Exit leaves VR or AR; it sits on the stage (not in the hub's group, which a
    module hides) and is a target on every page."""
    client = await aiohttp_client(make_app())
    hub = await (await client.get("/hub/xr-hub.js")).text()
    # in the hub's place (issue #611: it moves with the hub), not in the hub's group
    assert "this.place.add(this.exit.mesh)" in hub and "this.hub.group.add(this.exit" not in hub
    assert "[...this.hub.targets(), this.exit.mesh]" in hub
    assert "session.end()" in hub
    mods = await (await client.get("/hub/xr/modules.js")).text()
    assert "export class ExitButton" in mods and 'kind: "exit"' in mods


async def test_settings_in_vr_and_a_larger_hub(aiohttp_client):
    """Quick job 60: ⚙ in the strip opens Settings in VR, with the screens' groups (This Device
    first, then the brain's sections from /api/settings), saved through the same APIs; Back or B
    closes it. The whole hub is ~15 % larger, with the core at its distance."""
    client = await aiohttp_client(make_app())
    hub = await (await client.get("/hub/xr/hub.js")).text()
    assert "export const HUB_SCALE = 1.15" in hub and "this.group.scale.setScalar(HUB_SCALE)" in hub
    assert 'kind: "settings"' in hub and "this.openSettings(now)" in hub
    assert 'if (this.mode === "settings") return [this.settings.mesh, this.setBar.mesh]' in hub
    assert 'else if (this.mode === "settings") this.closeSettings(now)' in hub  # B
    graph = await _module_graph(client, "/hub/xr-hub.js")
    assert "/hub/xr/settings.js" in graph
    page = graph["/hub/xr/settings.js"]
    assert 'fetch("/api/settings"' in page and "setPref(" in page  # the brain's, this device's
    assert '{ id: "device", title: "This Device"' in page
    assert "Change it on a screen" in page  # text, colours and lists: no keyboard in VR


async def test_power_opens_a_menu_with_exit_on_every_page(aiohttp_client):
    """The builder, 2026-11-20: ⏻ on every page of the hub in VR opens a menu with Exit. Issue
    #450: one ⏻, under the core (the way out, also on the details pages and Settings); the strip has
    none. A module's tab has its own ⏻ (the hub hides while a module is open); the open menu is the
    only thing to press; B closes it."""
    client = await aiohttp_client(make_app())
    hub = await (await client.get("/hub/xr/hub.js")).text()
    assert "if (this.menu.mesh.visible) return [this.menu.mesh]" in hub
    assert "return [this.page.mesh, this.pageBar.mesh]" in hub
    assert "return [this.settings.mesh, this.setBar.mesh]" in hub
    assert "this.power" not in hub and "i-power" not in hub  # the strip has no ⏻
    show = await (await client.get("/hub/xr-hub.js")).text()
    assert "[...this.hub.targets(), this.exit.mesh]" in show  # the way out on every hub page
    assert 'if (w.kind === "power") { this.sfx.blip(); this.openMenu(hit.obj)' in hub
    assert "if (this.menu.mesh.visible) return this.closeMenu();" in hub  # B
    mods = await (await client.get("/hub/xr/modules.js")).text()
    assert "export class PowerMenu" in mods and '["exit", "i-headset", "Exit"]' in mods
    # quick job 157: the tab has the way out (⏻, EXIT, ×) from xr/way.js
    tab = mods.split("class ModuleTab", 1)[1].split("class ", 1)[0]
    assert "wayAt(" in tab and "drawWay(" in tab
    way = await (await client.get("/hub/xr/way.js")).text()
    assert '"power"' in way and '"exit"' in way and '"back"' in way


QUEST_UA = (
    "Mozilla/5.0 (X11; Linux x86_64; Quest 3) AppleWebKit/537.36 OculusBrowser/38.0 Chrome/130"
)


async def test_a_quest_gets_the_start_page_first(aiohttp_client):
    """The builder, 2026-11-21: a Quest opening the hub gets three choices in the middle (Enter VR,
    Enter AR, the hub in the browser), not the idle page. ?flat=1 is the hub in the browser."""
    client = await aiohttp_client(make_app())
    for path in ("/", "/design"):
        page = await (await client.get(path, headers={"User-Agent": QUEST_UA})).text()
        assert 'id="vr"' in page and 'id="ar"' in page and 'id="flat"' in page, path
        flat = await (await client.get(f"{path}?flat=1", headers={"User-Agent": QUEST_UA})).text()
        assert 'id="vr"' not in flat, path
    desk = await (await client.get("/design")).text()  # a computer: the hub, as before
    assert 'id="vr"' not in desk
    main = await (await client.get("/hub/xr-hub.js")).text()
    assert "Insecure origins treated as secure" in main  # over Wi-Fi: how to make VR possible


async def test_the_hub_installs_as_an_app(aiohttp_client):
    """The builder, 2026-11-21: a bookmark or an app icon instead of typing in the headset."""
    client = await aiohttp_client(make_app())
    res = await client.get("/manifest.webmanifest")
    assert res.status == 200 and res.content_type == "application/manifest+json"
    m = await res.json()
    assert m["start_url"] == "/" and m["display"] == "standalone"
    for icon in m["icons"]:
        assert (await client.get(icon["src"])).status == 200
    for path in ("/", "/design", "/xr"):
        assert 'rel="manifest"' in await (await client.get(path)).text(), path


def test_the_teleop_page_has_the_headset_options():
    """The builder, 2026-11-21: Arm Control opens the Arm Control page on every hub version; there
    you choose relative or 1:1 and the rest, then Enter VR or Enter AR, each doing what it says.
    Desktop control can't be chosen in a headset."""
    from test_hub_server import SRC

    web = SRC / "teleop" / "web"
    page = (web / "index.html").read_text()
    for el in ('id="enter"', 'id="enter-ar"', 'id="mode-set"', 'id="speed-set"', 'id="xr-style"',
               'id="xr-place-reset"'):  # fmt: skip
        assert el in page, el
    xr = (web / "xr.js").read_text()
    # a button this device can't use is hidden, with one dim line (quick job 155)
    assert 'offer(ar, hasAR, "immersive-ar")' in xr and 'offer(vr, hasVR, "immersive-vr")' in xr
    assert "btn.hidden = !ok" in xr and 'id="xr-none"' in page
    assert "STYLE_KEY" in xr and "localStorage.removeItem(PLACE_KEY)" in xr
    tp = (web / "teleop-page.js").read_text()
    assert "if (isHeadset())" in tp and 'd.dataset.unavailable = "1"' in tp  # test_teleop_buttons


def _options(call: str):
    """Run xr/teleop-options.js (no imports) with node and return what `call` gives."""
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if node is None:
        pytest.skip("node isn't installed")
    url = (SRC / "hub/web/xr/teleop-options.js").as_uri()
    script = f"import({json.dumps(url)}).then(m => console.log(JSON.stringify({call})))"
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


STATUS = {"speed_scale": 0.5, "max_speed_scale": 0.8, "mode": "relative",
          "modes": ["relative", "one_to_one"], "one_to_one_deg_per_s": 180}  # fmt: skip


def test_the_vr_teleop_options_are_the_teleop_pages():
    """Quick job 102: the hub's VR and AR Arm Control has the Arm Control page's options for the
    headset: the speed (5 % a step, up to the venue's cap), relative or 1:1 (only where the brain
    offers it), the 3D arm's look, and putting the 3D arm back."""
    rows = _options(f"m.optionRows({json.dumps(STATUS)}, 'stick')")
    assert [r["key"] for r in rows] == ["speed", "mode", "auto", "style", "place"]
    speed, mode, _, style, _ = rows
    assert speed["value"] == "50%" and speed["can"] == {"minus": True, "plus": True}
    enabled = [c["value"] for c in mode["choices"] if c["enabled"]]
    assert enabled == ["relative", "one_to_one", "hands"]
    assert style["value"] == "stick"
    only = _options(f"m.optionRows({json.dumps(STATUS | {'modes': ['relative']})})")
    assert [c["enabled"] for c in only[1]["choices"]] == [True, False, True]
    assert "1:1 is off in this venue" in only[1]["help"]
    at_cap = _options(f"m.optionRows({json.dumps(STATUS | {'speed_scale': 0.8})})")
    assert at_cap[0]["can"]["plus"] is False
    msg = _options(f"m.optionMessage('speed', 'plus', null, {json.dumps(STATUS)})")
    assert msg == {"type": "set_speed", "speed_scale": 0.55}
    capped = STATUS | {"speed_scale": 0.78}
    assert _options(f"m.optionMessage('speed', 'plus', null, {json.dumps(capped)})") == {
        "type": "set_speed",
        "speed_scale": 0.8,
    }
    assert _options(f"m.optionMessage('mode', 'pick', 'one_to_one', {json.dumps(STATUS)})") == {
        "type": "set_mode",
        "mode": "one_to_one",
    }
    no_1to1 = STATUS | {"modes": ["relative"]}
    assert _options(f"m.optionMessage('mode', 'pick', 'one_to_one', {json.dumps(no_1to1)})") is None
    assert _options("m.optionMessage('speed', 'plus', null, null)") is None  # no brain yet


def _hand_choice(call: str):
    """Run teleop/web/hand-choice.js (no imports) with node and return what `call` gives."""
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if node is None:
        pytest.skip("node isn't installed")
    url = (SRC / "teleop/web/hand-choice.js").as_uri()
    script = f"import({json.dumps(url)}).then(m => console.log(JSON.stringify({call})))"
    out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_a_lost_pinch_hand_is_lost_tracking():
    """Issue #628: the left hand's pinch is the clutch. While that hand is out of view, the right
    hand is sent without a position, so the brain waits for a new pinch."""
    hands = '{"left": {"pos": null}, "right": {"pos": [1, 2, 3], "quat": [0, 0, 0, 1], "grip": 0}}'
    lost = {"pos": None, "quat": None, "grip": 0}
    assert _hand_choice(f"m.pinchInView({hands}, undefined)")["right"] == lost
    assert _hand_choice(f"m.pinchInView({hands}, {{pos: null}})")["right"] == lost
    seen = _hand_choice(f"m.pinchInView({hands}, {{pos: [0, 1, 0]}})")
    assert seen["right"]["pos"] == [1, 2, 3]
    xr = (SRC / "teleop/web/xr.js").read_text()
    assert "pinchInView(hands, bare.left)" in xr


def test_an_estimated_position_is_sent_as_one():
    """Issue #648: WebXR's emulatedPosition, for a controller and for each of the bare hands."""
    at = "transform: {position: {x: 1, y: 2, z: 3}, orientation: {x: 0, y: 0, z: 0, w: 1}}"
    seen = {"pos": [1, 2, 3], "quat": [0, 0, 0, 1]}
    assert _hand_choice(f"m.readPose({{{at}, emulatedPosition: false}})") == seen
    guess = _hand_choice(f"m.readPose({{{at}, emulatedPosition: true}})")
    assert guess == seen | {"estimated": True}
    assert _hand_choice("m.readPose(null)") == {"pos": None, "quat": None}
    hands = '{"right": {"pos": [1, 2, 3], "quat": [0, 0, 0, 1], "grip": 1}}'
    pinch = _hand_choice(f"m.pinchInView({hands}, {{pos: [0, 1, 0], estimated: true}})")
    assert pinch["right"]["estimated"] and pinch["right"]["pos"] == [1, 2, 3]
    xr = (SRC / "teleop/web/xr.js").read_text()
    assert "...readPose(pose)" in xr and "...readPose(w)" in xr
    assert "estimated: h.right.estimated" in xr


def test_hand_control_only_when_you_choose_it():
    """Quick job 114 (the builder, 2026-11-24: "HUGE issue"): putting the controllers down no
    longer switches to the hands by itself. Off by default: the controllers drive, and with them
    down the arm holds still (no hands are sent). Hands is a mode next to Relative and 1:1; a switch
    turns the old automatic change back on."""
    pick = "m.pickSource({}, {}, {})"
    off = '{"hands": false, "auto": false}'
    hands = '{"hands": true, "auto": false}'
    auto = '{"hands": false, "auto": true}'
    assert _hand_choice("m.loadHandChoice(null)") == {"hands": False, "auto": False}
    # (controllers seen, hands seen) → the source that drives
    assert _hand_choice(pick.format("false", "true", off)) == "controllers"  # put down: holds
    assert _hand_choice(pick.format("true", "true", off)) == "controllers"
    assert _hand_choice(pick.format("true", "false", hands)) == "hands"  # controllers do nothing
    assert _hand_choice(pick.format("false", "true", auto)) == "hands"  # the old way
    assert _hand_choice(pick.format("true", "true", auto)) == "controllers"
    assert _hand_choice(pick.format("false", "false", auto)) is None
    xr = (SRC / "teleop/web/xr.js").read_text()
    assert "pickSource(" in xr and "loadHandChoice()" in xr and "setHandChoice(c)" in xr

    rows = _options(f"m.optionRows({json.dumps(STATUS)}, '', {hands})")
    mode, switch = rows[1], rows[2]
    assert mode["value"] == "hands" and "left pinch" in mode["help"]
    assert switch["label"] == "Switch to Hands by Itself" and switch["value"] == "off"
    rows = _options(f"m.optionRows({json.dumps(STATUS)}, '', {auto})")
    assert rows[1]["value"] == "relative" and rows[2]["value"] == "on"
    assert [c["enabled"] for c in rows[1]["choices"]] == [True, True, False]  # auto: no Hands
    assert _options(f"m.optionRows({json.dumps(STATUS)})")[2]["value"] == "off"  # the default
    # Hands drive relative: from 1:1 the brain goes to relative
    one = STATUS | {"mode": "one_to_one"}
    assert _options(f"m.optionMessage('mode', 'pick', 'hands', {json.dumps(one)})") == {
        "type": "set_mode",
        "mode": "relative",
    }
    assert _options(f"m.optionMessage('mode', 'pick', 'hands', {json.dumps(STATUS)})") is None
    after = "m.handChoiceAfter('{}', 'pick', '{}', {})"
    assert _options(after.format("mode", "hands", off)) == {"hands": True, "auto": False}
    assert _options(after.format("mode", "relative", hands)) == {"hands": False, "auto": False}
    assert _options(after.format("auto", "on", hands)) == {"hands": False, "auto": True}
    assert _options(f"m.handChoiceAfter('speed', 'plus', null, {off})") is None
    mods = (SRC / "hub/web/xr/modules.js").read_text()
    assert "handChoiceAfter(" in mods and "this.tele.setHandChoice(choice)" in mods


async def test_the_way_out_of_vr_teleop_is_beside_its_status_box(aiohttp_client):
    """Quick job 102 (the builder did not find a way out): in the VR and AR Arm Control, STOP,
    Options, Back and Exit sit under the status box, in the teleop room, where you look while you
    drive. The right controller or right hand points at them (its beam shows while it is on one);
    the floating tab and the Exit at the floor are not shown there. B still closes Arm Control."""
    client = await aiohttp_client(make_app())
    graph = await _module_graph(client, "/hub/xr-hub.js")
    assert "/hub/xr/teleop-panel.js" in graph and "/hub/xr/teleop-options.js" in graph
    panel = graph["/hub/xr/teleop-panel.js"]
    # ⏻, EXIT, × (quick job 157)
    for kind in ('kind: "stop"', 'op: "options"', "wayAt(", "drawWay("):
        assert kind in panel, kind
    mods = graph["/hub/xr/modules.js"]
    module = mods.split("export class TeleopModule", 1)[1].split("\n}\n", 1)[0]
    # in the teleop room, beside the status box: one window with it (issue #611)
    assert "sc.root.add(this.win)" in module and "this.win.add(m)" in module
    assert "this.link = link" in module  # STOP on the bar
    assert "this.tele.xrScene.setStyle(" in module and "this.tele.putInFront()" in module
    hub = graph["/hub/xr/hub.js"]
    assert "this.tab.mesh.visible = inModule && this._hasTab()" in hub
    assert 'this.module.id !== "teleop" && !VR_SCRIPTS[this.module.id]' in hub  # #477
    assert 'if (w.kind === "tele" || w.kind === "rasp")' in hub
    main = graph["/hub/xr-hub.js"]
    # a module: the way out is on its tab
    assert 'this.exit.mesh.visible = P === "hub" && !this.hub.module' in main
    assert 'teleop ? "on-hit" : true' in main
    assert 'show === "on-hit" ? !!found : show' in graph["/hub/xr/pointer.js"]


def test_two_arms_on_every_screen():
    """Quick job 119: with two arms, Monitor in VR shows both arms (each on its own floor grid,
    the left one on your left); the desktop 3D view's grid is under both arms; and on the Monitor
    page the left arm's joints card is built and styled like the right arm's."""
    mods = (SRC / "hub/web/xr/modules.js").read_text()
    holo = mods.split("export class ArmHologram", 1)[1].split("\n}\n", 1)[0]
    assert "getArmFeed(this.link, side, this.kind)" in holo and 'id === "monitor"' in holo
    assert "armsOf(s, this.kind).length" in holo  # every open arm (issue #784)
    view = (SRC / "teleop/web/arm/arm-view.js").read_text()
    assert "setGrid(places())" in view
    page = (SRC / "teleop/web/monitor.html").read_text()
    script = (SRC / "teleop/web/monitor.js").read_text()
    assert 'class="in gauges" id="joints"' in page and 'class="in gauges" id="joints-$' in script
    css = (SRC / "teleop/web/pages.css").read_text()
    assert "#joints .joint" not in css and ".gauges .joint" in css


async def test_the_vr_hub_follows_the_devices_look(aiohttp_client):
    """Quick job 157: the VR hub reads this headset's Level of Detail (not only the theme's
    default), before the scene is made; in minimal the core is still, the network has no
    pulses, the jump is skipped and panels appear at once. AR: no white flash, a stronger panel
    fill."""
    client = await aiohttp_client(make_app())
    graph = await _module_graph(client, "/hub/xr-hub.js")
    look = graph["/hub/xr/look.js"]
    assert "/api/hub-devices/" in look and '"quality"' in look
    main = graph["/hub/xr-hub.js"]
    assert "await loadLook();" in main and 'this.phase === "ignite" && minimal()' in main
    assert "if (!this.ar) this.sky.flash(now)" in main and "PASS.ar = ar" in main
    assert "const tgt = still ? 0" in graph["/hub/xr/core.js"]
    assert "minimal() ? 0 : show" in graph["/hub/xr/network.js"]
    assert "theme.quality?.default" not in graph["/hub/xr/core.js"] + graph["/hub/xr/network.js"]


async def test_the_vr_hub_core_the_buttons_and_no_traces(aiohttp_client):
    """Issue #450: the core keeps its colour while the greeting speaks (hot only in minimal, as on
    the screen); the layout is wider; no traces cross the module buttons."""
    client = await aiohttp_client(make_app())
    core = await (await client.get("/hub/xr/core.js")).text()
    assert 'this.state === "speaking" ? (still ? "hot" : "primary") : look.color' in core
    hub = await (await client.get("/hub/xr/hub.js")).text()
    assert "const AZ_COL = 46;" in hub and "onCurve(b.mesh, s * AZ_BUTTONS, y, R - 0.02)" in hub
    assert "traces.setModules" not in hub
    page = (SRC / "hub" / "web" / "design.html").read_text()
    assert 'b.setAttribute("aria-pressed", String(!shown)); // at once' in page


async def test_the_vr_raspbot_window_and_windows_you_can_move(aiohttp_client):
    """Issue #458: the VR Raspbot window has the camera's picture in the middle, the Raspbot's 3D
    model on the left wing and large controls on the right wing (STOP first), with the way out on
    its own window bar. The grip, or the trigger or a pinch on a grab bar, moves every hub window
    but Arm Control's room. In Arm Control the docked core follows your view; on a window it stays
    at the window's corner."""
    client = await aiohttp_client(make_app())
    # the Raspbot plug-in's VR module (issue #477): the hub imports it by its plug-in's address
    hub = await (await client.get("/plugins.js")).text()
    assert '"vr": "/plugins/raspbot/xr/raspbot.js"' in hub
    graph = await _module_graph(client, "/hub/xr-hub.js")
    graph |= await _module_graph(client, "/plugins/raspbot/xr/raspbot.js")
    for url in ("/hub/xr/grab.js", "/plugins/raspbot/xr/raspbot-holo.js"):
        assert url in graph
    assert "/plugins/raspbot/raspbot-model.js" in graph
    rasp = graph["/plugins/raspbot/xr/raspbot.js"]
    assert "new RaspbotHolo()" in rasp and "this.holo.step(dt, now, this.status)" in rasp
    assert "new GrabBar()" in rasp and "this.coreDock" in rasp
    assert "wayAt(" in rasp and "drawWay(" in rasp  # ⏻, EXIT and × on its window bar
    assert 'return { kind: "stop" }' in rasp  # STOP over the full width of the right wing
    page = await (await client.get("/hub/xr-hub.js")).text()
    assert "new HeadsetStops()" in page and "resumePlane(" in rasp  # A / X stop the car (#750)
    assert "moveWindow" not in rasp  # one way to move windows: xr/grab.js
    holo = graph["/plugins/raspbot/xr/raspbot-holo.js"]
    assert 'setJointValue("arm1_Joint"' in holo and 'setJointValue("arm2_Joint"' in holo
    assert "status.wheel_speeds" in holo and "floorGrid()" in holo  # the SO-101 hologram's grid
    grab = graph["/hub/xr/grab.js"]
    assert "export class Grab" in grab and "export class GrabBar" in grab
    assert 'r.hit?.what.kind === "grab"' in grab  # the trigger or a pinch: only on the grab bar
    hub = graph["/hub/xr/hub.js"]
    assert 'this.module.id !== "teleop" && v?.group' in hub  # every module window but Arm Control
    assert "return { place: this.pagePlace" in hub  # a details page and Settings
    assert "this.pagePlace.position, k)" in hub  # they open where you put them
    assert "dock ? { pos: local(dock), scale: 0.12 } : this._followView()" in hub
    assert 'w.kind === "grab") return null' in hub  # a press on the grab bar does nothing else
    show = graph["/hub/xr-hub.js"]
    assert "this.hub.moveWindows(dt, this.rays, head)" in show
    assert "show.pinch[key] = true" in show
    assert "show.pinch[e.inputSource.handedness] = false" in show
    mods = graph["/hub/xr/modules.js"]
    assert "this.grabBar = new GrabBar()" in mods and "export function floorGrid()" in mods
    assert "this.grabBar = new GrabBar()" in graph["/hub/xr/cameras.js"]


async def test_only_b_closes_a_window_in_vr(aiohttp_client):
    """Issue #610: B (the right controller's upper button) closes every window in the VR hub; Y
    (the left one's) closes nothing and keeps its own uses, for example Arm Control's Y."""
    client = await aiohttp_client(make_app())
    show = await (await client.get("/hub/xr-hub.js")).text()
    assert 'const b = key === "right" && !!src.gamepad?.buttons[5]?.pressed;' in show
    assert "B or Y" not in show
    hub = await (await client.get("/hub/xr/hub.js")).text()
    assert 'if (this.mode === "module") this.closeModule(now);' in hub
    raspbot = (SRC / "plugins/raspbot/web/xr/raspbot.js").read_text()
    assert '["i-back", "B", "Closes this window"]' in raspbot and "B or Y" not in raspbot


async def test_the_whole_hub_and_the_arm_control_window_move_in_vr(aiohttp_client):
    """Issue #611: a grab bar under the ask line moves the whole hub (the core, the panels, the
    module buttons and ⏻ as one); the place stays in this browser, and ⏻'s menu puts the hub back.
    The Arm Control window (the status box, its bar and its options) has a grab bar that moves it
    with the trigger or a pinch only, never with the grip (the clutch), and not while the clutch is
    held."""
    client = await aiohttp_client(make_app())
    graph = await _module_graph(client, "/hub/xr-hub.js")
    grab = graph["/hub/xr/grab.js"]
    assert "{ grip = true, blocked = false } = {}" in grab
    assert "const gripNow = grip && r.grip" in grab and "if (blocked) this.drag = null;" in grab
    hub = graph["/hub/xr/hub.js"]
    assert "this.place.add(this.group);" in hub and "this.resetPlace(loadPlace());" in hub
    assert "this.hubBar = new GrabBar(" in hub
    assert 'if (this.mode === "hub") return { place: this.place' in hub
    assert "opts: { grip: false, blocked: !!v.clutch }" in hub  # Arm Control: trigger or pinch only
    assert "savePlace(this.place)" in hub and "localStorage.setItem(PLACE_KEY" in hub
    assert 'if (id === "hub-home") { this.resetPlace(null); savePlace(null); return null; }' in hub
    mods = graph["/hub/xr/modules.js"]
    assert '["hub-home", "i-undo", "Put the hub back"]' in mods
    module = mods.split("export class TeleopModule", 1)[1].split("\n}\n", 1)[0]
    assert "this.grabBar = new GrabBar(" in module and "this.grabBar.mesh" in module
    assert "this.clutch = !!this.tele?.feed.status?.clutch" in module
    show = graph["/hub/xr-hub.js"]
    assert "this.stage.add(this.sky.mesh, this.stars.group, this.place);" in show
    assert "this.place.add(this.exit.mesh);" in show
    assert "this.hub.cameraPos = this.place.worldToLocal(" in show
    # a plug-in's window placed in front of you turns by its parent's turn in the room
    rasp = (SRC / "plugins/raspbot/web/xr/raspbot.js").read_text()
    assert "parent.getWorldQuaternion(" in rasp and "a - parent.rotation.y" not in rasp
