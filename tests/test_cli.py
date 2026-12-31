import pytest

from contr52 import cli
from contr52.sim import specs


@pytest.fixture(autouse=True)
def here(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "RUNS", tmp_path)
    return tmp_path


def test_named_robots():
    assert specs.named("contr52") == specs.SeatSpec("contr52")
    assert specs.named("ben") == specs.SeatSpec("http", "ben", "http://127.0.0.1:8085")
    assert specs.named("bencb") == specs.SeatSpec("http", "bencb", "http://127.0.0.1:8087")
    assert specs.named("lia=http://x:1") == specs.SeatSpec("http", "lia", "http://x:1")
    with pytest.raises(ValueError, match="nobody"):
        specs.named("nobody")


def test_match_prints_a_summary_and_keeps_the_boards(here, capsys):
    assert cli.main("match quick quick --boards 4 --workers 1 --seed 3".split()) == 0
    out = capsys.readouterr().out
    assert "quick v quick" in out and "+0.00" in out and "4 boards" in out and "0 faults" in out
    assert len((here / "quick-v-quick-beside-brill-IMP-3.jsonl").read_text().splitlines()) == 5


def test_gate_exit_codes(monkeypatch, capsys):
    from test_gate import played
    for diffs, faults, code in [([5, 6] * 200, (), 0), ([-5, -6] * 200, (), 1), ([1], ["b"], 2)]:
        monkeypatch.setattr(cli, "run_match", lambda *a, **k: played(diffs, faults))
        assert cli.main(["gate", "quick", "brill"]) == code


def test_confirm_uses_real_robots_beside_us(monkeypatch, capsys):
    from test_gate import played
    seen = {}

    def fake(a, b, others, **k):
        seen.update(k, a=a.kind, b=b.kind, others=others.name)
        return played([1, -1])

    monkeypatch.setattr(cli, "run_match", fake)
    assert cli.main("confirm quick brill --against ben --boards 40".split()) == 0
    assert (seen["a"], seen["b"], seen["others"], len(seen["boards"])) == ("quick", "brill", "ben", 40)
