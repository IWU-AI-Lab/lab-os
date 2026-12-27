"""`lab-os serve`'s startup summary (issue #593): one block in place of the many lines of the
start. The brain's own lines are here; a module adds its own with `logparts.add_part(...,
summary=...)` (the Raspbot does), and they come after the arms. `term.summary` draws the block."""

import os
import socket
from pathlib import Path

from lab_os import config, devices, logparts
from lab_os.logparts import Line, Start
from lab_os.venues import name_in_use

LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


def short(path: Path | str) -> str:
    """A path as short as it can be read: from the folder lab-os runs in, else from ~."""
    path = Path(path)
    try:
        return str(path.relative_to(Path.cwd()))
    except ValueError:
        pass
    try:
        return str(Path("~") / path.relative_to(Path.home()))
    except ValueError:
        return str(path)


def _short_paths(text: str) -> str:
    """`text` with the .env's full path made short (the AI's and the voice's sentences)."""
    env = config.env_file()
    return text.replace(str(env), short(env))


def lan_address() -> str:
    """This computer's address on the network (no packet is sent), or a placeholder."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "<this computer's IP address>"


def addresses(port: int, host: str, mcp_port: int, https_port: int) -> list[Line]:
    """The hub's address, the address for other devices and phones, the AI tools."""
    out = [
        Line(
            "ok",
            "Hub",
            f"http://localhost:{port}/ (Arm Control /arm-control, Monitor /monitor, "
            "Webcam /webcam)",
        )
    ]
    if host in LOCAL_HOSTS:
        out.append(Line("off", "Other devices", "This computer only (--host 0.0.0.0 to share)."))
    else:
        ip = lan_address()
        out.append(Line("ok", "Other devices", f"http://{ip}:{port}/"))
        if https_port:
            out.append(Line("ok", "Phones", f"https://{ip}:{https_port}/ (the microphone)"))
    if mcp_port:
        out.append(Line("ok", "AI tools", f"http://127.0.0.1:{mcp_port}/mcp (this computer only)"))
    else:
        out.append(Line("off", "AI tools", "Off (--mcp-port 0)."))
    return out


def place_line(place: config.Place, speed: float) -> Line:
    where = "" if config.is_default() else f" ({short(config.active_dir())})"
    venue = f", venue {name}" if (name := name_in_use()) else ""
    return Line("ok", "Place", f"{place.name}{where}{venue}, speed {speed:g}")


def test_mode_line() -> Line | None:
    if not config.simulating():
        return None
    return Line(
        "warn",
        "Test mode",
        f"Simulated robots and cameras. Changes are saved in {short(config.local_dir())}.",
    )


def arms_line(open_arms) -> Line:
    """The arms of the two hands at the start: real, simulated, or the fake arm. The other arms
    that are connected open a moment later."""
    arms = [x.arm for x in open_arms.chosen]

    def say(arm, side: str) -> str:
        if config.simulating():
            how = "simulated"
        elif arm.name.startswith("fake"):
            how = "software"
        else:
            how = "real"
        return f"{arm.name} ({side}{how})"

    text = ", ".join(say(a, "left, " if i else "") for i, a in enumerate(arms))
    if all(a.name.startswith("fake") for a in arms) and not config.simulating():
        return Line("warn", "Arms", f"{text}. No real arm is open.")
    return Line("ok", "Arms", text)


def cameras_line(registry: devices.Registry) -> Line:
    """The cameras in devices.yaml and which are plugged in (it opens none)."""
    names = [d.name for d in registry.devices.values() if d.kind == "camera" and not d.off_limits]
    if not names:
        return Line("off", "Cameras", "None in devices.yaml.")
    here, gone = [], []
    for name in names:
        try:
            devices.camera_paths(name, registry)
            here.append(name)
        except (LookupError, devices.PortNotAllowed, OSError):
            gone.append(name)
    if config.simulating():
        return Line("ok", "Cameras", f"{len(here)} simulated: {', '.join(here)}")
    if not gone:
        return Line("ok", "Cameras", f"{len(here)}: {', '.join(here)}")
    return Line(
        "warn" if here else "missing",
        "Cameras",
        f"{len(here)} of {len(names)} plugged in. Not found: {', '.join(gone)}",
    )


def _voice_files_missing(voice) -> str:
    """The sentence for a first voice whose model files are not on this computer ("" = fine)."""
    from lab_os.ai import local_voice

    if voice.service != "local":
        return ""
    try:
        engine = local_voice.engine(voice.speak)
        if not engine.missing(voice.speaker or engine.default_voice):
            return ""
        entry = local_voice.download(voice.speak, voice.speaker)
    except local_voice.LocalVoiceError as e:
        return f". {e}"
    if entry.by_itself:  # the start gets it (lab_os.downloads)
        return f". {entry.title} is not here yet: lab-os downloads it at the start"
    return f". {entry.title} has no files here. Run: {entry.command}"


def ai_lines(brain) -> list[Line]:
    """The chat's model, the AI keys in .env and the ones missing, the voice, the assistant."""
    from lab_os.ai.models import NoSetup, load_setups
    from lab_os.ai.voices import NoVoice, load_voices

    out = []
    try:
        setup = brain.chat.setup()
        out.append(Line("ok", "AI", f"{setup.model} ({setup.where or setup.name})"))
    except NoSetup as e:
        out.append(Line("missing", "AI", _short_paths(e.detail)))
    try:
        wanted = {s.key_env for s in load_setups().values() if s.key_env}
        wanted |= {v.key_env for v in load_voices().values() if v.key_env}
    except (OSError, KeyError, config.ConfigError):
        wanted = set()
    have = sorted(k for k in wanted if os.environ.get(k))
    lack = sorted(k for k in wanted if not os.environ.get(k))
    if wanted:
        text = ", ".join(have) if have else "None"
        if lack:
            text += f". Not in {config.env_file().name}: {', '.join(lack)}"
        mark = "missing" if not have else "warn" if lack else "ok"
        out.append(Line(mark, "AI keys", text))
    persona = brain.voice.persona()
    try:
        voice = brain.voice.setup()
        text = f"{voice.where or voice.service}: hears {voice.hear}. Speaks: "
        text += ", then ".join(v.speak for v in voice.speaks)
        missing = _voice_files_missing(voice.speaks[0])
        out.append(Line("warn" if missing else "ok", "Voice", f"{text}{missing}"))
    except NoVoice as e:
        mark = "off" if persona.voice in ("", "none") else "missing"
        out.append(Line(mark, "Voice", _short_paths(e.detail)))
    wake = brain.voice.wake_phrase() if persona.wake_word not in ("", "none") else ""
    out.append(
        Line(
            "ok",
            "Assistant",
            persona.display_name + (f', wake word "{wake}"' if wake else ", no wake word"),
        )
    )
    return out


def lines(start: Start, place: config.Place, registry: devices.Registry) -> list[Line]:
    """Every line of the summary, in order."""
    from lab_os.hub.app_state import BRAIN
    from lab_os.hub.server import HTTPS_PORT
    from lab_os.teleop.server import ARMS

    app, args = start.app, start.args
    brain, arms = app[BRAIN], app[ARMS]
    out = addresses(args.port, args.host, args.mcp_port, app.get(HTTPS_PORT, 0))
    test = test_mode_line()
    out += [test] if test else []
    out.append(place_line(place, arms.slider))
    out.append(arms_line(arms))
    out += logparts.summary_lines(start)  # the modules' own lines (the Raspbot)
    out.append(cameras_line(registry))
    out += ai_lines(brain)
    return out
