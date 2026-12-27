"""Every open arm, and which arm each hand drives (issue #784).

Each arm has its own `TeleopLoop`, kept here by the arm's name: its kinematics, limits, floor, Speed
and calibration. A person chooses on Arm Control which one the right hand drives, and which one, if
any, the left hand drives. The keys, the mouse, the Virtual Hand and the webcam drive the right
hand's arm. An arm with no hand stays where it is, held; the AI tools reach it by its name.

All loops read the same `InputState`: one page drives at a time, with one dead-man rule. A change of
hands (`choose`) moves nothing: each arm whose hand changed freezes and waits for a new grip or a
new key. No arm is let go of because of a change of choice (an SO-101 goes limp then).

One arm at a time for an AI: nothing in lab-os keeps two arms apart. `claim` gives an AI's move tool
its arm from its first move to its last one; meanwhile, a move of another arm is refused. The loops
refuse a second move too (`TeleopLoop._check_start`).

`waiting`: the arms that are plugged in and not open, with the reason why not ("" for a borrowed arm
that a person can choose: the green arm opens only then). `stand_in`: the software arm that the
brain started with because no arm was plugged in; the first arm that comes takes its place
(quick job 73).
"""

import contextlib
import logging
from collections import Counter
from collections.abc import Callable, Iterator

from lab_os.speeds import finite
from lab_os.teleop.loop import UNPLUGGED, TeleopLoop
from lab_os.teleop.mapping import MODES

log = logging.getLogger(__name__)

RIGHT, LEFT = "right", "left"
HANDS = (RIGHT, LEFT)


class CannotChoose(ValueError):
    """This choice of arms is not possible; the message is a sentence for the page."""


class AnotherArmMoves(RuntimeError):
    """An AI moves another arm: one arm at a time."""


def one_at_a_time(arm: str) -> str:
    return f"an AI moves {arm} now, and only one arm moves for an AI at a time"


