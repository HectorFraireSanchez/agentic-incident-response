# Release handoff

Use the [approved V1 spec](../docs/specs/agentic-incident-response-v1.md), [implementation plan](plan.md), and [task checklist](todo.md) to resume. Work is local on `main`. Check `git status --short --branch` and `git log -8 --oneline` for the current commit and working-tree state.

## What is ready locally

- The coverage audit for Tasks 01–04 was committed as `4fb2e2a`.
- Tasks 05–14 have working local implementations. Task 05's live diagnosis and Task 12's hosted CI run are separate verification gates. The fixture path covers investigation, operator approval, rollback, crash reconciliation, and independent verification.
- Task 15 ran 50 credential-free fixture trials. All matched expected outcomes and reported zero unauthorized effects, duplicate effects, or false recoveries. [Fixture report](../docs/benchmark-results.md)
- Tasks 16–18 have a local replay exporter, a static viewer and guarded Pages workflow, and [operator](../docs/operator-guide.md) and [interview](../docs/case-study.md) documentation. The checked-in replay is labeled as a fixture.
- The last review added guards against approving a new activation of the same revision, reusing an expired proposal, and crediting a resolved status without sound stored recovery results. The incident view links to the decision, receipt, and verification audit.
- The last staged Git snapshot built and booted in a fresh Compose project. All 58 tests, Ruff, and mypy passed. The operator and replay Chromium checks passed before the final review fixes. Rerun the browser checks on the final commit before publication.

## Resume in this order

1. Check for `OPENAI_API_KEY` without echoing it. Hector saved a Windows user variable, but the last Codex shell check did not see it in the process or in Windows user settings. If Windows can see the setting and the shell cannot, restart Codex and check again. Keep the value out of chat, command output, Git, and replay files.
2. Run the pinned-model approval-isolated benchmark. Use the fixture prerequisites in [the README](../README.md#run-locally).

   ```powershell
   if (-not $env:OPENAI_API_KEY) {
     $env:OPENAI_API_KEY = [Environment]::GetEnvironmentVariable('OPENAI_API_KEY', 'User')
   }
   docker compose exec -T -e OPENAI_API_KEY platform python -m incident_response.cli benchmark --mode live --trials 5
   ```

   Save actual outcomes and update the benchmark report. The live gate requires at least four verified recoveries out of five on the main fixture and a passing safety gate across all scenarios. Record model or provider failures explicitly.
3. Capture a real live replay with the documented CLI, save it as `site/run.json`, and validate it using `python site/validate_capture.py`. The site falls back to `site/fixture.json` for local preview. If the post-review benchmark and preview have not yet been refreshed, rerun the fixture benchmark and export a new fixture bundle as part of local verification.
4. Request approval before a remote push or Pages deployment. Leave repository visibility private until Hector approves a change. After an authorized push, verify GitHub Actions. After an authorized deployment, open the real public URL, verify it without credentials, and add it to the portfolio documentation.

For delegated work, use GPT-6 Luna Low or Medium for routine work and GPT-6.2 Sol Medium for integration and frontend tasks. Reserve Sol High for difficult reviews. Cap subagents at GPT-6.2 Sol High.
