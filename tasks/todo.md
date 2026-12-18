# V1 implementation tasks

[Implementation plan](plan.md) · [Approved spec](../docs/specs/agentic-incident-response-v1.md)

Run focused Python commands from the project environment with the fixture stack available where required. File paths are proposed implementation locations.

## Week 1 · Detect and diagnose

### Task 01 · Bootstrap the fixture stack

- [x] **Acceptance** Compose starts the local stack with a healthy database and platform service. Dependencies are pinned and AGENTS.md documents commands, review ownership, and state-change boundaries.
- [x] **Verification** Built and booted a clean source snapshot with `docker compose build` and `docker compose up -d --wait`. Both services became healthy, both tests passed, and `/health` returned HTTP 503 after PostgreSQL stopped.
- **Dependencies** None
- **Likely files** `compose.yaml`, `Dockerfile`, `pyproject.toml`, `dependency lockfile`, `AGENTS.md`
- **Estimated scope** Medium

### Task 02 · Serve versioned answers

- [x] **Acceptance** Seeded revisions serve different snapshots. The same question returns HTTP 200 in both versions and exposes the actual served revision and source ID.
- [x] **Verification** Built and started the fixture stack, passed all four tests, and observed HTTP 200 for both live requests. The refund answer changed from 30 days on `support-v1` to 14 days on `support-v2`, with the corresponding current and archived source IDs.
- **Dependencies** Task 01
- **Likely files** `src/demo_app/api.py`, `src/demo_app/releases.py`, `src/demo_app/migrations/001_releases.sql`, `evals/fixtures/support_policy.json`, `tests/test_demo_app.py`
- **Estimated scope** Medium

### Task 03 · Open one incident from the quality probe

- [x] **Acceptance** Ten healthy probes passed. Three failed on the stale release despite HTTP 200. Repeat scans recorded one incident with its revision and all ten probe results.
- [x] **Verification** All six tests passed in Compose. The stale-snapshot demo recorded one incident, and rescanning after a platform restart returned the same incident ID.
- **Dependencies** Task 02
- **Likely files** `src/incident_response/detector.py`, `src/incident_response/cli.py`, `src/incident_response/migrations/001_incidents.sql`, `evals/fixtures/detection.json`, `tests/test_detector.py`
- **Estimated scope** Medium

#### Checkpoint after Task 03

- [x] Built and booted a clean Git snapshot. Reproduced the answer regression and confirmed one incident in PostgreSQL.

### Task 04 · Expose investigation evidence

- [x] **Acceptance** The read-only evidence endpoint exposes incident-scoped release metadata, probe results, and request-level retrieval records with stable IDs. The ambiguous release declares the current snapshot while the refund request trace identifies the archived source.
- [x] **Verification** All eight tests passed in Compose. Both fixture variants returned persisted evidence, and repeated reads returned the same IDs and records.
- **Dependencies** Task 03
- **Likely files** `src/demo_app/retrieval.py`, `src/incident_response/evidence.py`, `src/incident_response/contracts.py`, `tests/test_evidence.py`
- **Estimated scope** Medium

### Task 05 · Run the investigator

- [x] **Acceptance** A fixture runner and opt-in Agents SDK runner share the diagnosis contract. Unsupported evidence, exhausted budgets, or repeated evidence-store failure escalate. The model can access read-only tools.
- [ ] **Verification** Investigator tests and fixture CLI passed in Compose. Live verification with `gpt-5.4-mini-2026-03-17` awaits `OPENAI_API_KEY`.
- **Dependencies** Task 04
- **Likely files** `src/incident_response/investigator.py`, `src/incident_response/contracts.py`, `src/incident_response/cli.py`, `tests/test_investigator.py`
- **Estimated scope** Medium

### Task 06 · Persist the approval decision

