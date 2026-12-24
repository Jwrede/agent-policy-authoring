"""apa: traffic | measure | report | check | example"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="apa", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("traffic", help="replay the recorded agent runs against fresh CAP services and derive the Cedar requests")
    t.add_argument("--out", default=None)
    t.add_argument("--workers", type=int, default=6)
    m = sub.add_parser("measure", help="generate (or replay) the policies and run gate and traffic check on each")
    m.add_argument("--mode", choices=("replay", "record"), default="replay")
    m.add_argument("--n", type=int, default=30)
    m.add_argument("--models", default="haiku,sonnet")
    m.add_argument("--effort", default=None)
    m.add_argument("--out", default=None)
    m.add_argument("--workers", type=int, default=6)
    sub.add_parser("report", help="print the README result tables from results/")
    c = sub.add_parser("check", help="run the deployment gate and the traffic check on a policy file")
    c.add_argument("policy", type=Path)
    sub.add_parser("example", help="one recorded agent run through the Cedar enforcement point against a fresh CAP service")
    a = p.parse_args(argv)

    if a.cmd == "traffic":
        from .traffic import build
        s = build(a.workers, a.out)
        print(json.dumps({k: v for k, v in s.items() if k != "disagree"}, indent=1))
        if s["disagree"]:
            print("disagreements with OPA:\n" + "\n".join(s["disagree"]), file=sys.stderr)
            sys.exit(1)
    elif a.cmd == "measure":
        from .measure import measure
        measure(a.n, a.models.split(","), a.mode, a.out, a.effort, a.workers)
    elif a.cmd == "report":
        from .report import report
        print(report())
    elif a.cmd == "check":
        from .gate import Traffic, check
        r = check(a.policy.read_text(), Traffic())
        print(json.dumps(r, indent=1))
        sys.exit(0 if r["gate_full"] else 1)
    elif a.cmd == "example":
        from .example import example
        example()


if __name__ == "__main__":
    main()
