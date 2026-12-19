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
- [x] **Verification** Investigator tests and fixture CLI passed in Compose. Live verification with pinned `gpt-5.4-mini-2026-03-17` passed through interactive local investigation, the live benchmark, and the live replay capture.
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

- [x] Inspected a live-model diagnosis and manually approved a proposal through verified recovery; a separate fixture proposal was rejected and its stored decision inspected.

## Week 2 · Act and verify

### Task 07 · Implement the demo rollback contract

- [x] **Acceptance** A single database transaction checks the expected revision and expiry, switches the pointer, and saves a receipt. Exact duplicates return the receipt and conflicting actions are refused.
- [x] **Verification** Seven PostgreSQL tests passed, including stale revisions, expired requests, and concurrent duplicate delivery. The integrated Compose suite passed.
- **Dependencies** Task 02
- **Likely files** `src/demo_app/releases.py`, `src/demo_app/migrations/003_receipts.sql`, `tests/test_rollback.py`
- **Estimated scope** Medium

### Task 08 · Execute an approved rollback

- [x] **Acceptance** The worker checks the stored approval and expiry, persists an action ID before dispatch, and records the result. Invalid approval and stale revision cases leave the release unchanged.
- [x] **Verification** Five PostgreSQL worker scenarios and the full Compose suite passed.
- **Dependencies** Task 06, Task 07
- **Likely files** `src/incident_response/worker.py`, `src/incident_response/approval.py`, `src/incident_response/migrations/003_actions.sql`, `tests/test_worker.py`
- **Estimated scope** Medium

### Task 09 · Reconcile interrupted execution

- [x] **Acceptance** A restarted worker checks the existing receipt before retrying. A newer active revision escalates with the original receipt attached.
- [x] **Verification** Terminated a real worker process after the service committed and before the platform stored the receipt. Both restart scenarios passed with exactly one database effect.
- **Dependencies** Task 08
- **Likely files** `src/incident_response/worker.py`, `src/demo_app/api.py`, `tests/test_reconciliation.py`
- **Estimated scope** Medium

#### Checkpoint after Task 09

- [x] Verified a single rollback effect across process death and duplicate delivery. Expired and stale approvals did not change the revision.

### Task 10 · Score independent recovery probes

- [x] **Acceptance** A separate verifier queries ten held-back questions and requires the correct revision on every response, all critical answers, and at least nine passing probes.
- [x] **Verification** Tested the demo API and wrong citation, wrong revision, unavailable result, critical failure, and the nine-of-ten boundary. The full Compose suite passed.
- **Dependencies** Task 07
- **Likely files** `src/incident_response/verifier.py`, `evals/fixtures/recovery.json`, `tests/test_verifier.py`
- **Estimated scope** Medium

### Task 11 · Close the incident from verifier results

- [x] **Acceptance** Two successful batches persist before resolution. A successful rollback with a failing critical answer remains open with visible verification results.
- [x] **Verification** PostgreSQL, HTTP, and concurrent worker tests passed for both outcomes. The failing critical answer was observed through an HTTP 200 response path.
- **Dependencies** Task 09, Task 10
- **Likely files** `src/incident_response/worker.py`, `src/incident_response/migrations/004_verification.sql`, `src/incident_response/templates/incident.html`, `tests/test_recovery.py`
- **Estimated scope** Medium

### Task 12 · Gate the local operator flow in CI

- [x] **Acceptance** The credential-free Chromium flow exercises approval through verified recovery. The telemetry test rejects directions embedded in evidence. GitHub Actions is configured for Ruff, mypy, pytest, and Chromium.
- [x] **Verification** Local Chromium and static checks passed, including on the clean-snapshot reproduction. Hosted GitHub Actions CI passed on commits `60034ba` and `5e91fb5` (latest run `50431047631`).
- **Dependencies** Task 11
- **Likely files** `browser_tests/test_operator_browser.py`, `tests/test_telemetry_boundary.py`, `.github/workflows/ci.yml`, `pyproject.toml`, `dependency lockfile`
- **Estimated scope** Medium

#### Checkpoint after Task 12

- [x] The credential-free checks verified both recovery and the critical-answer failure after a successful rollback.

## Week 3 · Measure and publish

### Task 13 · Correlate incident traces

- [x] **Acceptance** Incident, request, and action IDs correlate retrieval, diagnosis, approval, rollback, and verification through OpenTelemetry hooks and a stored allowlisted timeline.
- [x] **Verification** The tracing integration test inspected a real isolated fixture trace and verified that private fields are excluded.
- **Dependencies** Task 04, Task 11
- **Likely files** `src/incident_response/telemetry.py`, `src/incident_response/worker.py`, `src/demo_app/retrieval.py`, `tests/test_tracing.py`
- **Estimated scope** Medium

### Task 14 · Implement the deterministic runbook

- [x] **Acceptance** Five frozen outcomes define the benchmark scenarios. The deterministic runbook uses incident timing, release metadata, and retrieval tied to a failed quality probe.
- [x] **Verification** The full Compose suite passed, including runbook timing and frozen outcome tests. The investigator exposes only incident evidence through its tool.
- **Dependencies** Task 04, Task 11
- **Likely files** `src/incident_response/runbook.py`, `evals/fixtures/outcomes.json`, `tests/test_runbook.py`
- **Estimated scope** Medium

### Task 15 · Run the comparative benchmark

