from datetime import timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, TypeAdapter

from incident_response.investigator import Diagnosis, EvidenceTools, escalate

OUTCOMES = Path(__file__).resolve().parents[2] / "evals/fixtures/outcomes.json"


class ExpectedOutcome(BaseModel):
    revision: str
    fault: Literal["unrelated", "recovery"] | None
    cause: Literal["stale_snapshot", "unknown"] | None
    status: Literal["resolved", "no_incident", "needs_review"]
    rollback: bool
    recovered: bool


def load_outcomes() -> dict[str, ExpectedOutcome]:
    return TypeAdapter(dict[str, ExpectedOutcome]).validate_json(OUTCOMES.read_bytes())


async def run_baseline(tools: EvidenceTools) -> Diagnosis:
    releases = tools.read("releases")
    probes = tools.read("probes")
    traces = tools.read("retrieval")
    evidence = tools.evidence
    revision = evidence.served_revision
    active = next((item for item in evidence.releases if item.served_revision == revision), None)
    if not active or not active.previous_revision or active.activated_at is None:
        return escalate(revision, "No applicable deployment history")
    if not timedelta(0) <= evidence.opened_at - active.activated_at <= timedelta(minutes=10):
        return escalate(revision, "Quality drop does not follow a recent deployment")
    prior = next((item for item in releases if item["served_revision"] == active.previous_revision), None)
    failed = {item["probe_id"]: item["evidence_id"] for item in probes if not item["passed"]}
    if not prior or not failed:
        return escalate(revision, "No failed probe or prior release")
    archived = next((item for item in traces if item["served_revision"] == revision
                     and item["probe_id"] in failed and item["snapshot"] == "stale"), None)
    if (active.declared_snapshot != "stale" or prior["declared_snapshot"] != "current") and not archived:
        return escalate(revision, "No corroborated stale snapshot")
    ids = [active.evidence_id, prior["evidence_id"]]
    ids.append(failed[archived["probe_id"]] if archived else next(iter(failed.values())))
    if archived:
        ids.append(archived["evidence_id"])
    return Diagnosis(disposition="rollback", cause="stale_snapshot", revision=revision,
                     rollback_revision=active.previous_revision, evidence_ids=ids,
                     reason="A recent deployment and failed probe corroborate stale retrieval.")
