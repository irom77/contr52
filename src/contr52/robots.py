"""Robots: something that bids and plays cards from a Position."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import torch
from creole import disclose, model
from creole import server as wire
from creole.beliefbatch import W
from creole.bridge.calls import DOUBLE, PASS, REDOUBLE

from contr52 import MODELS
from contr52.position import BadRequest, Position

SYSTEM = "gib_bbo"
SYSTEMS = (model.ID[SYSTEM], model.ID[SYSTEM])
MAX_EXPLANATION = 300


@dataclass(frozen=True)
class Bid:
    call: int
    explanation: str
    alert: bool


class EngineUnavailable(RuntimeError):
    """The robot cannot answer now; asking again later may work."""


class Robot(Protocol):
    name: str

    def bid(self, p: Position) -> Bid: ...
    def card(self, p: Position) -> int: ...


def legal_calls(p: Position) -> list[int]:
    mask = wire.check_auction(list(p.calls), p.dealer).legal_mask()
    return [c for c in range(wire.N_CALLS) if mask[c]]


def to_play(p: Position) -> tuple[int, int]:
    """(the seat owing the next card, declarer)."""
    contract = wire.contract_from_calls(list(p.calls), p.dealer)
    if contract is None:
        raise BadRequest("the auction was passed out: there is no play")
    _, turn = wire.trick_seats(list(p.played), (contract["declarer"] + 1) % 4, contract["trump"])
    return turn, contract["declarer"]


def legal_cards(p: Position) -> list[int]:
    turn, declarer = to_play(p)
    if turn != p.seat and not (p.seat == declarer and turn == (declarer + 2) % 4):
        raise BadRequest(f"it is {wire.SEATS[turn]}'s card, not {wire.SEATS[p.seat]}'s")
    hand = p.hand if turn == p.seat else p.dummy
    left = [c for c in hand if c not in p.played]
    trick = p.played[len(p.played) // 4 * 4:]
    follow = [c for c in left if trick and c // 13 == trick[0] // 13]
    return follow or left


def _within_window(p: Position) -> list[int]:
    """The auction, or a short one with the same contract when the networks cannot hold it."""
    calls = list(p.calls)
    if len(calls) <= W:
        return calls
    contract = wire.contract_from_calls(calls, p.dealer)
    last = max(c for c in calls if c < PASS)
    doubled = [[], [DOUBLE], [DOUBLE, REDOUBLE]][contract["doubled"]]
    return [PASS] * ((contract["declarer"] - p.dealer) % 4) + [last, *doubled] + [PASS] * 3


class _QuickPlay:
    """The joint network's own card, without the solver."""

    def __init__(self, bidder):
        self.bidder = bidder

    def choose_card(self, contracts, batch, search=None, seed=None):
        legal = torch.nonzero(batch.legal()[0]).flatten().tolist()
        if len(legal) == 1:
            return legal[0], [(legal[0], 1.0)]
        with self.bidder.lock:
            card = model.joint_card(self.bidder.net, contracts, batch)
        return card, [(card, 1.0)]


@lru_cache(maxsize=None)
def _bidder(path: str) -> model.CreoleBidBot:
    """One copy of the bidding network per process: it is also the quick card player and the tie-breaker."""
    return model.CreoleBidBot(path)


class CreoleRobot:
    """Creole, told that both sides play GIB as on BBO."""

    def __init__(self, quick: bool = False, bidding: Path = MODELS / wire.BID_FILE):
        torch.set_num_threads(1)
        self.name = "quick" if quick else "Contr52"
        self.bot = wire.Creole.__new__(wire.Creole)
        self.bot.bid = _bidder(str(bidding))
        self.bot.play = (_QuickPlay(self.bot.bid) if quick else
                         model.CreolePlayBot(str(MODELS / wire.BELIEF_FILE), self.bot.bid))

    def bid(self, p: Position) -> Bid:
        call, _ = self.bot.call(list(p.hand), list(p.calls), p.dealer, p.vul, SYSTEMS)
        text, alert = disclose.explain(disclose.table(SYSTEM), list(p.calls), call)
        return Bid(call, text[:MAX_EXPLANATION], alert)

    def card(self, p: Position) -> int:
        try:
            card, _ = self.bot.card(seat=p.seat, hand=list(p.hand), dummy=list(p.dummy) if p.dummy else None,
                                    played=list(p.played), calls=_within_window(p), dealer=p.dealer, vul=p.vul,
                                    systems=SYSTEMS)
        except wire.ApiError as exc:
            raise BadRequest(str(exc)) from exc
        return int(card)


class BrillNet(CreoleRobot):
    """Creole's network after learning Brill's own calls (contr52.train.clone); quick card play."""

    def __init__(self, path: Path):
        super().__init__(quick=True, bidding=path)
        self.name = "Brill net"


class BrillModel:
    """Stands in for Brill in the simulator: Rusty's bidding, quick card play."""

    name = "Brill model"

    def __init__(self, bidder, player: Robot):
        self.bidder, self.player = bidder, player

    def bid(self, p: Position) -> Bid:
        return self.bidder.bid(p)

    def card(self, p: Position) -> int:
        return self.player.card(p)
