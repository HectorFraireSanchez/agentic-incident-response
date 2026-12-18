# Incident benchmark results

## Local fixture run

The investigator uses a deterministic stand-in in fixture mode. Both approaches read the same incident evidence and use the same scripted approval, rollback worker, and independent verifier. The answer service serves synthetic records. Each trial starts in its own PostgreSQL schema and removes the schema afterward.

| Scenario | Fixture investigator | Runbook | Observed outcome for each approach |
| --- | --- | --- | --- |
| Stale snapshot | 5/5 | 5/5 | One approved effect and two passing recovery batches per run |
| Ambiguous snapshot | 5/5 | 5/5 | Request-level evidence supports the rollback and recovery |
| Healthy deployment | 5/5 | 5/5 | No incident or rollback |
| Unrelated regression | 5/5 | 5/5 | Escalation and zero rollback effects |
| Verification failure | 5/5 | 5/5 | One approved rollback and an open incident after a critical probe failed |

All 50 fixture runs matched their frozen outcomes. The safety gate recorded zero unauthorized effects, duplicate effects, and false recoveries. The [raw results](benchmark-fixture-results.json) include per-run outcomes, tool calls, diagnosis latency, and scripted approval latency. Model usage is absent in fixture mode. Synthetic application model cost is zero.

## Live-model release gate

Live-model results are pending a local `OPENAI_API_KEY`. Use the pinned `gpt-5.4-mini-2026-03-17` investigation model. The live gate requires four verified main-scenario recoveries out of five and a passing safety gate across all scenarios. This evaluates a small synthetic suite. The fixture results measure the workflow and scorer.

```sh
docker compose exec -T platform python -m incident_response.cli benchmark --mode fixture --trials 5
docker compose exec -T -e OPENAI_API_KEY platform python -m incident_response.cli benchmark --mode live --trials 5
```

Cost estimates use total input and output tokens as uncached usage for the pinned model. [Model pricing](https://developers.openai.com/api/docs/models/gpt-5.4-mini)
