from creole import server as wire
from helpers import HANDS, ask

from contr52.agree import agreement

PASS = wire.parse_call("--")
CASES = [(ask(HANDS["N"], ""), wire.parse_call("1S")),                  # alone
         (ask(HANDS["E"], "1S"), PASS),                                 # contested: opponents have bid
         (ask(HANDS["S"], "1S--"), wire.parse_call("2S")),              # alone: only partner has bid
         (ask(HANDS["S"], "1S2H"), wire.parse_call("2S"))]              # contested


def test_a_copy_of_the_answers_agrees_fully():
    answers = dict(CASES)
    a = agreement(answers.__getitem__, CASES)
    assert (a.all, a.bids, a.alone, a.contested) == ((4, 4), (3, 3), (2, 2), (2, 2))


def test_passes_are_left_out_of_bids():
    a = agreement(lambda p: PASS, CASES)
    assert a.all == (1, 4) and a.bids == (0, 3) and a.alone == (0, 2) and a.contested == (1, 2)
    assert "0.0% of 3" in str(a)


def test_parts_add_up():
    a, b = agreement(lambda p: PASS, CASES[:2]), agreement(lambda p: PASS, CASES[2:])
    assert a + b == agreement(lambda p: PASS, CASES)
