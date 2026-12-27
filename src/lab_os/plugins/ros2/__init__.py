"""A robot with a ROS 2 driver (issue #478): lab-os talks to rosbridge on the robot's computer, so
the brain needs no ROS. A robot joins through config/devices.yaml (`kind: ros2`, its rosbridge
address and its `ros2:` topics); docs/dev/add-a-robot.md → "A robot with a ROS 2 driver".

Its parts: the rosbridge client (rosbridge.py), the robot and its desk (driver.py), the fake
rosbridge with recorded messages (fake.py, recorded.json), the ROS 2 Control page (page.py, web/),
its AI tools (tools.py) and the hooks below (brain.py). Its robot profile: config/robots/ros2.yaml.
"""

from pathlib import Path

from lab_os.plugins.base import Page, RobotPlugin

INSTRUCTIONS = """\
ROS 2 robot: each ros2_ tool takes `robot`, the robot's name. With one ROS 2 robot, leave it out.
With more than one, always give it, and ask the person which one when they do not say it.
When asked to drive a ROS 2 robot, start with ros2_status and ros2_camera. Use
ros2_drive for short moves and check the picture between moves. ros2_drive refuses when the
robot's driver does not stop by itself when the commands stop (stop_check). It drives at the Speed
that the person set. Use ros2_stop for STOP."""


def _hook(name: str):
    """A hook of brain.py, imported only when the brain calls it."""

    def call(*args, **kwargs):
        from lab_os.plugins.ros2 import brain

        return getattr(brain, name)(*args, **kwargs)

    call.__name__ = name
    return call


PLUGIN = RobotPlugin(
    name="ros2",
    title="ROS 2",
    kinds=("ros2",),
    stop=_hook("stop"),
    live_kind="robot",
    top_speeds=_hook("top_speeds"),
    pages=(
        Page(
            "ros2",
            "/ros2",
            "ROS 2 Control",
            "Drive a robot with a ROS 2 driver: forward, back, turn, STOP, and its camera.",
            icon="i-pi",
            file="ros2.html",
        ),
    ),
    modules=("ros2",),
    models={"ros2": "/plugins/ros2/model.js"},
    instructions=INSTRUCTIONS,
    tool_titles={
        "ros2_status": "Read the ROS 2 robot",
        "ros2_camera": "Took a picture",
        "ros2_drive": "Drive",
    },
    remote_refused=frozenset({"ros2_drive"}),
    picture_tools=frozenset({"ros2_camera"}),
    web=Path(__file__).parent / "web",
    start=_hook("start"),
    connect=_hook("connect"),
    diagnostics=_hook("diagnostics"),
    cameras=_hook("cameras"),
    live=_hook("live"),
    simulate=_hook("simulate"),
    setup=_hook("setup"),
)
