"""Two robots play South on the same deals, beside the same three other seats."""

import json
import math
import multiprocessing
import statistics
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from contr52.server import build as commit
from contr52.sim.score import imps, matchpoint
from contr52.sim.seats import Seat
from contr52.sim.specs import SeatSpec, build, running
from contr52.sim.table import Result, SeatFault, deal, play_board


@dataclass(frozen=True)
class Pair:
    board: int
    a: Result
    b: Result
    imps: int
    mp: float


@dataclass(frozen=True)
class Fault:
    board: int
    who: str            # "a", "b" or "others"
    text: str


@dataclass(frozen=True)
class Match:
    pairs: list[Pair]
    faults: list[Fault]


@dataclass(frozen=True)
class Summary:
    n: int
    mean: float
    ci95: float
    mp_percent: float
    by_role: dict[str, tuple[int, float]]
    faults: int


def _jobs(a, b, others, seed, matchtype, boards: Iterable[int]) -> list[tuple]:
    return [(a, b, others, seed, n, matchtype) for n in boards]


class _Remembering:
    """The three other seats of one pair: the same question gets the same answer at both tables."""

    def __init__(self, seat: Seat):
        self.seat, self.name, self.systems, self.answers = seat, seat.name, seat.systems, {}

    def ask(self, endpoint: str, params: dict[str, str]) -> dict:
        key = (endpoint, *sorted(params.items()))
        if key not in self.answers:
            self.answers[key] = self.seat.ask(endpoint, params)
        return self.answers[key]


def _play(job) -> Pair | Fault:
    a, b, others, seed, number, matchtype = job
    results, beside = [], _Remembering(build(others))
    for who, spec in (("a", a), ("b", b)):
        try:
            results.append(play_board(deal(seed, number), build(spec), beside, matchtype))
        except SeatFault as fault:
            return Fault(number, who if fault.seat == "S" else "others", f"{fault} {json.dumps(fault.params)}")
    diff = results[0].ns_score - results[1].ns_score
    return Pair(number, *results, imps(diff), matchpoint(diff))


def _read(line: str) -> Pair | Fault:
    record = json.loads(line)
    if "who" in record:
        return Fault(**record)
    return Pair(**{**record, "a": Result(**record["a"]), "b": Result(**record["b"])})


def _resume(out: Path, head: str) -> list[Pair | Fault]:
    """Boards already played. A last line cut short by a stop is dropped."""
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(head + "\n")
        return []
    version = json.loads(head)["commit"]
    if version == "unknown" or version.endswith("-dirty"):
        raise ValueError(f"{out} exists, and with uncommitted code nobody can tell whether it is this version: "
                         "commit first, or move the file away")
    whole = out.read_text().rpartition("\n")[0].splitlines()
    if not whole or whole[0] != head:
        raise ValueError(f"{out} belongs to another match or another version: choose a new name")
    out.write_text("\n".join(whole) + "\n")
    return [_read(line) for line in whole[1:]]


def run_match(a: SeatSpec, b: SeatSpec, others: SeatSpec, seed: int, boards: range, workers: int, matchtype: str,
              out: Path, stop: Callable[[Match], bool] = lambda m: False) -> Match:
    """Plays the boards in order, writing each to `out`, until done or until `stop` says so."""
    head = json.dumps({"commit": commit(), "seed": seed, "matchtype": matchtype, "a": asdict(a), "b": asdict(b),
                       "others": asdict(others),
                       "running": {"a": running(a), "b": running(b), "others": running(others)}})
    match = Match([], [])

    def add(record: Pair | Fault) -> None:
        (match.pairs if isinstance(record, Pair) else match.faults).append(record)

    for record in _resume(out, head):
        add(record)
        if stop(match):
            return match
    done = {r.board for r in match.pairs + match.faults}
    jobs = _jobs(a, b, others, seed, matchtype, [n for n in boards if n not in done])
    if jobs:
        with multiprocessing.get_context("spawn").Pool(workers) as pool, out.open("a") as fh:
            for record in pool.imap(_play, jobs):
                fh.write(json.dumps(asdict(record)) + "\n")
                fh.flush()
                add(record)
                if stop(match):
                    break
    return match


def summary(m: Match) -> Summary:
    diffs = [p.imps for p in m.pairs]
    roles: dict[str, list[int]] = {}
    for p in m.pairs:
        roles.setdefault(p.a.role, []).append(p.imps)
    n = len(diffs)
    return Summary(
        n=n,
        mean=statistics.fmean(diffs) if n else 0.0,
        ci95=1.96 * statistics.stdev(diffs) / math.sqrt(n) if n > 1 else math.inf,
        mp_percent=100 * statistics.fmean(p.mp for p in m.pairs) if n else 50.0,
        by_role={role: (len(d), statistics.fmean(d)) for role, d in sorted(roles.items())},
        faults=len(m.faults),
    )
