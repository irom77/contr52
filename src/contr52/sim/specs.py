"""Names for robots, so that a worker process can build the one it is told to."""

from dataclasses import dataclass
from functools import lru_cache

from contr52.engine import Engine
from contr52.robots import BrillModel, CreoleRobot, EngineUnavailable
from contr52.rusty import RustyBidder
from contr52.sim.seats import HttpSeat, LocalSeat, Seat


@dataclass(frozen=True)
class SeatSpec:
    """`contr52`, `quick`, `brill`, or `http` with the robot's address."""

    kind: str
    name: str = ""
    url: str = ""


class _Faulty:
    name = "Faulty"

    def bid(self, p):
        raise EngineUnavailable("made to fail, for tests")


@lru_cache(maxsize=None)
def _creole(quick: bool) -> CreoleRobot:
    return CreoleRobot(quick)


@lru_cache(maxsize=None)
def build(spec: SeatSpec) -> Seat:
    """The robot, loaded once in this process."""
    if spec.kind == "http":
        return HttpSeat(spec.name, spec.url)
    robots = {
        "contr52": lambda: _creole(False),
        "quick": lambda: _creole(True),
        "brill": lambda: BrillModel(RustyBidder(), _creole(True)),
        "faulty": _Faulty,
    }
    if spec.kind not in robots:
        raise ValueError(f"unknown robot {spec.kind!r}; known: http, {', '.join(robots)}")
    return LocalSeat(Engine(robots[spec.kind]()))
