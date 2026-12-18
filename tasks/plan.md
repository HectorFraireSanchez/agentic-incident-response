# V1 implementation plan

[Approved product spec](../docs/specs/agentic-incident-response-v1.md) · [Task checklist](todo.md)

## Release outcome

In three weeks, ship a reproducible incident from HTTP 200 with wrong answers through evidence-backed diagnosis, operator-approved rollback, and independent verification. The local stack runs both a repeatable fixture and an opt-in live model. The public site lets a hiring reviewer inspect a recorded live-model run and the evidence behind its outcome.

## Architecture decisions

- Use FastAPI and Pydantic for typed contracts across the synthetic app, investigator, executor, and verifier. Keep one read-only investigation agent and a deterministic runbook with access to the same evidence.
- Use PostgreSQL for incident state and release receipts. Persist the platform action ID before dispatch. The demonstration service commits the revision change with its receipt in one transaction. The worker checks that receipt first after a restart.
- Keep the verifier on the answer endpoint with held-back expectations. Two passing batches gate resolution. Persist each batch so the reason for an unresolved incident remains visible.
- Use Docker Compose for local execution and an allowlisted JSON export for the hosted replay. GitHub Pages is the proposed host. Keep the replay export portable so an existing static host can serve it if Pages is unavailable.
- Maintain the ordered checklist in this repository. There is no Git remote or connected issue tracker configured here. Once a GitHub repository is connected, use GitHub Issues to track concrete changes and link them back here.

## Dependency graph

```mermaid
flowchart TD
    A[Local stack and versioned service] --> B[Quality detector and evidence]
    B --> C[Investigator and proposal approval]
    A --> D[Rollback contract and action receipt]
    C --> E[Approval-bound executor and restart recovery]
    D --> E
    D --> F[Independent verifier]
    E --> G[Auditable incident closeout and CI]
    F --> G
    G --> H[Traces and comparison against runbook]
    H --> I[Live benchmark and replay export]
    I --> J[Hosted replay and portfolio case study]
```

## Sequence and checkpoints

| Target | Tasks | Evidence at the checkpoint |
| --- | --- | --- |
| Week 1, first half | 01–03 | Healthy Compose boot and an incident triggered by wrong answers with HTTP 200. |
| Week 1, second half | 04–06 | Evidence contract, one real model call, and an authenticated approval decision. |
| Week 2, first half | 07–09 | Actual revision change with one recorded effect across duplicate delivery and worker restart. |
| Week 2, second half | 10–12 | Successful and unsuccessful verification paths. Credential-free lint, typing, integration, and browser checks. |
| Week 3, first half | 13–15 | Correlated traces and published raw benchmark counts for both approaches, with spec gates evaluated. |
| Week 3, second half | 16–18 | Hosted replay of a live run, fresh-checkout reproduction, and a case study linked to the evidence. |

Implement in checklist order by default. The rollback contract can start once the versioned app works, and the verifier can be developed against that contract while restart behavior is being checked. Keep schema migrations and changes to shared workflow transitions sequential. Once the export schema is stable, the replay view and the written case study can proceed independently.

## Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| A successful rollback is mistaken for recovery | Exercise a fixture whose critical answer stays wrong after the expected revision is restored. Require independently observed quality before resolving. |
| A crash repeats an action | Test the gap between the service committing the change and the worker recording the receipt. Recover by action ID and escalate on a conflicting revision. |
| The benchmark flatters the agent | Freeze outcomes and inputs, give the runbook access to the same traces, publish every run, and report costs and failures by scenario. Treat the small sample as a demo acceptance check. |
| Model or hosting setup consumes the release window | Try a live diagnosis in week one. Keep fixture mode free of credentials and static hosting independent of the live stack. Verify account access before the publishing checkpoint. |
| Interview evidence becomes a list of technologies | Save a concrete debugging example during implementation and explain the observed failure, the design choice, and the test that verifies the fix. |

The decisions that can wait until implementation are the pinned model and budget for the live benchmark, and the repository and hosting destination for publication. These do not block local development. Review this plan before starting Task 01.
