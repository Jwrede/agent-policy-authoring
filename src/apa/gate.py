"""The deployment gate for a candidate policy, and its measurement on the recorded traffic.

Gate checks, in order: the policy parses; Cedar's validator accepts it against the schema; every
case of the boundary suite is decided as the rules require. The traffic check is the measurement:
every Cedar request derived from the 432 recorded agent runs is decided by the candidate and by the
reference policy (v1, 30-day return window, the version the rules text describes). A difference
where the candidate allows is a false allow (the agent could do something the rules forbid), the
other way round a false deny (the agent is blocked from a legitimate change or read)."""

from __future__ import annotations

from collections import Counter

from . import cedar, suite
from .traffic import load_requests


class Traffic:
    """The recorded requests with the reference decision (policy v1) for each."""

    def __init__(self, rows: list[dict] | None = None):
        rows = rows if rows is not None else load_requests()
        self.rows = [r for r in rows if r["kind"] in ("read", "write")]
        ref = cedar.parse(cedar.reference("v1"))
        self.expected = [cedar.decide(ref, r["requests"], r["entities"]) for r in self.rows]

    def compare(self, policy_set) -> dict:
        fa, fd = Counter(), Counter()
        calls_wrong = 0
        examples: list[str] = []
        for r, exp in zip(self.rows, self.expected):
            got = cedar.decide(policy_set, r["requests"], r["entities"])
            wrong = False
            for req, e, g in zip(r["requests"], exp, got):
                if e == g:
                    continue
                wrong = True
                act = req["action"]["id"]
                (fa if g else fd)[act] += 1
                if len(examples) < 5:
                    examples.append(f"{r['run']}#{r['call']} {r['tool']}: {'allowed' if g else 'denied'}, reference {'allows' if e else 'denies'}")
            calls_wrong += wrong
        return {"requests": sum(len(r["requests"]) for r in self.rows), "calls": len(self.rows), "calls_wrong": calls_wrong,
                "false_allow": sum(fa.values()), "false_deny": sum(fd.values()),
                "false_allow_by_action": dict(sorted(fa.items())), "false_deny_by_action": dict(sorted(fd.items())),
                "examples": examples}


def check(policies: str, traffic: Traffic) -> dict:
    ps = cedar.parse(policies)
    valid, errors = cedar.validate(policies)
    out = {"parses": ps is not None, "valid": valid, "validation_errors": len(errors)}
    if ps is None:
        out.update(suite_failed=None, gate_validate=False, gate_full=False, traffic=None)
        return out
    failed = suite.run(ps)
    out["suite_failed"] = [f["id"] for f in failed]
    out["gate_validate"] = valid
    out["gate_full"] = valid and not failed
    out["traffic"] = traffic.compare(ps)
    return out
