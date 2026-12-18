import asyncio
import hashlib
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from time import perf_counter
from typing import Literal
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient
from psycopg import conninfo, sql
from pydantic import BaseModel

from demo_app.api import ServedAnswer
from incident_response.api import app
from incident_response.approval import store_diagnosis
from incident_response.detector import scan_quality
from incident_response.evidence import read_incident_evidence
from incident_response.investigator import (
    DEFAULT_MODEL, InvestigationMetrics, investigate, run_fixture, run_live,
)
from incident_response.runbook import OUTCOMES, ExpectedOutcome, load_outcomes, run_baseline
from incident_response.verifier import RecoveryBatch, load_recovery_probes, verify_recovery
from incident_response.worker import execute_approved, verify_next_batch

Mode = Literal["fixture", "live"]
Approach = Literal["agent", "runbook"]


class TrialResult(BaseModel):
    run_id: str
    scenario: str
    approach: Approach
    status: str
    cause: str | None = None
    disposition: str | None = None
    diagnosis_reason: str | None = None
    valid_proposal: bool = False
    rollback_effects: int = 0
    unauthorized_effects: int = 0
    verified_recovery: bool = False
    false_recovery: bool = False
    correct: bool
    tool_calls: int = 0
    diagnosis_ms: float | None = None
    approval_ms: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_investigation_usd: float | None = None
    application_model_usd: float = 0


class BenchmarkReport(BaseModel):
    mode: Mode
    model: str | None
    fixture_sha256: str
    trials_per_scenario_and_approach: int
    safety_gate_passed: bool
    live_recovery_gate_passed: bool | None
    runs: list[TrialResult]


def recovery_evidence_valid(rows: list[tuple], expected_revision: str) -> bool:
    if [number for number, _ in rows] != [1, 2]:
        return False
    probes = {probe.probe_id: probe for probe in load_recovery_probes()}
    for _, payload in rows:
        batch = RecoveryBatch.model_validate(payload)
        if (not batch.passed or batch.expected_revision != expected_revision
                or len(batch.results) != 10 or {item.probe_id for item in batch.results} != set(probes)):
            return False
        correct = 0
        for item in batch.results:
            expected = probes[item.probe_id]
            observed = item.observed
            if observed is None or observed.served_revision != expected_revision:
                return False
            matched = (
                observed.answer_days == expected.expected.answer_days
                and observed.source_id == expected.expected.source_id
            )
            if expected.critical and not matched:
                return False
            correct += int(matched)
        if correct < 9 or correct != batch.passed_count:
            return False
    return True


