"""Hold the car's direction during a drive (issue #705). Only numbers: nothing here knows the car.

A picture shows the car about half a second ago. If the brain steers by the picture alone, it steers
again for a turn that it has asked for already. So `Steering` keeps what it asked for, and works out
where the car is now. The rest of the turn is the drift: the turn that nobody asked for. It is
almost the same during a move, so the brain steers against it all the time, not only when the car is
off its direction.

Degrees, and degrees for each second; right is positive."""

import math

BACK_S = 0.9  # the car is back in its direction after about this time
SURE_S = 0.6  # a drift from a shorter time counts less
DRIFT_MAX = 15.0
RATE_MAX = 20.0


def _limit(value: float, most: float) -> float:
    return max(-most, min(value, most))


class Steering:
    """One move. `start_s`: how long a command takes until the car does it."""

    def __init__(self, start_s: float) -> None:
        self.start_s = start_s
        self.asked: list[tuple[float, float]] = []  # (when it was sent, the turn for each second)

    def ask(self, at: float, rate: float) -> None:
        """A drive command with this turn was sent."""
        if not self.asked or self.asked[-1][1] != rate:
            self.asked.append((at, rate))

    def turned(self, start: float, end: float) -> float:
        """How far the commands that were sent between two times turn the car."""
        ends = [at for at, _ in self.asked[1:]] + [math.inf]
        return math.fsum(
            rate * max(0.0, min(end, until) - max(start, at))
            for (at, rate), until in zip(self.asked, ends, strict=False)
        )

    def drift(self, when: float, turn: float) -> float:
        """The turn for each second that nobody asked for. At `when`, the car had turned by `turn`
        since the start."""
        since = when - self.asked[0][0] - self.start_s if self.asked else 0.0
        if since <= 0:
            return 0.0
        rest = turn - self.turned(-math.inf, when - self.start_s)
        return _limit(rest / (since + SURE_S), DRIFT_MAX)

    def rate(self, at: float, when: float, to_go: float, drift: float) -> float:
        """The turn for each second to ask for now. At `when`, the car had to turn by `to_go`."""
        works = at + self.start_s  # when this command turns the car
        began = self.asked[0][0] + self.start_s if self.asked else works
        to_go -= self.turned(when - self.start_s, at) + drift * (works - max(when, began))
        return _limit(to_go / BACK_S - drift, RATE_MAX)
