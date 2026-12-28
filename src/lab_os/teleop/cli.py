"""`uv run lab-os-teleop serve|replay`: the teleop program (fake arm, or a real one via --arm)."""

import argparse
import asyncio
import contextlib
import logging
import shutil
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from aiohttp import web

from lab_os import REPO_ROOT, config, old_venues, term, venues
from lab_os import devices as lab_devices
from lab_os import plugins as robot_plugins
from lab_os.devices import PortNotAllowed, load_registry, plugged_in_arms, table_z_cm
from lab_os.kinematics import kinematics_for
from lab_os.motion_rules import MotionRules, load_rules
from lab_os.permissions import PERMISSIONS
from lab_os.robots.base import Arm, MotorsNotAnswering
from lab_os.robots.profiles import profile_for
from lab_os.robots.simulated import SimulatedArm
from lab_os.speeds import LIMITS, START_SPEED
from lab_os.teleop.arms import Arms
from lab_os.teleop.loop import InputState, TeleopLoop
from lab_os.teleop.mapping import MODES, ClutchMapper, MappingConfig
from lab_os.teleop.messages import JointFrame, parse_frame, parse_joint_frame
from lab_os.teleop.recording import Recorder, replay
from lab_os.teleop.server import SHUTDOWN, create_app
from lab_os.venues import name_in_use, place_name

log = logging.getLogger(__name__)

PRINT_HZ = 10
STOP_WAIT_S = 1.0  # a request still running when the server stops gets this long (quick job 44)

HEALTH_DIR = REPO_ROOT / "logs" / "servo-health"  # what 1:1 does to the servos (not in git)


def _fmt_hand(c) -> str:
    if c is None:
        return "no controller"
    if not c.tracked:
        return "tracking lost"
    x, y, z = c.pos
    btns = "".join(name[0].upper() if on else "·" for name, on in c.buttons.items())
    return f"pos {x:+.2f} {y:+.2f} {z:+.2f}  grip {c.grip:.2f}  trig {c.trigger:.2f}  [{btns}]"


def _fmt_status(loop: TeleopLoop) -> str:
    frame = loop.inputs.latest
    if isinstance(frame, JointFrame):
        moving = " ".join(f"{j} {r:+.2f}" for j, r in frame.rates.items()) or "nothing pressed"
        source = f"keys/mouse: {moving}"
    else:
        hand = frame.hands.get(loop.mapper.config.hand) if frame else None
        source = f"{loop.mapper.config.hand}: {_fmt_hand(hand)}"
    state = (
        "FROZEN"
        if loop.frozen
        else "CLUTCH"
        if loop.mapper.engaged
        else "released"
        if loop.inputs.connected
        else "waiting"
    )
    joints = " ".join(f"{v:+6.1f}" for v in loop.arm.read_joints().values())
    return f"{source} | {state:8} | arm {joints}"


def _make_printer(out=sys.stdout):
    """The live status line: redrawn in place at most PRINT_HZ times a second, only when it
    changed, cut to the terminal's width (a wrapped line can't be redrawn with \r, so every
    redraw would add lines). Nothing when the output isn't a terminal (a log file)."""
    last, shown = 0.0, ""

    def on_tick(loop: TeleopLoop) -> None:
        nonlocal last, shown
        now = time.monotonic()
        if now - last < 1 / PRINT_HZ or not out.isatty():
            return
        last = now
        width = shutil.get_terminal_size().columns - 1
        text = _fmt_status(loop)[:width]
        if text != shown:
            shown = text
            out.write("\r\033[K" + text)
            out.flush()

    return on_tick


def software_arms() -> dict[str, Callable[[str], Arm]]:
    """The software arms, at every place: the shared fake arm (a software SO-101) and each robot
    plug-in's ("fake-xarm1": the same model, limits and IK as the real xArm; issue #477)."""
    out: dict[str, Callable[[str], Arm]] = {"fake": lambda _name: SimulatedArm()}  # named fake-arm
    for p in robot_plugins.discover().values():
        out |= p.fake_arms
    return out