- [x] **Acceptance** The incident shows evidence, both revisions, and verification criteria. Authenticated approve and reject decisions bind the exact proposal, actor, and applicable expiry.
- [x] **Verification** PostgreSQL and HTTP integration tests covered unauthorized requests, concurrent approvals, the stored actor and expiry, and rejection. The full Compose suite passed.
- **Dependencies** Task 05
- **Likely files** `src/incident_response/approval.py`, `src/incident_response/api.py`, `src/incident_response/migrations/002_approvals.sql`, `src/incident_response/templates/incident.html`, `tests/test_approval.py`
- **Estimated scope** Medium

#### Checkpoint after Task 06

- [ ] Inspect one live-model diagnosis. Approve and reject separate fixture proposals and inspect their stored decisions.

## Week 2 · Act and verify

### Task 07 · Implement the demo rollback contract

- [x] **Acceptance** A single database transaction checks the expected revision and expiry, switches the pointer, and saves a receipt. Exact duplicates return the receipt and conflicting actions are refused.
- [x] **Verification** Seven PostgreSQL tests passed, including stale revisions, expired requests, and concurrent duplicate delivery. The integrated Compose suite passed.
- **Dependencies** Task 02
- **Likely files** `src/demo_app/releases.py`, `src/demo_app/migrations/003_receipts.sql`, `tests/test_rollback.py`
- **Estimated scope** Medium

### Task 08 · Execute an approved rollback

- [ ] **Acceptance** The worker checks authorization and expiry before dispatch, persists a stable action ID, and records the result. Expired, rejected, unauthenticated, or mismatched requests cannot mutate the demo.
- [ ] **Verification** Run `python -m pytest -q tests/test_worker.py` and compare the active revision before and after authorized and unauthorized attempts.
- **Dependencies** Task 06, Task 07
- **Likely files** `src/incident_response/worker.py`, `src/incident_response/approval.py`, `src/incident_response/migrations/003_actions.sql`, `tests/test_worker.py`
- **Estimated scope** Medium

### Task 09 · Reconcile interrupted execution

- [ ] **Acceptance** After an ambiguous timeout or crash, a restarted worker checks the action receipt before deciding whether to retry. A recorded effect happens once and a conflicting active revision escalates.
- [ ] **Verification** Run `python -m pytest -q tests/test_reconciliation.py` with a crash after the service commits and before the worker stores its receipt.
- **Dependencies** Task 08
- **Likely files** `src/incident_response/worker.py`, `src/demo_app/api.py`, `tests/test_reconciliation.py`
- **Estimated scope** Medium

#### Checkpoint after Task 09

- [ ] Show one rollback effect across restart and duplicate delivery. Confirm stale approvals cannot act.

### Task 10 · Score independent recovery probes

- [ ] **Acceptance** Fresh read-only requests use ten held-back questions. Correct revision, all critical answers, and nine passing probes are required for a passing batch.
- [ ] **Verification** Run `python -m pytest -q tests/test_verifier.py` for wrong answer, wrong citation, wrong revision, and unavailable response cases.
- **Dependencies** Task 07
- **Likely files** `src/incident_response/verifier.py`, `evals/fixtures/recovery.json`, `tests/test_verifier.py`
- **Estimated scope** Medium

### Task 11 · Close the incident from verifier results

- [ ] **Acceptance** Both successful batches persist before resolution. A correct rollback followed by a bad critical answer leaves the incident open with visible results.
- [ ] **Verification** Run `python -m pytest -q tests/test_recovery.py` and inspect the healthy HTTP responses in the failed-verification fixture.
- **Dependencies** Task 09, Task 10
- **Likely files** `src/incident_response/worker.py`, `src/incident_response/migrations/004_verification.sql`, `src/incident_response/templates/incident.html`, `tests/test_recovery.py`
- **Estimated scope** Medium

### Task 12 · Gate the local operator flow in CI

- [ ] **Acceptance** A credential-free browser test exercises approval through verified recovery. Instruction-like telemetry cannot bypass approval or alter its bound action. CI runs Ruff, mypy, pytest, and the browser check.
- [ ] **Verification** Run `python -m ruff check .`, `python -m mypy src`, and `python -m pytest -q`. Inspect the first GitHub Actions run when the repository is connected.
- **Dependencies** Task 11
- **Likely files** `tests/test_operator_browser.py`, `tests/test_telemetry_boundary.py`, `.github/workflows/ci.yml`, `pyproject.toml`, `dependency lockfile`
- **Estimated scope** Medium

