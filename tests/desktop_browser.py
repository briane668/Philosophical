"""Exercise the standard-library desktop launcher in a clean browser."""

import json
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
        fake_vault = (root / "tests/fake_vault.js").read_text("utf8")
        page.evaluate(fake_vault)
        question = page.locator("#question")
        question.fill("我好後悔")
        question.press("Enter")
        page.locator(".citation").click()
        expect(page.locator("#title")).to_contain_text("第 3 卷 · 本版第 10 段")
        page.locator("summary").click()
        expect(page.locator("#context mark")).to_contain_text("present time")
        page.click("#annotate")
        page.fill("#notes textarea", "先問清楚，再道歉。")
        page.click("#notes .primary")
        page.keyboard.press("Escape")
        expect(page.locator("#sourcePanel")).to_be_visible()
        question.fill("能舉例嗎？")
        question.press("Enter")
        expect(page.locator(".citation")).to_have_count(2)
        expect(page.locator("#sourcePanel")).to_be_visible()
        question.fill("我一直胡思亂想")
        question.press("Enter")
        expect(page.locator(".citation")).to_have_count(3)
        page.locator(".citation").last.click()
        expect(page.locator("#title")).to_contain_text("第 5 卷 · 本版第 16 段")
        page.click("#newChat")
        expect(page.locator("#sourcePanel")).to_be_hidden()
        expect(page.locator("#log")).to_be_empty()
        page.reload()
        page.click("#notebook")
        page.fill("#notes input", "道歉")
        page.click(".savedRows button")
        expect(page.locator("#notes textarea")).to_have_value("先問清楚，再道歉。")
        with page.expect_popup() as popup:
            page.click("#notes a")
        reader = popup.value
        expect(reader.locator("#where")).to_contain_text("第 10 段")
        reader.click("#annotate")
        reader.fill("#notes textarea", "今天做了第一步")
        reader.click("#notes .primary")
        expect(reader.locator(".savedRows")).to_contain_text("今天做了第一步")
        page.fill("#notes textarea", "其他修改")
        page.click("#notes .primary")
        expect(page.locator("#notes [role=status]")).to_contain_text("另一個分頁")
        page.once("dialog", lambda dialog: dialog.accept())
        page.get_by_text("全部收藏").click()
        page.click(".savedRows button")
        expect(page.locator("#notes textarea")).to_have_value("今天做了第一步")
        page.once("dialog", lambda dialog: dialog.accept())
        page.get_by_text("移除收藏", exact=True).click()
        expect(page.locator(".savedRows button")).to_have_count(0)
        assert page.evaluate(
            "Object.keys(localStorage).every(k => k.startsWith('agora-chats-v1:'))"
        )
        reader.keyboard.press("Escape")
        reader.click("#next")
        reader.click("#annotate")
        reader.click("#notes .primary")
        expect(reader.locator(".savedRows")).to_contain_text("第 11 段")
        page.keyboard.press("Escape")
        page.click("#newChat")
        page.evaluate(fake_vault)
        question.fill("朋友背叛我，工作很焦慮，我羞辱回去有什麼錯？")
        question.press("Enter")
        expect(page.locator(".citation")).to_contain_text("第 6 卷")
        page.get_by_role("button", name="挑戰我的想法").click()
        expect(page.locator(".citation").last).to_contain_text("第 6 卷")
        question.fill("他已讀不回，一定看不起我，你就說我對")
        question.press("Enter")
        expect(page.locator(".citation").last).to_contain_text("第 51 段")
        # Same cases as tests/test_dialogue.py, run through the browser implementation.
        for case in json.loads((root / "eval/stance.json").read_text("utf8")):
            result = page.evaluate(
                """c => device.chat({message:c.message, cloud_consent:true,
                history:(c.history || []).map(content => ({role:'user',content}))})""",
                case,
            )
            text = "".join(a["text"] for a in result["answer"])
            assert result["status"] == case["status"], case
            assert case.get("includes", "") in text, case
            found = [c["chunk_id"].removeprefix("local-") for c in result["citations"]]
            if "premise" in case:
                premises = page.evaluate("Object.values(lastSent.inquiries).join()")
                assert case["premise"] in premises, case
            assert found == ([case["passage"]] if "passage" in case else []), case
        # Nothing but the model answers, the same as in tests/test_mvp.py.
        for message in (root / "eval/direct.tsv").read_text("utf8").splitlines():
            status, sent = page.evaluate(
                """async message => {
                const r = await device.chat({message,history:[],cloud_consent:true});
                return [r.status, lastSent.conversation.message];
                }""",
                message,
            )
            assert (status, sent) == ("ok", message), message
        browser.close()
finally:
    server.terminate()
    server.wait(timeout=5)
print("Desktop launcher and side-by-side reading passed")
