"""Exercise a two-day decision in a real browser. Test-only dependency: Playwright."""
import json
import os
from http.server import HTTPServer
from pathlib import Path
from secrets import token_urlsafe
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from run import handler

HERE = Path(__file__).parent
token = token_urlsafe(32)
template = (HERE / "index.html").read_text(encoding="utf-8").replace("__WORKBENCH_TOKEN__", token)
with HTTPServer(("127.0.0.1", 0), None) as http, sync_playwright() as driver:
    http.RequestHandlerClass = handler(template.encode(), token, http.server_port)
    Thread(target=http.serve_forever, daemon=True).start()
    try:
        browser = driver.chromium.launch(executable_path=os.environ.get("CHROME_BIN"))
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{http.server_port}")
        page.get_by_text("Import observations from CSV", exact=True).click()
        page.locator("#csv-file").set_input_files(HERE / "samples/checkout-observations.csv")
        page.locator("#append-csv").click()
        expect(page.locator("#observations fieldset")).to_have_count(3)
        for key, value in {
            "question": "Should we change Safari checkout?", "hypothesis": "All Safari payments fail.",
            "finding": "Keep the Safari flow.", "next": "Compare payment methods.",
            "unknowns": "The production cause is unknown.",
        }.items():
            page.locator("#" + key).fill(value)
        page.locator("#generate").click()
        expect(page.locator("#preview")).to_be_visible()
        expect(page.locator("#revision-panel")).to_be_hidden()
        with page.expect_download() as downloaded:
            page.locator("#save-editable").click()
        saved = json.loads(downloaded.value.path().read_bytes())
        page.get_by_text("Continue a saved brief", exact=True).click()
        page.locator("#brief-file").set_input_files({
            "name": "day-one.json", "mimeType": "application/json", "buffer": json.dumps(saved).encode(),
        })
        page.once("dialog", lambda dialog: dialog.accept())
        page.locator("#open-brief").click()
        expect(page.locator("#open-status")).to_contain_text("Brief reopened")
        page.locator("#csv-file").set_input_files(HERE / "samples/checkout-replay.csv")
        page.locator("#append-csv").click()
        expect(page.locator("#observations fieldset")).to_have_count(4)
        page.locator("#next").fill("Verify the callback in staging.")
        page.locator("#generate").click()
        changes = page.locator("#revision-lines")
        for text in ("Conclusion (wording unchanged)", "Next step before: Compare payment methods.",
                     "Next step now: Verify the callback in staging.", "Added O4:", "QA-104",
                     "The production cause is unknown."):
            expect(changes).to_contain_text(text)
        page.locator("#update-decision").select_option(label="Unchanged")
        assert "Next step before" not in page.locator("#update-text").input_value()
        page.locator("#share-comparison").check()
        assert "Next step before" in page.locator("#update-text").input_value()
        for button in ("#download", "#download-html"):
            with page.expect_download() as downloaded:
                page.locator(button).click()
            assert "Next step before: Compare payment methods." in downloaded.value.path().read_text()
        page.locator("#hypothesis").fill("Only wallet payments fail.")
        page.locator("#generate").click()
        expect(changes).to_contain_text("Review observation roles")
        expect(page.locator("#share-comparison")).not_to_be_checked()
        browser.close()
        print("PASS: save, reopen, append, revise, review, opt-in exports and role reminder")
    finally:
        http.shutdown()
