import pytest
from creole import server as wire

from contr52.data.pbn import Record
from contr52.field import shown, standings, versus

GAME, PART = tuple(wire.parse_calls("1S--4S------")), tuple(wire.parse_calls("1S--2S------"))


def record(who, board, calls, tricks, kind="imp", date="2026-12-20"):
    return Record(kind, date, board, who, "BBOGib", 0, (False, False), ((),) * 4, calls, tricks, ())


@pytest.fixture
def records():
    return [
        # 420, 420, 170: the game is worth 6 IMPs (250 points) over the partscore
        record("A", 1, GAME, 10), record("B", 1, GAME, 10), record("C", 1, PART, 10),
        # 420, -50, 140: same contract, one trick
        record("A", 2, GAME, 10), record("B", 2, GAME, 9), record("C", 2, PART, 9),
        record("A", 3, GAME, 10, kind="mp"), record("B", 3, GAME, 9, kind="mp"), record("C", 3, GAME, 10, kind="mp"),
        record("A", 1, GAME, 9, date="2026-11-01"), record("B", 1, GAME, 10, date="2026-11-01"),
    ]


def test_standings_in_imps(records):
    table = standings(records, "imp", "2026-12-01", least=1)
    assert [s.entrant for s in table] == ["A", "B", "C"]
    # B: (0 + 6) / 2 and (-10 - 5) / 2; C: -6 and (-7 + 5) / 2
    assert [s.mean for s in table[1:]] == pytest.approx([-2.25, -3.5])
    # A: board 1 (0 + 6) / 2, board 2 (10 + 7) / 2
    assert table[0].mean == pytest.approx((3 + 8.5) / 2) and table[0].boards == 2
    assert sum(s.mean for s in table) == pytest.approx(0)


def test_standings_at_matchpoints(records):
    table = {s.entrant: s.mean for s in standings(records, "mp", "2026-12-01", least=1)}
    assert table == {"A": 75, "C": 75, "B": 0}


def test_versus_splits_by_contract(records):
    v = versus(records, "A", "B", "imp", "2026-12-01")
    assert (v.boards, v.total.mean, v.same.mean, v.different.mean) == (2, 5, 5, 0)
    v = versus(records, "A", "C", "imp", "2026-12-01")
    assert (v.total.mean, v.same.mean, v.different.mean) == (6.5, 0, 6.5)


def test_people_are_not_named():
    assert shown("Creole") == "Creole" and shown("Jane Doe") == "(another entrant)"
