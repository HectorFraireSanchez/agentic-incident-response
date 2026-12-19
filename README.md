# Agentic Incident Response

A support app starts giving the wrong refund window after a deployment. Its API still returns HTTP 200, but customers see **14 days instead of 30**. This project detects the drop in answer quality, investigates which release caused it, and verifies that a human-approved rollback restores the correct answers.

**[Watch the interactive replay](https://hectorfrairesanchez.github.io/agentic-incident-response/)** · [Read the case study](docs/case-study.md) · [Inspect the benchmark](docs/benchmark-results.md)

The replay is a read-only recording of a real OpenAI model investigating the synthetic incident. You can inspect the evidence, recorded approval, rollback receipt, and recovery results in your browser. The local demo gives you the operator role and runs without an API key.

## What happens during an incident

1. **Detect wrong answers.** A Python checker asks ten known questions and compares the answers and policy sources with expected values. Three failures open one incident, even when every request succeeds.
2. **Investigate with evidence.** The agent reads release history, failed checks, and records showing which policy was retrieved for each request. It cites the records that support a rollback or escalates when the evidence is insufficient.
3. **Approve and roll back.** The operator authorizes one specific change. A separate worker checks the approval against the active release and records a rollback receipt so a restart can recover the outcome without repeating the change.
4. **Verify recovery.** A separate checker asks fresh questions that the investigator never sees. Each batch must serve the expected release, pass every critical check, and pass at least nine of ten checks. Two passing batches are required to close the incident.

The rollback switches the active revision of one synthetic app. The hosted site only serves recorded data.

## What this project demonstrates

| Engineering skill | Where to see it |
| --- | --- |
| **Agent design and tool calling** | The OpenAI Agents SDK gives one agent a read-only evidence tool, a call and time budget, and a structured Pydantic response. Python validates its citations and rollback target before creating a proposal. [Investigator](src/incident_response/investigator.py) |
| **Human approval and reliable execution** | FastAPI exposes the operator workflow. PostgreSQL stores the approval, action ID, and receipt. The worker reconciles a committed rollback after a crash. [Approval](src/incident_response/approval.py) · [Worker](src/incident_response/worker.py) |
| **AI evaluation and engineering judgment** | The benchmark compares the model with a rule-based runbook using the same evidence and workflow. An independent Python verifier scores answers and sources, including a case where rollback succeeds but recovery fails. [Benchmark](docs/benchmark-results.md) · [Verifier](src/incident_response/verifier.py) |
| **Observability and reproducible delivery** | OpenTelemetry correlates requests, incidents, and actions. Docker Compose runs the fixture. GitHub Actions checks it with pytest, Playwright, Ruff, and mypy. [Telemetry](src/incident_response/telemetry.py) · [CI](.github/workflows/ci.yml) |
| **AI-assisted development and review** | Spec-driven development turned requirements into testable tasks. Incremental implementation verified each task, and test-driven development became a requirement for applicable work beginning with Task 05. [Development process](docs/case-study.md#what-i-owned) |

## Run locally

With Git and Docker Compose installed and Docker running:

```sh
git clone https://github.com/HectorFraireSanchez/agentic-incident-response.git
cd agentic-incident-response
docker compose up --build -d --wait
docker compose exec platform python -m incident_response.cli demo --scenario stale-snapshot
```

1. Find `incident_id` in the second JSON record. Open `http://127.0.0.1:8000/incidents/<incident_id>` with that number.
2. Wait for `awaiting_approval` and refresh if needed. Review the cited evidence and the proposed change from `support-v2` to `support-v1`.
3. Enter the local fixture credential `local-fixture-operator` and choose **Approve rollback**. Return to the incident view and refresh to see the receipt, two passing recovery batches, and `resolved`.

Use `docker compose down` to stop the services. For evidence endpoints, additional scenarios, tests, and optional live-model setup with `.env.example`, see the [operator guide](docs/operator-guide.md).

## Results and trade-off

The live agent verified recovery in **5 of 5** trials of the main incident. Across five synthetic scenarios, both approaches matched every expected outcome: **25 of 25** for the live agent and **25 of 25** for the runbook. The live benchmark observed zero unauthorized rollback effects, duplicate rollback effects, or false recoveries.

The runbook matched the agent and was faster and cost no model calls. These results establish behavior on a small, fixed test suite. They leave open whether a model helps on incidents outside those scenarios. The [benchmark report](docs/benchmark-results.md) explains the shared scripted approval policy and reports cost, latency, and [raw live results](docs/benchmark-live-results.json).

## Explore the project

- [Case study](docs/case-study.md) walks through the design, crash recovery, and two bugs caught during testing.
- [Operator guide](docs/operator-guide.md) covers local operation and [replay export](docs/operator-guide.md#export-a-replay).
- [V1 spec](docs/specs/agentic-incident-response-v1.md), [implementation plan](tasks/plan.md), and [task checklist](tasks/todo.md) record the scope and release evidence.
