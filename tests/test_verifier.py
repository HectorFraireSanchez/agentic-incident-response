import pytest

from demo_app.api import ServedAnswer
from incident_response.verifier import load_recovery_probes, verify_recovery


@pytest.mark.parametrize(
    ("wrong_indices", "wrong_revision_index", "unavailable_index", "expected_pass"),
    [
        ((), None, None, True),
        ((9,), None, None, True),
        ((8, 9), None, None, False),
        ((0,), None, None, False),
        ((), 9, None, False),
        ((), None, 9, False),
    ],
)
def test_recovery_requires_correct_revision_critical_results_and_nine_passes(
    wrong_indices, wrong_revision_index, unavailable_index, expected_pass,
):
    probes = load_recovery_probes()
    expected = {probe.question: (index, probe) for index, probe in enumerate(probes)}
    requested = []

    def fetch(question):
        requested.append(question)
        index, probe = expected[question]
        if index == unavailable_index:
            raise TimeoutError
        return ServedAnswer(
            answer_days=probe.expected.answer_days,
            source_id="wrong-source" if index in wrong_indices else probe.expected.source_id,
            served_revision="support-v2" if index == wrong_revision_index else "support-v1",
        )

    result = verify_recovery("support-v1", fetch)
    assert requested == [probe.question for probe in probes]
    assert len(set(requested)) == 10
    assert len(result.results) == 10
    assert result.passed is expected_pass
    assert result.passed_count == 10 - len(wrong_indices) - int(wrong_revision_index is not None) - int(
        unavailable_index is not None
    )


def test_held_back_recovery_probes_verify_the_demo_api(release_database):
    from fastapi.testclient import TestClient
    from incident_response.api import app
    from incident_response.detector import PROBES, QualityProbe
    from pydantic import TypeAdapter

    detection = TypeAdapter(list[QualityProbe]).validate_json(PROBES.read_bytes())
    recovery = load_recovery_probes()
    assert {item.question for item in detection}.isdisjoint(item.question for item in recovery)

    with TestClient(app) as client:
        def fetch(question):
            response = client.post("/demo/answer", json={"question": question})
            assert response.status_code == 200
            return ServedAnswer.model_validate(response.json())

        batch = verify_recovery("support-v1", fetch)
    assert batch.passed
    assert batch.passed_count == 10
