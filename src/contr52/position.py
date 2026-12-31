"""Seat Robot API request parameters -> a Position. Everything a robot may know is in it."""

from collections.abc import Mapping
from dataclasses import dataclass

from creole import server as wire

SYSTEM = "GIB-BBO"
PLAYS = [SYSTEM]
READS = [SYSTEM, "Brill-21GF", "21GF"]
CARDINGS = [*READS, "UDCA", "STANDARD"]
NAMES = {"ourSystem": PLAYS, "ourCarding": PLAYS, "theirSystem": READS, "theirCarding": CARDINGS}
MATCHPOINTS = {"MP", "MATCHPOINT", "MATCHPOINTS", "PAIRS"}


class BadRequest(ValueError):
    """A request we cannot answer: HTTP 400, never a guessed call or card."""


@dataclass(frozen=True)
class Position:
    seat: int
    dealer: int
    vul: tuple[bool, bool]
    hand: tuple[int, ...]
    dummy: tuple[int, ...] | None
    calls: tuple[int, ...]
    played: tuple[int, ...]
    matchtype: str


def _cards(text: str) -> tuple[int, ...]:
    if len(text) % 2:
        raise BadRequest("'played' must be two-character cards (SA, H7, ...)")
    return tuple(wire.parse_card(text[i:i + 2]) for i in range(0, len(text), 2))


def _matchtype(params: Mapping[str, str]) -> str:
    for key in ("matchtype", "tournament", "scoring"):
        if params.get(key):
            return "MP" if params[key].strip().upper() in MATCHPOINTS else "IMP"
    return "IMP"


def parse(endpoint: str, params: Mapping[str, str]) -> Position:
    try:
        return _parse(endpoint, params)
    except wire.ApiError as exc:
        raise BadRequest(str(exc)) from exc


def _parse(endpoint: str, params: Mapping[str, str]) -> Position:
    for key in ("hand", "seat", "dealer", "ctx"):
        if key not in params:
            raise BadRequest(f"Missing '{key}' parameter")
    if params.get("deal"):
        raise BadRequest("'deal' shows hidden hands: it must not be sent to a seat")
    for key, known in NAMES.items():
        name = params.get(key)
        if name and name.upper() not in (n.upper() for n in known):
            raise BadRequest(f"unsupported {key} {name!r}; supported: {', '.join(known)}")
    seat, dealer = wire.parse_seat(params["seat"], "seat"), wire.parse_seat(params["dealer"], "dealer")
    calls = wire.parse_calls(params["ctx"])
    over = wire.check_auction(calls, dealer).ended
    played = _cards(params.get("played", ""))
    dummy = tuple(wire.parse_hand(params["dummy"], "dummy")) if params.get("dummy") else None
    if endpoint == "bid":
        if over:
            raise BadRequest("the auction is already over")
        turn = (dealer + len(calls)) % 4
        if turn != seat:
            raise BadRequest(f"{wire.SEATS[turn]} is to call, not {wire.SEATS[seat]}")
    else:
        if not over:
            raise BadRequest("the auction is not over: no card is due")
        if endpoint == "lead" and played:
            raise BadRequest("/lead is for the opening lead; use /play once a card is down")
        if 0 < len(played) < 52 and dummy is None:
            raise BadRequest("'dummy' is required once the opening lead is made")
    return Position(seat, dealer, wire.parse_vul(params.get("vul", "")), tuple(wire.parse_hand(params["hand"])),
                    dummy, tuple(calls), played, _matchtype(params))
