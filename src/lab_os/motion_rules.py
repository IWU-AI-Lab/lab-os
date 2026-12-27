"""The rules for the robots that are valid now: which arms the brain may open, if a robot may move,
the AI tools' limits, the floor and Arm Control's 1:1. They come from place.yaml, with what is
different in the venue in use (`config.load_yaml`). The brain keeps one `MotionRules`; a switch of
the venue gives it a new one (`lab_os.hub.venues_api`)."""

import math
from dataclasses import dataclass, field

from lab_os import config
from lab_os.config import ConfigError, on_off
from lab_os.speeds import finite

LIMITS = ("per_move", "floor")


@dataclass(frozen=True)
class MotionRules:
    active_devices: tuple[str, ...] = ()
    motion_allowed: bool = False
    ai_tools: dict = field(default_factory=dict)  # limits for the AI tools (lab_os.tools.robot)
    one_to_one: bool = False  # Arm Control's 1:1 mode is available (left out = off)
    # Safety limits that can be switched off (`limits:`; on by default). Never off with
    # `limits_locked: true`. The soft joint limits and one controller at a time can't be switched
    # off at all.
    per_move_limit: bool = True  # the AI tools: max_joint_change_deg / max_move_cm per call
    floor: bool = True  # the AI tools' min_z_cm and teleop's floor (the same number)
    limits_locked: bool = False

    @property
    def limits_off(self) -> list[str]:
        """Which switchable limits are off: `per_move`, `floor`."""
        on = {"per_move": self.per_move_limit, "floor": self.floor}
        return [name for name, is_on in on.items() if not is_on]

    @property
    def floor_cm(self) -> float:
        """The lowest the gripper and wrist may go (cm above the table); -inf with the floor off."""
        return float(self.ai_tools.get("min_z_cm", 1.0)) if self.floor else -math.inf


def _limits(raw: dict, locked: bool) -> dict[str, bool]:
    """The `limits:` section: each `on` (default) or `off`."""
    given = raw.get("limits") or {}
    if not isinstance(given, dict):
        raise ConfigError("limits must be a section (per_move, floor)")
    if unknown := set(given) - set(LIMITS):
        raise ConfigError(
            f"unknown limit {', '.join(sorted(map(str, unknown)))} (known: {', '.join(LIMITS)})"
        )
    out = {k: on_off(given.get(k), f"limits.{k}") is not False for k in LIMITS}
    if locked and not all(out.values()):
        off = ", ".join(f"limits.{k}" for k, v in out.items() if not v)
        raise ConfigError(
            f"the limits can't be switched off here (limits_locked: true), but {off} is off. "
            "Set it to on."
        )
    return out


def _numbers(raw: dict) -> dict[str, float]:
    given = raw.get("ai_tools") or {}
    if not isinstance(given, dict):
        raise ConfigError("ai_tools must be a section")
    out = {}
    for key, value in given.items():
        try:
            out[str(key)] = finite(value)
        except (TypeError, ValueError):
            raise ConfigError(f"ai_tools.{key} must be a number, not {value!r}") from None
    return out


def parse(raw: dict) -> MotionRules:
    """The rules in place.yaml's data. ConfigError names a wrong value: a limit that a person set
    must not go away without a word."""
    devices = raw.get("active_devices") or ()
    if not isinstance(devices, list | tuple):
        raise ConfigError("active_devices must be a list of names: [fake-arm, my-arm]")
    locked = on_off(raw.get("limits_locked"), "limits_locked") is True
    limits = _limits(raw, locked)
    return MotionRules(
        active_devices=tuple(map(str, devices)),
        motion_allowed=on_off(raw.get("motion_allowed"), "motion_allowed") is True,
        ai_tools=_numbers(raw),
        one_to_one=on_off(raw.get("one_to_one"), "one_to_one") is True,
        per_move_limit=limits["per_move"],
        floor=limits["floor"],
        limits_locked=locked,
    )


def load_rules() -> MotionRules:
    """The rules that are valid in the venue in use."""
    raw = config.load_yaml("place.yaml")
    try:
        return parse(raw)
    except ConfigError as e:
        vid = config.venue()
        where = f"place.yaml with {config.venue_file(vid)}" if vid else "place.yaml"
        raise ConfigError(f"{where}: {e}") from None
