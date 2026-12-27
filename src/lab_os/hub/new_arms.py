"""The arms that are plugged in while the brain runs (quick job 73, issue #784).

Every few seconds the brain looks which arms are there (`lab_os.teleop.cli.ArmFinder`):

- An arm that is not borrowed opens by itself, and comes into Arm Control's lists with no hand. It
  never takes the place of an arm that somebody uses.
- A brain that started with no arm drives a software arm. The first arm that comes takes its place,
  while nobody drives it. What an AI does on the software arm ends then, and never moves the real
  one (lab_os.new_arm, issue #728).
- A borrowed arm (the green one) stays closed until a person chooses it on Arm Control or gives it
  to an AI task (`open_arm`). The lists say which program uses it.

No open arm closes here. An opening arm holds where it is: each driver's `connect()` sends no move.
"""

import asyncio
import logging
import time
from dataclasses import dataclass

from aiohttp import web

from lab_os import config
from lab_os import plugins as robot_plugins
from lab_os.activity import note
from lab_os.devices import load_registry
from lab_os.hub.app_state import AI_TASK, BRAIN, FIND_ARM, OPENING, PROGRAMS, TOOLS
from lab_os.robots.profiles import Profile, profile_for
from lab_os.teleop.arms import CannotChoose
from lab_os.teleop.cli import ArmNotOpened, teleop_floor_m
from lab_os.teleop.loop import TeleopLoop
from lab_os.teleop.server import ARMS, CONTROL, only_listed_drive

log = logging.getLogger(__name__)

EVERY_S = 2.0
QUIET_S = 5.0  # the software arm must be still this long before a real arm takes its place
CLOSE_S = 5.0  # the brain ends: an arm that opens now gets this long, and is then let go
IN_USE = "It opens when nobody drives {arm}."


@dataclass(frozen=True)
class WaitingArm:
    """A borrowed arm that is free but not open: a person can give it to an AI task."""

    name: str
    profile: Profile
    connected: bool = True
    not_open = True


def waiting_arms(app: web.Application) -> list[WaitingArm]:
    free = [name for name, why in app[ARMS].waiting.items() if not why]
    if not free:
        return []
    try:
        devices = load_registry().devices
    except (config.ConfigError, OSError):
        return []
    out = []
    for name in free:
        device = devices.get(name)
        plugin = robot_plugins.for_kind(device.kind) if device else None
        if plugin is not None:
            model = plugin.monitor.models[0] if plugin.monitor else device.kind
            out.append(WaitingArm(name, profile_for(model)))
    return out


async def open_arm(app: web.Application, name: str) -> None:
    """Open this arm now; nothing when it is open. CannotChoose: why it did not open."""
    arms, finder = app[ARMS], app[FIND_ARM]
    async with app[OPENING]:
        if name in arms:
            return
        if finder is None:
            raise CannotChoose(f"{name} is not connected.")
        loop = await _open(app, name)
        _only_listed(app)
        arms.add(loop)
    log.info("%s is open: Arm Control's lists have it.", name)


def _only_listed(app: web.Application) -> None:
    """Before a real arm can be driven: every screen may drive a software one."""
    if not config.simulating():
        only_listed_drive(app)


async def open_for_task(app: web.Application, name: str) -> str:
    """A person gives this arm to an AI task: open it if it waits. Returns why it did not open, or
    "" (also for a robot that is no arm)."""
    if name in app[ARMS] or name not in app[ARMS].waiting:
        return ""
    try:
        await open_arm(app, name)
    except CannotChoose as e:
        return str(e)
    return ""


