"""How the entrants of the dailies did, from the published results."""

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from math import sqrt
from statistics import fmean, stdev

from contr52.data.pbn import Record
from contr52.sim.score import imps, matchpoint

# Robots by name; anyone else may be a person and is not named in what we publish.
ROBOTS = set("""BBA BBAZBridge BBOBen BEN BENCB BRL-WBridge BlueChipBridge BridgeBaron Brill BrilliaNN CardBot Contr52
                Creole DownTwo Jack Jethro Lia Meadowlark MicroBridge MortyAI MortyAINovel OpenBridge Pidgin PowerShark
                QPlus RaysBridgeGame Redoublet RoboBridge Rusty Sid Tenace WBridge5""".split())


@dataclass(frozen=True)
class Mean:
    mean: float
    ci95: float


@dataclass(frozen=True)
class Standing(Mean):
    entrant: str
    boards: int


@dataclass(frozen=True)
class Versus:
    boards: int
    total: Mean
    same: Mean              # the part from boards where both reached the same contract
    different: Mean


def shown(entrant: str) -> str:
    return entrant if entrant in ROBOTS else "(another entrant)"


def _mean(values: list[float]) -> tuple[float, float]:
    return fmean(values), 1.96 * stdev(values) / sqrt(len(values)) if len(values) > 1 else float("inf")


def _compare(scoring: str, ours: int, theirs: int) -> float:
    """IMPs won, or the matchpoint percentage."""
    return imps(ours - theirs) if scoring == "imp" else 100 * matchpoint(ours - theirs)


def _tables(records: Iterable[Record], scoring: str, since: str) -> Iterator[dict[str, Record]]:
    """Full events only: entrant -> record, for each board."""
    boards = defaultdict(dict)
    for r in records:
        if r.kind in (scoring, f"{scoring}-strongest-hand") and r.date >= since:
            boards[r.kind, r.date, r.board][r.entrant] = r
    yield from boards.values()


def standings(records: Iterable[Record], scoring: str, since: str, least: int = 60) -> list[Standing]:
    """Each entrant's mean result against everybody else on the board, best first."""
    results = defaultdict(list)
    for table in _tables(records, scoring, since):
        if len(table) > 1:
            for name, r in table.items():
                results[name].append(fmean(_compare(scoring, r.ns_score, other.ns_score)
                                           for rival, other in table.items() if rival != name))
    rows = [Standing(*_mean(v), name, len(v)) for name, v in results.items() if len(v) >= least]
    return sorted(rows, key=lambda s: -s.mean)


def versus(records: Iterable[Record], us: str, them: str, scoring: str, since: str) -> Versus | None:
    """Our lead on the boards both played: IMPs a board, or matchpoint percentage points above 50."""
    same, different = [], []
    for table in _tables(records, scoring, since):
        if us in table and them in table:
            a, b = table[us], table[them]
            lead = _compare(scoring, a.ns_score, b.ns_score) - (0 if scoring == "imp" else 50)
            together = a.contract == b.contract
            same.append(lead if together else 0)
            different.append(0 if together else lead)
    if not same:
        return None
    total = [x + y for x, y in zip(same, different)]
    return Versus(len(total), Mean(*_mean(total)), Mean(*_mean(same)), Mean(*_mean(different)))


def report(records: list[Record], us: str, since: str) -> str:
    """The Markdown page for one entrant."""
    days = sorted({r.date for r in records if r.date >= since})
    lines = [f"# {us} in the dailies, {days[0]} to {days[-1]}", "",
             "Full events only: the entrant sits South and Brill plays the other seats. ± is the 95% interval. "
             "Entrants not known to be robots count but are not named."]
    for scoring, title, unit in (("imp", "IMPs", "IMPs a board against the field"),
                                 ("mp", "Matchpoints", "% against the field")):
        table = standings(records, scoring, since)
        lines += ["", f"## {title}", "", f"| | Entrant | {unit} | Boards |", "|---|---|---|---|"]
        lines += [f"| {i} | {shown(s.entrant)} | {s.mean:{'+.2f' if scoring == 'imp' else '.1f'}} ± "
                  f"{s.ci95:{'.2f' if scoring == 'imp' else '.1f'}} | {s.boards} |" for i, s in enumerate(table, 1)]
        lines += ["", f"{us} against each robot on the same boards, and how much of it comes from boards with the same "
                  "contract or a different one:", "", "| Robot | Total | Same contract | Different | Boards |",
                  "|---|---|---|---|---|"]
        for s in table:
            if s.entrant in ROBOTS and s.entrant != us and (v := versus(records, us, s.entrant, scoring, since)):
                parts = " | ".join(f"{m.mean:+.2f} ± {m.ci95:.2f}" for m in (v.total, v.same, v.different))
                lines.append(f"| {s.entrant} | {parts} | {v.boards} |")
    return "\n".join(lines) + "\n"
