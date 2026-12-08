"""The Raspbot (Yahboom Raspbot v2): a car with a camera, driven over the network (quick job 72).

Its parts: the driver and its fake (driver.py), the programs on the car (programs.py), the Raspbot
Control and Raspbot Monitor pages with the camera relay (page.py, web/), its AI tools (tools.py),
its setup checks (checks.py) and the hooks below (brain.py). Its 3D model is models/raspbot/.
"""

from pathlib import Path

from lab_os.plugins.base import Page, Requirements, RobotPlugin

INSTRUCTIONS = """\
Raspbot: when asked to drive raspbot1, start with raspbot_status and raspbot_camera. Use
raspbot_turn to turn by degrees and raspbot_drive to drive by centimetres, and check the picture
between moves. raspbot_find_object gives an object's direction in degrees from the car's front:
turn by that. raspbot_look turns only the camera. Read what each move really did ("turned_deg",
"driven_cm", "how"), and use that for the next one. When the requested object is straight ahead in
the camera and in the ultrasonic sensor's path, use raspbot_approach to stop at the 20 cm
threshold. The sensor measures the nearest object in its beam. It cannot tell objects apart. The
car has no distance sensor at its sides or its back.
To go to an object by its name, use raspbot_drive_to: the camera steers, and you call it again until
it says "arrived". raspbot_look_around gives pictures of every side with their directions. The scale
under each picture gives the degrees from the car's front.
How to drive: look, choose a free direction, make a short move, look again. Drive slowly near things
(less than 1 m in front) and faster in free space. When something is in the way, turn to a free
direction and go on. A small, low or thin thing (a cable, a chair's leg) can be in the way although
the front distance is long: look at the floor in the picture. Keep away from people, cables, stairs
and table edges. Choose your speed with speed_pct: you start at
25 %, and Max Speed is your limit. A person can change the speed at any time with the Speed slider.
You cannot change Max Speed: when a task needs more speed, ask for it in words
("Please raise Max Speed to 60 %.").
Do not resume after a stop unless the user asks. Use raspbot_stop for STOP."""


def _hook(name: str):
    """A hook of brain.py, imported only when the brain calls it."""

    def call(*args, **kwargs):
        from lab_os.plugins.raspbot import brain

        return getattr(brain, name)(*args, **kwargs)

    call.__name__ = name
    return call


PLUGIN = RobotPlugin(
    name="raspbot",
    title="Raspbot",
    kinds=("raspbot",),
    stop=_hook("stop"),
    stops=_hook("stops"),
    live_kind="robot",
    pages=(
        Page(
            "raspbot",
            "/raspbot",
            "Raspbot Control",
            "Drive raspbot1: forward, back, turn, STOP, and its camera.",
            icon="i-pi",
            keep_open=True,
            vr="/plugins/raspbot/xr/raspbot.js",
            vr_icon="i-cam",
        ),
        Page(
            "monitor-raspbot",
            "/monitor/raspbot",
            "Raspbot Monitor",
            "The Raspbot’s camera, 3D view and status, with STOP.",
            monitor_card="/plugins/raspbot/raspbot-status.js",
        ),
    ),
    modules=("raspbot",),
    models={"raspbot": "/plugins/raspbot/raspbot-model.js"},
    requirements=Requirements(
        programs=(
            ("ffmpeg", "ffmpeg", "the Raspbot's recordings as .mp4"),
            ("ssh", "openssh-client", "the Raspbot"),
            ("rsync", "rsync", "lab-os raspbot deploy"),
        ),
        files=("models/raspbot/Raspbot-V2.urdf",),
    ),
    instructions=INSTRUCTIONS,
    tool_titles={
        "raspbot_status": "Read the Raspbot",
        "raspbot_camera": "Took a picture",
        "raspbot_look": "Turn the camera",
        "raspbot_look_around": "Look around",
        "raspbot_turn": "Turn",
        "raspbot_drive": "Drive",
        "raspbot_drive_to": "Drive to an object",
        "raspbot_approach": "Approach",
    },
    remote_refused=frozenset(
        {
            "raspbot_look",
            "raspbot_look_around",
            "raspbot_turn",
            "raspbot_drive",
            "raspbot_drive_to",
            "raspbot_approach",
        }
    ),
    picture_tools=frozenset({"raspbot_camera", "raspbot_find_object", "raspbot_look_around"}),
    web=Path(__file__).parent / "web",
    start=_hook("start"),
    connect=_hook("connect"),
    diagnostics=_hook("diagnostics"),
    cameras=_hook("cameras"),
    live=_hook("live"),
    simulate=_hook("simulate"),
    setup=_hook("setup"),
    commands=_hook("commands"),
    labels=True,
)
