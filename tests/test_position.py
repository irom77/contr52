import pytest

from contr52.position import BadRequest, parse

B = dict(hand="T73.762.A54.Q985", seat="S", dealer="N", vul="NS", ctx="1S--")


def test_bid_position():
    p = parse("bid", B)
    assert (p.seat, p.dealer, p.vul, p.calls, p.matchtype) == (2, 0, (True, False), (3, 35), "IMP")


@pytest.mark.parametrize("change", [
    {"vul": "Both"}, {"vul": ""}, {"matchtype": "mp"}, {"hand": "T73_762_A54_Q985"},
    {"ctx": "1S-P"}, {"boardTimeLimitMs": "120000"}, {"somethingNew": "x"},
    {"meanings": '["5+ spades",""]'}, {"partnerMeanings": "true"},
    {"ourSystem": "gib-bbo", "theirSystem": "GIB-BBO", "theirCarding": "GIB-BBO"}])
def test_harmless_variants(change):
    assert parse("bid", {**B, **change}).seat == 2


def test_matchpoint_spellings():
    for key, v in [("matchtype", "MP"), ("tournament", "matchpoints"), ("scoring", "pairs")]:
        assert parse("bid", {**B, key: v}).matchtype == "MP"


@pytest.mark.parametrize("change,word", [
    ({"hand": ""}, "hand"), ({"hand": "T73.762.A54.Q98"}, "13"), ({"seat": "W"}, "to call"),
    ({"ctx": "2S1S"}, "legal"), ({"vul": "maybe"}, "vulnerability"), ({"deal": "N:..."}, "deal"),
    ({"ourSystem": "PRECISION"}, "PRECISION"),
    ({"theirCarding": "UDCA"}, "UDCA"), ({"theirSystem": "21GF"}, "21GF")])
def test_bad_requests(change, word):
    with pytest.raises(BadRequest, match=word):
        parse("bid", {**B, **change})


@pytest.mark.parametrize("missing", ["hand", "seat", "dealer", "ctx"])
def test_missing_parameter(missing):
    with pytest.raises(BadRequest, match=missing):
        parse("bid", {k: v for k, v in B.items() if k != missing})


def test_bid_after_auction_over():
    with pytest.raises(BadRequest, match="over"):
        parse("bid", {**B, "ctx": "1S------"})


def test_play_needs_dummy():
    play = dict(hand="AKQ82.AJ4.KT9.76", seat="N", dealer="N", vul="NS", ctx="1S--2S--4S------", played="HK")
    with pytest.raises(BadRequest, match="dummy"):
        parse("play", play)
    assert parse("play", {**play, "dummy": "T73.762.A54.Q985"}).played == (14,)


def test_card_requests_need_a_finished_auction():
    with pytest.raises(BadRequest, match="auction"):
        parse("lead", B)
