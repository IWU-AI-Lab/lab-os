"""The Training page's endpoints (/api/green, /api/lerobot-teleop, /api/trained-policy): the green
set's LeLab, LeRobot's own teleop and the trained policy. While a STOP is on for so101-green (or,
for the trained policy, for the AI), nothing starts. A STOP ends what moves the arm (issue #750):
the two programs here, and LeLab's movements through LeLab's own stops (lelab.py). It never ends
LeLab itself, or a model training.
"""

import asyncio
import logging
import threading

from aiohttp import web

from lab_os import config, green, lerobot_teleop, trained_policy
from lab_os.activity import note
from lab_os.hub.app_state import FEEDS
from lab_os.permissions import PERMISSIONS, READ_ONLY, read_only
from lab_os.plugins.base import NO_MOTION, Program
from lab_os.plugins.so101.lelab import MOVEMENTS, LeLab
from lab_os.stops import MARKS
from lab_os.teleop.loop import TeleopLoop
from lab_os.teleop.server import CONTROL, LOOP, MOTION_ALLOWED, NAMES, is_local

log = logging.getLogger(__name__)

ROBOT = green.GREEN[0]  # the arm that these programs move
LELAB = web.AppKey("lelab", LeLab)


async def api_green(request: web.Request) -> web.Response:
    """The green launcher's check (lab_os.green): looks at port names only, opens nothing."""
    c = await asyncio.to_thread(green.check)
    return web.json_response(c.as_dict() | {"here": is_local(request)})


async def api_green_start(request: web.Request) -> web.Response:
    """Start: checks again, then opens a terminal on this desktop that starts LeLab. Only from the
    brain's computer (it opens a window there)."""
    if not is_local(request):
        raise web.HTTPForbidden(text="The training setup starts only on the brain's computer.")
    return web.json_response(await green_start())


async def green_start() -> dict:
    """The Training page's Start (and the MCP tool `training_lelab`, quick job 80): check the
    green ports again, then open a terminal here that starts LeLab."""
    c = await asyncio.to_thread(green.check)
    if config.simulating():  # the test mode opens no green port (issue #563)
        return c.as_dict() | {"here": True, "started": False, "said": NOT_IN_TEST_MODE}
    if c.ok and not c.running:
        green.remember(c)
        green.open_terminal()
        log.info("green launcher: LeLab starting in a terminal")
    return c.as_dict() | {"here": True, "started": c.ok and not c.running}


async def api_green_stop(request: web.Request) -> web.Response:
    """Stop LeLab: only the one the launcher started (lab_os.green.stop_lelab)."""
    if not is_local(request):
        raise web.HTTPForbidden(text="LeLab can be stopped only from the brain's computer.")
    return web.json_response(await green_stop())


async def green_stop() -> dict:
    said = await asyncio.to_thread(green.stop_lelab)
    log.info("green launcher: %s", said)
    c = await asyncio.to_thread(green.check)
    return c.as_dict() | {"here": True, "said": said}


NOT_IN_TEST_MODE = "Not started: the test mode (lab-os serve --simulate) opens no green arm."


# ---------- LeRobot's own teleop for the green set (quick job 91) ----------
def _brain_uses(app: web.Application) -> tuple[str, ...]:
    """The devices the brain itself has open: its connected arms and its open cameras."""
    loop = app[LOOP]
    arms = [x.arm.name for x in (loop, loop.left) if x is not None and x.arm_connected]
    return (*arms, *app[FEEDS].open_names())


# ---------- the brain lets go of the green set for LeRobot's programs (issue #541) ----------
def _green_loops(app: web.Application, names: tuple[str, ...]) -> list[TeleopLoop]:
    loop = app[LOOP]
    return [x for x in (loop, loop.left) if x is not None and x.arm.name in names]


def green_driver(app: web.Application, names: tuple[str, ...]) -> str:
    """Who drives the brain's green arm now ("Arm Control on desk", "AI Control"), else "": then
    the brain may let go of it."""
    loops = [x for x in _green_loops(app, names) if x.arm_connected]
    if not loops:
        return ""
    if any(x.motion_active for x in loops):
        return "AI Control"
    ws = app[CONTROL].get("ws")
    if ws is None:
        return ""
    who = app[NAMES].get(ws, "")
    return f"Arm Control on {who}" if who else "Arm Control"


async def lend_green(app: web.Application, names: tuple[str, ...], title: str) -> None:
    """Close the brain's green arm(s) in `names` and the green cameras for `title`'s program: the
    brain opens none of them until `take_back_green` (one program per port)."""
    why = f"{title} has it now. lab-os opens it again when that program ends."
    for each in _green_loops(app, names):
        if each.arm_connected:
            each.lend(why)
            log.info("%s: lab-os let go of %s", title, each.arm.name)
    await asyncio.to_thread(app[FEEDS].lend, lerobot_teleop.CAMERAS, why)


