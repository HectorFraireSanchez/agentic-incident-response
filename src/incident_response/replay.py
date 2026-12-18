import os
from collections.abc import Callable

from pydantic import BaseModel, TypeAdapter

from demo_app.api import PolicyAnswer, ServedAnswer, policy_snapshots
from incident_response.benchmark import Mode, run_trial
from incident_response.detector import PROBES, QualityProbe
from incident_response.evidence import read_incident_evidence
from incident_response.investigator import DEFAULT_MODEL
from incident_response.runbook import load_outcomes
from incident_response.telemetry import IncidentTrace, read_incident_trace


class AnswerSnapshot(PolicyAnswer):
    served_revision: str


class AnswerComparison(BaseModel):
    question: str
    before: AnswerSnapshot
    after: AnswerSnapshot


class ReplayBundle(BaseModel):
    schema_version: int = 1
    run_id: str
    mode: Mode
    model: str | None
    trace: IncidentTrace
    answer_comparison: AnswerComparison


def build_replay(mode: Mode) -> ReplayBundle:
    if mode == "live" and not os.getenv("OPENAI_API_KEY"):
        raise ValueError("Live replay requires OPENAI_API_KEY")
    captured: list[tuple[IncidentTrace, AnswerComparison]] = []
    model = DEFAULT_MODEL if mode == "live" else None

    def capture(incident_id: int, fetch: Callable[[str], ServedAnswer]) -> None:
        trace = read_incident_trace(incident_id)
        evidence = read_incident_evidence(incident_id)
        if trace is None or evidence is None or trace.status != "resolved":
            return
        probes = TypeAdapter(list[QualityProbe]).validate_json(PROBES.read_bytes())
        refund = next(item for item in probes if item.probe_id == "refund")
        before = next(item.observed for item in evidence.probes if item.probe_id == refund.probe_id)
        after = fetch(refund.question)
        trusted_answers = {
            (snapshot[refund.question].answer_days, snapshot[refund.question].source_id)
            for snapshot in policy_snapshots().values()
        }
        def safe_answer(answer: PolicyAnswer, revision: str) -> AnswerSnapshot:
            if (answer.answer_days, answer.source_id) not in trusted_answers:
                raise ValueError("Replay answer was outside the synthetic allowlist")
            return AnswerSnapshot(answer_days=answer.answer_days, source_id=answer.source_id,
                                  served_revision=revision)

        if evidence.served_revision != "support-v2" or after.served_revision != "support-v1":
            raise ValueError("Replay capture did not observe the expected revision pair")
        captured.append((trace, AnswerComparison(
            question=refund.question,
            before=safe_answer(before, evidence.served_revision),
            after=safe_answer(after, after.served_revision),
        )))

    scenario = "stale-snapshot"
    result = run_trial(scenario, load_outcomes()[scenario], "agent", model, capture)
    if not result.correct or not captured:
        raise ValueError("Replay requires one resolved stale-snapshot incident")
    trace, comparison = captured[0]
    return ReplayBundle(run_id=result.run_id, mode=mode, model=model, trace=trace,
                        answer_comparison=comparison)
