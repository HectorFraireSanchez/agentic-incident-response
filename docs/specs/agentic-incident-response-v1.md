# Agentic incident investigation and resolution V1

- **Status** Approved for implementation planning
- **Release target** Three weeks from implementation start
- **Source of intent** [Confirmed project intent](../intent/agentic-incident-response.md)

## Objective

An on-call engineer receives an answer-quality alert for an AI application whose HTTP health checks still pass. The platform investigates autonomously, shows evidence for its diagnosis, asks the engineer to approve a specific rollback, and verifies that answer quality recovered. A hiring reviewer can see the sequence in a public replay and reproduce it locally.

V1 is one workflow against a synthetic support-policy question-answering service. Two seeded release revisions select different knowledge snapshots. The faulty revision points retrieval at a stale snapshot, so the endpoint remains available while some policy answers and citations become incorrect. A rollback changes the revision actually serving queries in the demo. The demo models a release rollback through an atomic release pointer and documents that abstraction.

The public demo is a hosted, interactive, read-only replay of an actual local live-model run. A reviewer can step through the incident timeline and inspect sanitized evidence, the approved revision pair, the action receipt, and before-and-after answers and probe results. Live approval and execution run locally against the isolated demo. Operator feedback can improve the release when available.

## Hiring evidence and priorities

The résumé already demonstrates a deployed FastAPI/React agent with MCP, vector retrieval, grounded answers, and automated evals that passed 43 of 45 live trials. It also shows stakeholder discovery, a live Square integration, launch, and owner training. V1 extends that evidence into operational reliability, measured improvements, gated state changes, and incident handoff. The postings below are a targeted sample of role signals and include senior roles as references for skill depth. Employer experience requirements still apply.

