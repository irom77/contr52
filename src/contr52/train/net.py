"""Creole's joint network over whole auctions at once: the same numbers as `policy_at`, many hands together.

During the auction only 64 of the network's 1,272 inputs can be other than zero: the player's cards,
vulnerability, dealer, whose turn it is, and whether that is the player. So only those are built.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import numpy as np
import torch
import torch.nn.functional as F
from creole.beliefbatch import START, W, call_legal
from creole.model import CTX, OWN, JointNet

from contr52.position import Position
from contr52.robots import SYSTEMS

INPUTS = [*range(OWN, OWN + 52), *range(CTX, CTX + 6), *range(CTX + 7, CTX + 12)]
LONGEST = W - 1         # from here on Creole passes without asking the network


@dataclass(frozen=True)
class Sequence:
    """One player's hand and the auction up to the last call to learn. Seats are counted from the player."""

    hand: tuple[int, ...]
    dealer: int
    vul: tuple[bool, bool]      # ours, theirs
    calls: tuple[int, ...]
    steps: tuple[int, ...]      # which of the calls to learn: always the player's own

    @classmethod
    def of(cls, p: Position, call: int) -> "Sequence":
        vul = p.vul if p.seat % 2 == 0 else p.vul[::-1]
        return cls(tuple(sorted(p.hand)), (p.dealer - p.seat) % 4, vul, (*p.calls, call), (len(p.calls),))


def sequences(cases: Iterable[tuple[Position, int]]) -> list[Sequence]:
    """The cases, with the successive calls of one player in one auction joined. Each case is learnt once."""
    found: dict[tuple, list[Sequence]] = {}
    for p, call in cases:
        if len(p.calls) >= LONGEST:
            continue
        new = Sequence.of(p, call)
        same_hand = found.setdefault((new.hand, new.dealer, new.vul), [])
        for i, old in enumerate(same_hand):
            if new.calls[:len(old.calls)] == old.calls:
                same_hand[i] = Sequence(new.hand, new.dealer, new.vul, new.calls, old.steps + new.steps)
                break
        else:
            same_hand.append(new)
    return [s for group in found.values() for s in group]


class Batch(NamedTuple):
    hand: torch.Tensor          # (N, 13) cards
    dealer: torch.Tensor        # (N,)
    vul: torch.Tensor           # (N, 2)
    calls: torch.Tensor         # (N, W), -1 after the end
    learn: torch.Tensor         # (N, W)

    def __getitem__(self, rows) -> "Batch":
        if isinstance(rows, int):
            return tuple.__getitem__(self, rows)
        return Batch(*(t[rows] for t in self))

    def to(self, device) -> "Batch":
        return Batch(*(t.to(device) for t in self))

    def save(self, path: Path) -> None:
        np.savez_compressed(path, **{k: t.numpy() for k, t in self._asdict().items()})

    @classmethod
    def load(cls, path: Path) -> "Batch":
        with np.load(path) as z:
            return cls(*(torch.from_numpy(z[k]) for k in cls._fields))


def join(batches: Iterable[Batch]) -> Batch:
    return Batch(*map(torch.cat, zip(*batches)))


def pack(seqs: list[Sequence]) -> Batch:
    n = len(seqs)
    calls, learn = np.full((n, W), -1, np.int8), np.zeros((n, W), bool)
    for i, s in enumerate(seqs):
        calls[i, :len(s.calls)] = s.calls
        learn[i, list(s.steps)] = True
    return Batch(torch.tensor([s.hand for s in seqs], dtype=torch.uint8).view(n, 13),
                 torch.tensor([s.dealer for s in seqs], dtype=torch.uint8),
                 torch.tensor([s.vul for s in seqs], dtype=torch.bool).view(n, 2),
                 torch.from_numpy(calls), torch.from_numpy(learn))


def _steps(batch: Batch) -> int:
    return int((batch.calls >= 0).sum(1).max())


def legal(batch: Batch) -> torch.Tensor:
    """(N, T, 38): the legal calls at each step."""
    calls = batch.calls.long()
    every = torch.full_like(batch.dealer, W, dtype=torch.long)
    return call_legal(calls, every, batch.dealer.long())[:, :_steps(batch)]


def call_logits(net: JointNet, batch: Batch, ours: torch.Tensor | None = None) -> torch.Tensor:
    """(N, T, 38): before the legal calls are singled out. Step k sees the first k calls only.

    `ours` (N,) is the system each player's side bids, when it is not GIB-BBO."""
    t, device = _steps(batch), batch.hand.device
    k = torch.arange(t, device=device)
    dealer, calls = batch.dealer.long(), batch.calls[:, :t].long()
    hand = F.one_hot(batch.hand.long(), 52).sum(1)
    turn = (dealer[:, None] + k) % 4
    fixed = torch.cat([hand, batch.vul.long(), F.one_hot(dealer, 4)], -1)
    x = torch.cat([fixed[:, None].expand(-1, t, -1), F.one_hot(turn, 4), (turn == 0)[..., None]], -1)
    before = F.pad(calls[:, :-1].clamp(min=0), (1, 0), value=START)
    who = F.pad(turn[:, :-1], (1, 0), value=4)
    us = net.sys_us.weight[SYSTEMS[0]] if ours is None else net.sys_us(ours)[:, None]
    z = (F.linear(x.to(net.inp.weight.dtype), net.inp.weight[:, INPUTS], net.inp.bias) + net.tok(before)
         + net.who(who) + net.pos(k)
         + us + net.sys_them.weight[SYSTEMS[1]])
    for block in net.core:
        z = block(z)
    return net.call(net.ln(z))
