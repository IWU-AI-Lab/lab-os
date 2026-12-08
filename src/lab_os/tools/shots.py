"""A camera picture that an AI tool gives, with what its label needs (issue #674): when it was
taken, by which camera, and where that camera looked from the robot's front. It goes in the MCP
picture's `_meta`, so any robot's tool can give it, and nothing changes for another AI tool."""

import time

from mcp.server.mcpserver import Image

META = "lab-os/picture"


def now() -> float:
    """The pictures' clock. Not `monotonic`: the brain keeps pictures over a restart."""
    return time.time()


class Shot(Image):
    """`direction`: where the camera looked from the robot's front, in words ("30° left"), or ""
    when the robot does not know it. `part`: cut out of a larger picture."""

    def __init__(
        self,
        jpeg: bytes,
        camera: str,
        direction: str = "",
        taken: float | None = None,
        part: bool = False,
    ):
        super().__init__(data=jpeg, format="jpeg")
        self.about = {
            "camera": camera,
            "direction": direction,
            "taken": now() if taken is None else taken,
            "part": part,
        }

    def to_image_content(self):
        return super().to_image_content().model_copy(update={"meta": {META: self.about}})
