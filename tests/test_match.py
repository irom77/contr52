import json

import pytest

from contr52.sim import match
from contr52.sim.match import Pair, run_match, summary
from contr52.sim.seats import Unreachable
from contr52.sim.specs import SeatSpec
from contr52.sim.table import Result

QUICK, BRILL, OURS = SeatSpec("quick"), SeatSpec("brill"), SeatSpec("contr52")


@pytest.fixture(autouse=True, scope="module")
def committed():
    with pytest.MonkeyPatch.context() as patch:         # these tests also run on an uncommitted tree
        patch.setattr(match, "commit", lambda: "abc1234")
        yield


def play(a, b, boards, out, workers=2, **more):
    return run_match(a, b, BRILL, seed=1, boards=boards, workers=workers, matchtype="IMP", out=out, **more)


@pytest.mark.parametrize("robot", [QUICK, pytest.param(OURS, marks=pytest.mark.slow)])
def test_self_match_is_exactly_zero(tmp_path, robot):
    m = play(robot, robot, range(1, 5), tmp_path / "m.jsonl")
    assert len(m.pairs) == 4 and not m.faults
    assert all(p.imps == 0 and p.mp == 0.5 and p.a == p.b for p in m.pairs)


@pytest.fixture(scope="module")
def forward(tmp_path_factory):
    out = tmp_path_factory.mktemp("m") / "m.jsonl"
    return play(QUICK, BRILL, range(1, 7), out), out


def test_swapping_a_and_b_flips_the_sign(forward, tmp_path):
    back = play(BRILL, QUICK, range(1, 7), tmp_path / "m.jsonl")
    assert [p.imps for p in back.pairs] == [-p.imps for p in forward[0].pairs]
    assert any(p.imps for p in back.pairs)


def test_worker_count_does_not_change_results(forward, tmp_path):
    assert play(QUICK, BRILL, range(1, 7), tmp_path / "m.jsonl", workers=1).pairs == forward[0].pairs


def test_a_stopped_match_resumes(forward, tmp_path, monkeypatch):
    out = tmp_path / "m.jsonl"
    lines = forward[1].read_text().splitlines()
    out.write_text("\n".join(lines[:4]) + "\n" + lines[4][:20])       # header, 3 boards, a torn line
    asked = []
    real = match._jobs
    monkeypatch.setattr(match, "_jobs", lambda *a: [asked.append(j[-2]) or j for j in real(*a)])
    assert play(QUICK, BRILL, range(1, 7), out).pairs == forward[0].pairs
    assert asked == [4, 5, 6]


def test_another_match_does_not_resume_this_file(forward, tmp_path):
    out = tmp_path / "m.jsonl"
    out.write_text(forward[1].read_text())
    with pytest.raises(ValueError, match="another match"):
        play(BRILL, QUICK, range(1, 7), out)


def test_a_new_version_at_the_same_address_does_not_resume_this_file(tmp_path, monkeypatch):
    v = {"engine": "X", "version": "1", "build": "one"}
    monkeypatch.setattr(match, "running", lambda spec: v if spec.kind == "http" else {})
    x, out = SeatSpec("http", "x", "http://x"), tmp_path / "m.jsonl"
    assert play(x, QUICK, range(0), out).pairs == []
    assert play(x, QUICK, range(0), out).pairs == []                    # the same version continues
    v["build"] = "two"
    with pytest.raises(ValueError, match="another version"):
        play(x, QUICK, range(0), out)


@pytest.mark.parametrize("version", ["abc1234-dirty", "unknown"])
def test_uncommitted_code_does_not_resume(tmp_path, monkeypatch, version):
    monkeypatch.setattr(match, "commit", lambda: version)
    play(QUICK, QUICK, range(0), tmp_path / "m.jsonl")
    with pytest.raises(ValueError, match="uncommitted"):
        play(QUICK, QUICK, range(0), tmp_path / "m.jsonl")


