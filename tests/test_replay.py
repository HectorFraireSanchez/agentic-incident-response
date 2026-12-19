import importlib.util
import json
from pathlib import Path

import pytest

from incident_response.replay import build_replay


def test_fixture_replay_preserves_outcomes_and_excludes_private_workflow_fields():
    replay = build_replay("fixture")
    payload = replay.model_dump(mode="json", exclude_none=True)
    assert replay.mode == "fixture"
    assert replay.trace.status == "resolved"
    assert replay.answer_comparison.before.answer_days == 14
    assert replay.answer_comparison.after.answer_days == 30
    stages = [step["stage"] for step in payload["trace"]["steps"]]
    assert {"proposal_created", "decision_recorded", "rollback_recorded"} <= set(stages)
    assert stages.count("verification_recorded") == 2
    serialized = replay.model_dump_json(exclude_none=True)
    for private in ("database_url", "credential", "operator_token", "raw_prompt", "reason", "actor"):
        assert f'"{private}"' not in serialized


def test_live_replay_requires_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        build_replay("live")


def load_validator():
    site = Path(__file__).parents[1] / "site"
    spec = importlib.util.spec_from_file_location("validate_capture", site / "validate_capture.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_checked_in_live_capture_passes_publication_validation():
    site = Path(__file__).parents[1] / "site"
    validator = load_validator()
    capture = json.loads((site / "run.json").read_text(encoding="utf-8-sig"))
    fixture = json.loads((site / "fixture.json").read_text(encoding="utf-8-sig"))
    validator.validate_capture(capture, fixture)
    assert validator.load_capture(site / "run.json")["mode"] == "live"


def test_publication_rejects_a_byte_order_mark(tmp_path):
    site = Path(__file__).parents[1] / "site"
    validator = load_validator()
    capture = json.loads((site / "run.json").read_text(encoding="utf-8"))
    with_bom = tmp_path / "run.json"
    with_bom.write_bytes(b"\xef\xbb\xbf" + json.dumps(capture).encode("utf-8"))
    with pytest.raises(ValueError, match="byte-order mark"):
        validator.load_capture(with_bom)


@pytest.mark.parametrize(("field", "value"), [
    ("incident_id", "unexpected text"),
    ("proposal_id", "unexpected text"),
    ("passed", "unexpected text"),
    ("passed_count", 10.0),
    ("batch_number", True),
])
def test_publication_rejects_invalid_values_in_allowed_fields(field, value):
    site = Path(__file__).parents[1] / "site"
    validator = load_validator()
    capture = validator.load_capture(site / "run.json")
    fixture = validator.load_capture(site / "fixture.json")
    trace = capture["trace"]
    if field == "incident_id":
        trace[field] = value
    for step in trace["steps"]:
        if field in step and (field != "batch_number" or step[field] == 1):
            if field != "passed" or step["stage"] == "probe":
                step[field] = value
    with pytest.raises(ValueError, match=f"Invalid {field}"):
        validator.validate_capture(capture, fixture)
