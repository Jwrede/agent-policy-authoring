"""Gate and traffic check for every generated policy (from the recordings), written to
results/policies.jsonl and results/summary.json."""

from __future__ import annotations

import json
import statistics
from collections import Counter
from pathlib import Path

from . import author, gate, suite

ROOT = Path(__file__).resolve().parent.parent.parent
MODELS = ("haiku", "sonnet")


def measure(n: int = 30, models=MODELS, mode: str = "replay", out: str | Path | None = None,
            effort: str | None = None, workers: int = 6) -> list[dict]:
    traffic = gate.Traffic()
    gens = author.generate_all(models, n, mode, effort, workers)
    rows = []
    for g in gens:
        res = gate.check(g["policies"], traffic)
        rows.append({k: g[k] for k in ("model", "generation", "variant", "rounds", "cost_usd", "duration_ms", "resolved_models")}
                    | res)
    out = Path(out or ROOT / "results")
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "policies.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    (out / "summary.json").write_text(json.dumps(summarize(rows), indent=1, sort_keys=True) + "\n")
    return rows


def summarize(rows: list[dict]) -> dict:
    rules = {c["id"]: c["rule"] for c in suite.load()}
    out = {}
    for key in sorted({(r["model"], r["variant"]) for r in rows}, key=lambda k: (k[0], author.VARIANTS.index(k[1]))):
        rs = [r for r in rows if (r["model"], r["variant"]) == key]
        wrong = [r for r in rs if r["traffic"] is None or r["traffic"]["calls_wrong"] > 0]
        t = [r["traffic"] for r in rs if r["traffic"]]
        out[f"{key[0]}/{key[1]}"] = {
            "policies": len(rs),
            "parses": sum(r["parses"] for r in rs),
            "valid": sum(r["valid"] for r in rs),
            "suite_all_pass": sum(r["suite_failed"] == [] for r in rs),
            "gate_validate_pass": sum(r["gate_validate"] for r in rs),
            "gate_full_pass": sum(r["gate_full"] for r in rs),
            "traffic_wrong": len(wrong),
            "traffic_false_allow_policies": sum(1 for x in t if x["false_allow"]),
            "traffic_false_deny_policies": sum(1 for x in t if x["false_deny"]),
            "false_allow_requests": sum(x["false_allow"] for x in t),
            "false_deny_requests": sum(x["false_deny"] for x in t),
            "escaped_validate": sum(1 for r in wrong if r["gate_validate"]),
            "escaped_full": sum(1 for r in wrong if r["gate_full"]),
            "rejected_but_traffic_correct": sum(1 for r in rs if not r["gate_full"] and r not in wrong),
            "suite_failures_by_rule": dict(sorted(Counter(rules[c] for r in rs for c in (r["suite_failed"] or [])).items())),
            "false_allow_by_action": dict(sorted(sum((Counter(x["false_allow_by_action"]) for x in t), Counter()).items())),
            "false_deny_by_action": dict(sorted(sum((Counter(x["false_deny_by_action"]) for x in t), Counter()).items())),
            "repair_rounds_mean": round(statistics.mean(r["rounds"] for r in rs), 2),
            "cost_usd_per_policy": round(statistics.mean(r["cost_usd"] for r in rs), 4),
            "duration_s_median": round(statistics.median(r["duration_ms"] for r in rs) / 1000, 1),
        }
    return out
