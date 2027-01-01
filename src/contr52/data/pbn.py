"""Brill's published deals: the daily results and the large bidding file, both PBN inside a zip.

Anything that cannot be read with certainty is skipped and counted, never guessed.
"""

import io
import json
import re
import zipfile
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path

from creole import server as wire

from contr52.position import Position
from contr52.sim.score import calls_score

GIB = "BBOGib"          # the archive's name for GIB-BBO
SOUTH = 2
BRILL = ("Brill", GIB)  # the large archive names the player after the system
TAG = re.compile(r'\[(\w+) "(.*)"\]\s*$')
NOTE = re.compile(r"=\d+=")
DAILY = re.compile(r"daily-(.+)-\d{4}-\d\d-\d\d-field\.pbn$")
VULS = {"None": (False, False), "NS": (True, False), "EW": (False, True), "All": (True, True)}


@dataclass(frozen=True)
class Record:
    kind: str | None                    # of daily event: imp, mp-strongest-hand, imp-defend-only, ...
    date: str                           # 2026-12-31
    board: int | None
    entrant: str                        # who sat South
    system: str | None
    dealer: int
    vul: tuple[bool, bool]
    hands: tuple[tuple[int, ...], ...]  # N E S W
    calls: tuple[int, ...]
    tricks: int | None                  # declarer's; None when passed out or never played
    played: tuple[int, ...]

    @cached_property
    def contract(self) -> dict | None:
        return wire.contract_from_calls(list(self.calls), self.dealer)

    @cached_property
    def ns_score(self) -> int:
        return calls_score(list(self.calls), self.dealer, self.vul, self.tricks)


class Unusable(ValueError):
    pass


@lru_cache(1 << 16)
def _finished(calls: tuple[int, ...]) -> bool:
    return wire.check_auction(list(calls)).ended


def _vul(text: str) -> tuple[bool, bool]:
    if text.startswith("{"):
        sides = json.loads(text)
        return bool(sides["NS"]), bool(sides["EW"])
    return VULS[text]


def _hands(text: str) -> tuple[tuple[int, ...], ...]:
    first, _, rest = text.partition(":")
    hands = [tuple(wire.parse_hand(h)) for h in rest.split()]
    if len(hands) != 4 or len({c for h in hands for c in h}) != 52:
        raise ValueError(text)
    start = wire.SEATS.index(first)
    return tuple(hands[(seat - start) % 4] for seat in range(4))


def _record(kind: str | None, tags: dict[str, str], auction: list[str]) -> Record:
    try:
        dealer, vul, hands = wire.SEATS.index(tags["Dealer"]), _vul(tags["Vulnerable"]), _hands(tags["Deal"])
    except (KeyError, ValueError, wire.ApiError) as exc:
        raise Unusable("deal") from exc
    try:
        calls = tuple(wire.parse_call(t) for line in auction for t in line.split() if not NOTE.fullmatch(t))
        over = _finished(calls)
    except wire.ApiError as exc:
        raise Unusable("auction") from exc
    if not over or tags.get("Auction", tags["Dealer"]) != tags["Dealer"]:
        raise Unusable("auction")
    result = tags.get("Result", "")
    record = Record(kind, tags.get("Date", "").replace(".", "-"),
                    int(tags["Board"]) if tags.get("Board", "").isdigit() else None, tags.get("South", ""),
                    tags.get("BiddingSystem"), dealer, vul, hands, calls, int(result) if result.isdigit() else None,
                    tuple(wire.parse_card(c) for c in tags.get("PlayCards", "").split()))
    # The large file holds only auctions, with a table of double-dummy results instead of a result.
    if record.contract and record.tricks is None and "OptimumResultTable" not in tags:
        raise Unusable("no result")
    return record


class Reader:
    """Iterate over the records of a .pbn file, or of every .pbn in a .zip, or of the `member` named."""

    def __init__(self, path: Path, member: str | None = None):
        self.path, self.member, self.skipped = Path(path), member, Counter()

    def _files(self) -> Iterator[tuple[str | None, io.TextIOBase]]:
        if self.path.suffix != ".zip":
            with self.path.open(encoding="utf-8", errors="replace") as fh:
                yield None, fh
            return
        with zipfile.ZipFile(self.path) as archive:
            for name in archive.namelist():
                if name == self.member if self.member else name.endswith(".pbn"):
                    daily = DAILY.search(name)
                    with archive.open(name) as raw:
                        yield daily and daily[1], io.TextIOWrapper(raw, encoding="utf-8", errors="replace")

    def __iter__(self) -> Iterator[Record]:
        self.skipped.clear()
        for kind, lines in self._files():
            tags: dict[str, str] = {}
            system = self.member and (GIB if self.member.startswith(GIB) else "Brill")
            auction: list[str] = []
            inside = False
            for line in lines:
                if line.startswith('[PlayCards "'):     # may run over several lines
                    while not line.rstrip().endswith('"]') and (more := next(lines, "")):
                        line = f"{line.rstrip()} {more}"
                tag = TAG.match(line)
                if tag and tag[1] == "Event":
                    yield from self._usable(kind, {"BiddingSystem": system, **tags} if tags and system else tags, auction)
                    tags, auction = {}, []
                if tag:
                    inside = tag[1] == "Auction"
                    if tag[1] != "Note":
                        tags[tag[1]] = tag[2]
                elif inside and line.strip():
                    auction.append(line)
            yield from self._usable(kind, {"BiddingSystem": system, **tags} if tags and system else tags, auction)

    def _usable(self, kind, tags, auction) -> Iterator[Record]:
        if not tags:
            return
        try:
            yield _record(kind, tags, auction)
        except Unusable as exc:
            self.skipped[str(exc)] += 1


def brill_calls(records: Iterable[Record], system: str | None = GIB) -> Iterator[tuple[Position, int]]:
    """Every position in which Brill called, once. Full events only: in the others the auction is given."""
    seen = set()
    for r in records:
        if r.system != system or (r.kind or "").endswith("-only"):
            continue
        for i, call in enumerate(r.calls):
            seat = (r.dealer + i) % 4
            if seat == SOUTH and r.entrant not in BRILL:
                continue
            key = (r.hands[seat], r.dealer, r.vul, r.calls[:i])
            if key not in seen:
                seen.add(key)
                yield Position(seat, r.dealer, r.vul, r.hands[seat], None, r.calls[:i], (), "IMP"), call
