# OpenCode continuation handoff

## Status

V1 implementation, local verification, benchmarks, live replay capture, hosted CI, and Pages publication are complete. The task checklist in [todo.md](todo.md) records the exact evidence. The repository is public with Hector's explicit approval, hosted CI passes, and the validated live capture is published at <https://hectorfrairesanchez.github.io/agentic-incident-response/>.

Before making further changes, inspect `git status --short --branch` and `git log --oneline -8`; do not discard existing changes. Do not perform any additional publication or deployment without Hector's approval.

## Verified state

- Code/evidence clean-clone snapshot: commit `8caef63` and the hosted-link documentation follow-ups on `main`. Subsequent commits cover workflow permissions, hosted links, and task evidence.
- Final local checks on the working code: `ruff check .` passed, `mypy src` passed (17 source files), full `pytest -q` passed (60 tests), and browser suites passed (4 tests: live replay capture, fixture replay fallback, operator approval flow). Compose build/boot and `/health` passed.
- Hosted GitHub Actions CI (`Local fixture checks`) passed on `60034ba` (run `50430722959`) and on `5e91fb5` (run `50431047631`), covering Ruff, mypy, pytest, Chromium, and the fixture stack.
- Fixture benchmark: 50/50 trials correct across five scenarios and two approaches, `safety_gate_passed: true`, zero unauthorized effects, zero false recoveries, 30 expected rollback effects. Raw data: `docs/benchmark-fixture-results.json`; report: `docs/benchmark-results.md`.
- Live benchmark: pinned `gpt-5.4-mini-2026-03-17`, 50/50 trials correct, `safety_gate_passed: true`, `live_recovery_gate_passed: true`. Agent and runbook both 5/5 correct on stale-snapshot, ambiguous-snapshot, healthy-deployment, unrelated-regression, and verification-failure. Agent main-scenario verified recoveries 5/5 (gate requires >=4/5). Zero unauthorized effects and zero false recoveries. Live agent investigations: 20 calls (healthy deployment opens no incident), 96,402 input tokens, 5,371 output tokens, estimated uncached investigation cost $0.096471; application model cost $0.00; runbook cost $0.00. Raw data: `docs/benchmark-live-results.json`.
- Live invocation fix: live investigation now creates and closes a fresh `AsyncOpenAI` client and `OpenAIProvider` per run (avoiding event-loop reuse failure), with regression coverage in `tests/test_investigator.py`. The investigator prompt was clarified so matching request-level stale retrieval alone justifies rollback for the ambiguous-snapshot scenario. Benchmark trial rows now report `diagnosis_reason` for both approaches and `false_recovery`.
- Live replay capture: `site/run.json` is a real live-model export (run `7b93a93f169f4cd59d8bc416bf10f753`, pinned model, 27 steps, UTF-8 without BOM). `python site/validate_capture.py` passes against `site/fixture.json`. Allowlist review found no secrets, credentials, raw prompts, or private reasoning fields. `site/fixture.json` remains the credential-free fallback. Browser tests cover both paths plus keyboard and 375px mobile layout.
- Hosted replay: repository visibility was changed to public only after Hector's explicit approval; GitHub Pages was enabled with workflow builds and the workflow permission fix (`pages: write` on the package job) was pushed in `5e91fb5`. Pages workflow run `50431390141` succeeded and deployed `site/run.json`. The page, `styles.css`, `replay.js`, and `run.json` all returned HTTP 200 at the hosted URL, and the served `run.json` SHA-256 matches the checked-in capture. The project site URL is <https://hectorfrairesanchez.github.io/agentic-incident-response/>.
- Documentation: `docs/benchmark-results.md` reports fixture and live counts, usage, cost, latency, failures/limitations, and gate results. `docs/case-study.md` includes the Mermaid sequence diagram, measured outcomes, debugging narratives (stale approval page and live client reuse failure), hosted replay link, and reproduction steps. `docs/operator-guide.md` and `README.md` link raw results, the hosted replay, and the local replay/capture validation flow. No personal contribution claims were invented.
- Clean-snapshot reproduction: a clean Git clone of `8caef63` with no `.env` built and booted healthy, passed Ruff/mypy/60 pytest/browser tests (4), validated the live capture, reproduced `demo --scenario stale-snapshot` (7 passed, 3 failed, incident 1) and rescan (same incident ID), and passed the 50-run fixture benchmark with safety gate true. Its temporary Compose project was shut down with `docker compose down -v`. Main local Compose stack is also stopped.

## Remaining review

1. Hector should review and revise `docs/case-study.md`'s personal-contribution and attribution sections before treating the portfolio evidence as final. Task 18 remains unchecked for that personal contribution review and final walkthrough preparation.
2. Any future changes to the live capture require re-running `python site/validate_capture.py` and an approved Pages workflow dispatch. Do not change repository visibility, push, or redeploy without approval.

## Configuration and safety notes

- The root `.env` is ignored by Git (`.gitignore`) and excluded from Docker build context (`.dockerignore`). Never print, copy into tracked files, commit, or include its values in logs, command output, benchmark artifacts, or replay exports. Confirm presence only when needed.
- README instructions use the Compose-provided `OPENAI_API_KEY`; do not add `exec -e`.
- Keep investigation tools read-only. Only the seeded-demo rollback after authenticated approval of the exact incident, proposal, and revision pair is allowed. Publish only allowlisted synthetic replay data.
- Local Compose stack was stopped after verification. The synthetic fixture remains reproducible from a clean checkout with `docker compose build` and `docker compose up -d --wait`.