def test_running_tells_versions_and_weights_apart(tmp_path, monkeypatch):
    from contr52.sim import specs
    monkeypatch.setattr(specs, "HttpSeat", lambda name, url: type("S", (), {"about": {
        "engine": "X", "version": "1", "build": "one", "preferred": 7}}))
    assert specs.running(SeatSpec("http", "x", "http://x")) == {"engine": "X", "version": "1", "build": "one"}
    ours = specs.running(OURS)
    assert len(ours) == 2 and all(len(h) == 64 for h in ours.values()) and specs.running(BRILL) == ours


def test_an_unreachable_robot_stops_the_match_and_its_boards_are_replayed(forward, tmp_path, monkeypatch):
    lines = forward[1].read_text().splitlines()
    out = tmp_path / "m.jsonl"
    out.write_text("\n".join(lines[:3]) + "\n")

    class Pool:
        def __init__(self, workers): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def imap(self, f, jobs):
            yield match._read(lines[3])
            raise Unreachable("gone")

    with monkeypatch.context() as patch:
        patch.setattr(match.multiprocessing, "get_context", lambda kind: type("C", (), {"Pool": Pool}))
        with pytest.raises(Unreachable):
            play(QUICK, BRILL, range(1, 7), out)
    assert out.read_text().splitlines() == lines[:4]
    assert play(QUICK, BRILL, range(1, 7), out).pairs == forward[0].pairs


def test_a_fault_is_reported_not_scored(tmp_path):
    m = play(SeatSpec("faulty"), QUICK, range(1, 4), tmp_path / "m.jsonl")
    assert m.pairs == [] and [(f.board, f.who) for f in m.faults] == [(1, "a"), (2, "a"), (3, "a")]
    assert summary(m).faults == 3
    again = play(SeatSpec("faulty"), QUICK, range(1, 4), tmp_path / "m.jsonl")
    assert again.faults == m.faults


def test_stops_when_told(tmp_path):
    m = play(QUICK, QUICK, range(1, 100), tmp_path / "m.jsonl", stop=lambda m: len(m.pairs) == 3)
    assert [p.board for p in m.pairs] == [1, 2, 3]


def test_summary():
    r = Result("", "", "S", 9, 0, "declare")
    d = Result("", "", "E", 9, 0, "defend")
    pairs = [Pair(1, r, r, 0, 0.5), Pair(2, d, r, 2, 1.0), Pair(3, d, d, 4, 1.0)]
    s = summary(match.Match(pairs, []))
    assert (s.n, s.mean, s.mp_percent) == (3, 2.0, pytest.approx(83.333, abs=0.01))
    assert s.ci95 == pytest.approx(1.96 * 2 / 3 ** 0.5)
    assert s.by_role == {"declare": (1, 0.0), "defend": (2, 3.0)}      # South's role at table a


def test_file_starts_with_what_was_played(forward):
    head = json.loads(forward[1].read_text().splitlines()[0])
    assert head["seed"] == 1 and head["a"]["kind"] == "quick" and head["commit"]


def test_others_are_asked_once_per_pair_but_south_twice(monkeypatch):
    asked = {"south": 0, "others": 0}

    class Counting:
        def __init__(self, seat, who):
            self.seat, self.name, self.systems, self.who = seat, seat.name, seat.systems, who

        def ask(self, endpoint, params):
            asked[self.who] += 1
            return self.seat.ask(endpoint, params)

    quick = match.build(QUICK)
    monkeypatch.setattr(match, "build", lambda spec: Counting(quick, "others" if spec == BRILL else "south"))
    pair = match._play((QUICK, QUICK, BRILL, 1, 1, "IMP"))
    south = len(pair.a.calls) // 2 + len(pair.a.played) // 2
    assert pair.a == pair.b and asked["south"] % 2 == 0 and asked["south"] + asked["others"] < 2 * south
    assert asked["others"] + asked["south"] // 2 in (south, south + 1)       # + the board-over message