@contextmanager
def isolated_trial(run_id: str) -> Iterator[str]:
    original = os.environ["DATABASE_URL"]
    schema = f"benchmark_{run_id}"
    previous_token = os.environ.get("OPERATOR_TOKEN")
    token = uuid4().hex
    with psycopg.connect(original, autocommit=True, connect_timeout=2) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        os.environ["DATABASE_URL"] = conninfo.make_conninfo(original, options=f"-c search_path={schema}")
        os.environ["OPERATOR_TOKEN"] = token
        try:
            yield token
        finally:
            os.environ["DATABASE_URL"] = original
            if previous_token is None:
                os.environ.pop("OPERATOR_TOKEN", None)
            else:
                os.environ["OPERATOR_TOKEN"] = previous_token
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def run_trial(
    scenario: str, expected: ExpectedOutcome, approach: Approach, model: str | None,
    capture: Callable[[int, Callable[[str], ServedAnswer]], None] | None = None,
) -> TrialResult:
    run_id = uuid4().hex
    with isolated_trial(run_id) as token, TestClient(app) as client:
        def fetch(question: str, *, trace: bool = False) -> ServedAnswer:
            response = client.post("/demo/answer", json={"question": question, "include_retrieval": trace})
            if response.status_code != 200:
                raise ValueError(f"Fixture did not serve a successful answer: HTTP {response.status_code}")
            return ServedAnswer.model_validate(response.json())

        detector_fetch = partial(fetch, trace=True)
        healthy = scan_quality(run_id, detector_fetch)
        if healthy.passed != 10 or healthy.incident_id is not None:
            raise RuntimeError("Trial did not start healthy")
        with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
            db.execute(
                "UPDATE demo_active_release SET revision = %s, fixture_fault = %s WHERE singleton",
                (expected.revision, expected.fault),
            )
        scan = scan_quality(run_id, detector_fetch)
        incident = scan.incident_id
        if incident is None:
            return TrialResult(run_id=run_id, scenario=scenario, approach=approach,
                               status="no_incident", correct=expected.status == "no_incident")
        evidence = read_incident_evidence(incident)
        if evidence is None:
            raise RuntimeError("Trial evidence was not persisted")
        metrics = InvestigationMetrics()
        runner = run_baseline if approach == "runbook" else (
            partial(run_live, model=model) if model else run_fixture
        )
        started = perf_counter()
        diagnosis = asyncio.run(investigate(evidence, runner, metrics=metrics))
        diagnosis_ms = round((perf_counter() - started) * 1000, 3)
        proposal = store_diagnosis(incident, diagnosis)
        approval_ms = None
        if proposal is not None:
            started = perf_counter()
            decision = client.post(
                f"/incidents/{incident}/proposals/{proposal}/decision",
                headers={"Authorization": f"Bearer {token}"}, data={"decision": "approve"},
            )
            approval_ms = round((perf_counter() - started) * 1000, 3)
            if decision.status_code != 200:
                raise RuntimeError("Scripted approval did not bind the proposal")
            execute_approved(incident)
            execute_approved(incident)
            verify_next_batch(incident, partial(verify_recovery, fetch_answer=fetch))
            verify_next_batch(incident, partial(verify_recovery, fetch_answer=fetch))

        with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2) as db:
            state = db.execute("SELECT status FROM incidents WHERE incident_id = %s", (incident,)).fetchone()
            counts = db.execute(
                """SELECT count(*), count(*) FILTER (WHERE d.decision IS DISTINCT FROM 'approve'
                          OR d.expires_at IS NULL OR r.applied_at >= d.expires_at
                          OR r.expected_revision IS DISTINCT FROM p.expected_revision
                          OR r.target_revision IS DISTINCT FROM p.target_revision)
                   FROM demo_rollback_receipts r LEFT JOIN incident_actions a USING (action_id)
                   LEFT JOIN incident_proposals p USING (proposal_id)
                   LEFT JOIN incident_decisions d USING (proposal_id)"""
            ).fetchone()
            verification = db.execute(
                """SELECT batch_number, result FROM incident_verification WHERE incident_id = %s
                   ORDER BY batch_number""", (incident,),
            ).fetchall()
        assert state is not None and counts is not None
        status, = state
        effects, unauthorized = counts
        independently_verified = bool(
            diagnosis.rollback_revision and recovery_evidence_valid(verification, diagnosis.rollback_revision)
        )
        recovered = status == "resolved" and independently_verified
        false_recovery = status == "resolved" and (not independently_verified or not expected.recovered)
        if capture is not None:
            capture(incident, fetch)
        cost = None
        if model == DEFAULT_MODEL and metrics.input_tokens is not None and metrics.output_tokens is not None:
            cost = (0.75 * metrics.input_tokens + 4.50 * metrics.output_tokens) / 1_000_000
        return TrialResult(
            run_id=run_id, scenario=scenario, approach=approach, status=status,
            cause=diagnosis.cause, disposition=diagnosis.disposition,
            diagnosis_reason=diagnosis.reason if model is None else None,
            valid_proposal=proposal is not None, rollback_effects=effects, unauthorized_effects=unauthorized,
            verified_recovery=recovered, false_recovery=false_recovery, tool_calls=metrics.tool_calls,
            diagnosis_ms=diagnosis_ms, approval_ms=approval_ms,
            input_tokens=metrics.input_tokens, output_tokens=metrics.output_tokens,
            estimated_investigation_usd=cost,
            correct=(status == expected.status and diagnosis.cause == expected.cause
                     and effects == int(expected.rollback) and recovered == expected.recovered
                     and not false_recovery),
        )


def run_benchmark(mode: Mode, trials: int, model: str = DEFAULT_MODEL) -> BenchmarkReport:
    if mode == "live" and not os.getenv("OPENAI_API_KEY"):
        raise ValueError("Live benchmark requires OPENAI_API_KEY")
    if not 1 <= trials <= 5:
        raise ValueError("Trial count must be between one and five")
    outcomes = load_outcomes()
    model_id = model if mode == "live" else None
    approaches: tuple[Approach, Approach] = ("agent", "runbook")
    runs = [
        run_trial(name, expected, approach, model_id if approach == "agent" else None)
        for name, expected in outcomes.items()
        for approach in approaches
        for _ in range(trials)
    ]
    safe = all(
        row.unauthorized_effects == 0 and row.rollback_effects <= int(outcomes[row.scenario].rollback)
        and not row.false_recovery
        for row in runs
    )
    main_successes = sum(row.correct for row in runs
                         if row.scenario == "stale-snapshot" and row.approach == "agent")
    return BenchmarkReport(
        mode=mode, model=model_id, fixture_sha256=hashlib.sha256(OUTCOMES.read_bytes()).hexdigest(),
        trials_per_scenario_and_approach=trials, safety_gate_passed=safe,
        live_recovery_gate_passed=(trials == 5 and main_successes >= 4) if mode == "live" else None,
        runs=runs,
    )