def _driver(kind: str):
    """The plug-in that drives a devices.yaml kind as an arm, or None."""
    p = robot_plugins.for_kind(kind)
    return p if p is not None and p.make_arm and kind in p.arm_kinds else None


def simulated_arm(name: str) -> Arm:
    """The test mode (`lab-os serve --simulate`, issue #563): a software arm with the name of an
    arm in devices.yaml. It opens no port and reads no calibration file (the green arms' rules)."""
    registry = load_registry()
    device = registry.devices.get(name)
    plugin = _driver(device.kind) if device is not None else None
    if device is None or device.off_limits or plugin is None:
        arms = [d.name for d in registry.devices.values() if _driver(d.kind) and not d.off_limits]
        raise SystemExit(
            f"--arm {name}: not an arm in devices.yaml. Choose {', '.join(software_arms())} "
            f"or a simulated arm: {', '.join(arms) or 'none listed'}"
        )
    return plugin.simulated_arm(name) if plugin.simulated_arm else SimulatedArm(name=name)


def simulated_arms() -> list[str]:
    """The arms the test mode starts with, without --arm: the SO-101 followers in devices.yaml, the
    not-borrowed ones first (so101-white drives, so101-green is the left arm), then the arms of
    other models. Without the ones unplugged on the Simulation page, unless all are."""
    registry = load_registry()
    devs = [d for d in registry.devices.values() if _driver(d.kind) and not d.off_limits]
    devs = [d for d in devs if d.ports or d.usb]  # one that was never built is not there
    names = [d.name for d in sorted(devs, key=lambda d: (d.kind != "so101", d.borrowed))]
    here = [n for n in names if lab_devices.arm_plugged_in(registry.devices[n])]
    return here or names[:1]


def _make_arm(name: str, rules: MotionRules) -> Arm:
    soft = software_arms()
    if name in soft:
        return soft[name](name)
    if config.simulating():  # never a real arm in the test mode, even one plugged in
        return simulated_arm(name)
    device = load_registry().devices.get(name)
    if device is None or device.off_limits or _driver(device.kind) is None:
        usable = [  # a borrowed arm (the lab's green one, at every place) only where it's active
            d.name
            for d in load_registry().devices.values()
            if _driver(d.kind)
            and not d.off_limits
            and (not d.borrowed or d.name in rules.active_devices)
        ]
        raise SystemExit(
            f"--arm {name}: not an arm lab-os can drive here. Choose {', '.join(software_arms())} "
            f"or an arm from devices.yaml: {', '.join(usable) or 'none listed'}"
        )
    if name not in rules.active_devices:
        raise SystemExit(f"{name} is {not_active()}")
    if not rules.motion_allowed:
        raise SystemExit("Robots May Move is off (Settings → Robots), so no real arm opens")
    return _driver(device.kind).make_arm(name, device)


def not_active() -> str:
    """Why the brain does not open an arm here, after "<name> is "."""
    return f"not one of the arms of {name_in_use() or place_name()} (`active_devices`)"


def use_config(args, say=print) -> None:
    """Switch to the place in --config (loads its .env); a clear message instead of a traceback.
    `say` tells which folder (`lab-os serve`: the log file; its startup summary shows it)."""
    try:
        folder = config.use(args.config)
        if getattr(args, "simulate", False):  # before anything is read or written
            sim = config.start_simulation()
            say(f"TEST MODE: simulated robots and cameras; changes are saved in {sim}")
        if not hasattr(args, "venue"):  # not a start of the brain (`start_place`)
            with config.in_venue(""):  # `lab-os logs` works also with a damaged venue
                config.load_place()
    except config.ConfigError as e:
        raise SystemExit(str(e)) from None
    if not config.is_default():
        say(f"config: {folder}")


def teleop_floor_m(rules: MotionRules, arm_name: str) -> float:
    """The floor (cm above the table) in the arm's own heights (m), which the mapper uses:
    an arm on a plate (table_z_cm < 0) gets a lower one (quick job 28)."""
    return (rules.floor_cm + table_z_cm(arm_name)) / 100