class Arms:
    def __init__(self, right: TeleopLoop, left: TeleopLoop | None = None) -> None:
        self.inputs = right.inputs
        self._loops: dict[str, TeleopLoop] = {}
        self._hands = {RIGHT: right.arm.name, LEFT: left.arm.name if left else ""}
        self.shutting_down: str | None = None
        self.on_open: list[Callable[[TeleopLoop], object]] = []  # called with each arm that opens
        self.waiting: dict[str, str] = {}
        self.stand_in = ""
        # by the arm's loop: it stays the same when a real arm takes the software arm's place
        self._claims: Counter[TeleopLoop] = Counter()
        self._keep(right, RIGHT)
        if left:
            self._keep(left, LEFT)

    @classmethod
    def of(cls, arms: "Arms | TeleopLoop") -> "Arms":
        """One loop alone is the right hand's arm."""
        return arms if isinstance(arms, Arms) else arms.group or cls(arms)

    # ---------- the arms ----------

    def _keep(self, loop: TeleopLoop, hand: str) -> None:
        name = loop.arm.name
        if name in self._loops:
            raise ValueError(f"{name} is open already")
        loop.inputs, loop.group = self.inputs, self
        loop.mapper.config.hand = hand
        self._loops[name] = loop

    def add(self, loop: TeleopLoop) -> None:
        """An arm that opened after the start. It has no hand until a person chooses it."""
        self._keep(loop, "")
        self.waiting.pop(loop.arm.name, None)
        loop.shutting_down = self.shutting_down
        for tell in self.on_open:
            tell(loop)

    def replace_stand_in(self, new: TeleopLoop):
        """The first real arm takes the software arm's place, its hand too (quick job 73). Returns
        the software arm: the caller closes it."""
        loop = self._loops[self.stand_in]
        hand, name = loop.hand, new.arm.name
        old = loop.adopt(new)
        loop.mapper.config.hand = hand
        # the same place in the order: the desks list the arms by it
        self._loops = {name if x is loop else n: x for n, x in self._loops.items()}
        self._hands = {h: name if n == old.name else n for h, n in self._hands.items()}
        self.waiting.pop(name, None)
        self.stand_in = ""
        return old

    def __iter__(self) -> Iterator[TeleopLoop]:
        """Every open arm: the right hand's, the left hand's, then the others."""
        chosen = self.chosen
        yield from chosen
        yield from (x for x in list(self._loops.values()) if x not in chosen)

    def __len__(self) -> int:
        return len(self._loops)

    def __contains__(self, name: str) -> bool:
        return name in self._loops

    def get(self, name: str) -> TeleopLoop | None:
        return self._loops.get(name)

    def names(self) -> list[str]:
        return [x.arm.name for x in self]

    # ---------- the hands ----------

    @property
    def right(self) -> TeleopLoop:
        return self._loops[self._hands[RIGHT]]

    @property
    def left(self) -> TeleopLoop | None:
        return self._loops.get(self._hands[LEFT])

    @property
    def chosen(self) -> list[TeleopLoop]:
        """The one or two arms that Arm Control drives."""
        return [x for x in (self.right, self.left) if x is not None]

    def changed(self, right: str, left: str = "") -> set[str]:
        """The arms whose hand would change with this choice."""
        new = {RIGHT: right, LEFT: left}
        return {n for h in HANDS if new[h] != self._hands[h] for n in (new[h], self._hands[h]) if n}

    def check_choice(self, right: str, left: str = "") -> None:
        """Raises CannotChoose for a choice that can never be."""
        if self.shutting_down:
            raise CannotChoose(f"{self.shutting_down}: the arms stay as they are.")
        if not right:
            raise CannotChoose("Choose an arm for the Right Hand.")
        if right == left:
            raise CannotChoose(f"{right} cannot be in both hands.")
        for name in filter(None, (right, left)):
            if name not in self._loops and name not in self.waiting:
                raise CannotChoose(f"{name} is not connected.")
            if why := self.waiting.get(name):
                raise CannotChoose(f"{name}: {why}")
            loop = self._loops.get(name)
            if loop and not loop.arm_connected and not loop.hand:
                raise CannotChoose(f"{name} is not connected ({loop.arm_problem}).")

    def choose(self, right: str, left: str = "") -> None:
        """The arm of each hand from now on (each one is open). Nothing moves: an arm whose hand
        changed is held, and waits for a new press or grip."""
        self.check_choice(right, left)
        for name in filter(None, (right, left)):
            if name not in self._loops:
                raise CannotChoose(f"{name} is not open.")
        changed, mode = self.changed(right, left), self.mode
        self._hands = {RIGHT: right, LEFT: left}
        for name in changed:
            hand = next((h for h in HANDS if self._hands[h] == name), "")
            self._loops[name].take_hand(hand)
        for loop in self.chosen:  # one mode for both hands, as before the change
            if loop.arm.name in changed and mode in loop.modes():
                loop.set_mode(mode)
        log.info("Arm Control: right hand %s, left hand %s", right, left or "none")

    # ---------- an AI moves one arm at a time ----------

    @property
    def motion_active(self) -> bool:
        """An AI moves one of the arms."""
        return any(x.motion_active for x in self._loops.values())

    def moves_another(self, name: str) -> str:
        """The other arm that an AI moves now, or ""."""
        for other, loop in self._loops.items():
            if other != name and (self._claims[loop] or loop.motion_active):
                return other
        return ""

    @contextlib.contextmanager
    def claim(self, name: str) -> Iterator[None]:
        """An AI's move tool has this arm, also between two of its moves. AnotherArmMoves: an AI
        has another arm."""
        if other := self.moves_another(name):
            raise AnotherArmMoves(one_at_a_time(other))
        loop = self._loops[name]
        self._claims[loop] += 1
        try:
            yield
        finally:
            self._claims[loop] -= 1

    # ---------- what is for both hands ----------

    @property
    def slider(self) -> float:
        """The Speed slider's value: the faster arm's Speed."""
        return max(x.speed_scale for x in self.chosen)

    def set_speed(self, scale: float, may: Callable[[str], bool] = lambda arm: True) -> float:
        """The Speed slider: both hands' arms get it, and each one stops at its own limit.
        `may(arm)`: who asks may change this arm. Returns the slider's new value."""
        scale = finite(scale)
        for loop in self.chosen:
            if may(loop.arm.name):
                loop.set_speed(scale)
        return self.slider

    @property
    def mode(self) -> str:
        """The hand → arm mode that a person chose: 1:1 when one of the hands has it."""
        on = any(x.mapper.config.mode == "one_to_one" for x in self.chosen)
        return "one_to_one" if on else "relative"

    def modes(self) -> list[str]:
        """The modes that at least one hand's arm has."""
        return [m for m in MODES if any(m in x.modes() for x in self.chosen)]

    def set_mode(self, mode: str, may: Callable[[str], bool] = lambda arm: True) -> str:
        """The mode for both hands. An arm that does not have it stays in relative mode
        (`mode_note` says so). Returns the mode now."""
        if mode not in MODES:
            raise ValueError(f"mode: expected one of {MODES}, got {mode!r}")
        if mode not in self.modes():
            raise ValueError("1:1 isn't available here (the venue has it off, or no kinematics)")
        for loop in self.chosen:
            if may(loop.arm.name) and mode in loop.modes():
                loop.set_mode(mode)
        return self.mode

    def mode_note(self) -> str:
        """The mode that only one of the two arms has, as a sentence; or ""."""
        without = [x.arm.name for x in self.chosen if "one_to_one" not in x.modes()]
        if not without or "one_to_one" not in self.modes():
            return ""
        return f"{without[0]} has no 1:1 mode: it stays in relative mode."

    def release(self) -> None:
        """The driving page let go of control: every arm freezes now (`TeleopLoop.release`)."""
        self.inputs.disconnect()
        for loop in self:
            loop.release()

    def use_one_to_one(self, on: bool) -> None:
        """Another venue's 1:1 switch, for every arm."""
        for loop in self:
            loop.use_one_to_one(on)

    def shut_down(self, why: str) -> None:
        """lab-os is shutting down or restarting: every arm freezes, and nothing moves again."""
        self.shutting_down = why
        for loop in self:
            loop.shut_down(why)

    # ---------- what the pages show ----------

    def choices(self) -> list[dict]:
        """Arm Control's lists: each arm that is connected, and each hand's arm also when it is not
        connected any more. `why`: why it can't be chosen now, or ""."""
        out = []
        for x in self._loops.values():
            # plugged in, but another program has it: the green arm, for example
            taken = not x.arm_connected and x.arm_problem != UNPLUGGED
            if x.arm_connected or x.hand or taken:
                why = (x.arm_problem or "Not connected.") if taken else ""
                here = x.arm_connected or taken
                out.append({"name": x.arm.name, "hand": x.hand, "connected": here, "why": why})
        out += [
            {"name": name, "hand": "", "connected": True, "why": why}
            for name, why in self.waiting.items()
            if name not in self._loops
        ]
        return out

    def status(self) -> dict:
        """The `status` message (docs/dev/protocol.md): the right hand's arm as its loop says it,
        what is for both hands, and every open arm."""
        return self.right.status() | {
            "ai_motion": self.motion_active,
            "shutting_down": self.shutting_down is not None,
            "speed_scale": self.slider,
            "max_speed_scale": max(x.limit for x in self.chosen),
            "hand_mode": self.mode,
            "modes": self.modes(),
            "mode_note": self.mode_note(),
            "arms": [x.part() for x in self],
            "choices": self.choices(),
        }
