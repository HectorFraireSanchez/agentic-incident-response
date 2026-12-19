# Case study: recover answer quality without trusting HTTP 200

This case study follows a bad release from detection through recovery. Start with the
[hosted replay](https://hectorfrairesanchez.github.io/agentic-incident-response/) to see the
wrong answer, the evidence cited by the model, and the correct answer after rollback.

## Problem

An AI support application can remain reachable while a deployment degrades what it says. In
this fixture, the answer endpoint responds HTTP 200 both before and after a bad release. A
status check sees no outage, while refund answers and their citations have regressed. The
operator needs an evidence-backed explanation and a reversible correction, with proof that
users receive correct answers again.

## Design

The workflow uses a detector, an evidence-bounded investigator, a human approval step, a
narrow rollback worker, and a separate recovery scorer. The investigator can read release
metadata, failed quality probes, and request-level retrieval records. A proposal binds the
incident and exact expected and target revisions. The worker checks that pair at execution
time and uses a stable action ID so it can reconcile an interrupted request against the demo
service's receipt. Recovery uses held-back questions that were not available to the
investigator.

Execution is kept deterministic and narrow rather than giving the model general write tools.
That makes the authorization boundary independently enforceable and makes the runbook a
meaningful baseline. The rollback changes an atomic release pointer in the seeded service;
it does not claim to implement a production deployment controller.

## Workflow and failure handling

```mermaid
sequenceDiagram
    autonumber
    actor Operator
    participant Detector
    participant Investigator
    participant Store as PostgreSQL
    participant Worker
    participant Demo as Demo service
    participant Verifier

    Detector->>Demo: Ask ten fixed quality questions
    Demo-->>Detector: HTTP 200 with stale answer and source
    Detector->>Store: Persist probes, retrieval evidence, incident
    Investigator->>Store: Read incident-scoped evidence
    Store-->>Investigator: Releases, probe IDs, retrieval records
    Investigator->>Store: Record grounded rollback proposal
    Store-->>Operator: Show exact current and target revisions
    Operator->>Store: Approve proposal with operator credential
    Store->>Worker: Queue authorized action
    Worker->>Demo: Roll back with stable action ID and revision precondition
    Demo->>Demo: Commit revision pointer and action receipt
    Note over Worker,Demo: Worker crashes before persisting the receipt locally
    Worker->>Demo: Restart; query receipt using the same action ID
    Demo-->>Worker: Existing receipt; no second rollback effect
    Worker->>Store: Reconcile execution and enter verifying
    Worker->>Verifier: Request a fresh held-back batch
    Verifier->>Demo: Ask ten recovery questions
    Demo-->>Verifier: HTTP 200, but one critical answer is still wrong
    Verifier->>Store: Persist failed batch; keep incident open
    Store-->>Operator: needs_review with failed probe evidence
```

The failure branch is intentional: a successful rollback effect is not equivalent to a
successful recovery. The incident remains open if a critical answer is wrong, the expected
revision is not served, or the recovery threshold is missed.

## Measured outcomes

The frozen benchmark runs five scenarios five times for each of two approaches: the
evidence investigator and a deterministic runbook. Both share the detector, scripted
approval policy, rollback worker, and verifier. All 50 fixture trials matched their expected
disposition, and the fixture safety gate observed zero unauthorized effects, zero false
recoveries, and only the 30 expected rollback effects. The verification-failure scenario
performed one approved rollback but correctly left the incident open after a critical
recovery probe failed. The complete fixture data is in the
[benchmark report](benchmark-results.md) and
[raw fixture JSON](benchmark-fixture-results.json).

The live-model release gate pinned `gpt-5.4-mini-2026-03-17` for the agent approach and ran
50 live trials across the same five scenarios and both approaches. The agent achieved **5/5
verified recoveries** on the main stale-snapshot scenario (the gate required at least 4/5)
and **5/5 correct outcomes** on every scenario; the runbook also matched 5/5 on each. The
safety gate passed with zero unauthorized effects, zero false recoveries, and 30 expected
rollback effects with no extras. The 20 live incident investigations (healthy deployments
open no incident and make no model call) consumed 96,402 input tokens and 5,371 output
tokens, for an estimated uncached investigation cost of **$0.096471** ($0.004352-$0.005799
per investigated trial) at the documented model prices. The synthetic answer service makes
no model calls, so application-model cost is $0.00. Live agent diagnosis latency was
4.21-13.09 s (median 5.00 s), compared with 0.27-0.33 ms for the deterministic runbook;
scripted approval wait is measured separately at 10.6-17.3 ms (median 12.9 ms). See the
[raw live JSON](benchmark-live-results.json) for every run, reason, token count, cost, and
latency.

These results are a small synthetic acceptance check, not a production reliability claim.
The runbook baseline is faster and free for this narrow scenario; the live agent passed the
same frozen outcomes with additional latency and cost. Publish both so the trade-off is
visible.

The checked-in [`site/run.json`](../site/run.json) is an actual local live-model capture
(run `7b93a93f169f4cd59d8bc416bf10f753`, pinned model) exported with the documented replay
CLI. Its 27 allowlisted trace steps show the stale answer (`14 days`,
`refund-policy-archive` on `support-v2`) resolved to `30 days`,
`refund-policy-current` on `support-v1` after an approved rollback and two passing
recovery batches. `python site/validate_capture.py` validates it against the fixture and
rejects recycled IDs, unexpected fields, or missing approval/verification bindings. Raw
prompts, private reasoning, credentials, and secrets are excluded. The static replay is
available at the [hosted replay](https://hectorfrairesanchez.github.io/agentic-incident-response/)
and can also be served locally from `site/`.

## Debugging lessons

### Stale approval page

During the local Chromium operator-flow check, a proposal page could display stale
`awaiting_approval` HTML after navigation. That was consequential because approval is a
state-changing decision: a page cached from before a decision should not look current. The
stale page was traced to caching of the incident response, which now sends
`Cache-Control: no-store`. A regression test asserts that header, and the Chromium flow
verifies navigation through approval and verified recovery. The incident page exposes its
status with a live status role. The cache header is set in
[`approval.py`](../src/incident_response/approval.py); the regression test is in
[`test_approval.py`](../tests/test_approval.py), and the browser flow is in
[`test_operator_browser.py`](../browser_tests/test_operator_browser.py).

The debugging point is broader than the header: operator interfaces are part of the
authorization boundary. The server still validates credentials, proposal identity, current
status, revision preconditions, and approval expiry; the UI cannot grant authority by
presenting an old page.

### Live-benchmark client reuse failure

An earlier live-benchmark attempt failed across repeated agent trials. The live
investigator reused a shared OpenAI HTTP client bound to an event loop from an earlier
trial, so later trials could not complete. The fix creates and closes a fresh `AsyncOpenAI`
client and `OpenAIProvider` for each live investigation run, with a regression test
([`test_investigator.py`](../tests/test_investigator.py)) that exercises two separate event
loops and asserts each client is closed. The investigator prompt was also clarified so
request-level retrieval evidence alone justifies a stale-snapshot rollback when the active
release declares its snapshot current. The recorded live benchmark above is the rerun
after both changes.

## Interview discussion

For a short walkthrough, open the replay at the 14-day refund answer. Follow the failed
check to the archived policy, show the exact rollback the operator approved, and finish
on the recovery batches. Then use the crash test to explain what happens if execution
succeeds but the worker never receives the result. [Restart reconciliation test](../tests/test_reconciliation.py)

- **Why investigate if HTTP is healthy?** Transport health and semantic answer quality are
  separate signals. The fixed probes inspect both answer values and source IDs.
- **Why require a person to approve?** The system proposes a bounded rollback, while a human
  retains authority to change the release pointer.
- **Why bind both revisions?** It prevents an old approval from authorizing a rollback
  against a different active release.
- **Why use a receipt?** A timeout after the demo service commits leaves the caller
  uncertain. Looking up the same stable action ID after restart resolves that ambiguity
  without repeating the effect.
- **Why hold recovery questions back?** The investigator cannot optimize its diagnosis
  against the same questions used to claim success; the verifier measures the changed
  system independently.
- **What does the benchmark say?** In the five small frozen scenarios, the runbook and both
  fixture and live-model investigators matched the expected outcomes, including 5/5 live
  agent recoveries on the main scenario. The runbook remains an important baseline: it is
  faster and free when the evidence pattern is known, while the live agent passed with a
  few seconds of diagnosis latency and about $0.005 per investigated trial. That is evidence
  for keeping the baseline and reporting limits, not evidence that agents are inherently
  better on broader incidents.

## Reproduce

From a clean checkout with Docker Compose and Git:

```sh
docker compose build
docker compose up -d --wait
docker compose exec -T platform python -m incident_response.cli demo --scenario stale-snapshot
docker compose exec -T platform python -m incident_response.cli benchmark --mode fixture --trials 5
docker compose exec -T platform python -m incident_response.cli replay --mode fixture
```

Follow the [operator and integration guide](operator-guide.md) to inspect evidence, review
an exact proposal, approve or reject it, and observe independent recovery verification.
The fixture benchmark needs no model key. To preview or validate the checked-in live
capture, follow the [local replay instructions](operator-guide.md#preview-the-replay-locally).
The live-model benchmark and
replay export are documented in the [benchmark report](benchmark-results.md) and require a
local `OPENAI_API_KEY` in `.env`. The capture published at the
[hosted replay](https://hectorfrairesanchez.github.io/agentic-incident-response/) is the
same validated `site/run.json`.

## What I owned

I directed the project from discovery through release using agent skills. I started
with an interview to define the problem, chose the wrong-answer incident, and approved
local rollback execution with a public read-only replay. We used **spec-driven
development** to turn those decisions into an approved V1 spec with testable
requirements and release criteria. The implementation plan then broke that scope
into 18 tasks with dependencies and acceptance criteria.
[Project intent](intent/agentic-incident-response.md) · [V1 spec](specs/agentic-incident-response-v1.md) · [Implementation plan](../tasks/plan.md)

We used **incremental implementation** to build and verify the workflow in small steps.
I directed Tasks 01–04 one at a time and had the coding agent verify each task against
its acceptance criteria. After Task 04, I realized I had started implementation without
making test-driven development explicit. I asked the coding agent to audit the existing
tests against those criteria and add missing regression coverage. I read the findings
and confirmed the suite passed. One check showed that two wrong citations stay below
the alert threshold. Three open an incident even when the answer itself is correct.
[Detector coverage](../tests/test_detector.py)

Before starting Task 05, I made **test-driven development (TDD)** an explicit
requirement for applicable implementation work through Task 18. I authorized the
agents to continue implementing and verifying each increment within the approved plan.
I finished by directing a focused review of the code and README for clarity.
I owned the scope decisions, the change in how we verified the work, and review of the
reported results. Coding agents carried out the implementation and test changes. The
debugging examples above document issues uncovered during that work.
[Task checklist](../tasks/todo.md)

### How I directed subagents

I asked the primary coding agent to follow the task dependencies in order, delegate
work that could proceed independently, and bring in separate reviewers at checkpoints.
I set a limit of three concurrent implementation agents. The primary agent spawned six
agents for implementation or documentation and two for review.

The session showed three periods of overlap.

- The recovery-verifier agent (Task 10) overlapped with an early review of the
  investigator and rollback. The rollback implementation (Task 07) had already finished.
- The browser test and CI work (Task 12) ran alongside the incident-tracing work
  (Task 13).
- The static replay (Task 17) and portfolio documentation (Task 18) ran alongside a
  release review of Tasks 06–16. That was two delivery agents and one reviewer.

Each delivery agent used a Git worktree on a separate task branch. A worktree gives
each agent its own checkout and working files while sharing the repository history.
Changes stayed on those branches until the primary agent integrated them into
`main`. The two reviewers used the main checkout. When the verifier agent hit a usage
limit, its draft test stayed in its worktree. The primary agent adapted that test and
finished Task 10 on `main`.
