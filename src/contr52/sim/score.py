"""Duplicate scores, IMPs and matchpoints, always from North-South's side."""

from bisect import bisect_right

from creole import server as wire
from creole.bridge.calls import PASS
from creole.pimc import contract_score

STEPS = [20, 50, 90, 130, 170, 220, 270, 320, 370, 430, 500, 600, 750, 900, 1100, 1300, 1500, 1750, 2000, 2250,
         2500, 3000, 3500, 4000]


def imps(diff: int) -> int:
    return bisect_right(STEPS, abs(diff)) * (1 if diff >= 0 else -1)


def matchpoint(diff: int) -> float:
    return 1.0 if diff > 0 else 0.5 if diff == 0 else 0.0


def ns_score(ctx: str, dealer: int, vul: tuple[bool, bool], tricks: int | None) -> int:
    return calls_score(wire.parse_calls(ctx), dealer, vul, tricks)


def calls_score(calls: list[int], dealer: int, vul: tuple[bool, bool], tricks: int | None) -> int:
    contract = wire.contract_from_calls(calls, dealer)
    if contract is None:
        return 0
    strain = max(c for c in calls if c < PASS) % 5
    side = contract["declarer"] % 2
    points = contract_score(contract["level"], strain, tricks, contract["doubled"], vul[side])
    return points if side == 0 else -points
