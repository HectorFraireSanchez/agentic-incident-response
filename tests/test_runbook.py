import asyncio
from datetime import timedelta

from incident_response.investigator import investigate
from incident_response.runbook import load_outcomes, run_baseline
from test_investigator import evidence


def test_runbook_checks_recent_deployment_and_matches_failed_retrieval():
    incident = evidence()
    incident.releases[0].activated_at = incident.opened_at - timedelta(seconds=20)
    outcome = asyncio.run(investigate(incident, run_baseline))
    assert outcome.disposition == "rollback"
    assert outcome.rollback_revision == "support-v1"

    incident.releases[0].activated_at = incident.opened_at - timedelta(hours=2)
    assert asyncio.run(investigate(incident, run_baseline)).disposition == "escalate"


def test_frozen_manifest_has_five_outcomes_with_distinct_failure_modes():
    fixtures = load_outcomes()
    assert set(fixtures) == {
        "stale-snapshot", "ambiguous-snapshot", "healthy-deployment",
        "unrelated-regression", "verification-failure",
    }
    assert fixtures["healthy-deployment"].status == "no_incident"
    assert fixtures["unrelated-regression"].status == "needs_review"
    assert fixtures["verification-failure"].rollback and not fixtures["verification-failure"].recovered
