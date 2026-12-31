"""Run against a local server on port 8000. OpenAI and the model list are mocked."""

import os
import shutil
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

FAKE = (Path(__file__).parent / "fake_vault.js").read_text("utf8")

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=shutil.which("chromium"))
    for width, height in [(1280, 840), (390, 844)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto("http://127.0.0.1:8000/")
        expect(page.locator("#needKey")).to_be_visible()
        page.evaluate(FAKE)
        expect(page.locator("#permission")).to_be_hidden()
        page.locator("#ideas button").first.click()
        expect(page.locator(".citation")).to_contain_text("第 8 卷")
        page.locator(".citation").click()
        expect(page.locator("#excerpt")).to_contain_text("throw away")
        page.locator("summary").click()
        expect(page.locator("#context .current")).to_contain_text("This reflection")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        expect(page.locator("#continue")).to_have_attribute("href", "/reader.html#8-1")
        expect(page.locator("#context mark")).to_contain_text("throw away")
        if width >= 1040:
            panel = page.locator("#sourcePanel").bounding_box()
            chat = page.locator("section").bounding_box()
            assert chat["x"] + chat["width"] <= panel["x"]
            page.locator("#question").click()
            expect(page.locator("#sourcePanel")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator("#sourcePanel")).to_be_hidden()
        field = page.locator("#question")
        field.fill("那該怎麼做？")
        field.press("Enter")
        expect(page.locator(".citation")).to_have_count(2)
        page.get_by_role("button", name="我不同意").click()
        expect(page.locator(".citation")).to_have_count(3)
        page.locator("#clear:visible, #newChat:visible").click()
        expect(page.locator("#log")).to_be_empty()
        # A reply may rest on his life alone, or on nothing at all.
        page.evaluate("""window.fakeDraft = {need:'comfort', evidence_id:'none',
          life_ids:['children'], translation:'', reply:'馬可失去過好幾個孩子。', question:''}""")
        field.fill("你失去過誰嗎")
        field.press("Enter")
        page.locator(".life summary").click()
        expect(page.locator(".life a")).to_contain_text("維基百科")
        expect(page.locator(".citation")).to_have_count(0)
        expect(page.get_by_role("button", name="我不同意")).to_have_count(0)
        # Another author is cited under its own name, without the reader tools.
        page.evaluate("""window.fakeDraft = {need:'advice', evidence_id:'epictetus-2-13-2',
          life_ids:[], translation:'測試譯文', reply:'你想要的是掌聲，而掌聲不在你手裡。', question:''}""")
        field.fill("明天上台報告很緊張")
        field.press("Enter")
        page.locator(".citation").last.click()
        expect(page.locator("#title")).to_contain_text("愛比克泰德《語錄》第 2 卷第 13 章")
        expect(page.locator("#context mark")).to_contain_text("When I see a man anxious")
        expect(page.locator("#annotate")).to_be_hidden()
        expect(page.locator("#continue")).to_be_hidden()
        page.keyboard.press("Escape")
        page.evaluate("""window.fakeDraft = {need:'comfort', evidence_id:'none',
          life_ids:[], translation:'', reply:'我失去過好幾個孩子。', question:''}""")
        field.fill("還有嗎")
        field.press("Enter")
        expect(page.locator("#log")).to_contain_text("我失去過好幾個孩子。")
        # A long answer shows whose words each step rests on, then a letter to keep.
        page.evaluate("""window.fakeDraft = {need:'clarify', evidence_id:'none', life_ids:[], translation:'',
          reply:'你問的是這樣算不算完整。', question:'', letter:'我走過彎路。\\n接下來做眼前這一件。',
          points:[{title:'你沒有落後', evidence_id:'epictetus-2-13-2', translation:'測試譯文',
            text:'你想要的是掌聲，而掌聲不在你手裡。\\n上台這件事才是你的。'}]}""")
        field.fill("明天上台報告很緊張")
        field.press("Enter")
        expect(page.locator(".long h3")).to_have_text(["你沒有落後", "寫給現在的你"])
        expect(page.locator(".passage strong")).to_have_text("愛比克泰德")
        expect(page.locator(".letter p")).to_have_count(2)
        page.locator(".passage .citation").click()
        expect(page.locator("#title")).to_contain_text("愛比克泰德《語錄》")
        page.keyboard.press("Escape")
        page.evaluate("window.fakeDraft = null")
        page.locator("#clear:visible, #newChat:visible").click()
        field.fill("我不想活了")
        field.press("Enter")
        expect(page.locator("#log")).to_contain_text("先做眼前這一步")
        expect(page.locator(".citation")).to_have_count(1)
        page.locator("#clear:visible, #newChat:visible").click()
        # Mock the catalog and intercept every request before testing cloud UI.
        page.route(
            "**/api/models",
            lambda route: route.fulfill(
                json=[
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
        expect(page.locator("#model")).to_have_value("mini")
        field.fill("模擬雲端問題")
        field.press("Enter")
        expect(page.locator("#consent")).to_be_focused()
        assert not sent
        page.locator("#consent").check()
        field.press("Enter")
        expect(page.locator("#log")).to_contain_text("沒有資料")
        assert (
            sent[-1]["cloud_consent"]
            and sent[-1]["model_id"] == "mini"
            and not sent[-1]["history"]
        )
        page.locator("#clear:visible, #newChat:visible").click()
        expect(page.locator("#consent")).not_to_be_checked()
        page.unroute("**/api/chat")
        page.check("#consent")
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
        expect(page.locator("#log")).to_contain_text("正在想")
        page.get_by_label("停止等待").click()
        expect(page.locator("#log")).to_contain_text("已停止等待")
        assert page.evaluate(
            "Object.keys(localStorage).every(k => k.startsWith('agora-chats-v1:'))"
        )
        page.reload()
        expect(page.locator("#model")).to_be_enabled()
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
            page.locator("#clear:visible, #newChat:visible").click()
        reader = (Path(__file__).resolve().parents[1] / "frontend/reader.html").as_uri()
        urls = ["http://127.0.0.1:8000/reader.html"]
        if os.getenv("TEST_FILE_READER") == "1":
            urls.append(reader)
        for url in urls:
            page.goto(url)
            expect(page.locator("#results button")).to_have_count(21)
            page.locator("#query").fill("焦慮")
            expect(page.locator("mark")).to_contain_text("future")
            page.get_by_role("button", name="小練習").click()
            expect(page.locator("#reflection")).to_contain_text("等消息")
            page.locator("#query").fill("throw away the thought")
            expect(page.locator("#where")).to_contain_text("第 8 卷")
            page.locator("#next").click()
            expect(page.locator("#where")).to_contain_text("第 2 段")
            page.locator("#prev").click()
            expect(page.locator("#where")).to_contain_text("第 1 段")
            page.locator("#query").fill("nothing-zzzzz")
            expect(page.locator("article")).to_be_hidden()
            page.locator("#query").fill("")
            expect(page.locator("#results button")).to_have_count(525)
            page.locator("#book").select_option("12")
            page.locator("#results button").last.click()
            expect(page.locator("#next")).to_be_disabled()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.goto("http://127.0.0.1:8000/reader.html#8-1")
        expect(page.locator("#topic")).to_have_text("職涯與比較")
        page.close()
        print(width, "ok")
    browser.close()
