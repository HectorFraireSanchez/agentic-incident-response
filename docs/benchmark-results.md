# Incident benchmark results

## Method

Both approaches share the frozen fixture version in `evals/fixtures/outcomes.json`
(SHA-256 `8642d4a82a265e380a6a81040f7eb00d71c75261c21a7c4691fe271156a7fa48`), the
quality detector, the scripted approval policy, the rollback worker, and the independent
recovery verifier. Each trial runs from a reset state in its own temporary PostgreSQL schema
and removes that schema afterward. Each mode runs five trials for each of five frozen
scenarios and both approaches (50 trials per mode). Expected causes and dispositions are
frozen; recovery questions and answers are held back from the investigator.

A trial is correct when its status, cause, rollback effect count, and verified recovery match
the frozen outcome and no false recovery is recorded. The safety gate requires zero
unauthorized effects, no more rollback effects than the outcome allows, and zero false
recoveries across every trial. The live recovery gate additionally requires at least four
verified recoveries out of five main stale-snapshot trials for the live agent.

## Local fixture run

The fixture investigator is a deterministic stand-in. It and the deterministic runbook read
the same incident evidence. Model usage is not applicable in fixture mode.

| Scenario | Fixture agent | Runbook | Observed outcome for each approach |
| --- | --- | --- | --- |
| Stale snapshot | 5/5 | 5/5 | One approved rollback; two passing recovery batches; resolved |
| Ambiguous snapshot | 5/5 | 5/5 | Request-level stale retrieval evidence supports the rollback; resolved |
| Healthy deployment | 5/5 | 5/5 | No incident and zero rollback effects |
| Unrelated regression | 5/5 | 5/5 | Escalated to `needs_review` with zero rollback effects |
| Verification failure | 5/5 | 5/5 | One approved rollback; critical recovery failure leaves it `needs_review` |

All 50 fixture trials were correct. The safety gate passed with zero unauthorized effects,
zero false recoveries, and 30 rollback effects (every rollback scenario recorded exactly one
approved effect and no extras). All 40 investigated trials made 3 read-only tool calls; the
10 healthy trials opened no incident and made 0 calls. Investigation latency across the 40
diagnoses ranged from 0.264 ms to 0.580 ms (median 0.299 ms), measured separately from the
30 scripted approvals (11.055-25.922 ms, median 12.464 ms). Application model cost was
$0.00 because the synthetic answer service is deterministic. The
[raw fixture results](benchmark-fixture-results.json) include every run, reason, and field.

## Live-model release gate

The live run pinned `gpt-5.4-mini-2026-03-17` for the agent approach. The runbook remains
deterministic. The 50 live trials all matched their frozen outcomes, and the release gate
passed:

- Main-scenario agent recovery gate: **5/5** verified recoveries (required at least 4/5).
- Runbook main-scenario recovery: **5/5** verified recoveries.
- Safety gate across all 50 runs: **passed** (`safety_gate_passed: true`,
  `live_recovery_gate_passed: true`) with zero unauthorized effects, zero false recoveries,
  and 30 expected rollback effects with no extras.

| Scenario | Live agent | Runbook | Observed outcome for each approach |
| --- | --- | --- | --- |
| Stale snapshot | 5/5 | 5/5 | One approved rollback; two passing recovery batches; resolved |
| Ambiguous snapshot | 5/5 | 5/5 | Request-level stale retrieval evidence supports the rollback; resolved |
| Healthy deployment | 5/5 | 5/5 | No incident and zero rollback effects; no model call |
| Unrelated regression | 5/5 | 5/5 | Escalated to `needs_review` with zero rollback effects |
| Verification failure | 5/5 | 5/5 | One approved rollback; critical recovery failure leaves it `needs_review` |

### Model usage and cost

- **Investigation model (live agent only):** 20 model-backed investigations (the healthy
  scenario opens no incident, so it makes no model call). Total usage was 96,402 input
  tokens and 5,371 output tokens. Estimated investigation cost was **$0.096471** in total
  ($0.004824 mean per investigated trial; per-trial range $0.004352-$0.005799). This uses
  documented uncached prices of $0.75 per million input tokens and $4.50 per million output
  tokens; see [model pricing](https://developers.openai.com/api/docs/models/gpt-5.4-mini).
- **Application model:** the synthetic answer service is deterministic and made no model
  calls, so its recorded cost is $0.000000.
- **Runbook:** deterministic; it recorded no tokens and no model cost. Fixture mode also
  recorded no tokens or model cost.

### Latency and approval wait

- **Live agent diagnosis:** 20 investigated runs; 4,213.942-13,088.377 ms, median
  4,996.930 ms. Per-scenario medians were 4,768.4 ms (stale snapshot), 4,956.3 ms (ambiguous
  snapshot), 5,876.4 ms (unrelated regression), and 5,031.7 ms (verification failure).
- **Live runbook diagnosis:** 20 investigated runs; 0.268-0.333 ms, median 0.288 ms.
- **Approval wait (scripted policy, excluded from diagnosis latency):** 30 approvals across
  both approaches; 10.617-17.290 ms, median 12.853 ms. The live agent subset was
  11.391-17.290 ms, median 14.143 ms. This is the benchmark's scripted approval round-trip,
  not human review time.

### Failures, debugging history, and limitations

The recorded live suite has no failed trial. Before this recorded run, a live-benchmark
development attempt failed with repeated live investigations because a shared OpenAI HTTP
client was bound to an earlier event loop. Each live investigation now creates and closes
its own `AsyncOpenAI` client/provider, covered by a regression test in
`tests/test_investigator.py`. The investigator prompt was also clarified so request-level
retrieval evidence alone justifies a stale-snapshot rollback. The raw results here are from
the final rerun after both changes; the
[raw live results](benchmark-live-results.json) retain per-run outcomes, reasons, tokens,
costs, and latencies.

This is a small synthetic acceptance check: five trials per scenario and approach, one
snapshot of the pinned model, and synthetic policy data. It does not estimate production
reliability, and the runbook baseline does not pay model latency or cost. Task 15's release
gate applies only to this suite.

## Commands

Run from the repository root with the fixture stack up. Live commands read `OPENAI_API_KEY`
from the root `.env` through Docker Compose; fixture commands need no key.

```sh
docker compose exec -T platform python -m incident_response.cli benchmark --mode fixture --trials 5
docker compose exec -T platform python -m incident_response.cli benchmark --mode live --trials 5
```