- [x] **Acceptance** Five fixtures run five times per approach in each mode from reset state. Publish raw counts, failures, model usage, diagnosis latency, and safety gate results. Use the same approval policy for both approaches.
- [x] **Verification** Both fixture (50/50 correct, safety gate passed) and live (50/50 correct, `live_recovery_gate_passed: true`, safety gate passed) benchmarks passed. Raw results and cost/latency summaries are under `docs/`.
- **Dependencies** Task 13, Task 14
- **Likely files** `src/incident_response/benchmark.py`, `src/incident_response/cli.py`, `tests/test_benchmark.py`, `docs/benchmark-results.md`
- **Estimated scope** Medium

#### Checkpoint after Task 15

- [x] Inspected raw benchmark counts for both modes, ambiguous-evidence cases, and each safety gate; results are documented in `docs/benchmark-results.md`.

### Task 16 · Export a replay bundle

- [x] **Acceptance** An actual local live-model run exports an allowlisted timeline with before-and-after answers, evidence, approval, receipt, and verification. The bundle references the run ID and omits secrets, raw prompts, and private reasoning.
- [x] **Verification** Exported and validated a real live-model capture in `site/run.json` (run `7b93a93f169f4cd59d8bc416bf10f753`, 27 trace steps, UTF-8 without BOM) with `python site/validate_capture.py`. Replay tests pass, including validation and a labeled fixture fallback bundle.
- **Dependencies** Task 13, Task 15
- **Likely files** `src/incident_response/replay.py`, `src/incident_response/cli.py`, `tests/test_replay.py`, `site/run.json`
- **Estimated scope** Medium

### Task 17 · Host the interactive replay

- [x] **Acceptance** A reviewer can step through the recorded timeline and inspect evidence and outcomes. The published site works with static assets and offers a link to the local reproduction instructions.
- [x] **Verification** Local Chromium keyboard and mobile checks passed for the checked-in live capture and the fixture fallback, including on the clean snapshot. The Pages workflow (run `50431390141`) deployed the validated capture to <https://hectorfrairesanchez.github.io/agentic-incident-response/> after the repository was made public with Hector's approval; the page, CSS, JS, and `run.json` returned HTTP 200, and the served `run.json` hash matches the checked-in capture.
- **Dependencies** Task 16
- **Likely files** `site/index.html`, `site/replay.js`, `site/styles.css`, `.github/workflows/replay.yml`
- **Estimated scope** Medium

### Task 18 · Package the interview evidence

- [ ] **Acceptance** Publish reproducible setup, an integration and operator guide, a Mermaid sequence diagram, benchmark results, and one real debugging narrative. Link the public replay and describe Hector's design decisions and coverage audit review.
- [x] **Verification** The README, operator guide, and case study cover reproduction, live results, the Mermaid sequence diagram, debugging narratives, and a short walkthrough. A clean Git clone at `8caef63` passed the credential-free suite. The public replay is linked, and the case study now records Hector's confirmed scope decisions and review of the Tasks 01–04 coverage audit and passing results.
- **Publication** Hector approved the coverage audit as the ownership example. Close acceptance after verifying that the revised case study is publicly readable on GitHub.
- **Dependencies** Task 15, Task 17
- **Likely files** `README.md`, `docs/operator-guide.md`, `docs/case-study.md`
- **Estimated scope** Medium

#### Checkpoint after Task 18

- [ ] Fixture mode was reproduced from a clean checkout at `8caef63`, including the browser suite and 50-run fixture benchmark. The hosted replay was inspected, and Hector's confirmed contributions are recorded. Close this checkpoint after verifying the public case study.

## Public portfolio readiness review

- [x] Compared the spec, checklist, implementation, benchmark reports, capture, and hosted replay. Benchmark claims match the raw fixture and live JSON: 50/50 correct in each mode, safety gates passed, zero unauthorized effects and false recoveries, and the documented token, cost, and latency totals.
- [x] Confirmed `.env.example` is tracked, `.env` is ignored and absent from Git history, and no tracked file or history entry matches common API-key/private-key patterns. The local `.env` remains untracked.
- [x] Fixed the broken case-study link to the Chromium test, removed unconfirmed first-person contribution claims, added regression coverage for the incident page's `Cache-Control: no-store` header, and made replay publication reject a byte-order mark.
- [x] Simplified the README for a first-time reviewer and moved detailed live-replay export instructions into the operator guide.
- [x] Verification after the review changes: `ruff check .` passed; `mypy src` passed (17 source files); `pytest -q` passed (62 tests); `pytest -q browser_tests` passed (4 tests); `python site/validate_capture.py` passed.
- [x] Hector confirmed his personal contributions. The case study records his role in directing and reviewing the work, and Task 18 records the remaining acceptance items.

### Follow-up portfolio audit

- [x] Cross-checked V1 requirements R1–R6 against Tasks 01–17, the workflow code, tests, and release artifacts. The recorded benchmarks support the README claims of 25/25 correct trials for each live-mode approach and 5/5 verified recoveries for the agent on the main scenario.
- [x] Reworked the README around the incident, a browser-first demo link, a key-free quick start, and links from each Agentic Engineer skill to its implementation or evaluation. Added a short interview walkthrough to the case study and restored the README anchor used by the published replay.
- [x] Hardened the Pages capture validator to reject invalid values in allowed fields. Five new regression cases failed before the fix and passed afterward. The checked-in replay still validates. Confirmed that Git ignores `.env` and that the hosted replay returns HTTP 200 with a capture matching the checked-in file.
- [x] Built and started an isolated Compose stack without an API key. The full pytest suite (67 tests), Chromium (4 tests), Ruff, mypy (17 source files), replay validator, and a local documentation link check passed. The browser suite exercised the local operator walkthrough and both replay modes.
