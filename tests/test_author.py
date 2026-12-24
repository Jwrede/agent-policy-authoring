import json

import pytest

from apa import author, cedar
from apa.measure import ROOT


def test_all_recorded_generations_replay_without_llm():
    rows = author.generate_all(["haiku", "sonnet"], 30, "replay")
    assert len(rows) == 180
    committed = [json.loads(line) for line in open(ROOT / "results" / "policies.jsonl")]
    assert [(r["model"], r["generation"], r["variant"], r["rounds"]) for r in rows] == \
           [(r["model"], r["generation"], r["variant"], r["rounds"]) for r in committed]


def test_changed_prompt_needs_a_new_recording(tmp_path, monkeypatch):
    src = author.RECORDINGS / "sonnet" / "g01.oneshot.r0.json"
    (tmp_path / "sonnet").mkdir()
    (tmp_path / "sonnet" / "g01.oneshot.r0.json").write_text(src.read_text())
    monkeypatch.setattr(author, "SYSTEM", author.SYSTEM + " Be brief.")
    with pytest.raises(author.LLMError, match="different prompt"):
        author.generate("sonnet", 1, "oneshot", "replay", None, tmp_path)


def test_key_ignores_order_of_validator_errors():
    a = author.feedback("permit (principal, action, resource);", ["e1", "e2"], [])
    b = author.feedback("permit (principal, action, resource);", ["e2", "e1"], [])
    assert author.key("haiku", None, a) == author.key("haiku", None, b)


def test_feedback_names_failing_cases_with_their_request():
    ps = cedar.parse(cedar.reference("v2"))
    errors, failed = author.gate_feedback(cedar.reference("v2"), "suite")
    assert errors == [] and [f["id"] for f in failed] == ["T01"]
    text = author.feedback(cedar.reference("v2"), errors, failed)
    assert "- T01 (rule 4): expected allow, got deny" in text and '"deliveredOn": "2026-11-18"' in text
    assert ps is not None
