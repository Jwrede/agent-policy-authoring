"""Markdown tables for the README from results/summary.json and traffic/summary.json."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
LABEL = {"oneshot": "one-shot", "validate": "repair with validator errors", "suite": "repair with validator errors and suite failures"}


def ordered(s: dict) -> list:
    order = list(LABEL)
    return sorted(s.items(), key=lambda kv: (kv[0].split("/")[0], order.index(kv[0].split("/")[1])))


def report(results: Path | None = None, traffic: Path | None = None) -> str:
    s = json.loads(((results or ROOT / "results") / "summary.json").read_text())
    t = json.loads(((traffic or ROOT / "traffic") / "summary.json").read_text())
    n = next(iter(s.values()))["policies"]
    lines = [
        f"Traffic: {t['policy_checked_calls']} policy-checked tool calls from 432 recorded agent runs, "
        f"{t['cedar_requests']} Cedar requests ({t['write_calls']} writes, of which OPA denied {t['write_denied_opa']}; "
        f"{t['read_rows']} rows read, of which {t['rows_withheld_opa']} withheld). The reference Cedar policy decides "
        f"{t['agree']} of {t['policy_checked_calls']} calls as OPA did.",
        "",
        f"{n} generations per model; the repair variants start from the same one-shot policy. "
        "Gate = parses, Cedar validator accepts it against the schema, all 43 suite cases right. "
        "Wrong on traffic = at least one of the traffic requests decided differently from the reference policy.",
        "",
        "| Model | Variant | Valid (schema) | Suite all right | Pass gate | Wrong on traffic | of these with false allows | False allows / false denies (requests) | Wrong but valid (escape a validator-only gate) | Wrong but pass the full gate | Repair rounds (mean) | Cost per policy (USD) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, v in ordered(s):
        model, variant = k.split("/")
        lines.append(f"| {model} | {LABEL[variant]} | {v['valid']}/{v['policies']} | {v['suite_all_pass']}/{v['policies']} | "
                     f"{v['gate_full_pass']}/{v['policies']} | {v['traffic_wrong']}/{v['policies']} | "
                     f"{v['traffic_false_allow_policies']} | {v['false_allow_requests']} / {v['false_deny_requests']} | "
                     f"{v['escaped_validate']} | {v['escaped_full']} | {v['repair_rounds_mean']} | {v['cost_usd_per_policy']:.4f} |")
    lines += ["", "Suite failures by rule (all policies of the variant) and traffic errors by action:", "",
              "| Model | Variant | Suite failures by rule | False allows by action | False denies by action |",
              "|---|---|---|---|---|"]
    fmt = lambda d: ", ".join(f"{a} {b}" for a, b in d.items()) or "-"
    for k, v in ordered(s):
        model, variant = k.split("/")
        lines.append(f"| {model} | {LABEL[variant]} | {fmt({f'rule {r}': c for r, c in v['suite_failures_by_rule'].items()})} | "
                     f"{fmt(v['false_allow_by_action'])} | {fmt(v['false_deny_by_action'])} |")
    return "\n".join(lines)