async def _open(app: web.Application, name: str) -> TeleopLoop:
    """The arm's loop, which nobody drives yet. The caller has the OPENING lock."""
    arms, venue = app[ARMS], app[BRAIN].venue
    try:
        loop = await asyncio.to_thread(app[FIND_ARM].open, name, venue, arms.inputs)
    except ArmNotOpened as e:
        if arms.waiting.get(name) != str(e):  # once for each reason, not every two seconds
            log.warning("%s is plugged in, but it did not open: %s", name, e)
        arms.waiting[name] = str(e)
        raise CannotChoose(f"{name}: {e}") from None
    if arms.shutting_down:
        await asyncio.to_thread(loop.arm.close)
        raise CannotChoose(f"{arms.shutting_down}.")
    if (now := app[BRAIN].venue) is not venue:  # the venue changed meanwhile
        loop.use_one_to_one(now.one_to_one)
        loop.mapper.config.floor_m = teleop_floor_m(now, name)
    return loop


async def take_new_arms(app: web.Application) -> bool:
    """One look. True: an arm opened."""
    arms, finder = app[ARMS], app[FIND_ARM]
    if arms.shutting_down:
        return False
    await asyncio.to_thread(finder.look, app[BRAIN].venue, arms.names())
    before = arms.waiting
    # the ones that open now keep the reason of the last try until this one ends
    arms.waiting = dict(finder.waiting) | {
        n: before.get(n, "It opens now.") for n in finder.to_open
    }
    took = False
    for name in finder.to_open:
        try:
            if arms.stand_in:
                took |= await _take_its_place(app, name)
            else:
                await open_arm(app, name)
                took = True
        except CannotChoose:
            continue  # the lists say why, and the next look tries again
    return took


def _in_use(app: web.Application) -> bool:
    """Someone drives the software arm, or did a moment ago (a wave between two steps)."""
    arms = app[ARMS]
    return (
        app[CONTROL].get("ws") is not None
        or arms.motion_active
        or arms.inputs.connected
        or time.monotonic() - arms.get(arms.stand_in).last_command_t < QUIET_S
    )


def _ai_on(app: web.Application, arm: str) -> str:
    """What an AI does on this arm now, for the sentence that it ended; or ""."""
    task = app[AI_TASK]
    if task.running and task.state["robot"] == arm:
        return "the AI task"
    if app[PROGRAMS].running_on(arm):
        return "the AI's program"
    return "the AI's move" if app[TOOLS].get(arm).moving else ""


async def _take_its_place(app: web.Application, name: str) -> bool:
    """The first arm that is plugged in takes the software arm's place, its hand too."""
    arms = app[ARMS]
    async with app[OPENING]:
        if name in arms:
            return False
        if _in_use(app):
            arms.waiting[name] = IN_USE.format(arm=arms.stand_in)
            return False
        new = await _open(app, name)
        if _in_use(app):  # someone started driving meanwhile
            arms.waiting[name] = IN_USE.format(arm=arms.stand_in)
            await asyncio.to_thread(new.arm.close)
            return False
        tools = app[TOOLS].get(arms.stand_in)
        ended = _ai_on(app, arms.stand_in)
        _only_listed(app)
        old = arms.replace_stand_in(new)
        tools.use_arm()
        old.close()
    print(f"\n{name} was plugged in: lab-os drives it now, instead of {old.name}.")
    if ended:
        why = f"{name} was plugged in, so {ended} on {old.name} ended"
        print(f"{why}. Start it again to use the real arm.")
        note(app, why)
    return True


async def looking_task(app: web.Application):
    """Look for new arms while the brain runs (`cleanup_ctx`)."""
    over = asyncio.Event()

    async def run():
        while True:
            try:
                await asyncio.wait_for(over.wait(), EVERY_S)  # first: the start has just looked
                return
            except TimeoutError:
                pass
            try:
                await take_new_arms(app)
            except Exception:  # a failed look must not end the looking
                log.exception("looking for an arm plugged in since the start")

    task = asyncio.create_task(run()) if app[FIND_ARM] else None
    yield
    if task:  # not cancelled: an arm that opens now must be let go too (lab_os.cli)
        over.set()
        await asyncio.wait([task], timeout=CLOSE_S)
        task.cancel()
