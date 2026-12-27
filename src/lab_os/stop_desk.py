"""The STOP and Resume buttons (issue #750): what a press does. `lab_os.stops` keeps the marks.

A press sets the marks first, so from that moment every way to move the robot refuses. Then it sends
each robot's stop command itself: it waits for no running tool and no other robot. The arms of the
teleop loop stop at once; each plug-in robot, and each program that moves a robot past the brain
(`RobotPlugin.end_programs`), stops in its own task.

"STOP not confirmed": a robot's stop command failed or did not end in time, or a program did not say
that it ended. A command that was sent is never "stopped".
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from types import MappingProxyType

from aiohttp import web

from lab_os.activity import note
from lab_os.plugins.base import Program, RobotPlugin
from lab_os.plugins.desk import Desk
from lab_os.stops import AI, ALL, MARKS

log = logging.getLogger(__name__)

EMPTY: Mapping[str, str] = MappingProxyType({})
CONFIRM_S = 1.5  # a robot's stop command that takes longer is not confirmed
NUMBERS = 10_000  # the brain remembers the numbers of this many STOPs


class StopDesk:
    def __init__(self, app: web.Application, loop) -> None:
        self.app, self.loop = app, loop
        self._robots: dict[str, tuple[RobotPlugin, Desk | None]] = {}
        self._hosts: dict[str, str] = {}
        self._connected: dict[str, Callable[[str], bool]] = {}
        self.failed: set[str] = set()  # the plug-in robots whose stop is not confirmed
        self.changed = asyncio.Event()  # a press: the pages get the news at once
        self._tasks: set[asyncio.Task] = set()
        self._numbers: dict[str, None] = {}  # the STOPs that were pressed, the oldest first
        MARKS.clear()  # a new start of the brain: nothing is stopped
        MARKS.robots, MARKS.body = self.names, self._body

    def _body(self, name: str) -> str:
        """The first of the robots at this one's address: the same robot, reached in two ways."""
        host = self._hosts.get(name)
        return next((n for n, h in self._hosts.items() if h == host), name) if host else name

    def add_robots(
        self,
        plugin: RobotPlugin,
        names: Iterable[str],
        desk=None,
        hosts: Mapping[str, str] = EMPTY,
        connected: Callable[[str], bool] = lambda name: True,
    ) -> None:
        """The brain started this plug-in. `desk`: its robot's `Desk`, when it has one. `hosts`:
        the robots' addresses in devices.yaml. `connected(name)`: is this robot there now?"""
        for name in names:
            self._robots[name] = (plugin, desk if isinstance(desk, Desk) else None)
            self._hosts[name] = hosts.get(name, "")
            self._connected[name] = connected

    def _arms(self) -> list:
        return [x for x in (self.loop, self.loop.left) if x is not None]

    def names(self) -> list[str]:
        """Every robot that has a STOP: the loop's arms, then the plug-ins' robots."""
        return list(dict.fromkeys([*(x.arm.name for x in self._arms()), *self._robots]))

    def connected(self) -> list[str]:
        """The robots that are connected now: Resume All and Resume AI are for all of them."""
        arms = {x.arm.name: x.arm_connected for x in self._arms()}
        return [n for n in self.names() if (arms[n] if n in arms else self._connected[n](n))]

    def desks(self) -> list[Desk]:
        return list({id(d): d for _, d in self._robots.values() if d is not None}.values())

    async def end_ai_moves(self, robots: Iterable[str], by: str) -> None:
        """These robots became Read-only for an AI (issue #777): what an AI moves of them ends now,
        and the robot holds still. No STOP is on. The arm loop ends its own AI move by itself."""
        bodies = {MARKS.body(r) for r in robots}
        for name, (plugin, desk) in self._robots.items():
            if MARKS.body(name) not in bodies:
                continue
            if desk is not None:
                await desk.end_ai_move()
            if plugin.end_programs:
                self._run(plugin.end_programs(self.app, name, by, True), f"{name}: programs")

    def movers(self) -> dict[str, object]:
        """Each plug-in robot that moves now → the page or the AI tool that moves it."""
        desks = ((name, desk) for name, (_, desk) in self._robots.items() if desk)
        return {name: desk.mover for name, desk in desks if desk.mover is not None}

    # ---------- a press ----------

    def stop(self, targets: Iterable[str], by: str = "") -> list[str]:
        """A STOP button: `targets` are robots' names, "ai" or "all"; `by` is the device. Returns
        what it stopped. No target, or a robot that is not here: Stop All, the safe side."""
        targets, names = list(dict.fromkeys(targets)), self.names()
        if not targets or any(t not in (ALL, AI, *names) for t in targets):
            targets = [ALL]
        for t in targets:
            MARKS.press(t, by)
        words = f"{' and '.join(MARKS.stop_name(t) for t in targets)} pressed"
        said = f"{words} on {by}" if by else words
        log.info("%s", said)
        self._stop_robots(targets, names, said)
        note(self.app, said, "stop")
        self.tell()
        return targets

    def stop_once(self, targets: Iterable[str], by: str, number: str) -> bool:
        """A STOP with a number (issue #772): a page sends it again when it got no answer. The same
        number counts once, also after a Resume. False: it came before, and nothing is pressed."""
        if number and number in self._numbers:
            log.info("STOP %r came again: it counts once", number)
            return False
        self.stop(targets, by)
        if number:
            self._numbers[number] = None
            if len(self._numbers) > NUMBERS:
                del self._numbers[next(iter(self._numbers))]
        return True

    def _stop_robots(self, targets: list[str], names: list[str], by: str) -> None:
        bodies = {MARKS.body(t) for t in targets}
        robots = [n for n in names if ALL in targets or MARKS.body(n) in bodies]
        ai = AI in targets
        for each in self._arms():
            if each.arm.name in robots or (ai and each.motion_active):
                try:
                    each.stop(by)
                except Exception:  # the others must still stop
                    log.exception("%s: STOP failed", each.arm.name)
        for name, (plugin, desk) in self._robots.items():
            if name in robots:
                self._start(name, desk.stop(by) if desk else plugin.stop(self.app, name))
            elif ai and plugin.live_kind != "arm":  # with no desk, nobody knows who moves it
                self._start(name, desk.stop_ai(by) if desk else plugin.stop(self.app, name))
            if plugin.end_programs and (name in robots or ai):
                only_ai = name not in robots
                self._run(plugin.end_programs(self.app, name, by, only_ai), f"{name}: programs")

    def _start(self, name: str, stopping: Awaitable[bool | None]) -> None:
        async def stop() -> None:
            ok = False
            try:
                async with asyncio.timeout(CONFIRM_S):
                    ok = await stopping is not False
            except TimeoutError:
                pass
            finally:
                (self.failed.discard if ok else self.failed.add)(name)
                self.tell()
            if not ok:
                log.warning("%s: STOP not confirmed: press it again", name)

        self._run(stop(), name)

    def _run(self, work: Awaitable, what: str) -> None:
        async def run() -> None:
            try:
                await work
            except Exception:  # each robot on its own
                log.exception("%s: STOP failed", what)
            self.tell()

        task = asyncio.get_running_loop().create_task(run())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def end_programs(self, robot: str) -> str:
        """An AI's `stop` tool for an arm: end the programs that move it. Returns their warning."""
        warning = self._warning([p for p in self.programs() if p.robot == robot])
        if robot in self._robots and (end := self._robots[robot][0].end_programs):
            self._run(end(self.app, robot, "An AI's stop", False), f"{robot}: programs")
        return warning

    def resume(self, targets: Iterable[str], by: str = "") -> None:
        """A Resume button. It moves nothing and starts nothing."""
        for t in dict.fromkeys(targets):
            if t not in (ALL, AI, *self.names()):
                continue
            MARKS.resume(t)
            said = f"{MARKS.resume_name(t)} pressed" + (f" on {by}" if by else "")
            log.info("%s", said)
            note(self.app, said, "stop")
        self.failed = {name for name in self.failed if MARKS.stopped(name)}
        self.tell()

    def tell(self) -> None:
        self.changed.set()
        self.changed = asyncio.Event()

    # ---------- what the pages show ----------

    def programs(self) -> list[Program]:
        """The programs that move a robot past the brain now."""
        out: list[Program] = []
        for p in {id(p): p for p, _ in self._robots.values()}.values():
            if p.programs:
                try:
                    out += p.programs(self.app)
                except Exception:
                    log.exception("%s: its programs failed", p.title)
        return out

    @staticmethod
    def _warning(programs: list[Program]) -> str:
        return " ".join(dict.fromkeys(p.warning for p in programs if p.warning))

    def state(self) -> dict:
        """The `stops` message (docs/dev/protocol.md): each button's state, and what stops."""
        programs = self.programs()
        failed = self.failed | {p.robot for p in programs if p.stop_failed}
        failed |= {x.arm.name for x in self._arms() if x.arm_connected and x.stop_failed}

        def target(name: str, ends: list[Program]) -> dict:
            return {
                "stopped": MARKS.stopped(name),
                "said": _said(name),
                "warning": self._warning(ends),
            }

        bodies = {MARKS.body(name) for name in failed}
        robots = {}
        for name in self.names():
            state = target(name, [p for p in programs if p.robot == name])
            robots[name] = state | {"name": MARKS.body(name), "failed": MARKS.body(name) in bodies}
        return {
            "type": "stops",
            "all": target(ALL, programs),
            "ai": target(AI, [p for p in programs if p.ai]),
            "robots": robots,
        }


def _said(target: str) -> str:
    """ "Stop raspbot1 is on (pi7, 14:02)", with each button that holds the target; "" for none."""
    on = []
    for name, mark in MARKS.on(target):
        at = time.strftime("%H:%M", time.localtime(mark.at))
        on.append(f"{name} is on ({f'{mark.by}, ' if mark.by else ''}{at})")
    return ". ".join(on)
