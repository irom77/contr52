import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from helpers import HANDS, ask, auctions, card_position

from contr52 import rusty
from contr52.robots import BrillModel, EngineUnavailable, legal_calls, legal_cards
from contr52.rusty import RustyBidder


@pytest.fixture(scope="module")
def b():
    bidder = RustyBidder()
    yield bidder
    bidder.close()


def test_transfer_is_alerted(b):
    r = b.bid(ask("KJT73.76.A54.Q98", "1N--"))
    assert r.call == 7 and r.alert and "spades" in r.explanation


def test_natural_raise_is_not_alerted(b):
    r = b.bid(ask("T73.762.A54.Q985", "1S--"))
    assert r.call == 8 and not r.alert


def test_explanation_does_not_reveal_the_hand(b):
    r = b.bid(ask("K2.KQ7.AJ983.K64", ""))
    assert r.call == 4 and "15-17" in r.explanation and "5-3" not in r.explanation


def test_random_auctions_are_legal(b):
    for p, r in auctions(b, range(15)):
        assert r.call in legal_calls(p) and "\n" not in r.explanation and len(r.explanation) <= 300


def test_parallel_requests_keep_their_own_answers():
    b = RustyBidder()
    jobs = [ask(HANDS["N"], ""), ask(HANDS["S"], "1S--"), ask("KJT73.76.A54.Q98", "1N--"), ask(HANDS["E"], "1S")]
    fresh = RustyBidder()
    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(b.bid, jobs * 5)) == [fresh.bid(p) for p in jobs] * 5
    b.close(), fresh.close()


def test_restarts_once_after_a_crash():
    b = RustyBidder()
    first = b.bid(ask(HANDS["N"], ""))
    b.process.kill()
    b.process.wait()
    assert b.bid(ask(HANDS["S"], "1S--")).call == 8 and first.call == 4
    b.close()


def test_gives_up_when_it_cannot_start(monkeypatch):
    monkeypatch.setattr(rusty, "PROGRAM", "/bin/false")
    start = time.time()
    with pytest.raises(EngineUnavailable):
        RustyBidder().bid(ask(HANDS["N"], ""))
    assert time.time() - start < 5


def test_brill_model_bids_with_rusty_and_plays_legally(b, quick):
    model = BrillModel(b, quick)
    assert model.bid(ask(HANDS["S"], "1S--")) == b.bid(ask(HANDS["S"], "1S--"))
    p = card_position("N", "HK")
    assert model.card(p) in legal_cards(p)