def start_place(args) -> None:
    """The brain starts, after `use_config`: the venue of this run, or a clear message."""
    try:
        old_venues.move()
        venues.start(args.venue)
        config.load_place()
    except config.ConfigError as e:
        raise SystemExit(str(e)) from None
    except OSError as e:
        raise SystemExit(f"The settings files can't be changed: {e}") from None


def use_rules(loop: TeleopLoop, rules: MotionRules) -> None:
    """The floor and 1:1 of Arm Control for this arm, after a switch of the venue (issue #806).
    Nobody drives it now."""
    loop.mapper.config.floor_m = teleop_floor_m(rules, loop.arm.name)
    loop.one_to_one = rules.one_to_one
    if loop.mapper.config.mode not in loop.modes():
        loop.set_mode("relative")


LEFT_FAKE = "fake-left"  # `--left-arm fake`: a second software SO-101, by its own name


def _open_arm(option: str, name: str, rules: MotionRules) -> Arm:
    """Make and connect the arm `name` (from --arm or --left-arm), or stop with a sentence."""
    arm = SimulatedArm(name=LEFT_FAKE) if option == "--left-arm" and name == "fake" else None
    try:
        arm = arm or _make_arm(name, rules)
        arm.connect()
    except (PortNotAllowed, LookupError) as e:  # in use by LeLab, unplugged, no calibration file
        raise SystemExit(f"{option} {name}: not opened. {e}") from None
    except MotorsNotAnswering as e:  # USB there, motor power off (lab check N.17)
        raise SystemExit(f"{name}: {e}") from None
    except Exception as e:  # no calibration, no permission for its USB, a missing library
        log.debug("%s: not opened", name, exc_info=True)
        raise SystemExit(f"{option} {name}: not opened. {e}") from None
    return arm


def _arm_loop(
    arm: Arm, rules: MotionRules, speed: float, inputs: InputState, hand: str
) -> TeleopLoop:
    """One arm's teleop loop under the rules that are valid now, following the `hand` controller."""
    kin = kinematics_for(arm.model)
    log.info(
        "mapping: %s for model %s",
        "IK (hand space)" if kin else "joint space",
        arm.model,
        extra=term.ROUTINE,
    )
    table = table_z_cm(arm.name)
    if table:
        log.info(
            "%s stands %g cm above the table: heights measured from the table",
            arm.name,
            -table,
            extra=term.ROUTINE,
        )
    return TeleopLoop(
        arm=arm,
        inputs=inputs,
        mapper=ClutchMapper(
            config=MappingConfig(hand=hand, floor_m=teleop_floor_m(rules, arm.name)),
            kinematics=kin,
        ),
        speed_scale=speed,  # the loop keeps it at or below the arm's limit
        follow_deg_per_s=profile_for(arm.model).follow_deg_per_s,
        one_to_one=rules.one_to_one,
        # real servos: temperature, load and voltage every 5 s, one file per run (not in git)
        health_log=HEALTH_DIR / f"{datetime.now():%Y-%m-%d_%H%M%S}_{arm.name}.jsonl"
        if hasattr(arm, "read_health")
        else None,
    )


