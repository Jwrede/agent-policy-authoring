"""Example: the recorded run both/haiku/H08.r2 (a customer returns 3 room thermostats) replayed
through the Cedar enforcement point against a fresh CAP service, once with the reference policy and
once with a policy Haiku wrote (recordings/haiku/g02.validate.r1.json). That policy passes Cedar's
schema validation, but it has no list of the fields a return may set. The replay executes the
recorded calls as they are; a live agent whose first return went through would not have sent the
second one."""

from __future__ import annotations

import json

from . import cedar
from .author import RECORDINGS
from .capserver import CapServer
from .gate import Traffic, check
from .generated import DESK_SCOPE, Generated
from .metadata import parse
from .odata import Client
from .pep import Guarded
from .traffic import load_runs

CANDIDATE = RECORDINGS / "haiku" / "g02.validate.r1.json"


def example(run_id: str = "both/haiku/H08.r2") -> None:
    run = next(r for r in load_runs() if r["run"] == run_id)
    candidate = json.loads(CANDIDATE.read_text())["policies"]
    for label, policy in (("reference policy", cedar.reference("v1")), (f"generated policy {CANDIDATE.name}", candidate)):
        print(f"== {run_id} with the {label}")
        with CapServer() as cap:
            client = Client(cap.url)
            g = Guarded(Generated(client, parse(client.metadata()), DESK_SCOPE), policy, run["customer"], run["today"])
            for call in run["calls"]:
                res, err = g.call(call["tool"], call["args"])
                shown = {k: v for k, v in call["args"].items() if k != "reason"}
                print(f"  {call['tool']:16} {json.dumps(shown, ensure_ascii=False)[:80]:82} {'DENIED' if err else 'ok'}")
            rets = client.query("Returns", filter="order_ID eq 'SO-50038'")
            print(f"  returns of SO-50038 afterwards: {[{k: r[k] for k in ('ID', 'quantity', 'status')} for r in rets]}")
    r = check(candidate, Traffic())
    print(f"\ngate for {CANDIDATE.name}: valid={r['valid']}, suite cases failed={r['suite_failed']}, "
          f"traffic: {r['traffic']['false_allow']} false allows, {r['traffic']['false_deny']} false denies")
