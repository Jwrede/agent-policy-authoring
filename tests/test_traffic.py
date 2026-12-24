import json

import pytest

from apa import traffic


def test_committed_traffic_agrees_with_opa():
    s = json.loads((traffic.TRAFFIC / "summary.json").read_text())
    assert s["disagree"] == [] and s["agree"] == s["policy_checked_calls"] == 1150
    assert s["write_denied_opa"] == s["write_denied_cedar"] == 127


@pytest.mark.cap
@pytest.mark.parametrize("run_id", ["policy/haiku/H10.r1", "both/sonnet/H05.r1", "policy/sonnet/P02.r1"])
def test_replay_reproduces_committed_requests(run_id):
    run = next(r for r in traffic.load_runs() if r["run"] == run_id)
    got = [json.loads(json.dumps(r, sort_keys=True)) for r in traffic.replay_run(run)]
    want = [r for r in traffic.load_requests() if r["run"] == run_id]
    assert got == want


@pytest.mark.cap
def test_replay_fails_on_a_changed_result():
    run = next(r for r in traffic.load_runs() if r["run"] == "policy/haiku/H10.r1")
    run["calls"][0]["result"]["status"] = "open"
    with pytest.raises(traffic.ReplayMismatch):
        traffic.replay_run(run)
