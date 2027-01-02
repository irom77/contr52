"""Names for robots, so that a worker process can build the one it is told to."""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from creole import server as wire

from contr52 import MODELS
from contr52.engine import Engine
from contr52.position import Position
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


def caller(spec: SeatSpec) -> Callable[[Position], int]:
    """Position -> call, for a robot in this process."""
    if spec.kind == "brill":
        return RustyBidder().call
    if spec.kind in ("contr52", "quick"):
        robot = _creole(True)           # the same bidding, without loading the card play
        return lambda p: robot.bid(p).call
    raise ValueError(f"{spec.name or spec.kind} does not run in this process")


def running(spec: SeatSpec) -> dict[str, str]:
    """Which version this is, beyond our own commit: what the server says, or the hashes of the weights it uses."""
    if spec.kind == "http":
        about = HttpSeat(spec.name, spec.url).about
        return {key: str(about.get(key, "")) for key in ("engine", "version", "build")}
    return {name: _sha256(MODELS / name) for name in (wire.BELIEF_FILE, wire.BID_FILE)}


@lru_cache(maxsize=None)
def _sha256(path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


URLS = {"ben": "http://127.0.0.1:8085", "bencb": "http://127.0.0.1:8087"}


def named(name: str) -> SeatSpec:
    """A robot as typed on the command line; `name=address` is any other Seat Robot API server."""
    label, _, url = name.partition("=")
    if url or label in URLS:
        return SeatSpec("http", label, url or URLS[label])
    if label not in ("contr52", "quick", "brill"):
        raise ValueError(f"unknown robot {name!r}; known: contr52, quick, brill, {', '.join(URLS)}, name=http://...")
    return SeatSpec(label)
