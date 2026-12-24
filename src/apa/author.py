"""Let an LLM write the Cedar policy from the rules in natural language, as Amazon Bedrock AgentCore
Policy does, and optionally repair it with feedback.

Variants (each generation g01..gNN starts from the same one-shot answer):
- oneshot:  rules + schema -> policy, one call.
- validate: if Cedar's validator rejects the policy, its errors go back to the model (at most
            two repair rounds). This is the feedback a schema check alone can give.
- suite:    as validate, plus the failing cases of the boundary suite (at most two repair rounds).

Every call is recorded in recordings/<model>/<generation>.<variant>.r<round>.json; the key covers
system prompt, schema, model, effort and prompt, so a changed prompt needs a new recording. Mode
"replay" (tests, CI) never calls the model."""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import cedar, suite

ROOT = Path(__file__).resolve().parent.parent.parent
RECORDINGS = ROOT / "recordings"
MAX_ROUNDS = 2
VARIANTS = ("oneshot", "validate", "suite")

SYSTEM = """You write authorization policies in the Cedar policy language (cedarpolicy.com, Cedar 4).
You get the requirements in natural language and the Cedar schema. Write one policy set that
implements the requirements exactly, for the schema as given. Use the datetime and duration
extension functions where dates are compared. Return the complete policy set in the field
"policies" of the structured output, nothing else."""

OUT_SCHEMA = {"type": "object", "properties": {"policies": {"type": "string", "description": "the Cedar policy set"}},
              "required": ["policies"]}


class LLMError(Exception):
    pass


def first_prompt() -> str:
    return ("Requirements:\n\n" + (cedar.POLICY_DIR / "rules.md").read_text() +
            "\nCedar schema:\n\n" + cedar.schema_text() +
            "\nToday's date is passed as context.today. Write the policy set.")


def describe(case: dict) -> str:
    c = {k: v for k, v in case.items() if k not in ("id", "rule", "expect")}
    return json.dumps(c, ensure_ascii=False)


def feedback(policies: str, errors: list[str], failed: list[dict]) -> str:
    parts = ["Your policy set:\n\n" + policies + "\n"]
    if errors:
        parts.append("Cedar's validator rejects it against the schema:\n" + "\n".join(f"- {e}" for e in sorted(errors)[:15]))
    if failed:
        cases = {c["id"]: c for c in suite.load()}
        lines = [f"- {f['id']} (rule {f['rule']}): expected {f['expect']}, got {f['got']}: {describe(cases[f['id']])}"
                 for f in failed]
        parts.append("These test requests are decided wrongly (\"self\" is the signed-in customer; today is "
                     f"{suite.TODAY}):\n" + "\n".join(lines))
    parts.append("Fix the policy set so that it implements the requirements. Return the complete policy set.")
    return first_prompt() + "\n\n" + "\n\n".join(parts)


def key(model: str, effort: str | None, prompt: str) -> str:
    """Recording key. The prompt enters with its lines sorted: Cedar's validator reports errors in
    no fixed order, so the same feedback can arrive in different line orders."""
    h = hashlib.sha256()
    canonical = "\n".join(sorted(prompt.splitlines()))
    for part in (SYSTEM, json.dumps(OUT_SCHEMA, sort_keys=True), model, str(effort), canonical):
        h.update(part.encode())
        h.update(b"\0")
    return h.hexdigest()[:16]


def call_llm(model: str, effort: str | None, prompt: str, path: Path, mode: str, timeout: int = 600) -> dict:
    k = key(model, effort, prompt)
    if path.exists():
        rec = json.loads(path.read_text())
        if rec["key"] == k:
            return rec
        if mode == "replay":
            raise LLMError(f"{path}: recording is for a different prompt (key {rec['key']} != {k})")
    elif mode == "replay":
        raise LLMError(f"no recording {path}; run with --mode record")
    cmd = ["claude", "-p", "--model", model, "--tools", "", "--setting-sources", "", "--no-session-persistence",
           "--system-prompt", SYSTEM, "--output-format", "json", "--json-schema", json.dumps(OUT_SCHEMA),
           "--max-budget-usd", "1.0"]
    if effort:
        cmd += ["--effort", effort]
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="apa-") as tmp:
        p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout, cwd=tmp)
    wall = int((time.monotonic() - t0) * 1000)
    out = json.loads(p.stdout)
    if out.get("is_error") or out.get("structured_output") is None:
        raise LLMError(f"{path}: {str(out.get('result') or out.get('subtype'))[:300]}")
    u = out.get("usage") or {}
    rec = {"key": k, "model": model, "effort": effort, "resolved_models": sorted((out.get("modelUsage") or {}).keys()),
           "claude_version": subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=30).stdout.strip(),
           "cost_usd": out.get("total_cost_usd"), "duration_ms": out.get("duration_ms") or wall,
           "usage": {x: u.get(x) for x in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")},
           "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(), "policies": out["structured_output"]["policies"]}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rec, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    return rec


def gate_feedback(policies: str, variant: str) -> tuple[list[str], list[dict]]:
    """What the variant's repair loop sees: validator errors, and for 'suite' the failing cases."""
    ok, errors = cedar.validate(policies)
    failed: list[dict] = []
    if variant == "suite":
        ps = cedar.parse(policies)
        failed = suite.run(ps) if ps is not None else []
    if ok and not failed:
        return [], []
    return errors, failed


def generate(model: str, gen: int, variant: str, mode: str, effort: str | None, recordings: Path) -> dict:
    """The final policy of one generation and variant, with every round's cost."""
    base = recordings / model / f"g{gen:02d}"
    rec = call_llm(model, effort, first_prompt(), Path(f"{base}.oneshot.r0.json"), mode)
    rounds = [rec]
    if variant != "oneshot":
        for r in range(1, MAX_ROUNDS + 1):
            errors, failed = gate_feedback(rounds[-1]["policies"], variant)
            if not errors and not failed:
                break
            rounds.append(call_llm(model, effort, feedback(rounds[-1]["policies"], errors, failed),
                                   Path(f"{base}.{variant}.r{r}.json"), mode))
    return {"model": model, "generation": gen, "variant": variant, "rounds": len(rounds) - 1,
            "policies": rounds[-1]["policies"], "cost_usd": round(sum(x["cost_usd"] or 0 for x in rounds), 6),
            "duration_ms": sum(x["duration_ms"] or 0 for x in rounds),
            "resolved_models": sorted({m for x in rounds for m in x["resolved_models"]})}


def generate_all(models, n: int, mode: str, effort: str | None = None, workers: int = 6,
                 recordings: Path | None = None) -> list[dict]:
    recordings = Path(recordings or RECORDINGS)
    jobs = [(m, g) for m in models for g in range(1, n + 1)]

    def job(j):
        m, g = j
        # the one-shot answer first; the two repair variants start from it
        return [generate(m, g, v, mode, effort, recordings) for v in VARIANTS]

    with ThreadPoolExecutor(workers) as ex:
        return [r for rs in ex.map(job, jobs) for r in rs]

