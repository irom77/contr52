from concurrent.futures import ThreadPoolExecutor

import pytest
from creole import server as wire
from helpers import HANDS, ask, auctions, card_position, names, pbn

from contr52.engine import Engine, IllegalAnswer
from contr52.position import BadRequest
from contr52.robots import Bid, legal_calls, legal_cards


def test_1nt_opening_is_explained(robot):
    r = robot.bid(ask("K2.KQ7.AJ983.K64", ""))
    assert r.call == 4 and "HCP=" in r.explanation and not r.alert


def test_explanation_never_depends_on_the_hand(robot):
    a, b = robot.bid(ask("K2.KQ7.AJ983.K64", "")), robot.bid(ask("AQ3.K864.KJ2.QT5", ""))
    assert a == b and a.call == 4


def test_transfer_is_alerted(robot):
    r = robot.bid(ask("KJT73.76.A54.Q98", "1N--"))
    assert r.call == 7 and r.alert


def test_random_auctions_are_legal_and_explained(robot):
    n = 0
    for p, r in auctions(robot, range(40)):
        assert r.call in legal_calls(p)
        assert 1 <= len(r.explanation) <= 300 and "\n" not in r.explanation
        n += 1
    assert n > 300


def test_dummys_card_asked_of_declarer(robot):
    p = card_position("N", "HK")
    assert names([robot.card(p)]) <= {"H7", "H6", "H2"} == names(legal_cards(p))


def test_plays_for_partner_when_north_declares(robot):
    p = card_position("N", "HKH2H3")
    assert names([robot.card(p)]) <= {"HA", "HJ", "H4"} == names(legal_cards(p))


def test_whole_board_is_legal(robot):
    played = ""
    while len(played) < 104:
        _, turn = wire.trick_seats([wire.parse_card(played[i:i + 2]) for i in range(0, len(played), 2)], 1, 0)
        p = card_position("NENW"[turn], played)
        card = robot.card(p)
        assert card in legal_cards(p)
        played += wire.card_name(card)


def test_same_question_same_answer(robot):
    cards = [card_position("E", ""), card_position("N", "HK"), card_position("W", "HKH2"),
             card_position("N", "HKH2H3")]
    bids = [ask(HANDS["N"], ""), ask(HANDS["S"], "1S--"), ask("KJT73.76.A54.Q98", "1N--")]
    jobs = ([(robot.card, p) for p in cards] + [(robot.bid, p) for p in bids]) * 3
    alone = [f(p) for f, p in jobs]
    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(lambda j: j[0](j[1]), jobs)) == alone


def test_hidden_cards_do_not_matter(robot):
    """The robot is only ever given what the seat sees, so nothing else can reach it."""
    p = card_position("W", "HKH2")
    assert set(p.hand) | set(p.dummy) == {wire.parse_card(c) for c in names(p.hand) | names(p.dummy)}
    assert not hasattr(p, "deal") and robot.card(p) == robot.card(card_position("W", "HKH2"))


LONG = "1C----1D----1H----1S----1N----2C----2D----2H----2S----2N----3C----3D----3H----3S----3N----4C----4D"


def test_long_auction(robot, quick):
    assert len(LONG) // 2 == 49
    seat = "NESW"[49 % 4]
    p = ask(HANDS["S"], LONG)
    assert "NESW"[p.seat] == seat and robot.bid(p).call in legal_calls(p)
    ctx = LONG + "------"
    contract = wire.contract_from_calls(wire.parse_calls(ctx), 0)
    leader = "NESW"[(contract["declarer"] + 1) % 4]
    for r in (robot, quick):
        p = card_position(leader, "", ctx=ctx)
        assert r.card(p) in legal_cards(p)


def test_wrong_turn(robot):
    with pytest.raises(BadRequest, match="card"):
        robot.card(card_position("W", "HK"))


def test_quick_robot_plays_legally(quick):
    p = card_position("E", "")
    assert quick.card(p) in legal_cards(p)


def test_quick_robot_does_not_think_about_a_forced_card(quick, monkeypatch):
    monkeypatch.setattr("contr52.robots.model.joint_card", lambda *a: 1 / 0)
    p = card_position("W", "D8D4", hands={**HANDS, "W": "654.T53.2.AKT432"})
    assert names([quick.card(p)]) == {"D2"}


class Fake:
    name = "Fake"

    def __init__(self, call=None, card=None):
        self.call, self.c = call, card

    def bid(self, p):
        return Bid(self.call, "x", False)

    def card(self, p):
        return self.c


def test_illegal_choice_is_refused():
    bid = dict(hand=HANDS["S"], seat="S", dealer="N", vul="NS", ctx="1S--")
    with pytest.raises(IllegalAnswer, match="1C"):
        Engine(Fake(call=0)).answer("bid", bid)
    play = dict(hand=HANDS["W"], seat="W", dealer="N", vul="NS", ctx="1S--2S--4S------", dummy=HANDS["S"], played="HKH2")
    with pytest.raises(IllegalAnswer, match="S6"):
        Engine(Fake(card=wire.parse_card("S6"))).answer("play", play)
    assert Engine(Fake(card=wire.parse_card("H3"))).answer("play", play)["card"] == "H3"


def test_board_over_needs_no_card():
    deck = "".join(wire.card_name(c) for c in range(52))
    full = dict(hand=HANDS["S"], seat="S", dealer="N", vul="NS", ctx="1S--2S--4S------", dummy=HANDS["S"], played=deck)
    assert Engine(Fake()).answer("play", full) == {"boardOver": True}
    out = dict(hand=HANDS["S"], seat="S", dealer="N", vul="NS", ctx="--------")
    assert Engine(Fake()).answer("play", out) == {"boardOver": True}
