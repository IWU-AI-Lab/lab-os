"""Issue #583: start and stop the Raspbot's two programs from the Raspbot Control page."""

import asyncio
import shutil
import subprocess

import pytest
from robots_of import the_car
from test_hub_server import SRC, make_app

from lab_os.plugins.raspbot import programs as rp
from lab_os.plugins.raspbot.driver import FakeRaspbot, TcpRaspbot
from lab_os.plugins.raspbot.page import BRAIN_ONLY


def test_the_script_output_says_what_it_did_and_what_runs():
    out = "did stopped-yahboom\ndid started-lab\nstate  lab\n"
    assert rp.parse(out) == ("Stopped the Yahboom program. Started the lab-os program.", "lab")
    assert rp.parse("state\n")[1] == "none"
    assert rp.parse("state yahboom lab\n")[1] == "both"
    assert rp.parse("") == ("", None)  # no state line: the Raspbot did not answer


@pytest.mark.skipif(not shutil.which("bash"), reason="needs bash")
def test_the_script_has_no_syntax_error():
    assert subprocess.run(["bash", "-n"], input=rp.SCRIPT.encode()).returncode == 0


def test_yahboom_starts_as_its_autostart_starts_it():
    """The autostart file runs raspbot_start.sh: `python3 <folder>/raspbot.pyc &` and
    yb-discover.py. Start runs the same command, so Yahboom's own killprocess finds it too."""
    assert "setsid nohup python3 $d/raspbot.pyc" in rp.SCRIPT
    assert "d=/home/pi/project_demo/raspbot" in rp.SCRIPT
    assert "yb-discover.py" in rp.SCRIPT
    assert "autostart" not in rp.SCRIPT and "sudo" not in rp.SCRIPT  # the file stays as it is


async def test_one_program_at_a_time_on_the_fake():
    p = rp.FakePrograms()
    assert p.runs == "lab"
    said = await p.act("start-yahboom")
    assert said == "Stopped the lab-os program. Started the Yahboom program."
    assert p.runs == "yahboom"
    assert await p.act("start-yahboom") == "The Yahboom program already runs."
    said = await p.act("start-lab")
    assert said == "Stopped the Yahboom program. Started the lab-os program." and p.runs == "lab"
    assert await p.act("stop-yahboom") == "The Yahboom program was not running."
    assert await p.act("stop-lab") == "Stopped the lab-os program." and p.runs == "none"
    assert "Copied" in await p.act("deploy") and p.runs == "lab"
    with pytest.raises(ValueError):
        await p.act("reboot")


async def test_a_raspbot_that_does_not_answer_says_so(monkeypatch):
    p = rp.RaspbotPrograms("raspbot1")

    async def no_route(cmd, timeout, stdin=None):
        raise OSError("ssh: connect to host raspbot1 port 22: No route to host")

    monkeypatch.setattr(p, "_run", no_route)
    said = await p.act("start-lab")
    assert said == "raspbot1 does not answer. Is it on, and on the Wi-Fi?"
    assert p.status() == {"runs": "", "busy": False, "message": said}
    await p.refresh()
    assert p.runs == "" and p.said == said


async def test_nothing_waits_forever(monkeypatch):
    """A command that hangs ends at its time limit, and the page gets a sentence."""
    p = rp.RaspbotPrograms("raspbot1")
    monkeypatch.setattr(rp, "STATE_TIMEOUT_S", 0.2)
    real_run = p._run

    async def hangs(cmd, timeout, stdin=None):
        return await real_run(["sleep", "5"], timeout)

    monkeypatch.setattr(p, "_run", hangs)
    async with asyncio.timeout(2):
        await p.refresh()
    assert p.said.startswith("raspbot1 does not answer")


async def test_the_buttons_run_the_script_over_ssh_with_time_limits(monkeypatch):
    p = rp.RaspbotPrograms("raspbot1")
    calls = []

    async def fake_run(cmd, timeout, stdin=None):
        calls.append((cmd, timeout, stdin))
        return "did stopped-yahboom\nstate lab\n" if cmd[0] == "ssh" and stdin else ""

    monkeypatch.setattr(p, "_run", fake_run)
    said = await p.act("deploy")
    assert said == "Stopped the Yahboom program. Copied the current lab-os program and started it."
    assert calls[0][0][-3:] == ["bash", "-s", "before-deploy"] and calls[0][2] == rp.SCRIPT
    assert all("BatchMode=yes" in " ".join(cmd) for cmd, _, _ in calls)
    assert any(cmd[0] == "rsync" for cmd, _, _ in calls)
    assert p.runs == "lab"


async def test_only_one_button_at_a_time():
    p = rp.FakePrograms()
    async with p._lock:
        assert await p.act("stop-lab") == rp.BUSY
    assert p.calls == []


def test_the_fake_raspbot_gets_the_fake_programs():
    assert isinstance(rp.for_bot(FakeRaspbot()), rp.FakePrograms)
    real = rp.for_bot(TcpRaspbot("raspbot1", "192.168.8.175"))
    assert type(real) is rp.RaspbotPrograms and real.host == "raspbot1"  # ssh by its name


async def _reply(ws, kind):
    async with asyncio.timeout(2):
        while (msg := await ws.receive_json())["type"] != kind:
            pass
    return msg


async def test_the_page_starts_a_program_and_the_car_stops_first(aiohttp_client):
    app = make_app()
    client = await aiohttp_client(app)
    desk, programs = the_car(app).desk, the_car(app).programs
    async with client.ws_connect("/ws/raspbot") as ws:
        status = await ws.receive_json()
        assert status["programs"] == {"runs": "lab", "busy": False, "message": ""}
        assert programs.watchers == 1
        await ws.send_json({"type": "drive", "dir": "forward"})
        await ws.send_json({"type": "program", "action": "start-yahboom"})
        reply = await _reply(ws, "programs")
        assert reply["message"] == "Stopped the lab-os program. Started the Yahboom program."
        assert desk.bot.last == ("stop",) and desk.moving == ""
        while (status := await ws.receive_json())["type"] != "raspbot_status":
            pass
        assert status["programs"]["runs"] == "yahboom"
    await asyncio.sleep(0.05)
    assert programs.watchers == 0


async def test_a_page_that_only_watches_cannot_press_them(aiohttp_client):
    app = make_app()
    client = await aiohttp_client(app)
    async with client.ws_connect("/ws/raspbot?role=monitor") as monitor:
        await monitor.receive_json()
        await monitor.send_json({"type": "program", "action": "stop-lab"})
        await monitor.send_json({"type": "drive", "dir": "forward"})
        assert (await _reply(monitor, "error"))["message"] == "View only."
    assert the_car(app).programs.calls == [] and the_car(app).programs.runs == "lab"


def test_the_page_disables_them_for_a_page_that_only_watches():
    html = (SRC / "plugins" / "raspbot" / "web" / "raspbot.html").read_text()
    for action in rp.ACTIONS:
        assert f'data-program="{action}"' in html
    assert BRAIN_ONLY in html and "!s.may_program || p.busy" in html  # issue #626
    assert '"Yahboom program"' in html and '"lab-os program"' in html and 'none: "None"' in html
