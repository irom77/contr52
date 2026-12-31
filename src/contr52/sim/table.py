"""One board of a daily event: a robot sits South, another robot holds the other three seats.

The table asks each seat exactly what the site would ask, so a robot sees only what it may see.
"""

import json
import random
from dataclasses import dataclass

from creole import server as wire

from contr52.sim.score import ns_score
from contr52.sim.seats import Seat, Unreachable

SEATS = "NESW"
VULS = [(False, False), (True, False), (False, True), (True, True)]
VUL_NAMES = {(False, False): "None", (True, False): "NS", (False, True): "EW", (True, True): "All"}
SOUTH = 2


class SeatFault(Exception):
    """A robot failed or broke the rules. The board cannot be scored."""

    def __init__(self, robot: str, seat: str, endpoint: str, params: dict, reason: str):
        super().__init__(f"{robot} ({seat}, /{endpoint}): {reason}")
        self.robot, self.seat, self.endpoint, self.params, self.reason = robot, seat, endpoint, params, reason


@dataclass(frozen=True)
class Deal:
    dealer: int
    vul: tuple[bool, bool]
    hands: tuple[tuple[int, ...], ...]


@dataclass(frozen=True)
class Result:
    calls: str
    played: str
    declarer: str | None
    tricks: int | None
    ns_score: int
    role: str


def deal(seed: int, board: int) -> Deal:
    """Board numbers start at 1 and follow the standard dealer and vulnerability cycle."""
    deck = list(range(52))
    random.Random(f"{seed}:{board}").shuffle(deck)
    n = board - 1
    return Deal(n % 4, VULS[(n + n // 4) % 4], tuple(tuple(sorted(deck[i * 13:i * 13 + 13])) for i in range(4)))


def pbn(cards) -> str:
    return ".".join("".join(wire.RANKS[c % 13] for c in sorted(cards) if c // 13 == s) for s in range(4))


class _Table:
    def __init__(self, deal: Deal, south: Seat, others: Seat, matchtype: str):
        self.deal, self.matchtype = deal, matchtype
        self.seats = [others, others, south, others]
        self.ctx, self.said = "", []

    def ask(self, seat: int, endpoint: str, **more) -> dict:
        d, robot = self.deal, self.seats[seat]
        params = {"seat": SEATS[seat], "dealer": SEATS[d.dealer], "vul": VUL_NAMES[d.vul], "ctx": self.ctx,
                  "hand": pbn(d.hands[seat]), "matchtype": self.matchtype, **robot.systems, **more}
        heard = [text if (d.dealer + i - seat) % 2 else "" for i, text in enumerate(self.said)]
        if any(heard):
            params["meanings"] = json.dumps(heard, ensure_ascii=False)
        self.last = (robot.name, SEATS[seat], endpoint, params)
        try:
            return robot.ask(endpoint, params)
        except Unreachable:
            raise
        except Exception as exc:
            raise SeatFault(*self.last, f"{type(exc).__name__}: {exc}") from exc

    def fault(self, reason: str) -> SeatFault:
        return SeatFault(*self.last, reason)

    def bid(self) -> None:
        while not (state := wire.check_auction(wire.parse_calls(self.ctx), self.deal.dealer)).ended:
            reply = self.ask((self.deal.dealer + len(self.said)) % 4, "bid")
            try:
                call = wire.parse_call(reply["bid"])
            except (KeyError, wire.ApiError) as exc:
                raise self.fault(f"no readable bid in {reply}") from exc
            if not state.legal_mask()[call]:
                raise self.fault(f"{reply['bid']} is not a legal call after {self.ctx!r}")
            text = " ".join((reply.get("explanation") or "").split())[:300]
            self.said.append(f"* {text}".strip() if reply.get("alert") else text)
            self.ctx += wire.bid_token(call)

    def play(self, contract: dict) -> tuple[list[int], int]:
        """All 52 cards, and declarer's tricks."""
        declarer, dummy = contract["declarer"], (contract["declarer"] + 2) % 4
        left = [set(h) for h in self.deal.hands]
        played, tricks = [], 0
        while len(played) < 52:
            _, turn = wire.trick_seats(played, (declarer + 1) % 4, contract["trump"])
            asked = declarer if turn == dummy else turn
            if played:
                reply = self.ask(asked, "play", played="".join(map(wire.card_name, played)),
                                 dummy=pbn(self.deal.hands[dummy]))
            else:
                reply = self.ask(asked, "lead")
            try:
                card = wire.parse_card(reply["card"])
            except (KeyError, wire.ApiError) as exc:
                raise self.fault(f"no readable card in {reply}") from exc
            trick = played[len(played) // 4 * 4:]
            if card not in left[turn]:
                raise self.fault(f"{SEATS[turn]} does not hold {reply['card']}")
            if trick and card // 13 != trick[0] // 13 and any(c // 13 == trick[0] // 13 for c in left[turn]):
                raise self.fault(f"{reply['card']} is a revoke")
            left[turn].discard(card)
            played.append(card)
            if len(played) % 4 == 0:
                _, winner = wire.trick_seats(played, (declarer + 1) % 4, contract["trump"])
                tricks += winner % 2 == declarer % 2
        return played, tricks


def play_board(deal: Deal, south: Seat, others: Seat, matchtype: str, board_over_must_answer: bool = False) -> Result:
    """The site ignores an error on the board-over message (API §4), so by default the board stands."""
    table = _Table(deal, south, others, matchtype)

    def board_over(**more) -> None:
        try:
            table.ask(SOUTH, "play", **more)
        except (SeatFault, Unreachable):
            if board_over_must_answer:
                raise

    table.bid()
    contract = wire.contract_from_calls(wire.parse_calls(table.ctx), deal.dealer)
    if contract is None:
        board_over(played="")
        return Result(table.ctx, "", None, None, 0, "passed")
    cards, tricks = table.play(contract)
    played = "".join(map(wire.card_name, cards))
    declarer = contract["declarer"]
    board_over(played=played, dummy=pbn(deal.hands[(declarer + 2) % 4]))
    role = {SOUTH: "declare", 0: "dummy"}.get(declarer, "defend")
    return Result(table.ctx, played, SEATS[declarer], tricks, ns_score(table.ctx, deal.dealer, deal.vul, tricks), role)
