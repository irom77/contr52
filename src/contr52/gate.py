"""Decides whether a candidate replaces the champion, in IMPs a board."""

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from contr52.sim.match import Match

H0, H1 = 0.0, 0.2                       # "no gain" against "a gain worth having"
LIMIT = math.log(0.95 / 0.05)           # 5% wrong decisions each way
MIN_BOARDS, MAX_BOARDS, STEP = 400, 10_000, 100
MIN_CONFIRM = 200                       # and at least 95% of the boards asked for


@dataclass(frozen=True)
class Verdict:
    decision: str                       # "accept", "reject" or "continue"
    reason: str                         # "sprt", "cap", "fault" or ""
    n: int
    mean: float
    ci95: float
    llr: float


def llr(diffs: Sequence[int], h0: float = H0, h1: float = H1) -> float:
    """Log-likelihood ratio of a true mean of h1 against h0 (normal approximation)."""
    variance = statistics.pvariance(diffs) if diffs else 0
    if variance == 0:
        return 0.0
    return len(diffs) * (h1 - h0) * (2 * statistics.fmean(diffs) - h0 - h1) / (2 * variance)


def verdict(diffs: Sequence[int], h0: float = H0, h1: float = H1) -> Verdict:
    n, value = len(diffs), llr(diffs, h0, h1)
    decision, reason = "continue", ""
    if n >= MIN_BOARDS and abs(value) >= LIMIT:
        decision, reason = ("accept" if value > 0 else "reject"), "sprt"
    elif n >= MAX_BOARDS:
        decision, reason = "reject", "cap"
    ci95 = 1.96 * statistics.stdev(diffs) / math.sqrt(n) if n > 1 else math.inf
    return Verdict(decision, reason, n, statistics.fmean(diffs) if n else 0.0, ci95, value)


def decide(m: Match) -> Verdict | None:
    """The final verdict on a gate match, or None while it should go on."""
    diffs = [p.imps for p in m.pairs]
    if any(f.who == "a" for f in m.faults):
        v = verdict(diffs)
        return Verdict("reject", "fault", v.n, v.mean, v.ci95, v.llr)
    if len(diffs) < MIN_BOARDS or len(diffs) % STEP:
        return None
    v = verdict(diffs)
    return None if v.decision == "continue" else v


def confirmed(m: Match, boards: int) -> bool | None:
    """The confirm tier, against real robots: no loss on average and no fault by the candidate.

    None if too few of the `boards` asked for could be scored to say anything."""
    if any(f.who == "a" for f in m.faults):
        return False
    if len(m.pairs) < MIN_CONFIRM or 100 * len(m.pairs) < 95 * boards:
        return None
    return sum(p.imps for p in m.pairs) >= 0
