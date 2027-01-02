"""Ask our own copy of Brill what he bids when South does not bid like Brill.

    python -m contr52.train.collect http://127.0.0.1:5200 --first 0 --deals 20000 --out data/asked

Brill sits North, East and West, as in the dailies. South calls by Creole's network, sometimes its best call and
sometimes another it thinks possible; in half the deals it bids one of the other 32 systems the network knows, as the
other entrants often do not bid GIB-BBO quite as Brill does. Only Brill's calls after South has made one that he would not
have made are kept: the published deals already show the rest. The answers belong in `data/`. Never point this at Thorvald's server.
"""

import argparse
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import torch
from creole import model
from creole import server as wire

from contr52 import MODELS
from contr52.position import Position
from contr52.robots import SYSTEMS
from contr52.sim.seats import HttpSeat
from contr52.sim.table import SEATS, SOUTH, VUL_NAMES, Deal, deal, pbn
from contr52.train.net import LONGEST, Sequence, call_logits, legal, pack, sequences

WARMTH = (0.0, 1.0, 2.0, 4.0)   # South's best call; its own odds; flatter and flatter odds
POSSIBLE = 0.002                # calls below these odds are never made


def _points(hand: tuple[int, ...]) -> int:
    return sum(max(4 - c % 13, 0) for c in hand)


def deals(seed: int, n: int) -> list[Deal]:
    """Every other deal is turned so that South has the strongest hand, as in half of the dailies."""
    out = []
    for board in range(1, n + 1):
        d = deal(seed, board)
        if board % 2 == 0:
            strongest = max(range(4), key=lambda s: _points(d.hands[s]))
            d = Deal(d.dealer, d.vul, tuple(d.hands[(strongest - SOUTH + s) % 4] for s in range(4)))
        out.append(d)
    return out


@torch.no_grad()
def _souths(net, positions: list[Position], warmth: list[float], systems: list[int], avoid: list[int],
            rng: torch.Generator) -> list[int]:
    """A call for each position; not the one to `avoid` (-1 for none) if the network thinks any other possible."""
    batch = pack([Sequence.of(p, wire.PASS) for p in positions])
    rows, k = torch.arange(len(positions)), torch.tensor([len(p.calls) for p in positions])
    logits = call_logits(net, batch, torch.tensor(systems))[rows, k].masked_fill(~legal(batch)[rows, k], -torch.inf)
    odds, heat, avoid = logits.softmax(-1), torch.tensor(warmth)[:, None], torch.tensor(avoid)[:, None]
    possible = odds >= POSSIBLE
    others = possible & (torch.arange(wire.N_CALLS) != avoid)
    possible = torch.where(others.any(-1, keepdim=True), others, possible)
    varied = (logits / heat.clamp(min=1)).masked_fill(~possible, -torch.inf).softmax(-1)
    best = odds.masked_fill(~possible, -1).argmax(-1)
    return torch.where(heat[:, 0] == 0, best, torch.multinomial(varied, 1, generator=rng)[:, 0]).tolist()


def auctions(net, brill: Callable[[Position], int], table: list[Deal], seed: int,
             workers: int = 8) -> tuple[list[tuple[Position, int]], int]:
    """(Brill's calls after South left his path, with their positions; deals dropped for an illegal call)."""
    rng = torch.Generator().manual_seed(seed)
    warmth = [WARMTH[i] for i in torch.randint(len(WARMTH), (len(table),), generator=rng).tolist()]
    other = torch.randint(model.N_SYS, (len(table),), generator=rng).tolist()
    systems = [SYSTEMS[0] if gib else s for gib, s in
               zip(torch.randint(2, (len(table),), generator=rng).tolist(), other)]
    calls: list[tuple[int, ...]] = [()] * len(table)
    kept: list[list[tuple[Position, int]]] = [[] for _ in table]
    astray = [False] * len(table)
    live, dropped = list(range(len(table))), 0
    with ThreadPoolExecutor(workers) as pool:
        while live:
            at = {}
            for i in live:
                d, seat = table[i], (table[i].dealer + len(calls[i])) % 4
                at[i] = Position(seat, d.dealer, d.vul, d.hands[seat], None, calls[i], (), "IMP")
            his = [i for i in live if at[i].seat != SOUTH or not astray[i]]
            ours = [i for i in live if at[i].seat == SOUTH]
            said = dict(zip(his, pool.map(lambda i: brill(at[i]), his)))
            if ours:
                # Until South leaves his path, half of its turns are made to, if there is another sensible call.
                push = torch.randint(2, (len(ours),), generator=rng).tolist()
                avoid = [said[i] if i in said and now else -1 for i, now in zip(ours, push)]
                for i, call in zip(ours, _souths(net, [at[i] for i in ours], [warmth[i] for i in ours],
                                                 [systems[i] for i in ours], avoid, rng)):
                    astray[i] |= said.get(i) != call
                    said[i] = call
            still = []
            for i in live:
                if not wire.check_auction(list(calls[i]), table[i].dealer).legal_mask()[said[i]]:
                    kept[i], dropped = [], dropped + 1
                    continue
                if at[i].seat != SOUTH and astray[i]:
                    kept[i].append((at[i], said[i]))
                calls[i] += (said[i],)
                if len(calls[i]) < LONGEST and not wire.check_auction(list(calls[i]), table[i].dealer).ended:
                    still.append(i)
            live = still
    return [case for cases in kept for case in cases], dropped


def asker(url: str) -> Callable[[Position], int]:
    seat = HttpSeat("Brill", url)

    def ask(p: Position) -> int:
        reply = seat.ask("bid", {"hand": pbn(p.hand), "seat": SEATS[p.seat], "dealer": SEATS[p.dealer],
                                 "vul": VUL_NAMES[p.vul], "ctx": "".join(map(wire.bid_token, p.calls)),
                                 "matchtype": p.matchtype, **seat.systems})
        return wire.parse_call(reply["bid"])
    return ask


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("url")
    parser.add_argument("--first", type=int, default=0, help="number of the first file; each is its own set of deals")
    parser.add_argument("--files", type=int, default=1)
    parser.add_argument("--deals", type=int, default=2000, help="in each file")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    if urlsplit(a.url).hostname not in ("127.0.0.1", "localhost"):
        parser.error("only our own copy of Brill, on this machine")
    a.out.mkdir(parents=True, exist_ok=True)
    net, brill = model.load_joint(str(MODELS / wire.BID_FILE)), asker(a.url)
    for number in range(a.first, a.first + a.files):
        path = a.out / f"{number:05d}.npz"
        if path.exists():
            continue
        start = time.monotonic()
        cases, dropped = auctions(net, brill, deals(1_000_000 + number, a.deals), number, a.workers)
        half = a.out / f"{number:05d}.part.npz"
        pack(sequences(cases)).save(half)
        half.replace(path)
        print(f"{path.name}: {len(cases)} calls, {sum(c != wire.PASS for _, c in cases)} bids, {dropped} deals dropped, "
              f"{len(cases) / (time.monotonic() - start):.0f} calls/s", flush=True)


if __name__ == "__main__":
    main()
