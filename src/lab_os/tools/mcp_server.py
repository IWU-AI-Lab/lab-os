"""The brain's MCP server: the robot tools and the project helper's read tools for AI tools
(Claude Code, Codex, Claude Desktop). The hub's own chat uses its read tools too (lab_os.ai.tools).

Listens on this computer only (127.0.0.1), on its own port next to the hub (default 8081, path
/mcp), in the brain's event loop, so the tools drive the same teleop loop as the pages. How to
connect: docs/guides/ai-control.md. Permission tiers (docs/plan/log.md): arm_status,
list_poses, pose_view, camera_snapshot, table_point, find_object, preview_move (nothing moves)
and the project tools
(project_status, list_docs, read_doc, search_docs, git_status, git_log, list_devices) are read;
stop is always allowed; move_joints, gripper, move_to, go_to_pose and search_for_object are move
(never allow-list them: each one should ask). The hub's buttons as tools (quick job 80)
are added by lab_os.hub.system_tools. While Stop AI, Stop All or the robot's own STOP is on, the
move tools refuse every AI until a person presses its Resume (`LabServer`, `lab_os.stops`). Each
robot's AI mode (Auto, Ask, Read-only; `lab_os.permissions`) is checked here too, before the tool.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from dataclasses import replace

import uvicorn
from mcp.server.mcpserver import Context, Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from lab_os.asker import AI_TOOL
from lab_os.permissions import PERMISSIONS, REQUEST, AiRequest, ai_request
from lab_os.plugins.base import WhichRobot, which_robot
from lab_os.robots.profiles import ARM_SKILLS
from lab_os.stops import MARKS, STOP_ENDED
from lab_os.tools.arm_tools import ArmTools
from lab_os.tools.calllog import PROGRAM, CallLog
from lab_os.tools.program import (
    DEFAULT_LIMIT_S,
    SESSION,
    ProgramRobot,
    ProgramRunner,
    ProgramSessions,
)
from lab_os.tools.project import NotFound, ProjectTools
from lab_os.tools.robot import SEARCH, Refused, RobotTools
from lab_os.tools.shots import Shot

log = logging.getLogger(__name__)

MCP_HOST = "127.0.0.1"  # never anything else: the move tools are for this computer only
DEFAULT_PORT = 8081
# When the brain stops, an AI tool's open connection gets this long, then it is cut (quick job 44)
STOP_WAIT_S = 1

INSTRUCTIONS = """\
Tools for the lab's robot arm, through the lab-os brain. Call arm_status first: it gives the joint
angles, the gripper's position (cm from the arm's base: x forward, y to the arm's left, z up, 0 =
the table, also for an arm standing on a plate), the tool angle (0 = gripper pointing up, 90 =
forward, 180 = straight down), who has control, the per-call limits, and the robot's skills (its
profile): a tool that isn't in "skills" is refused. Moves are small on purpose: a call moves at most
max_joint_change_deg per joint or max_move_cm (move_to) and says when it went only part of the way;
call again to continue. Every move returns where the arm really ended up: check it before the next
move. "result": "stopped_short" means the arm didn't get there (off_by_cm, joints_short_deg and a
message say how far): don't grip or carry on as if it had. Refusals say why; don't retry a refusal
unchanged. On a simulated arm only, a new move_joints, move_to, go_to_pose or gripper call during
your own move changes the arm's target at once, and the earlier call returns "result": "replaced".
If a move result says it was stopped, don't move again until the user says so. A person
has three kinds of STOP: Stop AI (no AI moves a robot), a STOP for each robot, and Stop All. While
one is on, a move that it stops is refused, and the refusal says which Resume a person must press:
tell the user, and wait. You cannot press it. All other tools go on. Your own stop call stops only
its robot, and needs no Resume. camera_snapshot
takes a real picture from a camera; on a camera with a table map it has a cm grid of the table on it
(table_point turns a pixel into cm): use it for an object's x and y, then the wrist camera to
fine-tune. find_object("cup") finds an object by its name with all the arm's cameras at the same
time (the brain's object detector, and the colour for a name with a colour) and gives its x and y
on the table and its place in each picture: use it first, then check with the picture. Only
"found" is for a pick; "out_of_reach" and "ignored" say what is not, and why. The picture counts
more than the detector: the detector misses things. When it finds nothing, look at the pictures of
all cameras yourself, and give table_point the pixel where the object touches the table. When its
answer does not fit the picture (for example a part of an arm), do not use it. table_point works
for the wrist camera too: an object in the wrist picture is no missing skill. When no camera sees
it, search_for_object moves the arm to look at the other parts of the table. pose_view draws the
arm as it is now (no camera): look at it after a move, with marks where you think the objects are,
before you grip.
Each robot has an AI mode, which only a person changes. Read-only: you can look, but every move is
refused. Ask: your first move waits until a person presses Allow (at most 60 s); then you move the
robot until the task ends. Auto: you move it without a question. A no counts for the whole request:
tell the user, and do not try again. When you are not sure what the person wants, ask in words
before you move. Someone watches the robot with STOP in reach, so say one short line before each
move. Named poses
(list_poses, go_to_pose): "ready" is the working pose, reaching forward a little above the table:
start a task from there. "home" is the folded pose the arm is left in: go there when the user says
you're done or asks for home.

Picking something up: find it with find_object, or on the stand camera's grid; move_to within
max_move_cm of the point above it; then pick_at (open, above, straight down, close, lift in one
call; it tilts the gripper up to 60° where pointing straight down can't reach; above the object the
wrist camera looks once more and corrects the place).

Putting something down: the normal way is pick_at, then place_at. After pick_at says "holding",
move_to within max_move_cm of the point above the place, then place_at(x, y, below_cm) (below_cm:
the height of the thing below, 0 for the table). It computes the heights and the jaw's distance
from the object's middle itself, and opens the gripper only at the place. It turns the wrist only
when the person asks for a direction: keep_direction=true ("put it down the same way"), or
turn_deg ("turn it to face the cup"). Don't compute these yourself with single moves.

Picking by hand (only when pick_at can't do it): come
down from above pointing straight down (tool angle 180), with the gripper fully open; look with
the wrist camera before closing (the object between the jaw tips); close fully (gripper 0); lift
a few cm and look again: the gripper stops part-way open on a held object. A thin object (a pen)
shows only as a thin line between the jaws in the wrist picture; the stand camera's picture shows
whether the object left its place. If unsure, stop and look instead of guessing; if a pick
missed, look before trying again. (Tips adapted from robot_MCP:
docs/dev/existing-work-teleop-ai.md.)

Tic-tac-toe on the paper grid: camera_snapshot of the stand camera with board true shows the board
and gives everything else you need (docs/archive/guides-2026-11-25/tic-tac-toe.md).

One program instead of many moves (run_program): when a task takes several moves (look, go
above, pick, carry), write one short Python program that calls the functions and run it in one
call. It runs on the brain with no wait between the steps, so it is much faster than single
calls. Use loops and ifs to check results (a move that went only part of the way says so in
"clipped"; call it again). Prefer it over many single moves. Single calls are for looking first.
The program's variables stay for the next program (its session): find the object in one program,
check the pictures, then pick it in the next with the same variables. preview_move checks a move
or a path with nothing moved (also inside a program): use it before a long or near-the-table path.
Each move's before and after camera pictures are in the result's "pictures" (files).

Several arms: arm_status lists "other_arms". When more than one arm is connected, give the arm's
name in `arm` in each call: a call without it is refused, and the answer names the arms. Only one
arm moves at a time: a move is refused while an AI moves another arm, or while a person drives one.
Nothing keeps two arms apart: look where the other arms are before you move near them. In a program
too, when more than one connected robot can do a call, name the robot in it (arm= or robot=), else
the program ends and lists the names. An AI task moves only its own robot.
The hub's buttons are tools too: hub_screens and open_on_device ("Open
on…"), bring_back, set_up_the_room, list_settings and change_setting, change_device_setting,
visitor_mode, quest_view, say_aloud, teleop_speed and teleop_mode, wave_arm, restart_lab_os and
shut_down_lab_os (only when asked). set_max_speed changes a robot's Max Speed, the limit of its
speed: to raise it, the brain asks a person each time. Only a person can change the Master Max
Speed, a robot's AI mode, and which robots a screen may drive.

Project tools (read only): project_status (the current focus and its steps), list_docs, read_doc
(one doc, or one section of it), search_docs, git_status, git_log, list_devices. Use them instead
of guessing about the project.
"""

WAVE = "wave_arm"  # the first arm's (lab_os.hub.system_tools)
READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)
MOVE = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=True)
STOP = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True)


# Every tool that moves a robot has this argument for an MCP client (`LabServer`): the assistant and
# the AI tasks know their goal
GOAL = "goal"
GOAL_FIELD = {
    "type": "string",
    "maxLength": 300,
    "description": "What the person asked for, in a few words (for example: pick up the red cube). "
    "The brain shows it when it asks a person whether you may move the robot.",
}
CLIENTS = {"claude-code": "Claude Code", "codex-mcp-client": "Codex", "claude-ai": "Claude"}


def client_name(context: Context) -> str:
    """The MCP client's name as a person reads it."""
    params = getattr(context.session, "client_params", None)
    info = getattr(params, "client_info", None)
    if info is None:
        return "An AI tool"
    return CLIENTS.get(info.name) or getattr(info, "title", None) or info.name or "An AI tool"


def in_words(tool: str, args: dict) -> str:
    """A move with no goal: the tool and its arguments."""
    said = ", ".join(f"{k} {v}" for k, v in args.items() if k != "code" and v is not None)
    return f"{tool.replace('_', ' ')} ({said})" if said else tool.replace("_", " ")


def _moves(tool) -> bool:
    ann = tool.annotations if tool else None
    return bool(ann and ann.destructive_hint and ann.open_world_hint)  # MOVE


def mark_ai_tool(ctx: Context) -> str:
    """Keep which AI tool makes this call (its MCP session) in AI_TOOL, for the robot it moves.
    Returns it ("" for the brain's own AI)."""
    try:
        headers = ctx.headers or {}
    except ValueError:  # the brain's own AI: the call did not come over HTTP
        headers = {}
    tool = headers.get("mcp-session-id") or ""
    AI_TOOL.set(tool)
    return tool


class LabServer(MCPServer):
    """The MCP server, where every AI's call comes in: Claude Code and the other MCP clients, the
    assistant and the AI tasks. Each call is a request of `lab_os.stops`, or part of one. A tool
    that moves a robot is refused before it starts while a STOP is on for the AI or for that robot,
    or when `lab_os.permissions` says no; in Ask it waits here for a person's yes. The robot asks
    both again itself."""

    def __init__(self, *args, calls: CallLog, **kw) -> None:
        super().__init__(*args, **kw)
        self.calls = calls
        self.mcp_sessions: set[str] = set()  # the MCP sessions that called a tool so far
        # a move tool's robot: (tool, arguments) → its name, "" when the tool has none of its own
        self.robot_of: Callable[[str, dict], str] = lambda _tool, _args: ""
        # each plug-in's tool → the plug-in's title and the names of all its robots (issue #781)
        self.plugin_tools: dict[str, tuple[str, list[str]]] = {}
        self.moving = 0  # the move tools' calls that run now, after a person's yes (issue #806)
        self.clients: dict[str, AiRequest] = {}  # each MCP session → what a person permitted it

    def check_stop(self, tool: str, args: dict, robot: str = "") -> None:
        """Refuse an AI's call while a STOP is on for the AI or for `robot`. Every MOVE tool has
        this check; a tool that only sometimes moves a robot calls it itself."""
        with MARKS.request():
            why = MARKS.why_not(robot)
        if why:
            self.calls.write(tool, args, "refused", why)
            raise ToolError(f"Refused: {why}")

    async def permit(self, tool: str, args: dict, robot: str) -> None:
        """Ask a person first when the robot is in Ask; refuse the call when an AI may not move it.
        Every MOVE tool has this check; another tool that moves a robot calls it itself."""
        if why := await PERMISSIONS.ask(robot):
            self.calls.write(tool, args, "refused", why)
            raise ToolError(f"Refused: {why}")

    def _request(self, session: str, context: Context | None, goal: str) -> AiRequest:
        """Whose request this call is part of. An MCP client's calls are all one request."""
        if session:
            if session not in self.clients:
                self.clients[session] = AiRequest(client_name(context), client=True)
            return replace(self.clients[session], goal=goal)  # it shares each yes and each no
        return REQUEST.get() or AiRequest(goal=goal, client=True)

    async def _handle_list_tools(self, ctx, params):
        """An MCP client's tools: each one that moves a robot also takes the goal."""
        # HACK: the MCP library has no public hook for this (docs/plan/current-focus.md → Hacks)
        out = await super()._handle_list_tools(ctx, params)
        for tool in out.tools:
            if _moves(tool):
                schema = tool.input_schema
                fields = (schema.get("properties") or {}) | {GOAL: GOAL_FIELD}
                tool.input_schema = schema | {"properties": fields}
        return out

    async def call_tool(self, name: str, arguments: dict, context: Context | None = None):
        moves = _moves(self._tool_manager.get_tool(name))
        goal = ""
        if moves:
            arguments = dict(arguments)
            goal = str(arguments.pop(GOAL, "") or "") or in_words(name, arguments)
        try:
            robot = self.robot_of(name, arguments) if moves else ""
        except WhichRobot as e:
            self.calls.write(name, arguments, "refused", str(e))
            raise ToolError(f"Refused: {e}") from e
        if moves:
            self.check_stop(name, arguments, robot)
            if MARKS.ended(robot):
                self.calls.write(name, arguments, "refused", STOP_ENDED)
                raise ToolError(f"Refused: {STOP_ENDED}")
        session = mark_ai_tool(context) if context is not None else ""
        if session:
            self.mcp_sessions.add(session)
        with ai_request(self._request(session, context, goal)), MARKS.request():
            if robot:  # a program asks for each robot that it moves
                await self.permit(name, arguments, robot)
            self.moving += moves
            try:
                return await super().call_tool(name, arguments, context)
            finally:
                self.moving -= moves


def create_mcp_server(
    tools: ArmTools | RobotTools,
    project: ProjectTools | None = None,
    more_robots: Callable[[], list[ProgramRobot]] = list,
    sessions: ProgramSessions | None = None,
    more_instructions: list[str] | tuple[str, ...] = (),
) -> LabServer:
    """`tools`: every open arm's, reached by the arm's name (issue #784). `more_robots`: the other
    robots a program may drive (the robot plug-ins', the Raspbot's); `sessions`: the program
    sessions (the AI Control page shows them and ends them). `more_instructions`: the robot
    plug-ins' lines in the instructions."""
    # each robot plug-in that is on adds its lines (`RobotPlugin.instructions`, issue #477)
    tools = ArmTools.of(tools)
    text = "\n\n".join([INSTRUCTIONS.rstrip(), *more_instructions]) + "\n"
    server = LabServer(name="lab-os", instructions=text, calls=tools.calls)
    server.mcp_sessions = tools.mcp_sessions  # they hear about an arm plugged in later (issue #728)
    if project:
        add_project_tools(server, project, tools.calls)
    sessions = sessions if sessions is not None else ProgramSessions()

    def robot_of(tool: str, args: dict) -> str:
        """The one robot that a move tool is for: an arm's by its name, a plug-in's by its
        `robot`. WhichRobot: the call does not say which one of several."""
        if tool in server.plugin_tools:
            title, names = server.plugin_tools[tool]
            return which_robot(names, args.get("robot"), title)
        arm = tool in ARM_SKILLS or tool in (SEARCH, WAVE)
        return tools.pick(args.get("arm")).name if arm else ""

    server.robot_of = robot_of

    def robots() -> list[ProgramRobot]:
        """What a program may drive: the arms, then the other robots."""
        return [*tools, *more_robots()]

    def _moving(tool: str) -> str | None:
        """`stop` without a name is for the arm that an AI moves now."""
        return tools.arms.moves_another("") or None if tool == "stop" else None

    async def run(tool: str, **args) -> dict:
        args = {k: v for k, v in args.items() if v is not None}
        try:
            mine = tools.pick(args.get("arm") or _moving(tool), args.get("camera"))
        except WhichRobot as e:
            tools.calls.write(tool, args, "refused", str(e))
            raise ToolError(f"Refused: {e}") from e
        try:
            result = await mine.call(tool, **args)
        except Refused as e:
            raise ToolError(f"Refused: {e}") from e
        if tool == "arm_status":
            result["other_arms"] = [t.name for t in tools if t is not mine]
        return result

    @server.tool(annotations=READ)
    async def arm_status(arm: str | None = None) -> dict:
        """The arm right now: connected?, joint angles (degrees), gripper opening (%), gripper
        position (cm) and tool angle, joint limits, who has control (free / teleop / ai), whether
        it's held still, whether robots may move, the per-call limits, and the robot's
        profile: "robot", "skills" (the move tools it has; others are refused), "reach_cm"
        and "cameras". `arm`: its lab-os name (not needed when one arm is connected)."""
        return await run("arm_status", arm=arm)

    @server.tool(annotations=READ)
    async def list_poses(arm: str | None = None) -> dict:
        """Named poses for go_to_pose (e.g. ready, home) with their joint angles."""
        return await run("list_poses", arm=arm)

    @server.tool(annotations=READ)
    async def pose_view(marks: list[dict] | None = None, arm: str | None = None) -> list:
        """A picture of the arm's 3D model in its current pose (from the joint readings, not a
        camera): side view in the arm's plane + top view, a grid in cm, the table, the gripper
        point (red dot) and the last move_to target (magenta x). `marks`: points to draw too
        (blue), e.g. where you think an object is: [{"x_cm": 15, "y_cm": 5, "z_cm": 1.5,
        "label": "cube", "size_cm": 3}] (at most 10). Use it to check a move before gripping."""
        r = await run("pose_view", marks=marks, arm=arm)
        png = r.pop("image_png")
        return [Image(data=png, format="png"), r]

    @server.tool(annotations=READ)
    async def camera_snapshot(
        camera: str, width_px: int = 640, grid: bool = True, board: bool = False
    ) -> list:
        """One picture from a camera (names in list_devices; the white arm's two:
        so101-white-cam-stand, on a stand about 2 ft up behind the arm, and so101-white-cam-wrist,
        on the wrist looking along the jaws; the green arm's: so101-green-cam-stand and
        so101-green-cam-wrist). Returns a JPEG `width_px` wide (160-1280). If a
        picture is very dark or washed out, take another. Use it to look before you reach
        and after you move; pose_view is drawn from the joints, this is real. A camera with a
        table map has the table's cm grid drawn on it ("table_grid" says how to read it; `grid`
        false = no grid): read where an object touches the table to get its x and y for
        move_to. The wrist camera's grid is for that picture only: take it with the arm still.
        With a measured lens, the picture is corrected (straight edges are straight; black at its
        border). A camera another program is using is refused. `board` true (tic-tac-toe, on the
        stand camera): the board's cells drawn and named (A1-C3) and the start spots of the
        robot's pieces numbered; "board" gives their positions and how to take and put down a
        piece, also when there's no picture (the fake arm has no camera)."""
        r = await run("camera_snapshot", camera=camera, width_px=width_px, grid=grid, board=board)
        jpeg = r.pop("image_jpeg", None)  # none: board true, and no picture ("picture" says why)
        return [Shot(jpeg, camera), r] if jpeg else [r]

    @server.tool(annotations=READ)
    async def table_point(camera: str, x_px: float, y_px: float, width_px: int = 640) -> dict:
        """Where a pixel of a camera_snapshot picture is on the table: x (forward) and y (left)
        in cm from the middle of the arm's base, as move_to takes them. `width_px`: the
        picture's width you asked for. Give the pixel where the object touches the table. Only
        cameras with a table map (the ones whose snapshot shows a grid). The wrist camera moves
        with the arm: the pixel counts in its newest picture, also when the arm moved since."""
        return await run("table_point", camera=camera, x_px=x_px, y_px=y_px, width_px=width_px)

    @server.tool(annotations=READ)
    async def find_object(label: str, camera: str | None = None, arm: str | None = None) -> dict:
        """Find an object by its name ("cup", "pen", "blue cube"; "cube" finds every coloured
        cube) with all the arm's cameras at the same time; nothing moves. The brain's object
        detector looks first; for a name with a colour, the colour too. "found": what the arm can
        pick, the surest first: "table_cm" (its middle on the table: x forward, y left, cm from
        the arm's base, as move_to and pick_at take them), "cameras" (the cameras that see it at
        about the same place), "how" ("detector" or "colour"), its place in the picture
        ("picture_px", "box_px") and "also" (the other camera's). Two places that differ are
        two matches, and "message" says so. "out_of_reach": what the arm can't reach.
        "ignored": what is not the object, and why (on the arm, cut off by the picture's edge,
        the wrong colour or size: the green arm's parts are not cubes). A camera with no table
        map gives picture places only ("table" says so). `camera`: only this camera. A name the
        detector has no word for is refused with its words. Check with camera_snapshot before
        you pick: the picture counts more than this answer. Nothing found: look at the pictures
        yourself and use table_point; nothing seen there either: search_for_object."""
        return await run("find_object", label=label, camera=camera, arm=arm)

    @server.tool(annotations=MOVE)
    async def search_for_object(label: str, arm: str | None = None) -> dict:
        """Find an object by its name, and move the arm to look for it when no camera sees it.
        First as find_object (nothing moves). Then the arm turns and looks at the other parts of
        the table with the wrist camera, a little above the table, until a camera sees the
        object (at most 75 s). Each move is a move_joints call with its checks: STOP ends it.
        Returns find_object's answer with "result": "found", "out_of_reach", "not_found" (with
        "seen_pct": how much of the table it saw) or "stopped", and "looks" (how many places it
        looked from). Needs a measured wrist camera."""
        return await run("search_for_object", label=label, arm=arm)

    @server.tool(annotations=MOVE)
    async def move_joints(
        joints: dict[str, float], relative: bool = False, arm: str | None = None
    ) -> dict:
        """Move some joints, in degrees. `joints`: e.g. {"shoulder_pan": 20, "elbow_flex": 45};
        names: shoulder_pan, shoulder_lift, elbow_flex, wrist_flex, wrist_roll, gripper.
        `relative`: true = change by these amounts instead of going to them. Clipped to the joint
        limits and to max_joint_change_deg per call (then it goes part of the way: call again).
        Returns where the arm really ended up."""
        return await run("move_joints", joints=joints, relative=relative, arm=arm)

    @server.tool(annotations=MOVE)
    async def gripper(open_pct: float, arm: str | None = None) -> dict:
        """Open or close the gripper: 0 = closed, 100 = fully open."""
        return await run("gripper", open_pct=open_pct, arm=arm)

    @server.tool(annotations=MOVE)
    async def move_to(
        x_cm: float,
        y_cm: float,
        z_cm: float,
        tool_angle_deg: float | None = None,
        arm: str | None = None,
    ) -> dict:
        """Move the gripper point (at the fingertips, on the fixed jaw's inner face) in a straight
        line to (x, y, z) cm from the arm's base: x forward, y to the arm's left, z up (0 = the
        table). `tool_angle_deg`: the gripper's tilt, 0 = up, 90 = forward, 180 = straight down (for
        picking from above); default: keep the current one. At most max_move_cm per call (then it
        goes part of the way: call again). Refuses points it can't reach or below min_z_cm, instead
        of guessing."""
        return await run(
            "move_to", x_cm=x_cm, y_cm=y_cm, z_cm=z_cm, tool_angle_deg=tool_angle_deg, arm=arm
        )

    @server.tool(annotations=MOVE)
    async def pick_at(
        x_cm: float,
        y_cm: float,
        height_cm: float = 2.5,
        open_pct: float = 100.0,
        arm: str | None = None,
        label: str | None = None,
    ) -> dict:
        """Pick up the object standing at (x, y) cm on the table (its middle, where it touches
        the table: the stand camera's grid), in one call: open the gripper (open_pct), go
        height_cm + 6 cm above it pointing straight down (tilted up to 60° when straight down
        can't reach it: the steepest that does; "tool_angle_deg" in the result), straight down
        as deep as the jaws reach (4 cm below its top, never below the floor), close, lift.
        Start within max_move_cm of the point above it (move_to there first, at that angle).
        Every point is checked before anything moves; each step shows on the AI Control page
        before it moves. Above the object, the wrist camera looks for it (`label`, or the name
        find_object gave for that place) and corrects the place by up to 3 cm before the arm
        goes down ("last_look" says what it saw). "result": "holding" (the gripper stopped above
        its empty close: a thin pen counts), "missed" (it shut all the way), or the step where it
        stopped ("steps" lists them); the message gives where the gripper stopped. Check
        afterwards: a thin object (a pen) shows as a thin line between the jaws in the wrist
        picture, and the stand camera's picture shows whether the object left its place."""
        return await run(
            "pick_at",
            x_cm=x_cm,
            y_cm=y_cm,
            height_cm=height_cm,
            open_pct=open_pct,
            arm=arm,
            label=label,
        )

    @server.tool(annotations=MOVE)
    async def place_at(
        x_cm: float,
        y_cm: float,
        below_cm: float = 0.0,
        turn_deg: float = 0.0,
        height_cm: float | None = None,
        arm: str | None = None,
        keep_direction: bool = False,
    ) -> dict:
        """Put down the object that the gripper holds, with its middle at (x, y) cm, in one
        call: the partner of pick_at. `below_cm`: the height of the thing below the place (0 =
        the table; for example 3.2 for a Duplo brick's top). The wrist does not turn unless the
        person asks for a direction: `keep_direction` true ("put it down the same way") turns it
        so the object keeps its direction on the table from the pick (the base's turn would turn
        it); `turn_deg` turns it more, for example "turn it to face the cup". A turn is the
        shortest one (the jaws look the same after 180°), and the wrist turns back after the
        place. Steps: the turn (only when asked), go 6 cm above the place at the pick's tool
        angle, straight down until the object's bottom is on the thing below, open the gripper
        only as far as needed, go straight up, turn the wrist back (only after a turn). It needs
        something in the gripper, and it uses the height that pick_at took (`height_cm` only when
        no pick_at took the object). Start within max_move_cm of the point above (move_to there
        first). Every point is checked before anything moves. "result": "placed" (with
        "placed_cm", the object's middle from the joints, "off_by_place_cm", and "turned_deg",
        how far the object is turned from the asked direction when the wrist can't turn
        further), "not_placed" (a step ended more than 1.5 cm off, or the way down stopped more
        than 0.5 cm above the place: the gripper did not open, the object is still in it), or
        the step where it stopped. Check with the wrist camera afterwards."""
        return await run(
            "place_at",
            x_cm=x_cm,
            y_cm=y_cm,
            below_cm=below_cm,
            turn_deg=turn_deg,
            height_cm=height_cm,
            arm=arm,
            keep_direction=keep_direction,
        )

    @server.tool(annotations=MOVE)
    async def go_to_pose(name: str, arm: str | None = None) -> dict:
        """Go to a named pose (list_poses), at most max_joint_change_deg per joint per call."""
        return await run("go_to_pose", name=name, arm=arm)

    @server.tool(annotations=STOP)
    async def stop(arm: str | None = None) -> dict:
        """Stop the arm now and hold it still. Always allowed, whoever has control. Only this arm
        stops, and it needs no Resume: a person's STOP buttons are not touched. It also ends LeRobot
        Control, the trained policy and LeLab's movement when they move this arm: the green arm then
        goes limp and can drop. "warning" says so: tell the user at once."""
        return await run("stop", arm=arm)

    @server.tool(annotations=READ)
    async def preview_move(moves: list[dict], arm: str | None = None) -> dict:
        """Check a move or a path of moves before it runs; nothing moves. `moves`: a list of
        move tool calls, each {"tool": "move_to" | "pick_at" | "place_at" | "move_joints" |
        "gripper" | "go_to_pose", and its arguments}, e.g. [{"tool": "move_to", "x_cm": 20,
        "y_cm": 0, "z_cm": 9, "tool_angle_deg": 180}, {"tool": "pick_at", "x_cm": 22, "y_cm": 0},
        {"tool": "place_at", "x_cm": 22, "y_cm": 8}] (at most 20). Each move has the move
        tool's own checks (the soft limits, the floor, the reach, a sudden big joint swing, the
        per-call limits), planned from where the move before it would end. Returns each move's
        result ("would_arrive", "would_pick", "would_place" or "refused" with why), what would
        be clipped, where the arm would end, its lowest point (lowest_cm) and its largest joint
        change, and whether the arm can move now. Stops at the first refusal.
        A real move can still stop short (load, sag)."""
        return await run("preview_move", moves=moves, arm=arm)

    @server.tool(annotations=MOVE)
    async def run_program(
        ctx: Context,
        code: str,
        time_limit_s: float = DEFAULT_LIMIT_S,
        session: str = SESSION,
        end_session: bool = False,
    ) -> list:
        """Run one short Python program on the brain that calls the robot functions, with no
        model call between the steps (much faster than single calls). The program's variables,
        functions and pictures stay for the next program in the same `session` (default
        "main"): find something in one program, use it in the next. `end_session` true: forget
        them after this program (code may be empty). Functions (each returns the same dict as
        the tool of that name; only those of the robots' skills are there, "functions" lists
        them): arm_status(), list_poses(), find_object(label, camera=None) (as the tool: its
        "found" list, the surest first, each with "table_cm" {"x", "y"}), find_cube() (the
        surest "blue cube": {"x_cm", "y_cm"}, or None), search_for_object(label) (it moves the
        arm to look), table_point(camera, x_px, y_px),
        move_to(x_cm, y_cm, z_cm, tool_angle_deg=None), pick_at(x_cm, y_cm, height_cm=2.5,
        label=None), place_at(x_cm, y_cm, below_cm=0, turn_deg=0, height_cm=None,
        keep_direction=False),
        gripper(open_pct), go_to_pose(name), move_joints(joints), preview_move(moves) (nothing
        moves), wait(seconds); each takes arm=, the arm's name: needed when more than one arm is
        connected (in an AI task, the task's robot is the default, and no other robot moves).
        The Raspbot: turn(direction, degrees), drive(direction, cm=20), look(direction, degrees),
        approach(), find_object(label) (its own camera: picture places and "from_front"); its
        moves take speed_pct= too. A ROS 2 robot: drive(direction, seconds=0.5), also left and
        right. A car's functions take robot= (its name): needed when more than one connected robot
        drives.
        Pictures: snapshot(camera, width_px=640, grid=True) (a camera's name, or a car's name for
        its own camera) gives {"picture": n, "width_px", "height_px", ...}; crop(picture, x_px,
        y_px, w_px, h_px) gives a part of it (in its pixels) as a new picture. The newest 4
        pictures come back with the result. Also
        math.*, statistics.*, print() and plain builtins. No imports, no files, no names
        starting with "_", no d[k] += x (write d[k] = d[k] + x). Set `result` to return a
        value. A move goes at most max_move_cm or max_joint_change_deg a call: loop until it's
        there (e.g. while "went" is in any of r["clipped"]). Every call has the usual checks,
        and each move's before and after pictures go in the AI tool log ("pictures"); a
        refusal, a stopped move, STOP or the time limit (default 120 s, at most 300) ends the
        program. Returns what happened: "result" (done, stopped, time limit, error), each call
        with its result, what it printed, where it stopped ("line"), and what the session
        keeps ("kept")."""
        mark_ai_tool(ctx)
        number = sessions.number()
        token = PROGRAM.set(number)
        try:
            tools.calls.write("run_program", {"code": code, "session": session}, "next", "")
            runner = ProgramRunner(
                robots,
                asyncio.get_running_loop(),
                session=sessions.get(session),
                number=number,
            )
            if code.strip():
                out = await asyncio.to_thread(runner.run, code, time_limit_s)
            else:
                out = {"result": "done", "printed": [], "calls": [], "pictures": []}
            images = runner.images(out)
            if end_session:
                sessions.end(session)
                out |= {"kept": [], "message": f"the session {session!r} ended"}
            outcome = {"done": "ok", "stopped": "stopped"}.get(out["result"], "error")
            brief = {k: out[k] for k in ("result", "error", "line", "seconds", "kept") if k in out}
            tools.calls.write("run_program", {"session": session}, outcome, brief)
        finally:
            PROGRAM.reset(token)
        return [out, *images]

    return server


def add_lab_status(server: MCPServer, report, calls) -> None:
    """The `lab_status` read tool (quick job 16): `report()` builds it (the hub server's
    lab_status, which knows the devices, voice and spend). Each call is logged."""

    @server.tool(annotations=READ)
    def lab_status() -> dict:
        """The lab right now, in one call: the arm (who drives it, held still, servo heat), the
        devices with the hub open, voice and the AI (connected? paused?), internet, this month's
        AI spend and budget (not while visitor mode hides it), the focus's next step, and warnings
        (limits switched off, warm servos, the chat paused). Only what the brain knows; anything not
        listed isn't known. For "how's the lab?" / "give me a status report": say it in a few
        sentences, warnings first. The AI spend is an estimate that counts this computer's brain
        only: say "estimated" with the number."""
        r = report()
        calls.write("lab_status", {}, "ok", {"warnings": r.get("warnings", [])})
        return r


def add_project_tools(server: MCPServer, project: ProjectTools, calls) -> None:
    """The project helper's read tools (step 6). Each call is logged, with the result's size."""

    def run(tool: str, **args) -> dict:
        args = {k: v for k, v in args.items() if v is not None}
        try:
            result = getattr(project, tool)(**args)
        except NotFound as e:
            calls.write(tool, args, "refused", str(e))
            raise ToolError(f"Not found: {e}") from e
        calls.write(tool, args, "ok", f"{len(str(result))} characters")
        return result

    @server.tool(annotations=READ)
    def project_status() -> dict:
        """The current focus (docs/plan/current-focus.md): its name, every step with done or not
        (and when), the step that's next. Start here for "what's next?" or "where are we?"."""
        return run("project_status")

    @server.tool(annotations=READ)
    def list_docs() -> dict:
        """The project's docs: name, file, title. In folders by who reads them: plan/
        (current-focus: what's being worked on; quick-jobs; ideas: the backlog, incl. "On hold";
        log: plan, decisions, devices), guides/ (lab-checklist, ai-control, plug-in, quest-setup,
        raspbot, …), dev/ (GOTCHAS: surprises and fixes; protocol, places, chat, personas, …),
        design/DESIGN (the hub's design), archive/ (history); plus README, CHANGELOG, SAFETY,
        AGENTS."""
        return run("list_docs")

    @server.tool(annotations=READ)
    def read_doc(name: str, section: str | None = None) -> dict:
        """Read one doc by name ("plan/current-focus", or just "current-focus", "ideas", "GOTCHAS"
        when only one doc has that name), or only the section under the first heading containing
        `section` (e.g. "On hold", "Step 7"). Long docs are cut off at 12,000 characters with a list
        of their sections: then ask for a section."""
        return run("read_doc", name=name, section=section)

    @server.tool(annotations=READ)
    def search_docs(text: str) -> dict:
        """Lines in the docs containing `text` (any case), with the doc, line number and heading.
        At most 30 hits."""
        return run("search_docs", text=text)

    @server.tool(annotations=READ)
    def git_status() -> dict:
        """The repository: branch (and ahead/behind its remote as of the last fetch), changed
        files, the last commit. Nothing is fetched."""
        return run("git_status")

    @server.tool(annotations=READ)
    def git_log(count: int = 15, path: str | None = None) -> dict:
        """Recent commits on the current branch, newest first (hash, date, author, subject); at
        most 50. `path`: only commits touching this file or folder."""
        return run("git_log", count=count, path=path)

    @server.tool(annotations=READ)
    def list_devices() -> dict:
        """The place's devices (config): name, kind, off limits, borrowed (another project's:
        usable, but never set up or recalibrated by lab-os), active, notes. With
        the brain running, also what is connected now: `connected` for each device,
        `motor_power` for the arms the brain drives, `other_connected` (devices the config
        doesn't know) and `screens` (the hub open). Use it for "which devices are connected"."""
        return run("list_devices")


class _Uvicorn(uvicorn.Server):
    """uvicorn that ends the AI tools' sessions at the right moment when it stops (issue #605)."""

    def __init__(self, config: uvicorn.Config, sessions):
        super().__init__(config)
        self.sessions = sessions

    @contextlib.contextmanager
    def capture_signals(self):
        yield  # Ctrl+C belongs to the brain, which stops this server itself

    async def shutdown(self, sockets=None) -> None:
        """Stop taking connections first, then end each AI tool's session, so its open stream
        closes cleanly; uvicorn would wait for it, then cut it with an error trace. Ending the
        sessions before the port closed let an AI tool that reconnects at once (Claude Code)
        open a new stream in the gap, and that one was cut."""
        for server in self.servers:
            server.close()
        for connection in list(self.server_state.connections):
            connection.shutdown()  # an idle kept-alive connection closes now
        # A request already on its way can still open a session: end those too, until every
        # connection is closed (at most STOP_WAIT_S; then uvicorn cuts what is left).
        deadline = asyncio.get_running_loop().time() + STOP_WAIT_S
        while True:
            await self._end_sessions()
            if not self.server_state.connections or asyncio.get_running_loop().time() > deadline:
                break
            await asyncio.sleep(0.05)
        await super().shutdown(sockets)

    async def _end_sessions(self) -> None:
        # HACK: the MCP library has no public call to end every session; this reads its own list
        # (docs/plan/current-focus.md → Hacks). If it moves, uvicorn's STOP_WAIT_S cut still works.
        for transport in list(getattr(self.sessions, "_server_instances", {}).values()):
            if transport.is_terminated:
                continue
            try:
                await transport.terminate()
            except Exception as e:  # the stop must go on
                log.warning("AI tools (MCP): ending a session: %s", e)


class McpHttp:
    """Runs the MCP server over HTTP (streamable HTTP, at /mcp) inside the brain's event loop."""

    def __init__(self, server: MCPServer, port: int = DEFAULT_PORT):
        app = server.streamable_http_app(streamable_http_path="/mcp", host=MCP_HOST)
        config = uvicorn.Config(
            app,
            host=MCP_HOST,
            port=port,
            log_level="warning",
            lifespan="on",
            timeout_graceful_shutdown=STOP_WAIT_S,
        )
        self.uvicorn = _Uvicorn(config, server.session_manager)
        self.port = port
        self.url = f"http://{MCP_HOST}:{port}/mcp"
        self.failed = False  # couldn't start (the port is taken): the brain runs on without it

    async def serve(self) -> None:
        try:
            await self.uvicorn.serve()
        except SystemExit:  # uvicorn exits the whole program when it can't bind; keep the brain
            self.failed = True
            log.error(
                "AI tools (MCP) are off: port %d is in use (another lab-os serve running?). The "
                "hub works without them; stop the other brain, or pick a port with --mcp-port.",
                self.port,
            )

    async def shutdown(self) -> None:
        """Stop: uvicorn closes the port, ends each AI tool's session, then stops."""
        self.uvicorn.should_exit = True
