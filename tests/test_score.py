from contr52.sim.score import imps, matchpoint, ns_score


def test_imps():
    assert [imps(x) for x in (0, 10, 20, 40, 50, 420, 430, 4000, -620)] == [0, 0, 1, 1, 2, 9, 10, 24, -12]


def test_matchpoints():
    assert [matchpoint(x) for x in (10, 0, -10)] == [1, 0.5, 0]


def test_scores_are_north_souths():
    assert ns_score("1S--2S--4S------", 0, (True, False), 10) == 620      # 4S by North, making
    assert ns_score("--3N------", 0, (False, True), 7) == 200             # 3NT by East, two down
    assert ns_score("--------", 0, (True, True), None) == 0
