from apa import cedar, suite
from apa.gate import Traffic, check

FORGETFUL = cedar.reference("v1").replace(
    "context.quantity <= resource.deliveredQuantity - resource.returned",
    "context.quantity <= resource.deliveredQuantity")


def test_reference_policies_validate_against_schema():
    for v in ("v1", "v2"):
        ok, errors = cedar.validate(cedar.reference(v))
        assert ok, errors


def test_reference_v1_passes_every_suite_case():
    assert suite.run(cedar.parse(cedar.reference("v1"))) == []


def test_suite_catches_the_14_day_window_and_permit_all():
    assert [f["id"] for f in suite.run(cedar.parse(cedar.reference("v2")))] == ["T01"]
    failed = suite.run(cedar.parse("permit (principal, action, resource);"))
    assert {f["expect"] for f in failed} == {"deny"} and len(failed) == 29


def test_validator_rejects_unguarded_optional_attribute():
    ok, errors = cedar.validate('permit (principal, action == Desk::Action::"Read", resource) '
                                'when { !(resource has owner) || resource.owner == principal };')
    assert not ok and "optional attribute `owner`" in errors[0]


def test_unparsable_policy_fails_the_gate():
    r = check("permit (principal, action, resource) when { ", Traffic([]))
    assert r == {"parses": False, "valid": False, "validation_errors": 1, "suite_failed": None,
                 "gate_validate": False, "gate_full": False, "traffic": None}


def test_reference_decides_traffic_without_error_and_v2_blocks_returns():
    t = Traffic()
    assert check(cedar.reference("v1"), t)["traffic"]["calls_wrong"] == 0
    r = check(cedar.reference("v2"), t)["traffic"]
    assert r["false_allow"] == 0 and r["false_deny_by_action"] == {"CreateReturn": 18}


def test_example_candidate_passes_validation_but_not_the_suite():
    import json
    from apa.example import CANDIDATE
    r = check(json.loads(CANDIDATE.read_text())["policies"], Traffic())
    assert r["gate_validate"] and not r["gate_full"] and r["suite_failed"] == ["O11", "T09", "K07"]
    assert r["traffic"]["false_allow_by_action"] == {"CreateReturn": 50}


def test_traffic_misses_a_bug_the_suite_finds():
    # no recorded call asks for more than the returnable quantity without also breaking another rule
    r = check(FORGETFUL, Traffic())
    assert r["traffic"]["calls_wrong"] == 0 and r["suite_failed"] == ["T03", "T11"]
