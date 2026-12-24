"""Optional Chrome smoke test against an empty, throwaway Compose project."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

port = os.environ.get("WEB_PORT", "3106")
samples = Path(__file__).resolve().parents[1] / "samples"
capture = os.getenv("SCREENSHOTS")


def screenshot(page, name):
    if capture:
        page.screenshot(path=f"{capture}/{name}.png", full_page=True)


def verify(page):
    failures = []
    page.on("pageerror", lambda e: failures.append(str(e)))
    page.on(
        "response",
        lambda r: failures.append(f"{r.status} {r.url}") if r.status >= 400 else None,
    )
    page.goto(f"http://127.0.0.1:{port}")
    expect(page.locator(".progress")).to_have_count(0)
    expect(page.locator(".source")).to_have_count(0)
    screenshot(page, "deskempty")
    page.locator("input[type=file]").set_input_files(
        [
            str(path)
            for path in sorted(samples.iterdir())
            if path.suffix in {".wav", ".png", ".mp4"}
        ]
    )
    expect(page.locator(".source")).to_have_count(3, timeout=90000)
    expect(page.locator("input:checked")).to_have_count(3)
    page.locator("video").evaluate("v=>v.readyState")
    screenshot(page, "deskready")

    def ask(q, expected):
        box = page.get_by_label("Question", exact=True)
        box.fill(q)
        box.press("Enter")
        expect(page.locator(".turn h3").last).to_have_text(q)
        expect(page.locator(".answer").last).to_contain_text(expected)

    def jump(label, tag, at):
        page.locator(".refs button").filter(has_text=label).last.click()
        page.wait_for_function(
            """([type,t])=>{
            const m=document.querySelector(type);
            return m && !m.error && m.readyState>=2 && Math.abs(m.currentTime-t)<0.02;
        }""",
            arg=[tag, at],
        )
        print("Verified playback", tag, at, flush=True)

    ask("Which files mention Brighton?", "Brighton")
    page.locator(".refs button").filter(has_text="Ticket.png").last.click()
    expect(page.locator(".screen img")).to_have_attribute("alt", "Ticket.png")
    ask("What changes in the video?", "Platform 7")
    jump("00:04", "video", 4)
    screenshot(page, "deskchange")
    ask("What color is it at the end?", "red")
    ask("And at the beginning?", "green")
    ask("When is the audio loudest?", "2s")
    jump("00:02", "audio", 2)
    screenshot(page, "deskaudio")
    ask("Which files mention London?", "verify")
    ask("Which one?", "Which source")
    page.get_by_role("button", name="Clear chat").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).not_to_be_visible()
    page.get_by_label("Include Platform.wav").uncheck()
    page.reload()
    expect(page.locator(".turn")).to_have_count(7)
    expect(page.locator("input:checked")).to_have_count(2)
    for width, height in [(1366, 768), (900, 620), (390, 844), (320, 650)]:
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
    page.set_viewport_size({"width": 390, "height": 844})
    screenshot(page, "deskphone")
    jump("00:04", "video", 4)
    expect(page.locator(".monitor.wide")).to_be_visible()
    page.get_by_label("Close expanded view").click()
    assert not failures, failures
    print("Browser smoke test passed.")


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        verify(browser.new_page(viewport={"width": 1440, "height": 900}))
        browser.close()
