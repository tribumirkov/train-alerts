"""Exercise the shipped static files with deterministic, browser-local responses."""

import os
from pathlib import Path
from time import sleep
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1] / "api/rn/web"
BASE = os.getenv("LIVE_URL")
URL = BASE or "http://peachline.test/"


def run(engine, width):
    browser = engine.launch()
    phone = width < 600
    page = browser.new_page(
        viewport={"width": width, "height": 840},
        has_touch=phone,
        color_scheme="dark" if width == 320 else "light",
    )
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def mock(route):
        parsed = urlparse(route.request.url)
        if parsed.path == "/health":
            return route.fulfill(json={"timetables": {"CH": ["20250101", "20991231"]}})
        if parsed.path == "/v1/stations":
            term = parse_qs(parsed.query)["q"][0]
            if term == "slow":
                sleep(0.3)
                return route.fulfill(json=[])
            return route.fulfill(
                json=[
                    {
                        "id": "CH:" + term * 4,
                        "name": term * 8,
                        "zone": "Europe/Zurich",
                        "country": "CH",
                    }
                ]
            )
        if parsed.path == "/v1/departures":
            if not getattr(mock, "retry", False):
                mock.retry = True
                return route.fulfill(status=503)
            return route.fulfill(
                json=[
                    {
                        "source": "CH",
                        "operator": "Sample",
                        "number": "123",
                        "time": "09:01",
                        "title": "A → B",
                        "direction": "B",
                        "stops": ["Pass", "B"],
                    }
                ]
            )
        file = ROOT / (parsed.path.strip("/") or "index.html")
        assert file.parent == ROOT
        route.fulfill(path=file)

    if not BASE:
        page.route("**/*", mock)
    page.goto(URL)
    origin = page.locator("#origin")
    if not BASE:
        origin.fill("slow")
        expect(page.locator("#fromNote")).to_contain_text("Searching")
        origin.press("Escape")
        expect(page.locator("#fromNote")).to_have_text("")
    for field, query, list_id in [
        ("origin", "Zurich HB", "fromList"),
        ("destination", "Bern", "toList"),
    ]:
        input_box = page.locator("#" + field)
        input_box.fill(query)
        first = page.locator("#" + list_id + " button").first
        expect(first).to_be_visible()
        if phone:
            first.tap()
        else:
            input_box.press("ArrowDown")
            expect(first).to_be_focused()
            first.press("Enter")
        expect(input_box).to_be_focused()
    page.locator("#clock").fill("09:00")
    find = page.locator("#find")
    find.click()
    if not BASE:
        expect(page.locator("#status")).to_contain_text("Try again")
        find.click()
    expect(page.locator("#status")).to_contain_text("Scheduled departures")
    summary = page.locator("summary").first
    if phone:
        summary.tap()
    else:
        summary.press("Enter")
    expect(page.locator("details[open]")).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    print(engine.name, width, page.locator("summary").count(), "departures", flush=True)
    if os.getenv("SHOTS"):
        page.screenshot(
            path=os.environ["SHOTS"] + "/" + engine.name + str(width) + ".png",
            full_page=True,
        )
    browser.close()


if __name__ == "__main__":
    with sync_playwright() as p:
        for engine in (p.webkit, p.chromium):
            for width in (320, 390, 1280):
                run(engine, width)
