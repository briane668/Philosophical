"""Exercise the standard-library desktop launcher in a clean browser."""

import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
url = "http://127.0.0.1:8765/"
server = subprocess.Popen(
    [sys.executable, "-S", "desktop.py", "--no-browser"],
    cwd=root,
    stdout=subprocess.PIPE,
)
try:
    assert url.encode() in server.stdout.readline()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.goto(url)
        assert page.request.get(url + ".env").status == 404
        assert page.request.get(url + "api/chat").status == 404
        question = page.locator("textarea")
        question.fill("我好後悔")
        question.press("Enter")
        page.locator(".citation").click()
        expect(page.locator("#title")).to_contain_text("第 3 卷 · 本版第 10 段")
        page.locator("summary").click()
        expect(page.locator("#context mark")).to_contain_text("present time")
        question.fill("能舉例嗎？")
        question.press("Enter")
        expect(page.locator("#log")).to_contain_text("昨天說了重話")
        expect(page.locator("#sourcePanel")).to_be_visible()
        question.fill("我一直胡思亂想")
        question.press("Enter")
        expect(page.locator(".citation")).to_have_count(3)
        page.locator(".citation").last.click()
        expect(page.locator("#title")).to_contain_text("第 5 卷 · 本版第 16 段")
        page.locator("#clear").click()
        expect(page.locator("#sourcePanel")).to_be_hidden()
        expect(page.locator("#log")).to_be_empty()
        browser.close()
finally:
    server.terminate()
    server.wait(timeout=5)
print("Desktop launcher and side-by-side reading passed")