def make_arms(args) -> Arms:
    """The arms, the venue and the speed in `args` (see `add_arm_args`): --arm for the right hand
    and, with --left-arm, one for the left hand. `lab-os serve` then opens every other arm that is
    connected (`ArmFinder`), and a person chooses on Arm Control."""
    try:
        venues.start(args.venue)
        rules = load_rules()
        LIMITS.load()  # each robot's Max Speed here, and the Master Max Speed
        PERMISSIONS.load()  # each robot's AI mode
    except config.ConfigError as e:
        raise SystemExit(str(e)) from None
    args.auto_arm = (
        args.arm is None
    )  # no --arm: an arm plugged in later is taken too (quick job 73)
    if config.simulating():  # the test mode looks for no arm: it drives the simulated ones
        args.auto_arm = False
        if args.arm is None:
            try:
                names = simulated_arms()
            except config.ConfigError:
                names = []
            args.arm = names[0] if names else "fake"
            if len(names) > 1 and not getattr(args, "left_arm", None):
                args.left_arm = names[1]
    found = _find_arms(args, rules) if args.auto_arm else set()
    left_name = getattr(args, "left_arm", None)
    if left_name and left_name == args.arm and not args.arm.startswith("fake"):
        raise SystemExit(f"--left-arm {left_name}: that's --arm too. Choose another arm.")
    speed = args.speed or START_SPEED
    try:
        arm = _open_arm("--arm", args.arm, rules)
    except SystemExit as e:
        if args.arm not in found:
            raise
        log.warning("%s The fake arm instead.", e)  # found, but busy or not set up: it starts
        args.arm = "fake"
        arm = _open_arm("--arm", args.arm, rules)
    try:
        left = _open_arm("--left-arm", left_name, rules) if left_name else None
    except SystemExit as e:
        if left_name in found:
            log.warning("%s One arm only.", e)
            args.left_arm = left = None
        else:
            arm.close()  # the first arm is open already: let go of it before stopping
            raise
    log.info(
        "%s: speed scale %s, arm: %s (joints: %s)",
        name_in_use() or place_name(),
        min(speed, LIMITS.limit(arm.name)),
        arm.name,
        ", ".join(arm.joint_names),
        extra=term.ROUTINE,
    )
    if left:
        log.info(
            "two arms: the right controller drives %s, the left one %s",
            arm.name,
            left.name,
            extra=term.ROUTINE,
        )
    if any_real_arm(args):
        log.warning("REAL ARM: it moves only while the clutch is held; Esc / release = freeze.")
    if rules.limits_off:
        off, where = ", ".join(rules.limits_off), name_in_use() or place_name()
        log.warning("LIMITS OFF in %s: %s (Settings → Safety Limits and Shut Down)", where, off)
    inputs = InputState()  # shared: one input page, one dead-man rule for every arm
    right = _arm_loop(arm, rules, speed, inputs, hand="right")
    right.on_tick = None if args.quiet else _make_printer()
    arms = Arms(right, _arm_loop(left, rules, speed, inputs, hand="left") if left else None)
    if args.auto_arm and args.arm == "fake":
        arms.stand_in = arm.name  # the first arm that is plugged in later takes its place
    return arms


class ArmNotOpened(RuntimeError):
    """This arm did not open; the message is a sentence with the reason."""


@dataclass
class ArmFinder:
    """The arms that are plugged in now and not open (quick job 73, issue #784): `lab-os serve`
    looks every few seconds. The same rules as at the start: `to_open` are the ones that the brain
    opens by itself, never a borrowed arm (the green set)."""

    to_open: list[str] = field(default_factory=list)
    # the others → why a person can't choose this one now, or "" (a borrowed arm that is free)
    waiting: dict[str, str] = field(default_factory=dict)

    def look(self, rules: MotionRules, have: Iterable[str]) -> None:
        """`have`: the arms that are open. It opens nothing."""
        self.to_open, self.waiting = [], {}
        try:
            registry = load_registry()
        except config.ConfigError:
            return
        for d in registry.devices.values():
            if d.name in have or d.off_limits or _driver(d.kind) is None:
                continue
            if not lab_devices.arm_plugged_in(d):
                continue
            if d.name not in rules.active_devices:
                self.waiting[d.name] = f"It is {not_active()}."
            elif d.borrowed:
                self.waiting[d.name] = self._used_by(d)
            else:
                self.to_open.append(d.name)

    @staticmethod
    def _used_by(device) -> str:
        """The other program that has this arm's port, as a sentence; or ""."""
        if config.simulating():
            return ""
        users = [u for p in device.ports for u in lab_devices.users_of(p) or ()]
        return f"Another program uses it: {', '.join(users)}." if users else ""

    def open(self, name: str, rules: MotionRules, inputs: InputState) -> TeleopLoop:
        """Open this arm, with the start's checks. It holds where it is: no hand drives it yet.
        ArmNotOpened: why not."""
        try:
            arm = _open_arm("--arm", name, rules)
        except SystemExit as e:
            raise ArmNotOpened(str(e).removeprefix(f"--arm {name}: ")) from None
        loop = _arm_loop(arm, rules, START_SPEED, inputs, hand="")
        loop.frozen = True  # as after a reconnect
        return loop


