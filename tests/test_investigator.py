import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

from demo_app.api import PolicyAnswer
from incident_response.contracts import IncidentEvidence, ProbeEvidence, ReleaseEvidence, RetrievalEvidence
from incident_response.investigator import (
    Diagnosis, EvidenceTools, InvestigationMetrics, investigate, investigate_incident, run_fixture, run_live,
)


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


def test_live_investigation_uses_a_fresh_closed_client_each_event_loop(monkeypatch):
    import agents
    from agents.models.openai_provider import OpenAIProvider

    clients = []

    class FakeResult:
        context_wrapper = SimpleNamespace(usage=SimpleNamespace(input_tokens=12, output_tokens=4))

        def final_output_as(self, expected, *, raise_if_incorrect_type=True):
            assert expected is Diagnosis and raise_if_incorrect_type
            return Diagnosis(disposition="escalate", cause="unknown", revision="support-v3",
                             rollback_revision=None, evidence_ids=[], reason="No claim")

    async def fake_run(agent, prompt, *, max_turns, run_config):
        provider = run_config.model_provider
        assert isinstance(provider, OpenAIProvider)
        assert run_config.tracing_disabled
        assert "Read releases, probes, and retrieval evidence" in agent.instructions
        assert "Condition 2 alone is sufficient" in agent.instructions
        clients.append(provider._get_client())
        return FakeResult()

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(agents.Runner, "run", staticmethod(fake_run))

    metrics = InvestigationMetrics()
    tools = EvidenceTools(evidence(), metrics=metrics)
    for _ in range(2):
        result = asyncio.run(run_live(tools, "test-model"))
        assert result.disposition == "escalate"

    assert len(clients) == 2 and clients[0] is not clients[1]
    assert all(client.is_closed() for client in clients)
    assert tools.metrics is not None
    assert (tools.metrics.input_tokens, tools.metrics.output_tokens) == (12, 4)
