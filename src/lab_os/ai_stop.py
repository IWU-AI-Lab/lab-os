"""After a person's STOP, the AI tools outside lab-os wait for a person's Resume (issue #652).

Claude Code, Codex and any other MCP client call the move tools one at a time, and each call is its
own request. So the brain keeps the STOP: until a person presses Resume on AI Control, the MCP
server refuses their moves and programs, for every robot (`tools.mcp_server.LabServer`). Only a
person's STOP counts (a page, the Phone Remote, A/X on the Quest: `teleop.server.stop_programs`),
not a `stop` call of an AI. The hub's assistant, AI tasks and driving by hand do not look at it. A
new start of the brain begins with no STOP.
"""

import time

REFUSED = (
    "A person pressed STOP, so no AI tool may move a robot now. Only a person can permit it again, "
    "with Resume on AI Control (the page /ai). Do not try again by yourself: tell the user, and "
    "wait until the user says that they pressed Resume."
)


class AiStop:
    def __init__(self) -> None:
        self.at: float | None = None  # when (epoch seconds) the last STOP came; None: no STOP now
        self.by = ""  # the device it came from, "" when the page did not say

    @property
    def stopped(self) -> bool:
        return self.at is not None

    def press(self, by: str = "") -> None:
        self.at, self.by = time.time(), by

    def resume(self) -> None:
        self.at, self.by = None, ""

    def status(self) -> dict:
        return {"stopped": self.stopped, "at": self.at, "by": self.by}
