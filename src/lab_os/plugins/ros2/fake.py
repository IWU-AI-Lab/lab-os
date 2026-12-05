"""A fake rosbridge with a fake ROS 2 driver behind it (issue #478): fake robot first.

It speaks the same JSON over a WebSocket as `rosbridge_server`, so the brain's client
(`lab_os.plugins.ros2.rosbridge`) runs unchanged against it. It sends the recorded messages of
recorded.json on the robot's topics (the camera, the range, the battery) and odometry from the
velocity it got on the drive topic. Its driver stops when no command came for `timeout_s`, as a
driver with a `cmd_vel` timeout does; `timeout_s=None` plays a driver without one (the stop check
then refuses to drive).

`lab-os serve --fake ros2` and the test mode run it on 127.0.0.1 inside the brain; the tests too.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import json
import time
from pathlib import Path

from aiohttp import WSMsgType, web

from lab_os.plugins.ros2.driver import Settings

RECORDED = Path(__file__).with_name("recorded.json")
TICK_S = 0.05
CAMERA_S = 0.1  # the fake camera's picture rate (10 a second)


class FakeRosbridge:
    def __init__(self, settings: Settings, timeout_s: float | None = 0.5) -> None:
        self.settings = settings
        self.timeout_s = timeout_s
        self.recorded = json.loads(RECORDED.read_text())
        self.velocity = (0.0, 0.0)  # what the fake driver does now: linear x, angular z
        self.last_cmd = 0.0
        self.commands: list[tuple[float, float]] = []  # every velocity it got, for the tests
        self.advertised: dict[str, str] = {}
        self.up = True  # the test mode's Simulation page unplugs it
        self.url = ""
        self._pages: set[web.WebSocketResponse] = set()
        self._runner: web.AppRunner | None = None
        self._task: asyncio.Task | None = None

    async def start(self) -> str:
        """Listen on a free port of 127.0.0.1. Returns its ws:// address."""
        app = web.Application()
        app.router.add_get("/", self._ws)
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        site = web.TCPSite(self._runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]  # noqa: SLF001 (aiohttp gives no getter)
        self.url = f"ws://127.0.0.1:{port}"
        self._task = asyncio.create_task(self._drive())
        return self.url

    async def close(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        for ws in list(self._pages):
            await ws.close()
        if self._runner:
            await self._runner.cleanup()

    async def unplug(self, unplugged: bool) -> None:
        self.up = not unplugged
        if unplugged:
            for ws in list(self._pages):
                await ws.close()

    async def _drive(self) -> None:
        """The fake driver: it stops when the commands stop (with a timeout)."""
        while True:
            await asyncio.sleep(TICK_S)
            stale = time.monotonic() - self.last_cmd
            if self.timeout_s is not None and stale > self.timeout_s:
                self.velocity = (0.0, 0.0)

    async def _ws(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=5.0)
        await ws.prepare(request)
        if not self.up:
            await ws.close()
            return ws
        self._pages.add(ws)
        senders: list[asyncio.Task] = []
        try:
            async for m in ws:
                if m.type != WSMsgType.TEXT:
                    continue
                msg = json.loads(m.data)
                op = msg.get("op")
                if op == "advertise":
                    self.advertised[msg["topic"]] = msg.get("type", "")
                elif op == "publish" and msg.get("topic") == self.settings.cmd_vel:
                    t = msg["msg"]
                    v = (float(t["linear"]["x"]), float(t["angular"]["z"]))
                    self.velocity, self.last_cmd = v, time.monotonic()
                    self.commands.append(v)
                elif op == "subscribe":
                    role = self._role(msg["topic"])
                    if role:
                        rate = max(msg.get("throttle_rate", 0) / 1000, TICK_S)
                        senders.append(
                            asyncio.create_task(self._send(ws, msg["topic"], role, rate))
                        )
        finally:
            for t in senders:
                t.cancel()
            self._pages.discard(ws)
        return ws

    def _role(self, topic: str) -> str:
        s = self.settings
        roles = {s.camera: "camera", s.range: "range", s.battery: "battery", s.odom: "odom"}
        roles.pop("", None)
        return roles.get(topic, "")

    def message(self, role: str) -> dict:
        msg = copy.deepcopy(self.recorded[role])
        if role == "odom":
            twist = msg["twist"]["twist"]
            twist["linear"]["x"], twist["angular"]["z"] = self.velocity
        return msg

    async def _send(self, ws: web.WebSocketResponse, topic: str, role: str, every: float) -> None:
        every = max(every, CAMERA_S) if role == "camera" else every
        with contextlib.suppress(ConnectionError, RuntimeError):
            while not ws.closed:
                out = {"op": "publish", "topic": topic, "msg": self.message(role)}
                await ws.send_str(json.dumps(out))
                await asyncio.sleep(every)
