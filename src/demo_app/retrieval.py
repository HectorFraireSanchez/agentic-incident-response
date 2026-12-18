from datetime import UTC, datetime
from uuid import uuid4

from pydantic import BaseModel


class RetrievalTrace(BaseModel):
    request_id: str
    served_revision: str
    snapshot: str
    source_id: str
    retrieved_at: datetime


def retrieval_snapshot(revision: str, declared_snapshot: str) -> str:
    # The ambiguous fixture routes retrieval to the archive under an unchanged manifest.
    return "stale" if revision == "support-v3" else declared_snapshot


def record_retrieval(revision: str, snapshot: str, source_id: str) -> RetrievalTrace:
    from incident_response.telemetry import record_span

    retrieval = RetrievalTrace(
        request_id=uuid4().hex,
        served_revision=revision,
        snapshot=snapshot,
        source_id=source_id,
        retrieved_at=datetime.now(UTC),
    )
    record_span("demo.retrieval", request_id=retrieval.request_id)
    return retrieval
