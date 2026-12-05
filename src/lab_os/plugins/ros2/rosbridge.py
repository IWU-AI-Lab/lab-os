"""A small rosbridge client (issue #478): JSON over a WebSocket, so the brain needs no ROS.

rosbridge (`rosbridge_server`, the rosbridge suite) runs on the robot's computer, beside the
robot's own ROS 2 driver. Its protocol is plain JSON messages with an "op":
https://github.com/RobotWebTools/rosbridge_suite/blob/ros2/ROSBRIDGE_PROTOCOL.md
This client uses four of them: advertise, publish, subscribe, and the incoming publish.

Why not roslibpy (the rosbridge suite's Python client): it runs a Twisted reactor in its own thread,
which cannot start again after it stops, beside the brain's asyncio loop. The four messages are
a few lines on aiohttp, which the brain already has.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass

import aiohttp

log = logging.getLogger(__name__)

RECONNECT_S = 3.0
CONNECT_TIMEOUT_S = 3.0


@dataclass
class Subscription:
    topic: str
    on_message: Callable[[dict], None]
    throttle_ms: int = 0  # rosbridge sends at most one message in this many ms (0: each one)


class Rosbridge:
    """One rosbridge connection. `run()` connects, and connects again after a loss. Each new
    connection advertises and subscribes again. `publish` while not connected does nothing and
    returns False."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.connected = False
        self.error = ""  # why the last try failed, for the pages
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._advertised: dict[str, str] = {}  # topic → type
        self._subs: list[Subscription] = []
        self._said = ""  # the last error logged: each error is logged once

    def advertise(self, topic: str, msg_type: str) -> None:
        """Say that this client publishes on `topic` (now, and after each reconnect)."""
        self._advertised[topic] = msg_type

    def subscribe(self, topic: str, on_message: Callable[[dict], None], throttle_ms: int = 0):
        """Get each message on `topic` (now, and after each reconnect). No type: rosbridge takes
        the type that the topic has on the robot."""
        self._subs.append(Subscription(topic, on_message, throttle_ms))

    async def publish(self, topic: str, msg: dict) -> bool:
        ws = self._ws
        if ws is None or ws.closed or not self.connected:
            return False
        try:
            await ws.send_str(json.dumps({"op": "publish", "topic": topic, "msg": msg}))
        except (ConnectionError, RuntimeError) as e:
            self._fail(f"rosbridge at {self.url}: {e}")
            return False
        return True

    async def _hello(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        for topic, msg_type in self._advertised.items():
            await ws.send_str(json.dumps({"op": "advertise", "topic": topic, "type": msg_type}))
        for s in self._subs:
            msg = {"op": "subscribe", "topic": s.topic, "queue_length": 1}
            if s.throttle_ms:
                msg["throttle_rate"] = s.throttle_ms
            await ws.send_str(json.dumps(msg))

    def _incoming(self, text: str) -> None:
        try:
            msg = json.loads(text)
        except ValueError:
            return
        if msg.get("op") == "publish":
            for s in self._subs:
                if s.topic == msg.get("topic") and isinstance(msg.get("msg"), dict):
                    s.on_message(msg["msg"])
        elif msg.get("op") == "status" and msg.get("level") in ("error", "warning"):
            log.warning("rosbridge at %s: %s", self.url, msg.get("msg"))

    def _fail(self, why: str) -> None:
        self.connected = False
        self.error = why
        if why != self._said:
            log.warning("%s", why)
            self._said = why

    async def run(self) -> None:
        timeout = aiohttp.ClientTimeout(total=None, sock_connect=CONNECT_TIMEOUT_S)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            while True:
                try:
                    async with session.ws_connect(self.url, heartbeat=5.0) as ws:
                        self._ws = ws
                        await self._hello(ws)
                        self.connected, self.error, self._said = True, "", ""
                        log.info("rosbridge at %s: connected", self.url)
                        async for m in ws:
                            if m.type == aiohttp.WSMsgType.TEXT:
                                self._incoming(m.data)
                            elif m.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                                break
                    self._fail(f"rosbridge at {self.url} closed the connection.")
                except (aiohttp.ClientError, OSError, TimeoutError) as e:
                    self._fail(
                        f"rosbridge at {self.url} does not answer ({e or type(e).__name__})."
                    )
                finally:
                    self._ws = None
                    self.connected = False
                await asyncio.sleep(RECONNECT_S)

    async def close(self) -> None:
        ws = self._ws
        if ws is not None:
            with contextlib.suppress(Exception):
                await ws.close()
