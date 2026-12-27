"""The Raspbot (Yahboom Raspbot v2): a car with a camera, driven over the network (quick job 72).

Its parts: the driver and its fake (driver.py), the programs on the car (programs.py), the Raspbot
Control and Raspbot Monitor pages with the camera relay (page.py, web/), its AI tools (tools.py),
its setup checks (checks.py) and the hooks below (brain.py). Its 3D model is models/raspbot/.
"""

from pathlib import Path

from lab_os.plugins.base import Page, Requirements, RobotPlugin

INSTRUCTIONS = """\
Raspbot (a car, for example raspbot1): each raspbot_ tool takes `robot`, the car's name. With one
car, leave it out. With more than one, always give it: a tool without it is refused with the names.
When the person does not say which car and more than one is connected, ask which one.
When asked to drive a car, start with raspbot_status and raspbot_camera. Use
raspbot_turn to turn by degrees and raspbot_drive to drive by centimetres, and check the picture
between moves. raspbot_find_object gives an object's direction in degrees from the car's front:
turn by that. raspbot_look turns only the camera. Read what each move really did ("turned_deg",
"driven_cm", "how"), and use that for the next one. When the requested object is straight ahead in
the camera and in the ultrasonic sensor's path, use raspbot_approach to stop at the 20 cm
threshold. The sensor measures the nearest object in its beam. It cannot tell objects apart. The
car has no distance sensor at its sides or its back.
To go to an object by its name, use raspbot_drive_to: the camera steers, and you call it again until
it says "arrived" or "near".
Your own look at the picture counts more than the object detector (raspbot_find_object,
raspbot_drive_to). "Not found", "lost" and "not seen" mean that the detector did not find the thing,
not that it is not there: the detector does not know a chair from very near and from below. Before
you say that a thing is not there or that you cannot reach it, look at a new picture yourself.
"Drive to X" is done when you see X large and straight ahead, at about 30 to 60 cm (1 to 2 ft).
Check this in the first picture too, and before each move. Judge it by X's size in the picture, not
by the front distance: the sensor looks between thin legs and measures a thing behind them. For
example, an office chair fills half of the picture's width, you see it from below, and the front
distance is 80 cm: the car is at the chair. Then do not drive nearer, do not turn away and do not
look for another way.
You can drive by what you see, without the detector. For example, the chair's middle is above "10°
right" on the scale under the picture: raspbot_turn right 10, then raspbot_drive forward 30, then
raspbot_camera. Do this again until you are there.
raspbot_look_around gives pictures of every side with their directions. The scale under each picture
gives the degrees from the car's front.
How to drive: look, choose a free direction, make a short move, look again. Drive slowly near things
(less than 1 m in front) and faster in free space. When something is in the way, turn to a free
direction and go on. A small, low or thin thing (a cable, a chair's leg) can be in the way although
the front distance is long: look at the floor in the picture. Keep away from people, cables, stairs
and table edges. Choose your speed with speed_pct: you start at 25 %, and Max Speed is your limit.
From 1 m before an object, the brain drives slower by itself. A person can change the speed at any
time with the Speed slider. You can lower Max Speed (set_max_speed). When a task needs more speed,
raise it with the same tool: the brain asks a person each time, and says no after 60 s.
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
    live_kind="robot",
    top_speeds=_hook("top_speeds"),
    pages=(
        Page(
            "raspbot",
            "/raspbot",
            "Raspbot Control",
            "Drive a Raspbot: forward, back, turn, STOP, and its camera.",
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
