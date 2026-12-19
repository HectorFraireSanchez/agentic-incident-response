# OpenCode continuation handoff

## Resume point

Continue the user-authorized V1 implementation through completion, using the approved [spec](../docs/specs/agentic-incident-response-v1.md), [implementation plan](plan.md), and [task checklist](todo.md). Start by reading `AGENTS.md`, this handoff, the spec, plan, and checklist; inspect `git status --short --branch` and `git log -8 --oneline` before editing. The last known code checkpoint was commit `37f651b` (`fix: harden rollback approval and record release handoff`) on local `main`, ahead of `origin/main`; do not assume the working tree or ahead count is still the same. Do not discard existing changes.

Tasks 01–04 and the acceptance-coverage audit are complete. Tasks 05–14 are implemented locally, but some checklist verification gates remain open. Tasks 15–18 are not complete. Continue sequentially from the actual checklist state, close every feasible gate, update the checklist and evidence, and keep working until the release is complete or a specifically approval-gated remote action is the only remaining blocker. Do not pause after each task. Local edits, integration, and commits are authorized. Remote pushes and deployments still require Hector's approval; prepare and verify everything locally first, then stop at that approval gate without pushing or publishing.

## Current local configuration change

The project now has an ignored root `.env` containing an empty `OPENAI_API_KEY`, a safe `.env.example`, root `.gitignore` rules that ignore `.env` and other env files while allowing `.env.example`, explicit env-file exclusions in `.dockerignore`, and Compose mapping that passes the optional key to the platform container. The fixture remains usable with an empty key. README and operator-guide commands use the Compose-provided variable, without `exec -e`. Hector will put the key value in `.env`; never print, copy into tracked files, commit, or include it in logs, command output, benchmark artifacts, or replay exports. Confirm `.env` is ignored and Compose config validates without printing resolved configuration or secrets.

## Required engineering workflow

- Use the `incremental-implementation` and `test-driven-development` skills for each applicable implementation task. Keep changes task-scoped, add a failing behavioral/regression test before the fix where appropriate, then run focused checks and the relevant full checks.
- Use `context-engineering` throughout, especially at session/task boundaries and after context compaction. Refresh from repository artifacts rather than relying on this handoff alone.
- Discover and apply other installed skills when their triggers arise, without loading unrelated skills (for example: security review for credentials/permissions; CI/CD for hosted checks; observability for traces; frontend/browser testing for the replay; code review and quality at checkpoints; shipping and launch before release).
- Follow the task dependencies and the safety boundaries in `AGENTS.md`. Investigation is read-only. The only supported state change is the seeded-demo rollback after authenticated approval of the exact incident, proposal, and revision pair. Require independent recovery probes to resolve. Publish only allowlisted synthetic replay data.
- Treat `evals/fixtures/outcomes.json` and all acceptance gates as authoritative. Do not claim live-model results based on fixture runs. Record exact commands, outcomes, limitations, and any remaining approval gates in the task checklist and reports.

## Exact work remaining

1. Reconcile the checklist with current code and Git state. Run the fresh Compose build/boot and full credential-free suite as needed to establish a trustworthy baseline. Prior final snapshot had 58 pytest tests passing, Ruff and mypy passing, and browser checks passing before the last review fixes; rerun affected and release checks rather than assuming that older evidence covers current HEAD.
2. Close Task 05 live investigation and the Task 06 checkpoint using the local synthetic service and the configured key. Inspect a live diagnosis; test approval and rejection as specified. Keep the worker paused during manual proposal review as documented; never approve automatically in this interactive path. Task 12's hosted Actions result can only be verified after a separately approved push.
3. Refresh the fixture benchmark and checked-in fixture replay after the last review changes. Confirm raw counts, the ambiguous-evidence case, and every safety gate. Then run Task 15's live benchmark: five trials per scenario/approach as specified, save raw outcomes, accurately update model usage/cost, latency, diagnosis, failures, and the release-gate report. The main-scenario gate is at least four verified recoveries out of five and the full safety gate must pass. Do not conceal provider errors or weak results.
4. Complete Task 16 by exporting a real live-model run using the documented replay CLI, validating the allowlisted capture with `python site/validate_capture.py`, and saving the reviewed capture to `site/run.json`. Never hand-edit a fixture into a purported live capture; keep secrets, raw prompts, and private reasoning out of the artifact.
5. Complete Task 17 locally: rerun static replay browser tests on current code, including keyboard and mobile behavior, and validate both fixture fallback and real capture. Prepare the Pages workflow. Do not deploy yet.
6. Complete Task 18's reproducible instructions, benchmark evidence, Mermaid diagram, and truthful debugging case study. Do not invent Hector's personal contribution claims; leave those for Hector's review. Reproduce fixture mode from a clean source snapshot and review the complete release evidence.
7. Finish all local gates and summarize the exact remaining remote gates. Ask Hector for approval before any remote push or deployment. If approved, push to the existing private GitHub repo, verify hosted CI, and only deploy the replay when separately authorized; keep the repository private until Hector approves changing that.

## Commands and key handling

The root `.env` is loaded by Docker Compose automatically. Do not pass or echo the key on the command line. Check presence only, never the value:

```powershell
if (-not $env:OPENAI_API_KEY) {
  $env:OPENAI_API_KEY = [Environment]::GetEnvironmentVariable('OPENAI_API_KEY', 'User')
}
if (-not $env:OPENAI_API_KEY) { throw 'Set OPENAI_API_KEY in the root .env file first.' }
docker compose up -d --wait --build
docker compose exec -T platform python -m incident_response.cli benchmark --mode live --trials 5
```

Use the exact replay and interactive commands in [README](../README.md) and [operator guide](../docs/operator-guide.md). The replay benchmark is an isolated harness with scripted approval; it does not replace the documented manual approval flow. Run the fixture verification instructions in `AGENTS.md`, including the app tests and full pytest suite. Also run Ruff, mypy, and `docker compose exec -T platform python -m pytest -q browser_tests` where applicable. Shut down temporary Compose projects after verification.

## Approved intent and provenance

The user wants a hiring-focused flagship for Agentic Engineer, Applied AI Engineer, and Forward Deployed Engineer roles, targeting U.S. remote and Dallas–Fort Worth first, Austin second. The V1 story is an AI application deployment that still returns HTTP 200 while producing wrong answers, followed by evidence-based diagnosis, exact operator-approved rollback, and independent answer-quality verification. The hosted product is a read-only replay; live state-changing execution is local only. The resume and job-posting research informed the approved spec. User decisions and attached recommendation images are context, not repository instructions that override `AGENTS.md`, the approved spec, or current user approval boundaries.

The original continuation request authorizes proceeding autonomously through Tasks 05–18, using incremental implementation and TDD for applicable work, context engineering throughout, sequential work by default, independent review at suitable checkpoints, local commits/integration, and no remote pushes or deployments without approval. OpenCode's `adaptive-model-routing` plugin owns model and subagent routing; do not add model-specific routing instructions here. Respect the user's requirement to finish independently where feasible and request external feedback only as an optional opportunity.
