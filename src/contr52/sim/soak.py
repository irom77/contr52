"""Plays many boards only to find out whether anything ever goes wrong."""

import multiprocessing
import time
from dataclasses import dataclass, field

from contr52.sim.specs import SeatSpec, build
from contr52.sim.table import SeatFault, deal, play_board

SEED = 52


@dataclass
class Soak:
    boards: int = 0
    fault: str | None = None
    ms: list[float] = field(default_factory=list)


class _Timed:
    def __init__(self, seat):
        self.seat, self.name, self.systems, self.ms = seat, seat.name, seat.systems, []

    def ask(self, endpoint, params):
        start = time.perf_counter()
        try:
            return self.seat.ask(endpoint, params)
        finally:
            self.ms.append(1000 * (time.perf_counter() - start))


def _board(job) -> tuple[str | None, list[float]]:
    south, number = job
    seat = _Timed(build(south))
    try:
        play_board(deal(SEED, number), seat, build(SeatSpec("brill")), "IMP" if number % 2 else "MP",
                   board_over_must_answer=True)
    except SeatFault as fault:
        return f"board {number}: {fault}\n{fault.params}", seat.ms
    return None, seat.ms


def soak(boards: range, workers: int, south: SeatSpec = SeatSpec("contr52")) -> Soak:
    result = Soak()
    with multiprocessing.get_context("spawn").Pool(workers) as pool:
        for fault, ms in pool.imap_unordered(_board, [(south, n) for n in boards]):
            result.ms += ms
            if fault:
                result.fault = fault
                break
            result.boards += 1
    return result
