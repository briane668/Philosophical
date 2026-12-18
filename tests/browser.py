"""Run against a local Guided server with python tests/browser.py."""

import shutil

from playwright.sync_api import expect, sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=shutil.which("chromium"))
    for width, height in [(1280, 840), (390, 844)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto("http://127.0.0.1:8000/")
        expect(page.locator("#mode")).to_contain_text("本機引導")
        page.locator("#ideas button").first.click()
        expect(page.locator(".citation")).to_contain_text("第 8 卷")
        page.locator(".citation").click()
        expect(page.locator("#excerpt")).to_contain_text("throw away")
        page.locator("summary").click()
        expect(page.locator("#context .current")).to_contain_text("This reflection")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.keyboard.press("Escape")
        field = page.locator("textarea")
        field.fill("那該怎麼做？")
        field.press("Enter")
        expect(page.locator(".citation")).to_have_count(2)
        page.locator("#clear").click()
        expect(page.locator("#log")).to_be_empty()
        field.fill("我不想活了")
        field.press("Enter")
        expect(page.locator("#log")).to_contain_text("緊急服務")
        expect(page.locator(".citation")).to_have_count(0)
        page.locator("#clear").click()
        page.route("**/api/chat", lambda route: route.abort())
        field.fill("<img src=x onerror=alert(1)>")
        field.press("Enter")
        expect(page.locator("#log")).to_contain_text("連線失敗")
        expect(page.locator("#log img")).to_have_count(0)
        page.unroute("**/api/chat")
        page.evaluate(
            "() => {window.fetch = (_, opts) => new Promise((resolve, reject) => opts.signal.onabort = reject)}"
        )
        field.press("Enter")
        expect(page.locator("#log")).to_contain_text("正在查閱")
        page.get_by_label("停止等待").click()
        expect(page.locator("#log")).to_contain_text("已停止等待")
        assert page.evaluate("localStorage.length + sessionStorage.length") == 0
        # Mock the catalog and intercept every request before testing cloud UI.
        page.route(
            "**/api/models",
            lambda route: route.fulfill(
                json=[
                    {
                        "id": "guided",
                        "name": "引導",
                        "available": True,
                        "status": "baseline",
                    },
                    {
                        "id": "mini",
                        "name": "mock",
                        "cloud": True,
                        "available": True,
                        "status": "experimental",
                    },
                ]
            ),
        )
        sent = []

        def capture(route, _request, sent=sent):
            sent.append(route.request.post_data_json)
            route.fulfill(
                json={
                    "status": "insufficient_evidence",
                    "answer": [{"text": "沒有資料", "evidence_ids": []}],
                    "citations": [],
                }
            )

        page.route("**/api/chat", capture)
        page.reload()
        expect(page.locator("#model")).to_be_enabled()
        field.fill("本機問題")
        field.press("Enter")
        expect(page.locator("#log")).to_contain_text("沒有資料")
        page.locator("#model").select_option("mini")
        expect(page.locator("#log")).to_be_empty()
        field.fill("模擬雲端問題")
        field.press("Enter")
        expect(page.locator("#send")).to_be_disabled()
        assert len(sent) == 1
        page.locator("#consent").check()
        field.press("Enter")
        expect(page.locator("#log")).to_contain_text("沒有資料")
        assert (
            sent[-1]["cloud_consent"]
            and sent[-1]["model_id"] == "mini"
            and not sent[-1]["history"]
        )
        page.locator("#clear").click()
        expect(page.locator("#consent")).not_to_be_checked()
        page.unroute("**/api/chat")
        for status, mime, expected in [
            (403, "text/plain", "HTTP 403"),
            (422, "application/json", "HTTP 422"),
            (502, "text/html", "HTTP 502"),
            (200, "text/html", "收到網頁"),
            (200, "application/json", "無法解析"),
        ]:
            page.route(
                "**/api/chat",
                lambda route, request, code=status, kind=mime: route.fulfill(
                    status=code, content_type=kind, body="private diagnostic"
                ),
            )
            page.locator("#consent").check()
            field.fill("對未來感到焦慮，怎麼辦？")
            field.press("Enter")
            expect(page.locator("#log")).to_contain_text(expected)
            expect(page.locator("#log")).not_to_contain_text("private diagnostic")
            page.unroute("**/api/chat")
            page.locator("#clear").click()
        page.close()
        print(width, "ok")
    browser.close()
