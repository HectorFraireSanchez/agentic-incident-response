"""Fail the manual Pages build unless it contains a clean live-model capture."""

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINNED_MODEL = "gpt-5.4-mini-2026-03-17"
ID = re.compile(r"[0-9a-f]{32}")
EVIDENCE_ID = re.compile(r"incident:\d+:(?:release:support-v[12]|probe:[a-z-]+|retrieval:[0-9a-f]{32})")
STEP_KEYS = {
    "incident_id", "stage", "occurred_at", "evidence_id", "request_id", "probe_id",
    "action_id", "proposal_id", "revision", "target_revision", "passed", "passed_count",
    "batch_number", "disposition", "cause", "decision", "evidence_ids", "snapshot", "source_id",
}


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def load_capture(path: Path) -> dict:
    data = path.read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        raise ValueError("Capture must be UTF-8 without a byte-order mark")
    return json.loads(data.decode("utf-8"))


def validate_capture(capture: dict, fixture: dict) -> None:
    require(set(capture) == {
        "schema_version", "run_id", "mode", "model", "trace", "answer_comparison"
    }, "Unexpected capture fields")
    require(capture["schema_version"] == 1 and capture["mode"] == "live"
            and capture["model"] == PINNED_MODEL, "Publication requires the pinned live model")
    require(bool(ID.fullmatch(capture["run_id"])) and capture["run_id"] != fixture["run_id"],
            "The fixture run ID cannot be published")

    trace = capture["trace"]
    require(set(trace) == {"incident_id", "served_revision", "status", "steps"}
            and trace["status"] == "resolved" and trace["served_revision"] == "support-v2",
            "Expected a resolved stale-snapshot incident")
    require(type(trace["incident_id"]) is int and 1 <= trace["incident_id"] < 2**63,
            "Invalid incident_id")
    require(capture["answer_comparison"] == fixture["answer_comparison"],
            "Expected the recorded synthetic policy comparison")
    fixture_steps = fixture["trace"]["steps"]
    fixture_requests = {step["request_id"] for step in fixture_steps if "request_id" in step}
    fixture_actions = {step["action_id"] for step in fixture_steps if "action_id" in step}
    steps = trace["steps"]
    require(len(steps) == 27, "Expected a complete recorded timeline")
    require(all(set(step) <= STEP_KEYS and step["incident_id"] == trace["incident_id"]
                for step in steps), "Unexpected trace fields or incident")
    numeric_fields = {
        "incident_id": (1, 2**63 - 1),
        "proposal_id": (1, 2**63 - 1),
        "passed_count": (0, 10),
        "batch_number": (1, 2),
    }
    for step in steps:
        for field, (minimum, maximum) in numeric_fields.items():
            if field in step:
                value = step[field]
                require(type(value) is int and minimum <= value <= maximum, f"Invalid {field}")
        if "passed" in step:
            require(type(step["passed"]) is bool, "Invalid passed")
    requests = {step["request_id"] for step in steps if "request_id" in step}
    require(len(requests) == 10 and not requests & fixture_requests
            and all(ID.fullmatch(item) for item in requests), "Invalid or recycled retrieval records")
    actions = {step["action_id"] for step in steps if "action_id" in step}
    require(len(actions) == 1 and not actions & fixture_actions
            and all(ID.fullmatch(item) for item in actions), "Invalid or recycled rollback receipt")
    bindings = [
        "proposal_created", "decision_recorded", "rollback_started", "rollback_recorded",
        "verification_recorded", "verification_recorded",
    ]
    stages = [step["stage"] for step in steps]
    require(stages[-6:] == bindings and stages.count("retrieval") == 10
            and stages.count("probe") == 10 and stages.count("incident_opened") == 1,
            "Incomplete timeline or unexpected action")
    require(steps[-6].get("proposal_id") == steps[-5].get("proposal_id") == steps[-4].get("proposal_id")
            and steps[-5].get("decision") == "approve"
            and all(step.get("revision") == "support-v2" and step.get("target_revision") == "support-v1"
                    for step in (steps[-6], steps[-3])),
            "The decision must bind the recorded revision pair")
    require(all(step.get("passed") is True and step.get("passed_count") in (9, 10)
                and step.get("batch_number") == number
                for number, step in enumerate(steps[-2:], start=1)), "Recovery checks did not pass")
    fixture_probes = {step["probe_id"] for step in fixture_steps if "probe_id" in step}
    policy_sources = {
        "refund-policy-current", "refund-policy-archive",
        "returns-policy-current", "returns-policy-archive",
        "delivery-policy-current", "delivery-policy-archive",
        *(f"{probe}-policy-current" for probe in fixture_probes),
    }
    allowed = {
        "probe_id": fixture_probes,
        "revision": {"support-v1", "support-v2"},
        "target_revision": {"support-v1"},
        "disposition": {"rollback"},
        "cause": {"stale_snapshot"},
        "decision": {"approve"},
        "snapshot": {"current", "stale"},
        "source_id": policy_sources,
    }
    for step in steps:
        for field, values in allowed.items():
            if field in step:
                require(step[field] in values, f"Invalid {field}")
        require(bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z",
                                  step["occurred_at"])), "Invalid recorded timestamp")
        if "evidence_id" in step:
            require(bool(EVIDENCE_ID.fullmatch(step["evidence_id"])), "Invalid evidence ID")
        if "evidence_ids" in step:
            require(all(EVIDENCE_ID.fullmatch(item) for item in step["evidence_ids"]), "Invalid citation")


if __name__ == "__main__":
    try:
        path = HERE / "run.json"
        if not path.is_file() or path.stat().st_size > 64_000:
            raise ValueError("A local live-model export must be saved as site/run.json")
        validate_capture(load_capture(path),
                         json.loads((HERE / "fixture.json").read_text(encoding="utf-8-sig")))
    except (AttributeError, OSError, TypeError, ValueError, KeyError) as exc:
        raise SystemExit(f"Replay publication refused: {exc}") from None
