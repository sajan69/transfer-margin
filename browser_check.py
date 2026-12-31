"""Exercise the viewer with a synthetic overnight interchange."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from services import load
from test_transfers import fixture
from web import create_app


def check(browser, url, width):
    page = browser.new_page(
        viewport={"width": width, "height": 840}, reduced_motion="reduce"
    )
    page.goto(url)
    page.keyboard.press("Tab")
    expect(page.get_by_label("Start", exact=True)).to_be_focused()
    for name, value in dict(
        origin="City",
        incoming="07",
        alight="East",
        board="West",
        outgoing="09",
        end="Bay",
        first="2026-12-30",
        second="2026-12-30",
        after="23:58:00",
        walk="120",
    ).items():
        page.locator(f'input[name="{name}"]').fill(value)
    compare = page.get_by_role("button", name="Compare dates")
    compare.press("Enter")
    expect(page.get_by_role("alert")).to_contain_text("distinct dates")
    expect(page.get_by_label("Start", exact=True)).to_have_value("City")
    page.get_by_label("Compare with").fill("2026-12-31")
    compare.press("Enter")
    expect(page.get_by_label("Finish")).to_have_value("Bay")
    expect(page.get_by_label("First route")).to_have_value("07")
    days = page.get_by_role("article")
    expect(days).to_have_count(2)
    for i in range(2):
        expect(days.nth(i)).to_contain_text("margin -60 s")
    expect(days.first).to_contain_text("24:06:00")
    expect(days.last).not_to_contain_text("24:06:00")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=f"screens/board-{width}.png", full_page=True)
    with page.expect_download() as event:
        page.get_by_role("button", name="Download JSON").click()
    report = json.loads(event.value.path().read_bytes())
    assert report["inbound"] == ["A", "R", "X"]
    assert list(report["days"]) == ["2026-12-30", "2026-12-31"]
    assert report["minimum_seconds"] == 240
    page.close()
    print(f"Chromium {width}: date correction, comparison and export passed")


def main():
    with (
        TemporaryDirectory() as folder,
        closing(sqlite3.connect(":memory:", check_same_thread=False)) as db,
    ):
        path = Path(folder) / "demo.zip"
        fixture(path, "X,Y,2,240,")
        load(db, path, include_rules=True)
        with (
            make_server("127.0.0.1", 0, create_app(db)) as server,
            sync_playwright() as api,
        ):
            worker = Thread(target=server.serve_forever)
            worker.start()
            try:
                browser = api.chromium.launch()
                for width in (375, 1280):
                    check(browser, f"http://127.0.0.1:{server.server_port}/", width)
                browser.close()
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    main()
