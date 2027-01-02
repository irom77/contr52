import random

import pytest
import torch
from creole import model, pimc
from creole import server as wire
from creole.beliefbatch import W, build
from helpers import SEATS, ask, pbn, random_hands

from contr52 import MODELS
from contr52.robots import SYSTEMS, BrillNet, CreoleRobot
from contr52.train import clone, net


def _random_cases(n, seed=1):
    """(position, a legal call) along random auctions of random deals, some of them long."""
    rng, cases = random.Random(seed), []
    while len(cases) < n:
        hands, dealer, vul = random_hands(rng), rng.randrange(4), rng.choice(["None", "NS", "EW", "All"])
        calls = []
        while not (auction := wire.check_auction(calls, dealer)).ended:
            mask = auction.legal_mask()
            legal = [c for c in range(38) if mask[c]]
            call = rng.choice(legal[:4] + [c for c in legal if c >= 35])
            p = ask(pbn(hands[(dealer + len(calls)) % 4]), "".join(map(wire.bid_token, calls)), SEATS[dealer], vul)
            cases.append((p, call))
            calls.append(call)
    return cases[:n]


@pytest.fixture(scope="module")
def creole():
    return model.load_joint(str(MODELS / wire.BID_FILE))


def _policy_at(joint, p):
    k = len(p.calls)
    calls = torch.full((W,), -1, dtype=torch.long)
    calls[:k] = torch.tensor(p.calls, dtype=torch.long)
    calls[k] = 35
    token = pimc.SYSTEMS.set(SYSTEMS)
    try:
        b = build(model.board(model.filled_owner(torch.eye(52)[list(p.hand)].sum(0).numpy(), p.seat), p.dealer,
                              *p.vul, calls, k + 1, torch.full((52,), -1, dtype=torch.long), None, p.seat))
    finally:
        pimc.SYSTEMS.reset(token)
    v = p.seat
    out = joint.policy_at(b["x"][v], b["prev_ev"][v], b["prev_rel"][v], b["sys"][v], k, False)[:38]
    return out, b["legal"][v, k, :38]


@torch.no_grad()
def test_batched_logits_equal_creoles_own(creole):
    cases = _random_cases(200)
    assert max(len(p.calls) for p, _ in cases) > 15
    batch = net.pack([net.Sequence.of(p, call) for p, call in cases])
    logits, legal = net.call_logits(creole, batch), net.legal(batch)
    for i, (p, _) in enumerate(cases):
        theirs, mask = _policy_at(creole, p)
        k = len(p.calls)
        assert torch.allclose(logits[i, k], theirs, atol=1e-4)
        assert torch.equal(legal[i, k], mask)


@torch.no_grad()
def test_another_system_changes_only_the_players_told_to_use_it(creole):
    batch = net.pack([net.Sequence.of(p, call) for p, call in _random_cases(40)])
    gib, sayc = SYSTEMS[0], model.ID["SAYC"]
    plain = net.call_logits(creole, batch)
    mixed = net.call_logits(creole, batch, torch.tensor([gib, sayc] * 20))
    assert torch.allclose(mixed[::2], plain[::2], atol=1e-5)
    assert (mixed[1::2] - plain[1::2]).abs().amax((1, 2)).min() > 0.01


def test_one_sequence_per_hand_and_auction():
    cases = _random_cases(120, seed=2)
    seqs = net.sequences(cases)
    assert len(seqs) < len(cases) / 2
    found = {(s.hand, s.vul, s.calls[:k], s.calls[k]) for s in seqs for k in s.steps}
    us = lambda p: p.vul if p.seat % 2 == 0 else p.vul[::-1]
    assert found == {(tuple(sorted(p.hand)), us(p), p.calls, call) for p, call in cases}
    assert sum(len(s.steps) for s in seqs) == len(cases)


def test_a_branching_auction_becomes_two_sequences_without_repeats():
    p = ask("AKQ82.AJ4.KT9.76", "")
    opened = wire.parse_call("1S")
    later = [ask("AKQ82.AJ4.KT9.76", ctx) for ctx in ("1S--2S--", "1S--3S--")]
    seqs = net.sequences([(p, opened)] + [(q, 35) for q in later])
    assert sorted(s.steps for s in seqs) == [(0, 4), (4,)]


def test_saved_examples_come_back(tmp_path):
    batch = net.pack(net.sequences(_random_cases(60)))
    batch.save(tmp_path / "x.npz")
    again = net.Batch.load(tmp_path / "x.npz")
    assert all(torch.equal(a, b) for a, b in zip(batch, again, strict=True))


def test_training_lowers_the_loss_and_the_file_loads(tmp_path):
    cases = _random_cases(64)
    batch = net.pack(net.sequences(cases))
    joint = model.load_joint(str(MODELS / wire.BID_FILE))
    before = clone.score(joint, batch).loss
    cards_before = joint.query.weight.clone()
    clone.train(joint, batch, steps=50, size=32, lr=1e-4, log=lambda *_: None)
    after = clone.score(joint, batch)
    assert after.loss < before / 2
    assert torch.equal(cards_before, joint.query.weight)
    out = tmp_path / "brill_net.pt"
    clone.save(joint, out)
    again = model.load_joint(str(out))
    assert clone.score(again, batch).loss == pytest.approx(after.loss, abs=1e-5)
    robot = BrillNet(out)
    assert sum(robot.bid(p).call == call for p, call in cases) == after.all[0]


def test_scores_agree_with_the_robot_itself(creole):
    cases = _random_cases(80, seed=3)
    score = clone.score(creole, net.pack(net.sequences(cases)))
    robot = CreoleRobot(quick=True)
    right = [robot.bid(p).call == call for p, call in cases]
    bids = [r for r, (_, call) in zip(right, cases) if call != 35]
    assert score.all == (sum(right), len(right)) and score.bids == (sum(bids), len(bids))
