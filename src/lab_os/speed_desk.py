"""The Speed slider's and the Max Speed box's part in the brain (issue #776), for every robot.

GET  /api/speed           every robot's `state`
GET  /api/speed/{robot}   one robot's `state`, and "may_change": this screen may change it
POST /api/speed/{robot}   {"max_speed": 0.6} the robot's own Max Speed; {"speed": 0.3} its Speed.
                          Only a screen that may drive the robot, also while an AI drives it

The robots: the arms of the teleop loop, and each robot of a plug-in that says what 100 % means
(`RobotPlugin.top_speeds`). A plug-in gives nothing else. Its controller (`Desk`) keeps the Speed;
for a plug-in with no controller, this desk keeps it. The shared page parts: /web/speed.js.
"""

from collections.abc import Callable, Iterable

from aiohttp import web

from lab_os import plugins as robot_plugins
from lab_os.asker import TASK_ROBOT
from lab_os.permissions import PERMISSIONS
from lab_os.plugins.base import NO_MOTION, RobotPlugin
from lab_os.speeds import LIMITS, START_SPEED, KeptSpeed, RobotSpeed, percent

MASTER_ONLY_A_PERSON = "Only a person can change the Master Max Speed."
MAY_NOT = "Only a screen that may drive this robot can change its speed."


class SpeedRefused(ValueError):
    """An AI may not do this; the message is a sentence for it."""


class SpeedDesk:
    def __init__(self, loop, may_drive: Callable[[web.Request, str, bool | None], bool]) -> None:
        """`may_drive(request, robot, fake)`: may this screen drive the robot? `fake`: a plug-in's
        robot is a fake one; None: an arm."""
        self.loop, self.may_drive = loop, may_drive
        self._robots: dict[str, tuple[RobotPlugin, RobotSpeed]] = {}
        self._top: dict[str, dict[str, str]] = {}  # what 100 % means for each robot

    def add_robots(
        self, plugin: RobotPlugin, names: Iterable[str], desk=None, speeds: dict | None = None
    ) -> None:
        """The brain started this plug-in. `desk`: its robot's controller, when it has one.
        `speeds`: the robots' Speed at the start, from devices.yaml."""
        if not plugin.top_speeds or plugin.live_kind == "arm":  # the arms are the loop's
            return
        for name in names:
            own = isinstance(desk, RobotSpeed) and desk.name == name
            start = (speeds or {}).get(name, START_SPEED)
            self._robots[name] = (plugin, desk if own else KeptSpeed(name, start))

    def _arms(self) -> dict:
        arms = [x for x in (self.loop, self.loop.left) if x is not None]
        return {x.arm.name: x for x in arms}

    def names(self) -> list[str]:
        return list(dict.fromkeys([*self._arms(), *self._robots]))

    def robot(self, name: str) -> RobotSpeed:
        """A plug-in robot's Speed: its driver reads `.speed` (a fraction of its top speed)."""
        return self._robots[name][1]

    # ---------- what the pages show ----------

    def state(self, name: str) -> dict:
        """KeyError: no such robot."""
        if (arm := self._arms().get(name)) is not None:
            speed, lowest = arm.speed_scale, arm.LOWEST_SPEED
        else:
            robot = self.robot(name)
            speed, lowest = robot.speed, robot.LOWEST_SPEED
        if name not in self._top:  # read once: the status asks 10 times a second
            plugin = _arm_plugin(arm.arm.model) if arm is not None else self._robots[name][0]
            top = plugin.top_speeds if plugin else {}
            self._top[name] = top(name) if callable(top) else dict(top)
        return {
            "robot": name,
            "speed": speed,
            "lowest": lowest,
            "max_speed": LIMITS.own(name),
            "limit": LIMITS.limit(name),
            "master": LIMITS.master,
            "top": self._top[name],
        }

    def arms(self) -> list[dict]:
        return [self.state(name) for name in self._arms()]

    # ---------- the changes ----------

    def set_speed(
        self, name: str, speed: float, may: Callable[[str], bool] = lambda robot: True
    ) -> None:
        """`may(robot)`: who asks may change that robot, for the one slider of two arms."""
        if name in self._arms():
            self.loop.set_speed(speed, may)
        else:
            self.robot(name).set_speed(speed)

    async def ai_max_speed(self, name: str, pct: float, may_move: bool) -> dict:
        """An AI's change of Max Speed, only of a robot that it may drive. Down: at once. Up: a
        person says yes for this one change, in every AI mode (issue #777)."""
        if name not in self.names():
            raise SpeedRefused(f"No robot called {name}. The robots: {', '.join(self.names())}.")
        if (mine := TASK_ROBOT.get()) and mine != name:
            raise SpeedRefused(f"This task is for {mine}: it changes no other robot.")
        if why := PERMISSIONS.why_no_ai(name, asked=False):
            raise SpeedRefused(why)
        if not may_move:
            raise SpeedRefused(NO_MOTION)
        before = percent(LIMITS.own(name))
        if pct > before and (why := await PERMISSIONS.ask_max_speed(name, before, pct)):
            raise SpeedRefused(why)
        if pct != before:
            LIMITS.set_max(name, pct / 100)
        out = {"robot": name} | LIMITS.for_ai(name)
        if LIMITS.by_master(name):
            out["message"] = (
                f"The Master Max Speed limits {name} to {percent(LIMITS.master)} %. "
                f"{MASTER_ONLY_A_PERSON}"
            )
        return out

    # ---------- the API ----------

    def _may_change(self, request: web.Request, name: str) -> bool:
        entry = self._robots.get(name)
        return self.may_drive(request, name, entry[1].is_fake if entry else None)

    def _answer(self, request: web.Request, name: str) -> dict:
        return self.state(name) | {"may_change": self._may_change(request, name)}

    def _named(self, request: web.Request) -> str:
        name = request.match_info["robot"]
        if name not in self.names():
            raise web.HTTPNotFound(text=f"No robot called {name}.")
        return name

    async def api_all(self, request: web.Request) -> web.Response:
        return web.json_response({"robots": [self._answer(request, n) for n in self.names()]})

    async def api_get(self, request: web.Request) -> web.Response:
        return web.json_response(self._answer(request, self._named(request)))

    async def api_set(self, request: web.Request) -> web.Response:
        name = self._named(request)
        if not self._may_change(request, name):
            return web.json_response({"ok": False, "message": MAY_NOT}, status=403)
        try:
            body = await request.json()
            if "max_speed" in body:
                LIMITS.set_max(name, body["max_speed"])
            else:
                self.set_speed(name, body["speed"], lambda n: self._may_change(request, n))
        except (ValueError, TypeError, KeyError):
            message = "Give the speed as a number."
            return web.json_response({"ok": False, "message": message}, status=400)
        return web.json_response({"ok": True} | self._answer(request, name))

    def add_routes(self, app: web.Application) -> None:
        app.router.add_get("/api/speed", self.api_all)
        app.router.add_get("/api/speed/{robot}", self.api_get)
        app.router.add_post("/api/speed/{robot}", self.api_set)


def _arm_plugin(model: str) -> RobotPlugin | None:
    """The plug-in of an arm's driver model (the shared fake arm is a software SO-101)."""
    every = robot_plugins.discover().values()
    return next((p for p in every if p.monitor and model in p.monitor.models), None)
