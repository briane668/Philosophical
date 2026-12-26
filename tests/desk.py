"""Decision journal, daily passage, seven-day practice and quote cards. No API calls."""

import json
import os
import shutil
from datetime import date, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
shots = os.getenv("SCREENSHOTS")


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


server = ThreadingHTTPServer(
    ("127.0.0.1", 0), partial(Quiet, directory=str(root / "frontend"))
)
Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/"


def snap(page, name):
    if shots:
        page.screenshot(path=f"{shots}/{name}.png", full_page=True)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=shutil.which("chromium"))
    context = browser.new_context(
        viewport={"width": 390, "height": 844}, accept_downloads=True
    )
    context.set_default_timeout(5000)
    errors, external = [], []
    context.on("weberror", lambda e: errors.append(str(e.error)))
    context.on(
        "request",
        lambda r: None if r.url.startswith((url, "blob:")) else external.append(r.url),
    )
    chat = context.new_page()
    chat.goto(url)
    snap(chat, "home-mobile")
    chat.fill("textarea", "我媽生病了，我要不要辭職照顧她？")
    chat.evaluate((root / "tests/fake_vault.js").read_text("utf8"))
    chat.check("#consent")
    chat.click("#send")
    with chat.expect_popup() as popup:
        chat.get_by_role("button", name="記成決定").click()
    page = popup.value
    title = page.get_by_label("你在決定什麼？")
    expect(title).to_have_value("我媽生病了，我要不要辭職照顧她？")
    assert "%" not in page.url
    page.get_by_label("你目前傾向怎麼做？").fill("先請假一個月，因為復健最需要人陪")
    snap(page, "decide-1")
    page.get_by_role("button", name="請馬可反問").click()
    expect(page.locator("form")).to_contain_text("第 8 卷 · 本版第 34 段")
    page.get_by_label("如果換成你倒下").fill("不會希望他們辭職")
    page.get_by_label("你最擔心發生什麼？").fill("主管不准假")
    page.get_by_label("出現什麼事實").fill("復健超過三個月")
    page.get_by_label("那麼，你現在的決定是？").fill("先請假 <b>一個月</b>")
    snap(page, "decide-2")
    page.get_by_role("button", name="存成決定卡").click()
    expect(page.locator("dl")).to_contain_text("先請假 <b>一個月</b>")
    expect(page.locator("dl b")).to_have_count(0)
    expect(page.locator("#status")).to_contain_text("已儲存")
    snap(page, "decision")

    with page.expect_download() as d:
        page.get_by_role("button", name="加入行事曆").click()
    event = Path(d.value.path()).read_bytes().decode()
    review = date.today() + timedelta(days=30)
    assert f"DTSTART:{review:%Y%m%d}T090000\r\n" in event
    assert "請假" not in event and "辭職" not in event

    # Make the stored decision due, then review it.
    page.evaluate(
        "date => desk.update(d => { d.decisions[0].review = date; })",
        str(date.today()),
    )
    chat.bring_to_front()
    chat.evaluate("remind()")
    expect(chat.locator("#desk")).to_contain_text("1 待回顧")
    page.bring_to_front()
    page.reload()
    page.get_by_role("link", name="決定紀錄").click()
    expect(page.locator("#due")).to_have_text("1")
    page.locator(".item.due").click()
    page.get_by_role("button", name="開始回顧").click()
    page.get_by_text("沒有發生", exact=True).click()
    page.locator("fieldset").nth(1).get_by_text("會", exact=True).click()
    page.get_by_label("關於自己怎麼做決定").fill("我高估了主管的反對")
    snap(page, "review")
    page.get_by_role("button", name="完成回顧").click()
    expect(page.locator("dl")).to_contain_text("我高估了主管的反對")
    page.get_by_role("button", name="全部決定").click()
    expect(page.locator("main")).to_contain_text("最擔心的事有 1 次沒有發生")
    expect(page.locator("#due")).to_be_hidden()

    # Safety applies before anything is saved.
    page.get_by_role("button", name="記下一個決定").click()
    page.get_by_label("你在決定什麼？").fill("我想結束自己的生命")
    page.get_by_label("你目前傾向怎麼做？").fill("撐不下去了")
    page.get_by_role("button", name="請馬可反問").click()
    expect(page.locator(".notice")).to_contain_text("緊急服務")
    assert len(page.evaluate("desk.load().decisions")) == 1
    page.once("dialog", lambda d: d.accept())
    page.get_by_role("link", name="今日一段").click()

    page.locator("main textarea").fill("今天先做一件事")
    page.get_by_role("button", name="寫下回答").click()
    expect(page.locator("#status")).to_contain_text("已儲存")
    expect(page.get_by_role("button", name="更新回答")).to_be_visible()
    snap(page, "today")
    with page.expect_download() as d:
        page.get_by_role("button", name="製作引文卡片").click()
    image = Path(d.value.path())
    assert image.read_bytes().startswith(b"\x89PNG") and image.stat().st_size > 50000
    if shots:
        shutil.copy(image, f"{shots}/card.png")

    page.get_by_role("link", name="七日練習").click()
    snap(page, "weeks")
    page.get_by_role("button", name="和焦慮相處").click()
    snap(page, "week-1")
    for n in range(7):
        page.locator("main textarea").fill(f"觀察 {n}")
        page.get_by_role("button", name="完成這一天").click()
        expect(page.locator("main .item")).to_have_count(n + 1)
    expect(page.locator("main")).to_contain_text("七天都完成了")

    # Backup survives a wiped browser, and invalid files change nothing.
    with page.expect_download() as d:
        page.click("#export")
    backup = Path(d.value.path()).read_text("utf8")
    before = page.evaluate("JSON.stringify(desk.load())")
    for bad in ["not json", json.dumps({"decisions": [{"id": "x"}], "daily": {}, "weeks": {}})]:
        page.set_input_files(
            "#file", {"name": "b.json", "mimeType": "application/json", "buffer": bad.encode()}
        )
        expect(page.locator("#status")).to_contain_text("不是有效")
        page.evaluate("document.querySelector('#status').textContent = ''")
        assert page.evaluate("JSON.stringify(desk.load())") == before
    page.evaluate("localStorage.clear()")
    page.reload()
    page.set_input_files(
        "#file",
        {"name": "b.json", "mimeType": "application/json", "buffer": backup.encode()},
    )
    expect(page.locator("#status")).to_contain_text("匯入完成")
    assert page.evaluate("JSON.stringify(desk.load())") == before

    # Damaged data is reported and left untouched.
    page.evaluate("Object.keys(localStorage).forEach(k => localStorage.setItem(k, '{oops'))")
    page.reload()
    expect(page.locator("main")).to_contain_text("無法讀取紀錄")
    assert page.evaluate("Object.values(localStorage)[0]") == "{oops"
    page.evaluate("localStorage.clear()")

    # Every built-in passage must produce a card.
    page.goto(url + "desk.html")
    assert page.evaluate(
        """async () => {
          for (const [book,paragraph,,item] of library.rows.filter(r => r[3]))
            if (!(await desk.card({book,paragraph,quote:item.quote,translation:item.ai_translation})).size) return false;
          return true;
        }"""
    )
    for width in (320, 390, 1280):
        page.set_viewport_size({"width": width, "height": 844})
        for tab in ("today", "decisions", "week"):
            page.goto(url + "desk.html#" + tab)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, tab)
        page.goto(url)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    snap(page, "home-desktop")
    page.goto(url + "desk.html#decisions")
    snap(page, "desk-desktop")
    assert not errors, errors
    assert not external, external
    browser.close()
server.shutdown()
print("Desk decisions, daily passage, practice, cards and backup passed")
