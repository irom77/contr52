"""How often a robot makes the call the real Brill made, from the published deals."""

import random
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import astuple, dataclass
from functools import partial
from multiprocessing import get_context
from pathlib import Path

from creole.bridge.calls import PASS

from contr52.data.pbn import Reader, brill_calls
from contr52.position import Position

Count = tuple[int, int]         # right, out of


@dataclass(frozen=True)
class Agreement:
    all: Count = (0, 0)
    bids: Count = (0, 0)        # where Brill did not pass
    alone: Count = (0, 0)       # the opponents have only passed
    contested: Count = (0, 0)

    def __add__(self, other: "Agreement") -> "Agreement":
        return Agreement(*((a + c, b + d) for (a, b), (c, d) in zip(astuple(self), astuple(other))))

    def __str__(self) -> str:
        return ", ".join(f"{name} {100 * right / max(n, 1):.1f}% of {n}" for name, (right, n) in vars(self).items())


def agreement(call: Callable[[Position], int], cases: Iterable[tuple[Position, int]]) -> Agreement:
    total = Agreement()
    for p, brills in cases:
        one = (int(call(p) == brills), 1)
        contested = any(c != PASS for c in p.calls[(len(p.calls) + 1) % 2::2])
        total += Agreement(one, one if brills != PASS else (0, 0), (0, 0) if contested else one,
                           one if contested else (0, 0))
    return total


def _part(robot: str, cases) -> Agreement:
    from contr52.sim.specs import caller, named
    return agreement(caller(named(robot)), cases)


def measure(robot: str, archive: Path, since: str, until: str, sample: int, workers: int) -> Agreement:
    """On the same random positions for every robot."""
    cases = list(brill_calls(r for r in Reader(archive) if since <= r.date <= until))
    random.Random(52).shuffle(cases)
    cases = cases[:sample]
    with ProcessPoolExecutor(workers, get_context("spawn")) as pool:
        return sum(pool.map(partial(_part, robot), [cases[i::workers] for i in range(workers)]), Agreement())
