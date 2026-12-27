"""The hub chat's tools: the brain's own MCP tools, offered to the chat model in the OpenAI-style
"tools" format. **Read tools only** (rule 5): every tool must be annotated read-only, and a few
names are refused outright, so a move tool never reaches the hub's chat, unless ⚙ → Assistant →
Full Access is on (quick job 80): then every tool, the move and picture tools included; a
picture goes to the model as an image (`take_images`).
With Full Access, the assistant may do what the asking screen may do (issue #626): each tool needs
what its button needs (`needs`), checked when the tools are listed and again at each call. A tool of
one robot needs May drive for that robot (issue #777). Full Access never goes around a robot's AI
mode: the MCP server checks it for every AI (`lab_os.permissions`)."""

import json
import logging
from collections.abc import Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from lab_os.asker import DRIVE_TAKEN
from lab_os.new_arm import NEW_ARM
from lab_os.plugins.base import WhichRobot
from lab_os.tools.shots import META

log = logging.getLogger(__name__)

NEVER = {
    "move_joints",
    "gripper",
    "move_to",
    "go_to_pose",
    "pick_at",
    "place_at",
    "search_for_object",
    "stop",
    "wave",
    "preview_move",  # nothing moves, but it is for a move: with Full Access only
}  # belt and braces
NOT_FOR_CHAT = {
    "pose_view",
    "camera_snapshot",
    "table_point",
    "find_object",
}  # read tools about a picture: the chat takes text (and each robot plug-in's `picture_tools`)


def not_for_chat() -> set[str]:
    """NOT_FOR_CHAT and the robot plug-ins' picture tools (the Raspbot's camera; issue #477)."""
    from lab_os import plugins

    return NOT_FOR_CHAT.union(*(p.picture_tools for p in plugins.discover().values()))


def remote_refused() -> frozenset[str]:
    """The robot plug-ins' tools that the chat offers only on the brain's computer."""
    from lab_os import plugins

    return frozenset().union(*(p.remote_refused for p in plugins.discover().values()))


# What the asking screen must have for a tool (issue #626), the same as for its button
DRIVE = "drive"  # May drive, for the tool's robot
BRAIN = "brain"  # the brain's own computer
MISSING = {
    DRIVE: "this screen does not have the May drive permission (the Command Center on the brain's "
    "computer gives it)",
    BRAIN: "only the brain's own computer may do this",
}
ANY_SCREEN = {"open_on_device", "bring_back", "set_up_the_room", "say_aloud"}
MAX_SPEED = "set_max_speed"
DRIVING_SCREEN = {"teleop_speed", "teleop_mode", "change_device_setting", MAX_SPEED}


def _moves_a_robot(ann) -> bool:  # mcp_server.MOVE
    return bool(ann and ann.destructive_hint and ann.open_world_hint)


def _stops_a_robot(ann) -> bool:  # mcp_server.STOP: every screen may stop a robot
    return bool(ann and ann.idempotent_hint and not ann.destructive_hint)


def needs(tool, brain_only: frozenset[str] = frozenset()) -> str:
    """What the asking screen must have for this MCP tool: "" (nothing), DRIVE or BRAIN. A tool
    that changes something and is not in a list above needs the brain's computer. `brain_only`:
    the plug-ins' `remote_refused`."""
    ann = tool.annotations
    if tool.name in brain_only:
        return BRAIN
    if tool.name in ANY_SCREEN or (ann and ann.read_only_hint) or _stops_a_robot(ann):
        return ""
    if tool.name in DRIVING_SCREEN or _moves_a_robot(ann):
        return DRIVE
    return BRAIN


# The tools that change what a screen shows: none of them works for a question from a locked
# screen (issue #782). The first is the chat's own, the next two are the hub's desks'.
SCREEN_TOOLS = {
    "open_page",
    "show_on_screens",
    "set_up_room",
    "open_on_device",
    "bring_back",
    "set_up_the_room",
}


def locked_result(why: str) -> str:
    """What such a tool returns there. `why`: "This screen is locked to Arm Control."."""
    return (
        f"Error: {why} Nothing opened or closed, here or on another screen. Tell the person that "
        "this screen is locked. Every other request works."
    )


MAX_RESULT_CHARS = 14_000
# A move tool's result after a STOP in the same question (issue #625)
STOPPED = (
    "Error: STOP was pressed, so this request stopped and nothing moves any more. Tell the person "
    "that the request stopped. Don't start it again unless they ask."
)

# The same after May drive was taken away from the asking screen (issue #653)
TAKEN = f"Error: {DRIVE_TAKEN} Nothing moves any more. Tell the person why the request ended."

