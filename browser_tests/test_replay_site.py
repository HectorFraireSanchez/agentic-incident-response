from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


def test_replay_previews_fixture_and_navigates_verification():
    handler = partial(SimpleHTTPRequestHandler, directory=str(Path(__file__).parents[1] / "site"))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_page(viewport={"width": 375, "height": 850})
                page.goto(f"http://127.0.0.1:{server.server_port}/")
                expect(page.get_by_text("Fixture preview", exact=True)).to_be_visible()
                expect(page.get_by_text("14 days", exact=True)).to_be_visible()
                expect(page.get_by_text("30 days", exact=True)).to_be_visible()
                verification = page.get_by_role("button", name="Recovery check 1", exact=True)
                verification.focus()
                page.keyboard.press("Enter")
                expect(page.get_by_role("heading", name="Recovery check 1")).to_be_visible()
                expect(page.get_by_text("10 of 10")).to_be_visible()
                page.get_by_role("button", name="Next event").click()
                expect(page.get_by_role("heading", name="Recovery check 2")).to_be_visible()
                assert page.locator("body").evaluate("(body) => body.scrollWidth") <= 375
        finally:
            server.shutdown()
            thread.join()


def test_static_document_has_a_replay_view():
    page = Path(__file__).parents[1] / "site" / "index.html"
    assert page.exists()
    assert "Next event" in page.read_text(encoding="utf-8")
