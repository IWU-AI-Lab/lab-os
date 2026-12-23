"""LeLab's own stops, on its port (issue #750): how a STOP ends a movement that LeLab makes with the
green arm, whoever started LeLab. LeLab itself always goes on, and so does a model training: this
module has no call that ends one of them.

| LeLab's movement | A person's or an AI's | Its calls |
|---|---|---|
| Teleoperation | a person's | POST /stop-teleoperation, GET /teleoperation-status |
| Recording | a person's | POST /stop-recording, GET /recording-status |
| Replay of a recording | a person's | POST /stop-replay, GET /replay-status |
| Inference (a trained policy) | an AI's | POST /stop-inference, GET /inference-status |

The names and the answers are from LeLab's code of 2026-12-10 (huggingface/leLab, 1dcaf42). A STOP
sends its calls at the same time. A movement ended only when LeLab says so; until then `unconfirmed`
has it, and the pages say "STOP not confirmed". A call that LeLab does not have is unconfirmed too.
"""

import asyncio
import logging
import time

import aiohttp

from lab_os import green
from lab_os.stops import AI, MARKS

log = logging.getLogger(__name__)

MOVEMENTS = {"teleoperation": False, "recording": False, "replay": False, "inference": True}
LOOK_S = 2.0  # how often the brain asks LeLab what moves
ANSWER_S = 1.0  # one status answer, at most
CONFIRM_S = 2.5  # a movement that did not end after this long: STOP not confirmed
STOP_S = 10.0  # one stop call, at most (LeLab waits up to 5 s for its own program)
HANGS_S = 4.9  # after this long, /stop-teleoperation says "stopped" also when it did not end
FORGET_S = 10.0  # after Resume, an old "not confirmed" goes


class LeLab:
    def __init__(self, url: str = "", robot: str = green.GREEN[0]) -> None:
        self.url, self.robot = url or green.LELAB_URL, robot
        self.moves: set[str] = set()  # the movements that LeLab makes now
        self.unconfirmed: set[str] = set()  # a STOP asked for the end, and LeLab did not confirm it
        self._asked = 0.0  # when the last STOP came (monotonic)

    async def _get(self, session: aiohttp.ClientSession, kind: str) -> bool | None:
        """LeLab makes this movement now? None: LeLab did not say."""
        limit = aiohttp.ClientTimeout(total=ANSWER_S)
        try:
            async with session.get(f"{self.url}/{kind}-status", timeout=limit) as r:
                said = await r.json() if r.status == 200 else None
        except aiohttp.ClientConnectorError:
            return False  # no LeLab
        except (aiohttp.ClientError, TimeoutError, ValueError):
            return None
        if not isinstance(said, dict) or f"{kind}_active" not in said:
            return None
        # a recording that LeLab saves moves nothing: its loop has ended
        return bool(said[f"{kind}_active"]) and said.get("current_phase") != "completed"

    async def look(self) -> None:
        """Ask LeLab what moves now."""
        async with aiohttp.ClientSession() as session:
            said = await asyncio.gather(*(self._get(session, k) for k in MOVEMENTS))
        self.moves = {k for k, moves in zip(MOVEMENTS, said, strict=True) if moves}
        held = MARKS.stopped(self.robot) or MARKS.stopped(AI)
        if not held and time.monotonic() - self._asked > FORGET_S:
            self.unconfirmed.clear()

    async def watch(self) -> None:
        while True:
            try:
                await self.look()
            except Exception:  # the pages' words must not end with one bad answer
                log.exception("LeLab: the status failed")
            await asyncio.sleep(LOOK_S)

    async def end(self, only_ai: bool = False) -> None:
        """End what LeLab does with the arm (`only_ai`: only the inference). Returns when LeLab
        confirmed it or did not answer in time; `unconfirmed` has what did not end."""
        self._asked = time.monotonic()
        kinds = [k for k, ai in MOVEMENTS.items() if ai or not only_ai]
        async with aiohttp.ClientSession() as session:
            await asyncio.gather(*(self._end_and_say(session, k) for k in kinds))

    async def _end_and_say(self, session: aiohttp.ClientSession, kind: str) -> None:
        ending = asyncio.create_task(self._end_one(session, kind))
        done, _ = await asyncio.wait({ending}, timeout=CONFIRM_S)
        if not done:
            self.unconfirmed.add(kind)
        if await ending:
            self.unconfirmed.discard(kind)
            self.moves.discard(kind)
        else:
            self.unconfirmed.add(kind)
            log.warning("STOP not confirmed: LeLab did not say that its %s ended", kind)

    async def _end_one(self, session: aiohttp.ClientSession, kind: str) -> bool:
        """True: LeLab says that this movement ended, or that there was none."""
        began = time.monotonic()
        try:
            limit = aiohttp.ClientTimeout(total=STOP_S)
            async with session.post(f"{self.url}/stop-{kind}", timeout=limit) as r:
                if r.status == 404:
                    return False
                await r.read()
        except aiohttp.ClientConnectorError:
            return True  # no LeLab: nothing of it moves the arm
        except (aiohttp.ClientError, TimeoutError):
            return False
        if kind == "teleoperation" and time.monotonic() - began >= HANGS_S:
            return False
        while time.monotonic() - began < STOP_S:
            if await self._get(session, kind) is False:
                return True
            await asyncio.sleep(0.1)
        return False
