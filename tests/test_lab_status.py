"""The lab status report (quick job 16): one read tool with the arm, devices, voice, AI, spend,
the next step and warnings, offered to the hub's chat too. Fake arm, no internet."""

import json
from dataclasses import replace

import pytest
from mcp import Client
from test_hub_server import VENUE, make_app

from lab_os.ai.tools import ChatTools
from lab_os.hub.server import BRAIN, lab_status


@pytest.mark.documents
def test_the_report_has_only_real_facts():
    app = make_app()
    r = lab_status(app)
    assert r["arm"] == {
        "name": "fake-arm",
        "connected": True,
        "driven_by": "free",
        "held_still": r["arm"]["held_still"],
        "motion_allowed": True,
    }
    assert r["hub_open_on"] == []  # no hub page connected
    assert r["internet"] is None  # not checked here: not claimed either way
    assert "next_step" in r and isinstance(r["warnings"], list)
    assert "budget_usd" not in r.get("ai_spend", {}) or r["ai_spend"]["budget_usd"] is not None
    assert r["ai_spend"]["estimated"] is True  # quick job 41: the assistant says "estimated"
    assert "this computer's brain only" in r["ai_spend"]["counts"]


@pytest.mark.documents
def test_limits_off_and_warm_servos_are_warnings():
    app = make_app(venue=replace(VENUE, floor=False))
    from lab_os.teleop.server import ARMS

    loop = app[ARMS].right
    loop.health = {"elbow_flex": {"temp_c": 63.0, "load_pct": 10.0, "volts": 12.0}}
    w = lab_status(app)["warnings"]
    assert "safety limit switched off in this venue: floor" in w
    assert any(x.startswith("servos warm (63") for x in w)


@pytest.mark.documents
def test_visitor_mode_says_nothing_about_spend():
    app = make_app()
    assert "ai_spend" in lab_status(app)
    app[BRAIN].visitor_mode = True
    assert "ai_spend" not in lab_status(app)


@pytest.mark.documents
async def test_the_hub_chat_and_ai_tools_get_it(aiohttp_client):
    app = make_app()
    await aiohttp_client(app)  # startup builds the MCP server
    chat_tools = app[BRAIN].chat.tools
    assert isinstance(chat_tools, ChatTools)
    offered = {t["function"]["name"] for t in await chat_tools.openai_tools()}
    assert "lab_status" in offered
    r = json.loads(await chat_tools.call("lab_status", "{}"))
    assert r["arm"]["name"] == "fake-arm"
    async with Client(chat_tools.server) as c:
        names = {t.name for t in (await c.list_tools()).tools}
    assert "lab_status" in names


@pytest.mark.documents
async def test_an_unplugged_arm_is_a_warning_and_the_api_says_disconnected(aiohttp_client):
    from lab_os.teleop.server import ARMS

    app = make_app()
    client = await aiohttp_client(app)
    loop = app[ARMS].right
    loop.arm.plugged = False
    loop.check_link(100.0, force=True)
    r = lab_status(app)
    assert r["arm"]["connected"] is False
    assert any("disconnected" in w for w in r["warnings"])
    st = await (await client.get("/api/status")).json()
    assert st["arm"]["connected"] is False
    arm = await (await client.get("/api/arm")).json()
    assert arm["connected"] is False and "unplugged" in arm["problem"]


@pytest.mark.documents
async def test_a_stop_that_is_not_confirmed_is_a_warning(aiohttp_client):
    """Issue #623: a STOP from a page fails, then a second one works."""
    from lab_os.teleop.server import ARMS, handle_message

    app = make_app()
    client = await aiohttp_client(app)
    arm = app[ARMS].right.arm
    works = arm.stop

    def broken():
        raise OSError("the USB just went")

    arm.stop = broken
    handle_message(app, {"type": "stop"}, is_input=False)
    r = lab_status(app)
    assert r["arm"]["held_still"] is False
    assert "STOP not confirmed on fake-arm: press STOP again" in r["warnings"]
    assert (await (await client.get("/api/arm")).json())["stop_failed"] is True
    arm.stop = works
    handle_message(app, {"type": "stop"}, is_input=False)
    r = lab_status(app)
    assert r["arm"]["held_still"] is True and not any("STOP" in w for w in r["warnings"])
    assert (await (await client.get("/api/arm")).json())["stop_failed"] is False