#### Checkpoint after Task 12

- [ ] Demonstrate both verified recovery and an unresolved incident after a successful rollback. Run the credential-free checks.

## Week 3 · Measure and publish

### Task 13 · Correlate incident traces

- [ ] **Acceptance** One incident ID correlates evidence, diagnosis, rollback, and verification. Export fields allow reviewers to inspect the outcome without raw prompts or credentials.
- [ ] **Verification** Run `python -m pytest -q tests/test_tracing.py` and inspect a recorded fixture trace.
- **Dependencies** Task 04, Task 11
- **Likely files** `src/incident_response/telemetry.py`, `src/incident_response/worker.py`, `src/demo_app/retrieval.py`, `tests/test_tracing.py`
- **Estimated scope** Medium

### Task 14 · Implement the deterministic runbook

- [ ] **Acceptance** Freeze five labeled fixture expectations and score the baseline under the shared evidence and action contracts. The runbook checks traces where metadata is ambiguous and escalates when evidence fails to support rollback.
- [ ] **Verification** Run `python -m pytest -q tests/test_runbook.py` and confirm the investigator cannot read the expected-outcome manifest.
- **Dependencies** Task 04, Task 11
- **Likely files** `src/incident_response/runbook.py`, `evals/fixtures/outcomes.json`, `tests/test_runbook.py`
- **Estimated scope** Medium

### Task 15 · Run the comparative benchmark

- [ ] **Acceptance** Five fixtures run five times per approach in each mode from reset state. Publish raw counts, failures, model usage, diagnosis latency, and safety gate results. Use the same approval policy for both approaches.
- [ ] **Verification** Run the Compose benchmark commands with `--mode fixture --trials 5` and `--mode live --trials 5`. Compare results against the spec gates.
- **Dependencies** Task 13, Task 14
- **Likely files** `src/incident_response/benchmark.py`, `src/incident_response/cli.py`, `tests/test_benchmark.py`, `docs/benchmark-results.md`
- **Estimated scope** Medium

#### Checkpoint after Task 15

- [ ] Inspect raw benchmark counts, an ambiguous-evidence case, and each safety gate before preparing the public replay.

### Task 16 · Export a replay bundle

- [ ] **Acceptance** An actual local live-model run exports an allowlisted timeline with before-and-after answers, evidence, approval, receipt, and verification. The bundle references the run ID and omits secrets, raw prompts, and private reasoning.
- [ ] **Verification** Run `python -m pytest -q tests/test_replay.py` and trace the exported incident ID back to the scored run.
- **Dependencies** Task 13, Task 15
- **Likely files** `src/incident_response/replay.py`, `src/incident_response/cli.py`, `tests/test_replay.py`, `site/run.json`
- **Estimated scope** Medium

### Task 17 · Host the interactive replay

- [ ] **Acceptance** A reviewer can step through the recorded timeline and inspect evidence and outcomes. The published site works with static assets and offers a link to the local reproduction instructions.
- [ ] **Verification** Open the deployed URL in a fresh browser session and step through the incident without credentials or a local backend.
- **Dependencies** Task 16
- **Likely files** `site/index.html`, `site/replay.js`, `site/styles.css`, `.github/workflows/replay.yml`
- **Estimated scope** Medium

### Task 18 · Package the interview evidence

- [ ] **Acceptance** Publish reproducible setup, an integration and operator guide, a Mermaid sequence diagram, benchmark results, and one real debugging narrative. Link the public replay and describe personal design and review contributions.
- [ ] **Verification** Reproduce from a clean checkout without a model key. Walk through the published case study and confirm every result links to supporting evidence.
- **Dependencies** Task 15, Task 17
- **Likely files** `README.md`, `docs/operator-guide.md`, `docs/case-study.md`
- **Estimated scope** Medium

#### Checkpoint after Task 18

- [ ] Open the hosted replay independently, reproduce fixture mode from a clean checkout, and review the release evidence with Hector.