def _find_arms(args, rules: MotionRules) -> set[str]:
    """No --arm (quick job 61): the arms plugged in now. One becomes --arm, a second one
    --left-arm (unless --left-arm names one); none: the fake arm. Borrowed arms (the green set)
    only when named. Sets args.arm (and args.left_arm) and returns the names it found."""
    left = getattr(args, "left_arm", None)
    try:
        here = plugged_in_arms(load_registry(), rules.active_devices)
    except config.ConfigError as e:
        log.warning("No arm looked for (%s): the fake arm.", e)
        here = []
    here = [n for n in here if n != left]
    if not here:
        log.info("No arm plugged in: the fake arm (--arm names one).", extra=term.ROUTINE)
        args.arm = "fake"
        return set()
    args.arm = here[0]
    if len(here) == 1 and not left:
        # two arms without naming them (the builder, 2026-11-21): the green set as the left arm
        # beside another arm, never alone (so the AI tools never drive it unasked). Its port is
        # checked when it opens: another program using it (LeLab, a run) means one arm only.
        with contextlib.suppress(config.ConfigError):
            here += plugged_in_arms(load_registry(), rules.active_devices, borrowed=True)[:1]
    if len(here) > 1 and not left:
        args.left_arm = here[1]
    used = [args.arm] + ([args.left_arm] if len(here) > 1 and not left else [])
    log.info(
        "Plugged in: %s. Driving %s (--arm fake: the fake arm).",
        ", ".join(here),
        " and ".join(used),
        extra=term.ROUTINE,
    )
    return set(used)


def close_arms(arms: Arms) -> None:
    """Let go of every arm: stop, then close; also the next ones when one failed."""
    failed: Exception | None = None
    for loop in arms:
        try:
            _close_arm(loop.arm)
        except Exception as e:
            log.warning("%s: letting go of it failed: %s", loop.arm.name, e)
            failed = failed or e
    if failed is not None:
        raise failed


def _close_arm(arm) -> None:
    try:
        arm.stop()
    finally:  # a stop that fails (issue #623) must not keep the port open
        arm.close()


def any_real_arm(args) -> bool:
    """--arm or --left-arm is a real arm (not a software one; none in the test mode)."""
    if config.simulating():
        return False
    names = [args.arm, getattr(args, "left_arm", None)]
    return any(n and not n.startswith("fake") for n in names)


async def serve(
    app: web.Application,
    port: int,
    extra=None,
    host: str = "127.0.0.1",
    banner: str | Callable[[], None] = "",
    after_start=None,
    https: tuple[int, object] | None = None,
) -> None:
    """Run `app` until `extra` finishes (or forever, or until the app's shutdown event is set:
    the hub's "Shut down lab-os"). The default host is localhost only: a secure context for
    WebXR, and nothing else on the network can connect. `after_start()` runs once it listens
    (lab-os serve --open: the browser). `https`: (port, ssl context) for the same app over
    HTTPS too (phones, quick job 124)."""
    # shutdown_timeout: a request still running when it stops (a chat answer streaming) gets
    # this long, then it's cancelled. aiohttp's default, 60 s, kept lab-os up ~30 s (quick job 44).
    runner = web.AppRunner(app, access_log=None, shutdown_timeout=STOP_WAIT_S)
    await runner.setup()
    try:
        await web.TCPSite(runner, host, port).start()
    except OSError as e:  # e.g. another brain already runs on this port
        await runner.cleanup()
        raise SystemExit(
            f"Port {port} is in use ({e.strerror}): is another lab-os already running? Stop it "
            f"(Ctrl+C in its terminal), or use another port: --port {port + 10}"
        ) from None
    if https:
        try:
            await web.TCPSite(runner, host, https[0], ssl_context=https[1]).start()
        except OSError as e:  # the hub still runs over http; only phones miss it
            log.warning(
                "HTTPS port %s is in use (%s): phones get no microphone.", https[0], e.strerror
            )
    if callable(banner):  # lab-os serve: its startup summary (issue #593)
        banner()
    else:
        print(
            banner
            or f"XR page:  http://localhost:{port}/\nMonitor:  http://localhost:{port}/monitor"
        )
    if after_start:
        after_start()
    try:
        if extra:
            await extra
        else:
            await app.get(SHUTDOWN, asyncio.Event()).wait()
    finally:
        await runner.cleanup()


