from dataclasses import replace

import torch
from creole import model
from creole import server as wire

from contr52 import MODELS
from contr52.position import Position
from contr52.robots import SYSTEMS
from contr52.sim.table import SOUTH
from contr52.train import collect


def _brill(p):
    """Opens or raises by points, so that auctions end; never looks at anything but its position."""
    points = sum(max(4 - c % 13, 0) for c in p.hand)
    last = max((c for c in p.calls if c < 35), default=-1)
    return last + 1 if points > 10 and last < 15 else 35


def _run(deals, brill=_brill, seed=5):
    return collect.auctions(model.load_joint(str(MODELS / wire.BID_FILE)), brill, deals, seed)


def test_only_brills_answers_after_south_left_his_path_are_kept():
    deals = collect.deals(seed=3, n=60)
    cases, dropped = _run(deals)
    souths = {d.hands[seat]: d.hands[SOUTH] for d in deals for seat in (0, 1, 3)}
    assert dropped == 0 and len(cases) > 100
    for p, call in cases:
        assert p.seat != SOUTH and call == _brill(p)
        assert not wire.check_auction(list(p.calls), p.dealer).ended
        left = [c != _brill(replace(p, seat=SOUTH, hand=souths[p.hand], calls=p.calls[:i]))
                for i, c in enumerate(p.calls) if (p.dealer + i) % 4 == SOUTH]
        assert any(left)
    after = [len(p.calls) for p, _ in cases]
    assert max(after) >= 8 and min(after) <= 3


def test_nothing_is_kept_while_south_bids_as_brill_does(monkeypatch):
    monkeypatch.setattr(collect, "_souths", lambda net, positions, *_: [_brill(p) for p in positions])
    assert _run(collect.deals(seed=3, n=12)) == ([], 0)


def test_souths_calls_vary_and_repeat_with_the_seed():
    deals = collect.deals(seed=4, n=24)
    assert _run(deals)[0] == _run(deals)[0]
    assert _run(deals)[0] != _run(deals, seed=6)[0]


def test_an_illegal_answer_drops_the_deal():
    deals = collect.deals(seed=3, n=6)
    bad = deals[0].hands[0]
    assert deals[0].dealer == 0
    cases, dropped = _run(deals, lambda p: 36 if p.hand == bad and not p.calls else _brill(p))
    assert dropped == 1 and all(p.hand not in deals[0].hands for p, _ in cases)


def test_half_the_deals_give_south_the_strongest_hand():
    points = lambda h: sum(max(4 - c % 13, 0) for c in h)
    deals = collect.deals(seed=1, n=400)
    best = [points(d.hands[SOUTH]) == max(map(points, d.hands)) for d in deals]
    assert all(best[1::2]) and not all(best[::2])
    assert sorted(c for h in deals[1].hands for c in h) == list(range(52))
    assert deals != collect.deals(seed=2, n=400)
    assert torch.equal(torch.tensor([d.dealer for d in deals]).bincount(), torch.tensor([100] * 4))


def test_south_avoids_a_call_when_another_is_possible():
    net = model.load_joint(str(MODELS / wire.BID_FILE))
    positions = [Position(d.dealer, d.dealer, d.vul, d.hands[d.dealer], None, (), (), "IMP")
                 for d in collect.deals(seed=8, n=60)]
    ask = lambda avoid, heat: collect._souths(net, positions, [heat] * 60, [SYSTEMS[0]] * 60, avoid,
                                              torch.Generator().manual_seed(0))
    best = ask([-1] * 60, 0.0)
    for heat in (0.0, 2.0):
        other = ask(best, heat)
        assert sum(a != b for a, b in zip(best, other)) > 20
    assert ask(best, 0.0) == ask(best, 0.0)
