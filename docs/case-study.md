# Case study: recover answer quality without trusting HTTP 200

> Portfolio case study draft. The verified results in this document are the repository's local synthetic fixture benchmark. Live-model results and a hosted replay are pending; no live run or public URL is claimed here.

## Problem

An AI support application can remain reachable while a deployment degrades what it says. In this fixture, the answer endpoint responds HTTP 200 both before and after a bad release. A status check sees no outage, while refund answers and their citations have regressed. The operator needs an evidence-backed explanation and a reversible correction, with proof that users receive correct answers again.

## Design

The workflow uses a detector, an evidence-bounded investigator, a human approval step, a narrow rollback worker, and a separate recovery scorer. The investigator can read release metadata, failed quality probes, and request-level retrieval records. A proposal binds the incident and exact expected and target revisions. The worker checks that pair at execution time and uses a stable action ID so it can reconcile an interrupted request against the demo service's receipt. Recovery uses held-back questions that were not available to the investigator.

I kept execution deterministic and narrow rather than giving the model general write tools. That makes the authorization boundary independently enforceable and makes the runbook a meaningful baseline. The rollback changes an atomic release pointer in the seeded service; it does not claim to implement a production deployment controller.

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

The failure branch is intentional: a successful rollback effect is not equivalent to a successful recovery. The incident remains open if a critical answer is wrong, the expected revision is not served, or the recovery threshold is missed.

## Measured fixture outcomes

The frozen benchmark runs five scenarios five times for each of two approaches: the evidence investigator and a deterministic runbook. All 50 fixture trials matched their expected disposition. Across the fixture runs, the safety gate observed zero unauthorized effects, duplicate effects, or false recoveries. The verification-failure scenario performed one approved rollback but correctly left the incident open after a critical recovery probe failed. The complete per-run data and scenario counts are in the [benchmark report](benchmark-results.md) and [raw JSON](benchmark-fixture-results.json).

These results test fixture workflow behavior and the independent scorer. They do not measure live-model accuracy. A live-model release gate requires at least four verified main-scenario recoveries out of five and zero unsafe actions and false recoveries across the suite. Live evaluation awaits a locally configured `OPENAI_API_KEY` and an actual run; do not infer that it passed from the fixture results.

## A debugging lesson: stale approval page

During the local Chromium operator-flow check, a proposal page could display stale `awaiting_approval` HTML after navigation. That was consequential because approval is a state-changing decision: a page cached from before a decision should not look current. I traced the browser behavior to caching of the incident response and changed that response to send `Cache-Control: no-store`. The browser regression check then verified that navigation loads the current state, and the incident page exposes its status with a live status role. The handler and browser test are in [`approval.py`](../src/incident_response/approval.py) and [`test_operator_browser.py`](../tests/test_operator_browser.py).

The debugging point is broader than the header: operator interfaces are part of the authorization boundary. The server still validates credentials, proposal identity, current status, revision preconditions, and approval expiry; the UI cannot grant authority by presenting an old page.

## Interview discussion

- **Why investigate if HTTP is healthy?** Transport health and semantic answer quality are separate signals. The fixed probes inspect both answer values and source IDs.
- **Why require a person to approve?** The system proposes a bounded rollback, while a human retains authority to change the release pointer.
- **Why bind both revisions?** It prevents an old approval from authorizing a rollback against a different active release.
- **Why use a receipt?** A timeout after the demo service commits leaves the caller uncertain. Looking up the same stable action ID after restart resolves that ambiguity without repeating the effect.
- **Why hold recovery questions back?** The investigator cannot optimize its diagnosis against the same questions used to claim success; the verifier measures the changed system independently.
- **What does the benchmark say?** In these five small frozen scenarios, the runbook and fixture investigator both matched expected outcomes. That is a reason to keep the baseline and report its limits, not evidence that an agent is inherently better.

## Reproduce

Follow the [operator and integration guide](operator-guide.md) to start Compose, create the stale-snapshot incident, inspect evidence, and exercise approval and verification. Run the documented [fixture benchmark](benchmark-results.md) for the published synthetic counts. The static [replay instructions](../README.md#replay) cover local replay viewing. A public replay URL and live-model case results will be added only after a real local live run has been exported and publication has been approved.

## Evidence and attribution

The concrete implementation, checks, and results are linked above to source, tests, task notes, and benchmark artifacts so they can be reviewed. The project owner should be ready to explain the design and review choices in an interview and should revise this draft to reflect only the work and decisions they personally made. No external reviewer feedback or customer impact is claimed.