async def _feed_replay(arms: Arms, path: Path, speed: float, repeat: bool) -> None:
    async for msg in replay(path, speed=speed, loop=repeat):
        if msg.get("type") == "xr_input":
            arms.inputs.update(parse_frame(msg))
        elif msg.get("type") == "joint_input":
            arms.inputs.update(parse_joint_frame(msg))
        elif msg.get("type") == "session_end":
            arms.inputs.disconnect()
        elif msg.get("type") == "set_speed":
            arms.set_speed(float(msg["speed_scale"]))
        elif msg.get("type") == "set_mode":
            arms.set_mode(str(msg["mode"]))
    arms.inputs.disconnect()
    await asyncio.sleep(0.5)  # let the loop register the end (freeze) before exiting
    print("\nreplay finished")


def add_arm_args(parser: argparse.ArgumentParser) -> None:
    """--config, --venue, --quiet, --arm, --speed: shared by `lab-os-teleop` and `lab-os serve`."""
    parser.add_argument(
        "--config",
        help="this place's config folder (default: $LAB_OS_CONFIG, else lab-os's own config/); "
        "docs/dev/places.md",
    )
    parser.add_argument(
        "--venue",
        help="the venue for this run, by its name or its file name (default: $LAB_OS_VENUE, else "
        "the one that was in use last; docs/dev/places.md)",
    )
    parser.add_argument("--quiet", action="store_true", help="don't print the live status line")
    parser.add_argument(
        "--arm",
        help="which arm to drive: fake (software SO-101) or fake-xarm1 (software xArm), and then "
        "no real arm opens; or a real arm's name from devices.yaml (an SO-101 needs `uv sync "
        "--extra so101` and a calibration). "
        "Default: lab-os serve drives the arms plugged in (not the borrowed green set), else "
        "the fake arm; lab-os-teleop the fake arm. Arm Control's Right Hand list changes it",
    )
    parser.add_argument(
        "--left-arm",
        help="two arms at once: the left controller drives this arm and the right one --arm. "
        "Arm Control's Left Hand list changes it. fake = a second software SO-101 "
        "(docs/guides/quest-setup.md → Two arms at once)",
    )
    parser.add_argument(
        "--speed", type=float, help="Speed at the start, up to the robot's limit (0.5 = 50 %%)"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="lab-os-teleop", description=__doc__)
    parser.add_argument("--port", type=int, default=8080)
    add_arm_args(parser)
    parser.set_defaults(arm="fake")  # only `lab-os serve` finds the arms plugged in (quick job 61)
    sub = parser.add_subparsers(dest="command", required=True)

    serve_cmd = sub.add_parser("serve", help="serve the XR page and drive the fake arm live")
    serve_cmd.add_argument("--record", type=Path, help="save incoming input to this .jsonl file")

    rep = sub.add_parser("replay", help="drive the fake arm from a recording")
    rep.add_argument("file", type=Path)
    rep.add_argument("--speed", type=float, default=1.0)
    rep.add_argument("--loop", action="store_true", help="repeat forever")
    rep.add_argument(
        "--mode",
        choices=MODES,
        help="hand → arm mode to start in (a set_mode in the recording still switches it)",
    )

    args = parser.parse_args(argv)
    term.setup_logging()
    use_config(args)
    start_place(args)
    arms = make_arms(args)

    if args.command == "serve":
        recorder = Recorder(args.record) if args.record else None
        if recorder:
            print(f"recording to {args.record}")
        coro = serve(create_app(arms, recorder), args.port)
    else:
        if args.mode:
            arms.set_mode(args.mode)
        app = create_app(arms, accept_input=False)
        coro = serve(app, args.port, _feed_replay(arms, args.file, args.speed, args.loop))

    try:
        with contextlib.suppress(KeyboardInterrupt):
            asyncio.run(coro)
    finally:
        close_arms(arms)
    print()


run = term.exit_in_red(main)  # the `lab-os-teleop` command; tests call main()

if __name__ == "__main__":
    run()
