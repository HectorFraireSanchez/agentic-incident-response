import json
import os
import subprocess
import sys
from time import monotonic, sleep
from uuid import uuid4

from playwright.sync_api import Page, expect, sync_playwright


def test_operator_approves_exact_rollback_and_sees_verified_recovery():
    demo = subprocess.run(
        [sys.executable, "-m", "incident_response.cli", "demo",
         "--scenario", "stale-snapshot", "--occurrence", f"browser-{uuid4().hex}"],
        check=True,
        capture_output=True,
        text=True,
    )
    incident = json.loads(demo.stdout.splitlines()[-1])["incident_id"]
    url = f"http://127.0.0.1:8000/incidents/{incident}"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        wait_for_incident_state(page, url, "awaiting_approval")
        expect(page.get_by_text("Expected revision: support-v2. Rollback target: support-v1.")).to_be_visible()
        page.get_by_label("Operator credential").fill(os.environ["OPERATOR_TOKEN"])
        page.get_by_role("button", name="Approve rollback").click()
        expect(page.get_by_text("Decision recorded: approve.")).to_be_visible()
        page.get_by_role("link", name="View incident").click()
        wait_for_incident_state(page, url, "resolved")
        expect(page.get_by_role("status")).to_have_text("resolved")
        expect(page.get_by_text("Verification batch 1: 10/10 (passed).")).to_be_visible()
        expect(page.get_by_text("Verification batch 2: 10/10 (passed).")).to_be_visible()

def wait_for_incident_state(page: Page, url: str, state: str) -> None:
    deadline = monotonic() + 15
    status = page.get_by_role("status")
    while monotonic() < deadline:
        page.goto(url)
        if status.text_content() == state:
            return
        sleep(0.1)
    expect(status).to_have_text(state)
