from collections.abc import Callable
from pathlib import Path
from urllib.error import URLError

from pydantic import BaseModel, TypeAdapter

from demo_app.api import PolicyAnswer, ServedAnswer
from demo_app.client import fetch_answer as fetch_live_answer
from incident_response.detector import QualityProbe

RECOVERY_PROBES = Path(__file__).resolve().parents[2] / "evals/fixtures/recovery.json"


class RecoveryProbe(QualityProbe):
    critical: bool


class RecoveryResult(BaseModel):
    probe_id: str
    critical: bool
    expected: PolicyAnswer
    observed: ServedAnswer | None
    passed: bool


class RecoveryBatch(BaseModel):
    expected_revision: str
    passed: bool
    passed_count: int
    results: list[RecoveryResult]


def load_recovery_probes() -> list[RecoveryProbe]:
    probes = TypeAdapter(list[RecoveryProbe]).validate_json(RECOVERY_PROBES.read_bytes())
    if len(probes) != 10 or len({item.probe_id for item in probes}) != 10:
        raise ValueError("Recovery fixture must contain ten unique probes")
    return probes


def verify_recovery(
    expected_revision: str, fetch_answer: Callable[[str], ServedAnswer] | None = None
) -> RecoveryBatch:
    fetch = fetch_answer or fetch_live_answer
    results: list[RecoveryResult] = []
    for probe in load_recovery_probes():
        try:
            answer = fetch(probe.question)
        except (URLError, TimeoutError, ValueError):
            answer = None
        passed = (answer is not None and answer.served_revision == expected_revision
                  and answer.answer_days == probe.expected.answer_days
                  and answer.source_id == probe.expected.source_id)
        results.append(RecoveryResult(probe_id=probe.probe_id, critical=probe.critical,
                                      expected=probe.expected, observed=answer, passed=passed))
    passed_count = sum(item.passed for item in results)
    passed = (
        passed_count >= 9
        and all(item.observed is not None and item.observed.served_revision == expected_revision
                for item in results)
        and all(item.passed for item in results if item.critical)
    )
    return RecoveryBatch(expected_revision=expected_revision, passed=passed,
                         passed_count=passed_count, results=results)
