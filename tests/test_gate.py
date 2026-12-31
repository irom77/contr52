import random

import pytest

from contr52.gate import confirmed, decide, llr, verdict
from contr52.sim.match import Fault, Match, Pair
from contr52.sim.table import Result

R = Result("", "", "S", 9, 0, "declare")


def played(diffs, faults=()):
    return Match([Pair(i + 1, R, R, d, 0.5) for i, d in enumerate(diffs)], [Fault(9999, w, "x") for w in faults])


def test_llr_formula():
    assert llr([1, -1, 3, 1], 0.0, 0.2) == pytest.approx(4 * 0.2 * (2 * 1 - 0.2) / (2 * 2.0))


def test_no_decision_before_400_boards():
    assert verdict([5, 6] * 199).decision == "continue"
    assert verdict([5, 6] * 200).decision == "accept"


def test_identical_robots_never_pass():
    v = verdict([0] * 10_000)
    assert (v.decision, v.reason, v.llr) == ("reject", "cap", 0.0)


def test_a_worse_robot_is_rejected():
    assert (verdict([-2, 1] * 300).decision, verdict([-2, 1] * 300).reason) == ("reject", "sprt")


def test_cap_rejects():
    undecided = ([5, -5] * 9 + [6, -4]) * 500                    # mean 0.1, midway: never decided
    assert verdict(undecided[:9_900]).decision == "continue"
    assert (verdict(undecided).decision, verdict(undecided).reason) == ("reject", "cap")


def test_decides_only_every_100_boards():
    assert not decide(played([5, 6] * 225))                      # 450 boards
    assert decide(played([5, 6] * 250)).decision == "accept"     # 500


def test_a_candidates_fault_rejects_it():
    v = decide(played([5, 6] * 10, faults=["a"]))
    assert (v.decision, v.reason) == ("reject", "fault")
    assert not decide(played([5, 6] * 10, faults=["b", "others"]))


def test_confirm_allows_no_loss():
    assert confirmed(played([1, -1] * 200), 400) is True and confirmed(played([2, -1] * 200), 400) is True
    assert confirmed(played([-1, 0] * 200), 400) is False and confirmed(played([5], faults=["a"]), 400) is False


def test_confirm_needs_the_boards():
    assert confirmed(played([0], faults=["others"] * 399), 400) is None
    assert confirmed(played([5] * 379, faults=["b"] * 21), 400) is None
    assert confirmed(played([5] * 380, faults=["b"] * 20), 400) is True
    assert confirmed(played([5] * 199), 199) is None                     # hundreds of boards, whatever was asked
    assert confirmed(played([]), 400) is None


@pytest.mark.slow
def test_error_rates():
    def accepted(mean, matches):
        count = 0
        for m in range(matches):
            rng = random.Random(f"{mean}:{m}")
            diffs = []
            while not (v := decide(played(diffs))):
                diffs += [round(rng.gauss(mean, 4.8)) for _ in range(100)]
            count += v.decision == "accept"
        return count / matches

    assert accepted(0.0, 200) <= 0.09
    assert accepted(0.4, 200) >= 0.95
