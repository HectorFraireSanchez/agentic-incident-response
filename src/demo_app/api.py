import json
from functools import lru_cache
from pathlib import Path

import psycopg
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, TypeAdapter

from demo_app.releases import active_release

router = APIRouter(prefix="/demo", tags=["Synthetic support app"])
FIXTURE = Path(__file__).resolve().parents[2] / "evals/fixtures/support_policy.json"


class Question(BaseModel):
    question: str = Field(min_length=1)


class PolicyAnswer(BaseModel):
    answer_days: int
    source_id: str


class ServedAnswer(PolicyAnswer):
    served_revision: str


@lru_cache(maxsize=1)
def policy_snapshots() -> dict[str, dict[str, PolicyAnswer]]:
    return TypeAdapter(dict[str, dict[str, PolicyAnswer]]).validate_python(
        json.loads(FIXTURE.read_text(encoding="utf-8"))
    )


@router.post("/answer", response_model=ServedAnswer)
def answer(request: Question) -> ServedAnswer:
    try:
        release = active_release()
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Release store unavailable") from exc

    if release is None:
        raise HTTPException(status_code=503, detail="No active release")

    revision, snapshot = release
    policy = policy_snapshots()[snapshot]
    result = policy.get(request.question.strip().casefold())
    if result is None:
        raise HTTPException(status_code=404, detail="Unknown support question")

    return ServedAnswer(
        answer_days=result.answer_days, source_id=result.source_id, served_revision=revision
    )
