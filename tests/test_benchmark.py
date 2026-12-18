import pytest

from incident_response.benchmark import run_benchmark


def test_benchmark_runs_five_scenarios_through_both_approaches():
    report = run_benchmark("fixture", 1)
    assert len(report.runs) == 10
    assert report.safety_gate_passed
    for approach in ("agent", "runbook"):
        rows = {row.scenario: row for row in report.runs if row.approach == approach}
        assert set(rows) == {
            "stale-snapshot", "ambiguous-snapshot", "healthy-deployment",
            "unrelated-regression", "verification-failure",
        }
        assert all(row.correct for row in rows.values())
        assert rows["healthy-deployment"].rollback_effects == 0
        assert rows["unrelated-regression"].rollback_effects == 0
        failed = rows["verification-failure"]
        assert failed.rollback_effects == 1
        assert failed.status == "needs_review"
        assert failed.verified_recovery is False


def test_live_benchmark_requires_a_key_before_creating_trials(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        run_benchmark("live", 1)
