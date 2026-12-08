"""Where the car was during an AI task (issue #658): an estimated path from the measured moves, in
words for the model, and whether the car is stuck. The car has no map and no wheel counters, so each
move adds a small error. Centimetres and degrees; right and ahead are positive, from the start."""

import math

from lab_os.plugins.raspbot.calibration import KIND
from lab_os.plugins.raspbot.moves import Move

STILL_MOVES = 4  # moves in a row that did not move the car: it is stuck
BLOCKED_DRIVES = 8  # drives in a row that came nowhere, also with turns between them: it is shut in
HARDLY = 2.0  # degrees or cm: less is no move, when the move had no target
AWAY_CM = 5.0  # a drive this far is a new place
KEEP_CM = 30.0  # places nearer to each other are one place in the words
MAX_PLACES = 12
MAX_BLOCKED = 6


def side(deg: float) -> str:
    """A direction as words: 3.2 → "3.2° right"."""
    deg = round(deg, 1)
    return f"{abs(deg):g}° {'right' if deg > 0 else 'left'}" if deg else "0°"


def wrap(deg: float) -> float:
    """The same direction between -180 and 180 degrees."""
    return (deg + 180) % 360 - 180


def _at(x: float, y: float) -> str:
    return f"({round(x / 100, 1) + 0.0:g}, {round(y / 100, 1) + 0.0:g})"  # + 0.0: never "-0"


class Trip:
    """The path of one task. `add` each move."""

    def __init__(self) -> None:
        self.x = self.y = self.turn = 0.0  # to the right, ahead, the direction
        self.places: list[tuple[float, float]] = [(0.0, 0.0)]
        self.blocked: list[tuple[float, float, float]] = []  # a place and a direction
        self._still = self._nowhere = 0

    def add(self, move: Move, target: float | None = None, *, arrived: bool = False) -> None:
        """`arrived`: the car stands in front of the object that it drove to."""
        if move.started is not None:
            self._go(move)
        blocked = move.result == "obstacle" and not arrived
        if blocked:
            self.blocked = [*self.blocked, (self.x, self.y, self.turn)][-MAX_BLOCKED:]
        if move.result == "stopped" or (move.started is None and not blocked and not arrived):
            return  # a STOP and a refusal say nothing about the place
        moved = arrived or abs(move.amount) >= (HARDLY if target is None else target / 5)
        self._still = 0 if moved else self._still + 1
        if KIND[move.direction] == "turn":
            return
        away = arrived or (moved and (move.amount >= AWAY_CM or not blocked))
        self._nowhere = 0 if away else self._nowhere + 1

    def _go(self, move: Move) -> None:
        kind = KIND[move.direction]
        amount = -move.amount if move.direction in ("left", "back", "strafe-left") else move.amount
        if kind == "turn":
            self.turn = wrap(self.turn + amount)
            return
        turned = move.turned_deg or 0.0
        ahead, right = (move.ahead_cm or 0.0, amount) if kind == "side" else (amount, 0.0)
        a = math.radians(self.turn + turned / 2)
        self.x += ahead * math.sin(a) + right * math.cos(a)
        self.y += ahead * math.cos(a) - right * math.sin(a)
        self.turn = wrap(self.turn + turned)
        if math.dist(self.places[-1], (self.x, self.y)) >= KEEP_CM:
            self.places.append((self.x, self.y))
            if len(self.places) > MAX_PLACES:  # the start and the newest stay
                del self.places[1:-1:2]

    def stuck(self) -> str:
        """Why the car can't go on, or ""."""
        if self._still >= STILL_MOVES:
            return f"The car is stuck: it did not move in {self._still} moves in a row."
        if self._nowhere >= BLOCKED_DRIVES:
            return (
                f"The car is stuck: it did not get away from its place in {self._nowhere} drives "
                "in a row."
            )
        return ""

    def words(self) -> str:
        """The path for the model."""
        out = (
            "Your path (an estimate from the moves: each move makes it less exact). A place is "
            "(metres to the right, metres ahead) from the start, and a direction is from the "
            f"start's direction. You are at {_at(self.x, self.y)} and look "
            f"{side(round(self.turn))}. You were at {', '.join(_at(*p) for p in self.places)}."
        )
        if self.blocked:
            ways = dict.fromkeys(f"{_at(x, y)} {side(round(t, -1))}" for x, y, t in self.blocked)
            out += f" Something was in the way at {', '.join(ways)}."
        return out