def take_back_green(app: web.Application) -> None:
    """LeRobot's program has ended: the brain opens the green arm again (its loop reconnects
    within a second, with the startup's checks) and the pages' next picture opens the cameras.
    Called from the program's waiting thread: it only clears flags."""
    for each in _green_loops(app, green.GREEN):
        each.take_back()
    app[FEEDS].take_back()


async def _start_on_green(
    app: web.Application,
    runner: lerobot_teleop.Runner,
    check,
    names: tuple[str, ...],
    busy: str,
    ai: bool = False,
) -> str:
    """Check, let go of the brain's green devices, then start `runner`. Returns what to say. `ai`:
    an AI moves the arm (the trained policy)."""
    if config.simulating():  # the test mode opens no green port (issue #563)
        return NOT_IN_TEST_MODE
    if not app[MOTION_ALLOWED]():  # these programs move the green follower (issue #624)
        return f"Not started. {NO_MOTION}"
    if why := MARKS.why_not(ROBOT, ai=ai or None):
        return f"Not started. {why}"
    # the press on Start is a person's yes in Ask; Read-only is for the trained policy too (#777)
    if ai and PERMISSIONS.mode(ROBOT) == READ_ONLY:
        return f"Not started. {read_only(ROBOT)}"
    began = MARKS.snapshot()

    def stopped() -> bool:
        return MARKS.ended(ROBOT, began, ai=ai)

    driver = green_driver(app, names)
    c, plan = await asyncio.to_thread(
        check, brain_uses=_brain_uses(app), busy=busy, brain_drives=driver
    )
    if not c.ok:
        return "Not started: fix the lines marked with a warning."
    if driver := green_driver(app, names):  # someone started to drive it meanwhile
        return f"Not started: {driver} has {names[0]} now. Stop it there first."
    if stopped():
        return STOPPED_AT_START
    await lend_green(app, names, runner.title)
    try:
        said = await asyncio.to_thread(runner.start, plan)
        if stopped() or (ai and PERMISSIONS.mode(ROBOT) == READ_ONLY):  # while it started: it ends
            await asyncio.to_thread(_end_by_stop, app, runner, "STOP")
            return runner.said
        return said
    except Exception as e:
        take_back_green(app)
        log.exception("%s: not started", runner.title)
        return f"Not started: {e}"


# ---------- a STOP ends them (issues #627 and #750) ----------
STOP_WARNING = "STOP makes the green arm go limp: hold it."
STOPPED_AT_START = "Not started: STOP was pressed."


def _runners(only_ai: bool = False) -> list[lerobot_teleop.Runner]:
    policy = [trained_policy.RUNNER]
    return policy if only_ai else [lerobot_teleop.RUNNER, *policy]


def programs(app: web.Application) -> list[Program]:
    """What moves the green arm past the brain now, for the words that the pages show near STOP."""
    policy = trained_policy.RUNNER
    out = [Program(ROBOT, r is policy, STOP_WARNING) for r in _runners() if r.running()]
    lelab = app[LELAB]
    for kind in sorted(lelab.moves | lelab.unconfirmed):
        warning = STOP_WARNING if kind in lelab.moves else ""
        out.append(Program(ROBOT, MOVEMENTS[kind], warning, kind in lelab.unconfirmed))
    return out


async def end_programs(app: web.Application, _robot: str, by: str, only_ai: bool) -> None:
    """A STOP (`by`: "Stop All on pi7"), or an AI's `stop` tool: end LeRobot's program as the
    Training page's Stop does, and LeLab's movement. Only the program that lab-os started. Each has
    its own thread (not the shared thread pool: STOP must not wait behind other work)."""
    for runner in _runners(only_ai):
        if runner.running() and not runner.stopping.locked():  # a second press changes nothing
            threading.Thread(target=_end_by_stop, args=(app, runner, by), daemon=True).start()
    if not config.simulating():  # the test mode's green arm is not LeLab's
        await app[LELAB].end(only_ai)


def _end_by_stop(app: web.Application, runner: lerobot_teleop.Runner, by: str) -> None:
    said = runner.stop(by=by)
    if said.startswith(runner.ended_by(by)):  # else it had already ended
        log.warning("%s", said)
        note(app, said, "stop")


async def _lerobot_state(request: web.Request, said: str = "") -> web.Response:
    return web.json_response(await lerobot_state(request.app, is_local(request), said))


async def lerobot_state(app: web.Application, here: bool = True, said: str = "") -> dict:
    runner = lerobot_teleop.RUNNER
    c, _ = await asyncio.to_thread(
        lerobot_teleop.check,
        brain_uses=_brain_uses(app),
        own_group=runner.group(),
        busy=_policy_busy(),
        brain_drives=green_driver(app, green.GREEN),
    )
    out = c.as_dict() | runner.state() | {"here": here, "duration_s": trained_policy.duration()}
    if said:
        out["said"] = said
    return out


async def api_lerobot_teleop(request: web.Request) -> web.Response:
    return await _lerobot_state(request)


