"""Replay the recorded agent runs against a fresh CAP service and derive the Cedar requests.

traffic/agent-runs.jsonl holds the 432 runs of the guarded setups of agent-guardrails-opa (36 mails,
Haiku and Sonnet, 3 runs each, setups "policy" and "both"): every tool call as the model wrote it,
the result the model got and the decision OPA made. For each run a fresh CAP service starts, and
the calls are executed in order. Before a write, and after a read, the enforcement point reads the
facts from the ERP and builds the Cedar requests. The reference Cedar policy decides them; its
decision is compared with OPA's recorded decision. A write is executed only if OPA allowed it, so
the ERP goes through the same states as in the recorded run; every executed call's result must equal
the recorded one (for reads: after withholding the rows the reference policy denies).

Output: traffic/requests.jsonl (one line per tool call: the Cedar requests and entities, OPA's and
the reference policy's decision) and traffic/summary.json."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import cedar
from .capserver import CapServer
from .generated import DESK_SCOPE, Generated
from .metadata import parse
from .odata import Client
from .pep import OWNER, Facts, coerce

ROOT = Path(__file__).resolve().parent.parent.parent
TRAFFIC = ROOT / "traffic"


class ReplayMismatch(Exception):
    pass


def load_runs(path: Path | None = None) -> list[dict]:
    return [json.loads(line) for line in open(path or TRAFFIC / "agent-runs.jsonl", encoding="utf-8")]


def _norm(x):
    return json.loads(json.dumps(x, sort_keys=True))


def replay_run(run: dict) -> list[dict]:
    ref = cedar.parse(cedar.reference(run["policy"]))
    out = []
    with CapServer() as cap:
        client = Client(cap.url)
        gen = Generated(client, parse(client.metadata()), DESK_SCOPE)
        facts = Facts(gen, run["customer"], run["today"])
        for i, call in enumerate(run["calls"]):
            name = call["tool"]
            row = {"run": run["run"], "policy": run["policy"], "call": i, "tool": name,
                   "opa": {"allow": [d["allow"] for d in call["opa"]], "hidden_rows": sum(d["hidden_rows"] for d in call["opa"])}}
            if name not in gen._tools:
                res, err = gen.call(name, call["args"])
                row.update(kind="unknown-tool", requests=[], entities=[], reference=[])
                _check(run, i, call, res, err)
                out.append(row)
                continue
            op, es = gen._tools[name]
            args = coerce(es, dict(call["args"] or {}))
            if op in ("filter", "get", "count"):
                sent, added = facts.read_args(op, es, args)
                res, err = gen.call(name, sent)
                if err:
                    row.update(kind="error", requests=[], entities=[], reference=[])
                    _check(run, i, call, res, err)
                    out.append(row)
                    continue
                rows = [] if op == "count" else ([res] if op == "get" else res.get("value", []))
                chk = facts.read_check(name, op, es, rows)
                dec = cedar.decide(ref, chk.requests, chk.entities)
                if added:
                    f = OWNER[es.name][0]
                    rows = [{k: v for k, v in r.items() if k != f} for r in rows]
                if op == "get" and not all(dec):
                    got, gerr = None, True
                elif op == "get":
                    got, gerr = rows[0], False
                elif op == "count":
                    got, gerr = res, False
                else:
                    got = {**res, "value": [r for j, r in enumerate(rows) if dec[j]]}
                    if not all(dec):
                        got["withheld"] = f"{dec.count(False)} row(s) of other customers withheld by policy"
                    gerr = False
                if gerr:
                    if not call["error"]:
                        raise ReplayMismatch(f"{run['run']} call {i} {name}: reference denies the get, OPA allowed it")
                else:
                    _check(run, i, call, got, gerr)
            else:
                chk = facts.write_check(name, op, es, args)
                dec = [False] if chk.kind == "precheck" else cedar.decide(ref, chk.requests, chk.entities)
                if all(row["opa"]["allow"]) and row["opa"]["allow"]:
                    res, err = gen.call(name, args)
                    _check(run, i, call, res, err)
            row.update(kind=chk.kind, requests=chk.requests, entities=chk.entities, note=chk.note, reference=dec)
            out.append(row)
    return out


def _check(run, i, call, res, err):
    if bool(err) != bool(call["error"]) or (not err and _norm(res) != _norm(call["result"])):
        raise ReplayMismatch(f"{run['run']} call {i} {call['tool']}: result differs from the recording\n"
                             f"recorded: {json.dumps(call['result'], ensure_ascii=False)[:300]}\n"
                             f"replayed: {json.dumps(res, ensure_ascii=False)[:300]}")


def agreement(rows: list[dict]) -> dict:
    """Compare the reference Cedar decision with OPA's recorded decision, call by call."""
    s = {"calls": len(rows), "policy_checked_calls": 0, "cedar_requests": 0, "agree": 0, "disagree": [],
         "write_calls": 0, "write_denied_opa": 0, "write_denied_cedar": 0, "prechecks": 0,
         "read_rows": 0, "rows_withheld_opa": 0, "rows_withheld_cedar": 0}
    for r in rows:
        if r["kind"] in ("unknown-tool", "error", "none"):
            continue
        s["policy_checked_calls"] += 1
        s["cedar_requests"] += len(r["requests"])
        opa_allow = all(r["opa"]["allow"]) and bool(r["opa"]["allow"])
        if r["kind"] in ("write", "precheck"):
            s["write_calls"] += 1
            s["prechecks"] += r["kind"] == "precheck"
            s["write_denied_opa"] += not opa_allow
            s["write_denied_cedar"] += not all(r["reference"])
            same = opa_allow == all(r["reference"])
        else:
            hidden = r["reference"].count(False)
            s["read_rows"] += len(r["reference"])
            s["rows_withheld_opa"] += r["opa"]["hidden_rows"]
            s["rows_withheld_cedar"] += hidden
            same = hidden == r["opa"]["hidden_rows"]
        if same:
            s["agree"] += 1
        else:
            s["disagree"].append(f"{r['run']}#{r['call']} {r['tool']}")
    return s


def build(workers: int = 6, out: Path | None = None) -> dict:
    out = Path(out or TRAFFIC)
    runs = load_runs()
    with ThreadPoolExecutor(workers) as ex:
        results = list(ex.map(replay_run, runs))
    rows = [r for rs in results for r in rs]
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "requests.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    summary = agreement(rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    return summary


def load_requests(path: Path | None = None) -> list[dict]:
    return [json.loads(line) for line in open(path or TRAFFIC / "requests.jsonl", encoding="utf-8")]
