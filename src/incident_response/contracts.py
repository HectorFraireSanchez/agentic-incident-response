from datetime import datetime

from pydantic import BaseModel

from demo_app.api import PolicyAnswer
from demo_app.retrieval import RetrievalTrace


class ReleaseEvidence(BaseModel):
    evidence_id: str
    served_revision: str
    declared_snapshot: str
    previous_revision: str | None
    activated_at: datetime | None = None


class ProbeEvidence(BaseModel):
    evidence_id: str
    probe_id: str
    expected: PolicyAnswer
    observed: PolicyAnswer
    passed: bool


class RetrievalEvidence(RetrievalTrace):
    evidence_id: str
    probe_id: str


class IncidentEvidence(BaseModel):
    incident_id: int
    served_revision: str
    opened_at: datetime
    releases: list[ReleaseEvidence]
    probes: list[ProbeEvidence]
    retrieval: list[RetrievalEvidence]
