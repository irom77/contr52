"""Teach a copy of Creole's network to bid like Brill, from his published deals.

    python -m contr52.train.clone pack data/dailies.zip --until 2026-12-03 --out data/days.npz
    python -m contr52.train.clone train --data data/days.npz --check data/check.npz --steps 2000 --out runs/brill_net.pt
    python -m contr52.train.clone score runs/brill_net.pt --data data/check.npz
"""

import argparse
import math
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from itertools import islice
from multiprocessing import get_context
from pathlib import Path

import torch
import torch.nn.functional as F
from creole import model
from creole import server as wire
from creole.bridge.calls import PASS

from contr52 import MODELS
from contr52.data.pbn import Reader, brill_calls
from contr52.train.net import Batch, call_logits, join, legal, pack, sequences


@dataclass(frozen=True)
class Score:
    loss: float
    all: tuple[int, int]        # right, out of
    bids: tuple[int, int]       # where Brill did not pass

    def __str__(self) -> str:
        return (f"loss {self.loss:.4f}, all {100 * self.all[0] / max(self.all[1], 1):.2f}% of {self.all[1]}, "
                f"bids {100 * self.bids[0] / max(self.bids[1], 1):.2f}% of {self.bids[1]}")


def _learnt(net, batch: Batch) -> tuple[torch.Tensor, torch.Tensor]:
    """(logits with illegal calls ruled out, Brill's calls), at the steps to learn."""
    logits = call_logits(net, batch)
    at = batch.learn[:, :logits.shape[1]]
    return logits[at].float().masked_fill(~legal(batch)[at], -torch.inf), batch.calls[:, :logits.shape[1]][at].long()


@torch.no_grad()
def score(net, data: Batch, size: int = 512) -> Score:
    device = net.inp.weight.device
    order = (data.calls >= 0).sum(1).argsort()          # similar lengths together: less padding
    loss, right, n, right_bids, bids = 0.0, 0, 0, 0, 0
    for rows in order.split(size):
        logits, calls = _learnt(net, data[rows].to(device))
        ok, bid = logits.argmax(-1) == calls, calls != PASS
        loss += F.cross_entropy(logits, calls, reduction="sum").item()
        right, n = right + int(ok.sum()), n + len(calls)
        right_bids, bids = right_bids + int((ok & bid).sum()), bids + int(bid.sum())
    return Score(loss / max(n, 1), (right, n), (right_bids, bids))


def _shuffled(data: Batch, size: int, seed: int) -> Iterator[Batch]:
    """Endless random batches, each of sequences of similar length."""
    rng = torch.Generator().manual_seed(seed)
    length = (data.calls >= 0).sum(1)
    while True:
        for pool in torch.randperm(len(length), generator=rng).split(size * 64):
            groups = pool[length[pool].argsort(stable=True)].split(size)
            for i in torch.randperm(len(groups), generator=rng).tolist():
                yield data[groups[i]]


def train(net, data: Batch, *, steps: int, size: int = 256, lr: float = 1e-4, seed: int = 0, every: int = 200,
          check: Batch | None = None, log: Callable[[str], None] = print,
          keep: Callable[[Score], None] | None = None) -> None:
    """Lower the cross-entropy of Brill's calls. Only what the bidding uses changes; the card play stays as it was."""
    device = net.inp.weight.device
    bidding = [p for name, p in net.named_parameters() if not name.startswith(("card_", "query", "key"))]
    warm = max(1, min(200, steps // 10))
    optimizer = torch.optim.AdamW(bidding, lr=lr, weight_decay=0.01, betas=(0.9, 0.98))
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda i: min((i + 1) / warm, 0.02 + 0.49 * (1 + math.cos(math.pi * i / steps))))
    start, running = time.monotonic(), 0.0
    for step, batch in enumerate(islice(_shuffled(data, size, seed), steps), 1):
        with torch.autocast(device.type, dtype=torch.bfloat16, enabled=device.type == "cuda"):
            logits, calls = _learnt(net, batch.to(device))
        loss = F.cross_entropy(logits, calls)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(bidding, 1.0)
        optimizer.step()
        schedule.step()
        running += loss.item()
        if step % every == 0 or step == steps:
            done = (step - 1) % every + 1
            line = f"step {step}: loss {running / done:.4f}, {step * size / (time.monotonic() - start):.0f} hands/s"
            running = 0.0
            if check is not None:
                now = score(net, check)
                line += f" | check: {now}"
                if keep:
                    keep(now)
            log(line)


def save(net, path: Path) -> None:
    """In Creole's own format, so that `load_joint` reads it."""
    args = torch.load(MODELS / wire.BID_FILE, map_location="cpu", weights_only=True)["args"]
    half = Path(f"{path}.part")
    torch.save({"net": {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}, "args": args}, half)
    half.replace(path)


def _packed(records) -> Batch:
    return pack(sequences(brill_calls(records)))


def _pack(a) -> None:
    records = (r for r in Reader(a.archive, a.member) if a.member or a.since <= r.date <= a.until)
    records = islice(records, a.skip, a.skip + a.deals if a.deals else None)
    if not a.member:
        batch = _packed(records)        # the same deal comes back in every entrant's file
    else:
        with ProcessPoolExecutor(a.workers, get_context("spawn")) as pool:
            chunks = iter(lambda: list(islice(records, 5000)), [])
            waiting, parts = [], []
            for chunk in chunks:
                waiting.append(pool.submit(_packed, chunk))
                if len(waiting) > 2 * a.workers:
                    parts.append(waiting.pop(0).result())
            batch = join(parts + [w.result() for w in waiting])
    batch.save(a.out)
    print(f"{len(batch.hand)} hands, {int(batch.learn.sum())} calls, "
          f"{int((batch.learn & (batch.calls != PASS)).sum())} of them bids")


def _train(a) -> None:
    torch.manual_seed(a.seed)
    net = model.load_joint(str(a.start)).to(a.device)
    data, check = join(Batch.load(p) for p in a.data), Batch.load(a.check)
    print(f"{len(data.hand)} hands to learn from; before: {score(net, check)}", flush=True)
    best = math.inf

    def keep(now: Score) -> None:
        nonlocal best
        if now.loss < best:
            best = now.loss
            save(net, a.out)

    train(net, data, steps=a.steps, size=a.size, lr=a.lr, seed=a.seed, every=a.every, check=check,
          log=lambda s: print(s, flush=True), keep=keep)
    print(f"kept the one with the lowest loss on the check days, {best:.4f}: {a.out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="what", required=True)
    p = sub.add_parser("pack")
    p.add_argument("archive", type=Path)
    p.add_argument("--member")
    p.add_argument("--since", default="")
    p.add_argument("--until", default="9999")
    p.add_argument("--skip", type=int, default=0)
    p.add_argument("--deals", type=int)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("train")
    p.add_argument("--data", type=Path, nargs="+", required=True)
    p.add_argument("--check", type=Path, required=True)
    p.add_argument("--start", type=Path, default=MODELS / wire.BID_FILE)
    p.add_argument("--steps", type=int, required=True)
    p.add_argument("--size", type=int, default=256)
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--every", type=int, default=200)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("score")
    p.add_argument("net", type=Path)
    p.add_argument("--data", type=Path, required=True)
    a = parser.parse_args()
    if a.what == "score":
        print(score(model.load_joint(str(a.net)), Batch.load(a.data)))
    else:
        {"pack": _pack, "train": _train}[a.what](a)


if __name__ == "__main__":
    main()
