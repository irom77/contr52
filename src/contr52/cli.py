"""The `contr52` command."""

import argparse
import sys
import time

from contr52.conformance import check
from contr52.sim.soak import soak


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
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
