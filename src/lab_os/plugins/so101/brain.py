"""The SO-101 plug-in's hooks (issue #477). The shared code calls them through
`lab_os.plugins.so101.PLUGIN`."""

from aiohttp import web

from lab_os.plugins.base import Parts, stop_arms


async def stop(app: web.Application) -> None:
    """Its arms stop through the shared teleop loop (STOP, the freeze)."""
    stop_arms(app, ("so101",), "STOP")


def page_stop(app: web.Application, who: str) -> None:
    """STOP on any page ends LeRobot Control and the trained policy (issue #627)."""
    from lab_os.plugins.so101 import training

    training.page_stop(app, who)


def stop_warning(_app: web.Application) -> str:
    from lab_os.plugins.so101 import training

    return training.stop_warning()


def start(app: web.Application, parts: Parts) -> None:
    """The Training page's endpoints (the green set: LeLab, LeRobot Control, the trained policy)
    and its two AI tools. The page itself is `Page.file`."""
    from mcp.server.mcpserver import Context

    from lab_os.hub.system_tools import ACT
    from lab_os.plugins.so101 import training

    training.add_routes(app)
    app.cleanup_ctx.append(training._lerobot_teleop_task)

    @parts.server.tool(annotations=ACT)
    async def training_lelab(on: bool) -> dict:
        """The Training page's LeLab (the green arms' training setup): on = check the green
        ports again, then start LeLab in a terminal on the brain's computer; off = stop the LeLab
        that was started so. It refuses while lab-os or another program has a green port."""
        return await (training.green_start() if on else training.green_stop())

    @parts.server.tool(annotations=ACT)
    async def training_lerobot_teleop(ctx: Context, on: bool) -> dict:
        """The Training page's LeRobot Control (the green leader drives the green follower, with
        the Rerun view): start after its checks, or stop."""
        if on:  # it moves the follower: not after a person's STOP (issue #652)
            parts.server.check_resume(ctx, "training_lerobot_teleop", {"on": on})
        return await (training.lerobot_start(app) if on else training.lerobot_stop(app))


def setup(registry, extras: bool = True) -> list:
    """`lab-os setup`: LeRobot (the so101 extra) and LeLab (the Training page)."""
    from lab_os.plugins.so101.checks import check_lelab, check_lerobot

    return [check_lerobot(extras), check_lelab()]


def make_arm(name: str, _device):
    from lab_os.plugins.so101.driver import SO101Arm

    return SO101Arm(name=name, allow_motion=True)


def simulated_arm(name: str):
    """The test mode: a software SO-101 with the arm's name (no port, no calibration file)."""
    from lab_os.robots.fake import FakeArm

    return FakeArm(name=name)