# The same after a real arm took the place of the fake one during the question (issue #728)
REPLACED = f"Error: {NEW_ARM} Nothing moves any more. Tell the person why the request ended."


class ChatTools:
    def __init__(self, server: MCPServer, full_access: Callable[[], bool] = lambda: False):
        self.server = server
        self.full_access = full_access  # read when the tools are listed for a question
        self._names: set[str] = set()
        self.moves: set[str] = set()  # the listed tools that move a robot
        self._needs: dict[str, str] = {}  # each tool of the question → what it needs
        # (need, robot): what the asking screen has now; no robot: for at least one
        self._has: Callable[..., bool] = lambda need, robot="": True
        self.refused: dict[str, str] = {}  # the tools the asking screen may not use → the need
        self._images: list[dict] = []  # pictures from the last calls, for the model

    async def openai_tools(
        self,
        skip: set[str] | frozenset = frozenset(),
        only: set[str] | None = None,
        has: Callable[..., bool] = lambda need, robot="": True,
    ) -> list[dict]:
        """The tools for one question (`skip`: names the chat has its own tool for). `only`:
        exactly these tools, whatever Full Access says (an AI task, issue #567). `has(need, robot)`:
        whether the asking screen has DRIVE (for this robot, "" for any) or BRAIN now (issue #626);
        asked again at each call."""
        full = self.full_access()
        hidden, brain_only = not_for_chat(), remote_refused()
        tools, moves = [], set()
        self._has, self._needs, self.refused = has, {}, {}
        for t in await self.server.list_tools():
            ann = t.annotations
            if t.name in skip:
                continue
            if only is not None:
                if t.name not in only:
                    continue
            elif not full and (t.name in NEVER | hidden or not (ann and ann.read_only_hint)):
                continue
            need = self._needs[t.name] = needs(t, brain_only)
            if need and not has(need):
                self.refused[t.name] = need
                continue
            if _moves_a_robot(ann):
                moves.add(t.name)
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description or "",
                        "parameters": t.input_schema,
                    },
                }
            )
        self._names, self.moves = {t["function"]["name"] for t in tools}, moves
        return tools

    def needs_drive(self, name: str) -> bool:
        """A tool of this question that needs May drive."""
        return self._needs.get(name) == DRIVE

    def robot_of(self, name: str, arguments: str) -> str:
        """The one robot that this call is for, "" when it has none (a program) or does not say
        which one (the call itself then refuses)."""
        try:
            args = json.loads(arguments or "{}")
        except ValueError:
            return ""
        if not isinstance(args, dict):
            return ""
        find = getattr(self.server, "robot_of", lambda _tool, _args: "")
        try:
            robot = find(name, args)
        except WhichRobot:
            return ""
        return robot or (str(args.get("robot") or "") if name == MAX_SPEED else "")

    async def call(self, name: str, arguments: str) -> str:
        """Run a listed tool; the result (or the reason it failed) as text for the model."""
        need = self._needs.get(name, "")
        # also when May drive went off during the question
        if need and not self._has(need, self.robot_of(name, arguments)):
            return f"Error: {MISSING[need]}. Nothing was done. Tell the person what is missing."
        if name not in self._names:
            return f"Error: {name!r} isn't a tool you have now."
        try:
            args = json.loads(arguments or "{}")
            if not isinstance(args, dict):
                raise ValueError("arguments must be an object")
        except ValueError as e:
            return f"Error: the arguments aren't valid JSON ({e})."
        try:
            result = await self.server.call_tool(name, args)
        except ToolError as e:
            return f"Error: {e}"
        except Exception as e:  # a tool crashed: tell the model, keep the chat alive
            log.warning("chat tool %s failed: %r", name, e)
            return f"Error: {name} failed."
        for c in result.content:  # a picture (camera_snapshot, pose_view): kept for the model
            if getattr(c, "type", "") == "image":
                url = f"data:{c.mime_type};base64,{c.data}"
                about = (getattr(c, "meta", None) or {}).get(META) or {}
                self._images.append(about | {"tool": name, "url": url})
        if getattr(result, "structured_content", None):
            text = json.dumps(result.structured_content, ensure_ascii=False)
        else:
            text = "\n".join(getattr(c, "text", "") for c in result.content)
        if getattr(result, "is_error", False):
            text = f"Error: {text}"
        return text[:MAX_RESULT_CHARS]

    def take_images(self) -> list[dict]:
        """The pictures the tool calls since the last time returned ({"tool", "url"}, and a
        camera picture's `Shot.about`), once."""
        images, self._images = self._images, []
        return images
