import json
from functools import lru_cache
from pathlib import Path

import psycopg
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, TypeAdapter

from demo_app.releases import serving_context
from demo_app.retrieval import RetrievalTrace, record_retrieval, retrieval_snapshot

router = APIRouter(prefix="/demo", tags=["Synthetic support app"])
FIXTURE = Path(__file__).resolve().parents[2] / "evals/fixtures/support_policy.json"


class Question(BaseModel):
    question: str = Field(min_length=1)
    include_retrieval: bool = False


class PolicyAnswer(BaseModel):
    answer_days: int
    source_id: str


class ServedAnswer(PolicyAnswer):
    served_revision: str
    retrieval: RetrievalTrace | None = None


@lru_cache(maxsize=1)
def policy_snapshots() -> dict[str, dict[str, PolicyAnswer]]:
    return TypeAdapter(dict[str, dict[str, PolicyAnswer]]).validate_python(
        json.loads(FIXTURE.read_text(encoding="utf-8"))
    )


@router.post("/answer", response_model=ServedAnswer, response_model_exclude_none=True)
def answer(request: Question) -> ServedAnswer:
    try:
        release = serving_context()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Release store unavailable") from exc

    if release is None:
        raise HTTPException(status_code=503, detail="No active release")

    revision, declared_snapshot, fault = release
    snapshot = retrieval_snapshot(revision, declared_snapshot)
    question = request.question.strip().casefold()
    result = policy_snapshots()[snapshot].get(question)
    if result is None:
        raise HTTPException(status_code=404, detail="Unknown support question")

    citation = policy_snapshots()[declared_snapshot][question].source_id
    wrong_value = (
        fault == "unrelated" and result.source_id in {
            "refund-policy-current", "returns-policy-current", "delivery-policy-current"
        }
    ) or (fault == "recovery" and result.source_id == "late-cancel-policy-current")
    return ServedAnswer(
        answer_days=result.answer_days + 1 if wrong_value else result.answer_days,
        source_id=citation,
        served_revision=revision,
        retrieval=record_retrieval(revision, snapshot, result.source_id)
        if request.include_retrieval
        else None,
    )