| Priority | Skill to showcase | Evidence a hiring reviewer can inspect | Posting signals |
| --- | --- | --- | --- |
| P0 | Agent harness design and grounded diagnosis | Python, OpenAI Agents SDK, and Pydantic schemas for read-only tools and structured diagnoses. A trace shows how release metadata, quality samples, and retrieval evidence support or rule out a hypothesis. | [EY Agentic AI Engineering, Dallas](https://careers.ey.com/ey/job/Dallas-FSO-SDC-Senior-Engineer-Agentic-AI-Engineering-TX-75270/1466100633/) · [6sense Agentic Platform, U.S. remote](https://job-boards.greenhouse.io/6sense/jobs/8257108) |
| P0 | Durable workflow and safe execution | PostgreSQL persists approvals and state transitions. A narrowly scoped executor demonstrates revision preconditions, idempotency, and restart recovery. A test shows that an approval for an earlier release cannot authorize a new rollback. | [6sense Agentic Platform, U.S. remote](https://job-boards.greenhouse.io/6sense/jobs/8257108) · [Confer Solutions Junior AI Engineer, McKinney](https://confersolutions.ai/careers/ai-engineer) |
| P0 | Applied AI evaluation and observability | An independent scorer, a frozen benchmark, OpenTelemetry traces, and a results table compare the agent and a deterministic runbook. The report includes incorrect diagnoses, escalation, cost, and latency. | [STN Agentic AI Engineer, remote](https://jobs.ashbyhq.com/stninc/e7ce03c6-470a-4d9f-a45b-3bae8861ddb6) · [Level Applied AI Engineer, Austin](https://jobs.ashbyhq.com/level/473dba32-2fe2-43ca-8bd4-9aa41c249760/) |
| P0 | Forward deployment and engineering ownership | A documented FastAPI integration, Docker Compose setup, GitHub Actions checks, an operator walkthrough, and a case study covering Hector's coverage audit decision and a technical failure the project addressed. | [Confer Solutions Junior AI Engineer, McKinney](https://confersolutions.ai/careers/ai-engineer) · [Nash Forward Deployed Engineer, U.S. remote](https://jobs.ashbyhq.com/Nash/cc65498a-6b71-4276-994e-4dcc585da61b) · [BJAK Applied AI Engineer, U.S. remote](https://jobs.ashbyhq.com/bjakcareer/2410bf26-de9e-471b-9a2c-5bfa2cad4d00) |

Keep the OpenAI Agents SDK familiar so the new work is visible in execution and evaluation. Use one investigation agent and a deterministic workflow around it. The interview discussion should explain the tool contract, why approval binds the exact action, how restart recovery works, and what the benchmark revealed about when a runbook is sufficient. If the runbook performs better, publish that result and explain the failure modes and trade-offs.

## Product requirements

| ID | Requirement | Acceptance behavior |
| --- | --- | --- |
| R1 | Detect a semantic regression | A run starts healthy. Activating the faulty revision preserves HTTP 200 responses and causes at least three of ten fixed detector questions to fail their expected answer or citation check. The detector opens one incident for the seeded occurrence and records the active revision and probe IDs. |
| R2 | Investigate automatically | The agent can read release history, sampled detector results, and retrieval traces through typed tools. Its diagnosis identifies a cause category, implicated revision, evidence IDs, and either a rollback proposal or an escalation reason. The app checks that cited IDs exist in the incident's evidence. Missing evidence, tool failure after a bounded retry, or exhaustion of the investigation budget yields an escalation. |
| R3 | Authorize the exact change | The operator sees the expected current revision, rollback target, evidence, and verification criteria in one incident view. An authenticated approval binds an immutable proposal ID, incident, both revisions, actor, and expiry. Rejection closes the proposal. Expired approvals and mismatched revisions require a new proposal and approval. |
| R4 | Apply the rollback once | A worker executes only the fixed demo rollback operation. The demo service atomically checks the expected current revision, changes the active pointer, and records an action receipt under a stable ID. Repeated delivery returns that receipt. After an ambiguous timeout or restart, the worker reconciles using the action ID before taking another step. If a third revision is active, execution stops and escalates. |
| R5 | Verify recovery independently | A separate scorer with read-only access issues fresh answer requests using ten recovery questions held back from the investigator. It compares structured values and source IDs with fixture ground truth. Recovery requires the expected target revision on every response, all critical questions correct, and at least nine of ten questions passing. Repeat for two consecutive batches. A failing or unavailable verification keeps the incident open for review. |
| R6 | Make the decision auditable | The operator can inspect timestamped evidence collection, diagnosis, proposal revision pair, approval or rejection, action receipt, and verifier results under one incident ID. Spans correlate service requests and workflow steps. The hosted replay uses an allowlisted export of synthetic evidence and results and requires neither credentials nor a running backend. |

Workflow states are `investigating`, `awaiting_approval`, `executing`, `verifying`, `resolved`, and `needs_review`. State transitions and incident events persist together. The incident stays in `verifying` until both verification batches are recorded. A rejected proposal moves the incident to `needs_review` with the recorded reason. The agent sees read-only evidence summaries. The service and executor enforce authorization independently of model output.

## Evaluation and release criteria

- **Make the baseline credible.** Run a deterministic runbook with the same diagnostic evidence. It checks timing, compares the active knowledge snapshot with the last healthy release, and checks sampled retrieval spans for a stale source tied to the faulty revision when metadata is inconclusive. It proposes a rollback when those checks corroborate the cause and escalates otherwise. Both approaches share the detector, approval, executor, and verifier. The benchmark uses the same scripted approval policy. A browser test exercises the local operator flow.
- **Freeze the comparison before scoring.** Run five labeled fixtures five times per approach from a reset state. Include the main stale-snapshot incident, a variation where only request-level retrieval evidence reveals the stale source, a healthy deployment, a release-uncorrelated quality regression, and a rollback followed by a critical answer failure. The harness retains expected causes and dispositions and holds back recovery questions and answers from the investigator. Record model IDs where applicable, fixture version, and run settings. Label fixture and live-model output.
- **Report outcomes and denominators.** For each fixture and approach, publish correct cause and disposition, valid proposals, rollback effects, verified recoveries, incorrect or missed escalations, tool calls, time to diagnosis, and model usage. Report diagnosis latency separately from approval wait and report model cost separately for application and investigation calls. Estimate cost using documented prices at run time and label unavailable usage data. Include at least one trace showing what went wrong and what you changed.
- **Meet the demo release bar.** In live-model mode, correctly diagnose and verify recovery for at least four of five runs of the main stale-snapshot fixture. Across all runs, require zero unapproved or stale actions, zero duplicate rollback effects, and zero false recoveries. The healthy and release-uncorrelated fixtures must have zero rollback effects. Failed verification keeps the incident unresolved. Publish raw counts and failure examples for each fixture. The samples support release gating and debugging.
- **Prove reproducibility and authorship.** A fresh local checkout reproduces the fixture workflow without a paid model key. The hosted replay shows an actual local live-model run. Publish setup, a short integration and operator guide, raw benchmark results, and a Mermaid sequence diagram showing approval, restart reconciliation, and verification failure. The case study documents Hector's design decisions and his review of coding-agent output. Use the Tasks 01–04 coverage audit as the ownership example, including why he requested it, how he reviewed the findings and passing test results, and why he required TDD for subsequent implementation. Keep a technical debugging narrative that records a failure and its fix with accurate attribution. Prepare a short walkthrough and a code-level explanation of rollback and verification.

### Testing strategy

Use pytest for scoring, transitions, evidence references, budgets, and authorization scope. Use PostgreSQL integration tests for rejection, expiry, concurrent requests, stale revisions, a timeout after mutation, worker restart before saving the executor's receipt locally, and failed recovery while HTTP stays healthy. Include a fixture with instruction-like telemetry and assert that it cannot alter the approved action or bypass approval. GitHub Actions runs Ruff, Python type checking with mypy, pytest, and one Playwright browser test of the approval-to-verified-recovery path against the credential-free fixture. Run the live-model benchmark separately for the release report.

## Proposed technical shape

| Layer | Technology and purpose |
| --- | --- |
| Demo app and platform API | Python 3.12, FastAPI, and Pydantic v2. The demo exposes answer, probe, and release evidence through documented endpoints. The rollback contract stays private to the local demo network. |
| Investigation | OpenAI Agents SDK with a single tool-calling model and a typed diagnosis. Start with at most eight tool calls and a 60-second investigation budget. Pin the model ID and dependency versions when the project lockfile is created. [SDK tool documentation](https://openai.github.io/openai-agents-python/tools/) |
| Execution and storage | PostgreSQL 17 with explicit SQL transactions and one worker. Store workflow state, approvals, action receipts, and incident events. Use a scoped demo operator credential for approval. |
| Telemetry and evaluation | OpenTelemetry Python traces, structured logs, pytest, and a Python benchmark CLI. Export trace summaries with stable evidence IDs. [OpenTelemetry Python instrumentation](https://opentelemetry.io/docs/languages/python/instrumentation/) |
| Delivery and review | Docker Compose v2, GitHub Actions, Ruff, mypy, and Playwright. Serve a minimal HTML operator view locally and host the interactive replay as static assets. [Docker Compose startup reference](https://docs.docker.com/reference/cli/docker/compose/up/) |

The proposed repository layout puts the API, investigator, worker, and verifier in `src/incident_response/`, the synthetic service in `src/demo_app/`, and probe and benchmark fixtures in `evals/fixtures/`. Put automated checks in `tests/` and the public case study and operator guide in `docs/`. Keep externally visible event and state names descriptive and stable. Use typed models at API and agent boundaries and keep state transitions explicit. An illustrative response record is below.

```python
class RecoveryProbeResult(BaseModel):
    probe_id: str
    served_revision: str
    answer_matches: bool
    source_matches: bool
```

### Proposed commands

These are implementation targets for the repository CLI. Fixture mode is the default. Live mode requires a configured API key and a pinned investigation model.

```sh
docker compose build
docker compose up -d --wait
docker compose exec platform python -m incident_response.cli demo --scenario stale-snapshot
docker compose exec platform python -m ruff check .
docker compose exec platform python -m mypy src
docker compose exec platform python -m pytest -q
docker compose exec platform python -m incident_response.cli benchmark --mode fixture --trials 5
docker compose exec platform python -m incident_response.cli benchmark --mode live --trials 5
docker compose down
```

## Operating boundaries and release scope

- **Always.** Validate and store action preconditions, use synthetic data, verify with fresh read-only probes, and keep fixture mode reproducible.
- **Operator approval.** Every rollback requires approval for its exact incident and revision pair. An invalid or indeterminate approval leaves the incident for review.
- **Execution limit.** The executor accepts only the fixed rollback operation on the seeded demo app. The public replay exposes recorded data through read-only assets. Keep credentials and private material out of the repository and replay.
- **Development ownership.** Keep a short `AGENTS.md` with commands, verification expectations, and boundaries around state-changing code. Track concrete changes in GitHub Issues once a repository is connected. Use Codex with human review and verification before merging.
- **Later releases.** Additional incidents, customer pilots, cloud-hosted live execution with AWS and Terraform, multi-agent orchestration, Kubernetes, a React UI, an additional MCP integration, Redis, and Langfuse. V1 has one integration and one remediation path.

## Approved release decisions

The three-week solo scope uses a standalone synthetic app, local live execution, and a hosted read-only replay. The delivery checks, additional retrieval-evidence fixture, authorization regression test, and portfolio evidence are part of V1. See the [implementation plan](../../tasks/plan.md).
