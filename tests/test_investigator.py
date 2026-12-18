import asyncio
from datetime import UTC, datetime

from demo_app.api import PolicyAnswer
from incident_response.contracts import IncidentEvidence, ProbeEvidence, ReleaseEvidence, RetrievalEvidence
from incident_response.investigator import Diagnosis, investigate, run_fixture
from incident_response.investigator import investigate_incident


def evidence():
    return IncidentEvidence(
        incident_id=1,
        served_revision="support-v3",
        opened_at=datetime.now(UTC),
        releases=[
            ReleaseEvidence(evidence_id="active", served_revision="support-v3",
                            declared_snapshot="current", previous_revision="support-v1"),
            ReleaseEvidence(evidence_id="prior", served_revision="support-v1",
                            declared_snapshot="current", previous_revision=None),
        ],
        probes=[
            ProbeEvidence(evidence_id="failed-probe", probe_id="refund",
                          expected=PolicyAnswer(answer_days=30, source_id="refund-policy-current"),
                          observed=PolicyAnswer(answer_days=14, source_id="refund-policy-current"),
                          passed=False),
        ],
        retrieval=[
            RetrievalEvidence(evidence_id="retrieval", probe_id="refund", request_id="request-1",
                              source_id="refund-policy-archive", snapshot="stale",
                              served_revision="support-v3", retrieved_at=datetime.now(UTC))
        ],
    )


def test_fixture_investigator_uses_request_evidence_for_ambiguous_release():
    result = asyncio.run(investigate(evidence(), run_fixture))

    assert result.disposition == "rollback"
    assert result.rollback_revision == "support-v1"
    assert "retrieval" in result.evidence_ids
    assert "failed-probe" in result.evidence_ids


def test_archived_trace_unrelated_to_failed_probe_cannot_authorize_proposal():
    incident = evidence()
    incident.retrieval[0].probe_id = "unrelated"
    assert asyncio.run(investigate(incident, run_fixture)).disposition == "escalate"


def test_stale_metadata_without_failed_probes_cannot_authorize_proposal():
    incident = evidence()
    incident.releases[0].declared_snapshot = "stale"
    incident.probes = []
    assert asyncio.run(investigate(incident, run_fixture)).disposition == "escalate"


def test_investigator_rejects_citations_outside_incident():
    async def forged(tools):
        tools.read("releases")
        return Diagnosis(disposition="rollback", cause="stale_snapshot",
                         revision="support-v3", rollback_revision="support-v1",
                         evidence_ids=["other-incident"], reason="Unverified")

    result = asyncio.run(investigate(evidence(), forged))
    assert result.disposition == "escalate"
    assert result.rollback_revision is None


def test_investigation_escalates_when_tool_budget_is_exhausted():
    async def looping(tools):
        for _ in range(9):
            tools.read("releases")
        raise AssertionError("The ninth call should be blocked")

    assert asyncio.run(investigate(evidence(), looping)).disposition == "escalate"


def test_investigation_escalates_when_deadline_expires():
    async def slow(tools):
        await asyncio.sleep(1)
        raise AssertionError("The investigation should time out")

    assert asyncio.run(investigate(evidence(), slow, timeout=0.01)).disposition == "escalate"


def test_total_deadline_includes_evidence_loading(monkeypatch):
    async def slow_load(*args):
        await asyncio.sleep(1)
        raise AssertionError("The evidence load should be cancelled")

    monkeypatch.setattr("incident_response.investigator.asyncio.to_thread", slow_load)
    result = asyncio.run(investigate_incident(3, timeout=0.01))
    assert result.disposition == "escalate"
    assert "deadline" in result.reason
