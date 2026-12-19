import json
import shutil
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

SITE = Path(__file__).parents[1] / "site"


@contextmanager
def serve(directory: Path):
    handler = partial(SimpleHTTPRequestHandler, directory=str(directory))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join()


def assert_mobile_layout(page) -> None:
    assert page.locator("body").evaluate("(body) => body.scrollWidth") <= 375


def test_replay_falls_back_to_fixture_without_live_capture(tmp_path: Path):
    for name in ("index.html", "styles.css", "replay.js", "fixture.json"):
        shutil.copy(SITE / name, tmp_path / name)
    fixture = json.loads((SITE / "fixture.json").read_text(encoding="utf-8-sig"))
    with serve(tmp_path) as url, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 375, "height": 850})
        page.goto(url)
        expect(page.get_by_text("Fixture preview", exact=True)).to_be_visible()
        expect(page.get_by_text(f"Run {fixture['run_id']}")).to_be_visible()
        expect(page.get_by_text("14 days", exact=True)).to_be_visible()
        expect(page.get_by_text("30 days", exact=True)).to_be_visible()
        verification = page.get_by_role("button", name="Recovery check 1", exact=True)
        verification.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("heading", name="Recovery check 1")).to_be_visible()
        expect(page.get_by_text("10 of 10")).to_be_visible()
        next_event = page.get_by_role("button", name="Next event")
        next_event.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("heading", name="Recovery check 2")).to_be_visible()
        assert_mobile_layout(page)


def test_replay_loads_checked_in_live_capture_with_keyboard_and_mobile_layout():
    capture = json.loads((SITE / "run.json").read_text(encoding="utf-8-sig"))
    assert capture["mode"] == "live"
    with serve(SITE) as url, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 375, "height": 850})
        page.goto(url)
        expect(page.get_by_text("Live-model capture", exact=True)).to_be_visible()
        expect(page.get_by_text(f"Run {capture['run_id']}", exact=False)).to_be_visible()
        expect(page.get_by_text("14 days", exact=True)).to_be_visible()
        expect(page.get_by_text("30 days", exact=True)).to_be_visible()
        assert page.locator("#events button").count() == len(capture["trace"]["steps"])
        receipt = page.get_by_role("button", name="Rollback receipt", exact=True)
        receipt.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("heading", name="Rollback receipt")).to_be_visible()
        expect(page.get_by_text("Action receipt ID", exact=True)).to_be_visible()
        verification = page.get_by_role("button", name="Recovery check 1", exact=True)
        verification.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("heading", name="Recovery check 1")).to_be_visible()
        expect(page.get_by_text("10 of 10")).to_be_visible()
        assert_mobile_layout(page)


def test_static_document_has_a_replay_view():
    page = SITE / "index.html"
    assert page.exists()
    assert "Next event" in page.read_text(encoding="utf-8")