async def api_lerobot_teleop_start(request: web.Request) -> web.Response:
    """Check again, then start LeRobot Control (the leader drives the follower) with Rerun."""
    if not is_local(request):
        raise web.HTTPForbidden(text="LeRobot Control starts only on the brain's computer.")
    return web.json_response(await lerobot_start(request.app))


async def lerobot_start(app: web.Application) -> dict:
    """The Training page's LeRobot Control Start (and its MCP tool, quick job 80)."""
    runner = lerobot_teleop.RUNNER
    if runner.running():
        return await lerobot_state(app)
    said = await _start_on_green(app, runner, lerobot_teleop.check, green.GREEN, _policy_busy())
    log.info("LeRobot teleop: %s", said)
    return await lerobot_state(app, said=said)


async def api_lerobot_teleop_stop(request: web.Request) -> web.Response:
    if not is_local(request):
        raise web.HTTPForbidden(
            text="LeRobot Control can be stopped only from the brain's computer."
        )
    return web.json_response(await lerobot_stop(request.app))


async def lerobot_stop(app: web.Application) -> dict:
    said = await asyncio.to_thread(lerobot_teleop.RUNNER.stop)
    log.info("LeRobot teleop: %s", said)
    return await lerobot_state(app, said=said)


async def _lelab_task(app: web.Application):
    """Ask LeLab what moves the green arm, for the warning near each STOP."""
    if config.simulating():
        yield
        return
    task = asyncio.create_task(app[LELAB].watch())
    yield
    task.cancel()


async def _lerobot_teleop_task(app: web.Application):
    for runner in (lerobot_teleop.RUNNER, trained_policy.RUNNER):  # issue #541
        runner.on_end = lambda: take_back_green(app)
    yield
    for runner in (lerobot_teleop.RUNNER, trained_policy.RUNNER):
        runner.on_end = None  # the brain stops: it opens nothing again
    if lerobot_teleop.RUNNER.running():  # the brain stops: so does LeRobot's teleop (limp)
        log.warning(
            "stopping LeRobot's teleop: %s", await asyncio.to_thread(lerobot_teleop.RUNNER.stop)
        )
    if trained_policy.RUNNER.running():  # and the trained policy (limp)
        log.warning(
            "stopping the trained policy: %s", await asyncio.to_thread(trained_policy.RUNNER.stop)
        )


# ---------- the trained policy on the green follower (quick job 172) ----------
def _policy_busy() -> str:
    return "The trained policy" if trained_policy.RUNNER.running() else ""


def _teleop_busy() -> str:
    return "LeRobot Control" if lerobot_teleop.RUNNER.running() else ""


async def policy_state(app: web.Application, here: bool = True, said: str = "") -> dict:
    runner = trained_policy.RUNNER
    c, _ = await asyncio.to_thread(
        trained_policy.check,
        brain_uses=_brain_uses(app),
        own_group=runner.group(),
        busy=_teleop_busy(),
        brain_drives=green_driver(app, green.GREEN[:1]),
    )
    out = c.as_dict() | runner.state() | {"here": here}
    if said:
        out["said"] = said
    return out


async def api_policy(request: web.Request) -> web.Response:
    return web.json_response(await policy_state(request.app, is_local(request)))


async def api_policy_start(request: web.Request) -> web.Response:
    """Check again, then run the trained policy on the green follower."""
    if not is_local(request):
        raise web.HTTPForbidden(text="The trained policy starts only on the brain's computer.")
    app, runner = request.app, trained_policy.RUNNER
    if runner.running():
        return web.json_response(await policy_state(app))
    said = await _start_on_green(
        app, runner, trained_policy.check, green.GREEN[:1], _teleop_busy(), ai=True
    )
    log.info("trained policy: %s", said)
    return web.json_response(await policy_state(app, said=said))


async def api_policy_stop(request: web.Request) -> web.Response:
    if not is_local(request):
        raise web.HTTPForbidden(
            text="The trained policy can be stopped only from the brain's computer."
        )
    said = await asyncio.to_thread(trained_policy.RUNNER.stop)
    log.info("trained policy: %s", said)
    return web.json_response(await policy_state(request.app, said=said))


def add_routes(app: web.Application) -> None:
    app[LELAB] = LeLab()
    app.router.add_get("/api/green", api_green)
    app.router.add_post("/api/green/start", api_green_start)
    app.router.add_post("/api/green/stop", api_green_stop)
    app.router.add_get("/api/lerobot-teleop", api_lerobot_teleop)
    app.router.add_post("/api/lerobot-teleop/start", api_lerobot_teleop_start)
    app.router.add_post("/api/lerobot-teleop/stop", api_lerobot_teleop_stop)
    app.router.add_get("/api/trained-policy", api_policy)
    app.router.add_post("/api/trained-policy/start", api_policy_start)
    app.router.add_post("/api/trained-policy/stop", api_policy_stop)
