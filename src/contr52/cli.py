"""The `contr52` command."""

import argparse
import sys
import time

from contr52 import ROOT
from contr52.agree import measure
from contr52.conformance import check
from contr52.data.pbn import Reader
from contr52.field import report
from contr52.gate import MAX_BOARDS, MIN_CONFIRM, confirmed, decide
from contr52.sim.match import run_match, summary
from contr52.sim.seats import Unreachable
from contr52.sim.soak import soak
from contr52.sim.specs import SeatSpec, named

RUNS = ROOT / "runs"


def _check(args) -> int:
    rows = check(args.url)
    for what, passed, detail in rows:
        print(f"{'pass' if passed else 'FAIL'}  {what}" + (f"  [{detail[:160]}]" if detail and not passed else ""))
    failed = sum(not passed for _, passed, _ in rows)
    print(f"{len(rows) - failed} of {len(rows)} rows pass")
    return int(failed > 0)


def _soak(args) -> int:
    start = time.time()
    r = soak(range(1, args.boards + 1), args.workers)
    ms = sorted(r.ms)
    print(f"{r.boards} boards, {int(r.fault is not None)} faults, {len(ms)} South requests, {time.time() - start:.0f} s")
    print("ms per request: " + ", ".join(f"{name} {ms[int(q * (len(ms) - 1))]:.0f}"
                                         for name, q in [("median", .5), ("99%", .99), ("slowest", 1)]))
    if r.fault:
        print(r.fault)
    return int(r.fault is not None)


def _play(args, others: SeatSpec, boards: int, **more):
    a, b = named(args.a), named(args.b)
    label = [n.partition("=")[0] for n in (args.a, args.b)]
    out = RUNS / f"{label[0]}-v-{label[1]}-beside-{others.name or others.kind}-{args.matchtype}-{args.seed}.jsonl"
    m = run_match(a, b, others, seed=args.seed, boards=range(1, boards + 1), workers=args.workers,
                  matchtype=args.matchtype, out=out, **more)
    s = summary(m)
    print(f"{label[0]} v {label[1]}, South beside {others.name or others.kind}, {args.matchtype}: "
          f"{s.mean:+.2f} ± {s.ci95:.2f} IMPs a board, {s.mp_percent:.1f}% matchpoints, {s.n} boards, {s.faults} faults")
    for role, (n, mean) in s.by_role.items():
        print(f"  {role:8} {mean:+.2f}  ({n} boards)")
    for fault in m.faults[:5]:
        print(f"  fault on board {fault.board} by {fault.who}: {fault.text[:300]}")
    return m


def _match(args) -> int:
    _play(args, SeatSpec("brill"), args.boards)
    return 0


def _gate(args) -> int:
    v = decide(_play(args, SeatSpec("brill"), MAX_BOARDS, stop=lambda m: decide(m) is not None))
    if v is None:
        print("no verdict: too many boards were lost to faults of the other robots")
        return 2
    print(f"{v.decision} ({v.reason}) after {v.n} boards: {v.mean:+.2f} ± {v.ci95:.2f}, llr {v.llr:.2f}")
    return int(v.decision != "accept")


def _confirm(args) -> int:
    passed = confirmed(_play(args, named(args.against), args.boards), args.boards)
    if passed is None:
        print(f"no verdict: it takes at least {MIN_CONFIRM} scored boards, and 95% of those asked for")
        return 2
    print("confirmed" if passed else "not confirmed")
    return int(not passed)


def _field(args) -> int:
    reader = Reader(args.archive)
    print(report(list(reader), args.entrant, args.since), end="")
    if reader.skipped:
        print(f"skipped records: {dict(reader.skipped)}", file=sys.stderr)
    return 0


def _agree(args) -> int:
    print(f"{args.robot} and Brill: "
          f"{measure(args.robot, args.archive, args.since, args.until, args.sample, args.workers)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="contr52")
    commands = parser.add_subparsers(required=True)
    p = commands.add_parser("check", help="run the Seat Robot API checklist against a server")
    p.add_argument("url")
    p.set_defaults(run=_check)
    p = commands.add_parser("soak", help="play many boards and stop at the first fault")
    p.add_argument("--boards", type=int, default=1000)
    p.add_argument("--workers", type=int, default=4)
    p.set_defaults(run=_soak)
    p = commands.add_parser("field", help="how an entrant did in the dailies, from Brill's archive")
    p.add_argument("archive")
    p.add_argument("--entrant", default="Contr52")
    p.add_argument("--since", default="2026-12-01")
    p.set_defaults(run=_field)
    p = commands.add_parser("agree", help="how often a robot makes the real Brill's call")
    p.add_argument("robot")
    p.add_argument("archive")
    p.add_argument("--since", default="2026-12-18", help="from this day on, nothing is trained or tuned")
    p.add_argument("--until", default="9999")
    p.add_argument("--sample", type=int, default=1500)
    p.add_argument("--workers", type=int, default=4)
    p.set_defaults(run=_agree)
    for name, run, first, second, text in [
            ("match", _match, "a", "b", "two robots play South on the same deals"),
            ("gate", _gate, "candidate", "champion", "play until it is clear whether the candidate is better"),
            ("confirm", _confirm, "candidate", "champion", "the same against a real robot; no loss allowed")]:
        p = commands.add_parser(name, help=text)
        p.add_argument("a", metavar=first)
        p.add_argument("b", metavar=second)
        p.add_argument("--workers", type=int, default=4)
        p.add_argument("--seed", type=int, default=1)
        p.add_argument("--matchtype", choices=["IMP", "MP"], default="IMP")
        if name != "gate":
            p.add_argument("--boards", type=int, default=400)
        if name == "confirm":
            p.add_argument("--against", required=True)
        p.set_defaults(run=run)
    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except Unreachable as exc:
        print(f"stopped: {exc}\nThe boards played so far are kept: repeat the command to go on.")
        return 2


if __name__ == "__main__":
    sys.exit(main())
