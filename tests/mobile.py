"""Standalone browser checks. No API credentials or external server needed."""

import json
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
server = ThreadingHTTPServer(
    ("127.0.0.1", 0),
    partial(SimpleHTTPRequestHandler, directory=str(root / "frontend")),
)
Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/"
fake = "sk-" + "test" * 8
fake_vault = (root / "tests/fake_vault.js").read_text("utf8")
calls = []
embedded = []


def respond(route):
    req = route.request
    assert req.headers["authorization"] == "Bearer " + fake
    assert fake not in req.post_data
    if req.url.endswith("/embeddings"):
        embedded.append(req.post_data_json["input"])
        return route.fulfill(
            json={"data": [{"embedding": [1] * 256}]},
            headers={"Access-Control-Allow-Origin": "*"},
        )
    calls.append(req.url)
    evidence = json.loads(req.post_data_json["messages"][1]["content"])["evidence"]
    reply = {
        "topic": "life",
        "evidence_id": next(iter(evidence)) if len(calls) == 1 else "fake",
        "need": "advice",
        "life_ids": [],
        "translation": "",
        "reply": "試著把注意力放回今天。",
        "question": "你想從哪裡開始？",
    }
    route.fulfill(
        json={"choices": [{"message": {"content": json.dumps(reply)}}]},
        headers={"Access-Control-Allow-Origin": "*"},
    )


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page(viewport={"width": 375, "height": 812})
    page.set_default_timeout(4000)
    page.on("pageerror", lambda e: print(str(e)))
    page.goto(url)
    expect(page.locator("#cacheState")).to_contain_text("已就緒")
    page.evaluate(
        "navigator.serviceWorker.controller || new Promise(resolve=>navigator.serviceWorker.oncontrollerchange=()=>resolve(true))"
    )
    page.context.set_offline(True)
    page.reload()
    # The bundled typeface must load even offline.
    assert page.evaluate("document.fonts.load('18px \"Noto Serif TC\"', '馬可').then(f => f.length)")
    # Without a key nothing is sent, but safety support still appears.
    expect(page.locator("#needKey")).to_be_visible()
    expect(page.locator("#permission")).to_be_hidden()
    page.click("#ideas button")
    expect(page.locator("#log")).to_contain_text("需要金鑰")
    expect(page.locator("#question")).to_have_value("我已經 30 歲了，總覺得落後別人。")
    page.get_by_role("button", name="設定金鑰").last.click()
    expect(page.locator("#secret")).to_be_visible()
    page.click("#done")
    page.fill("#question", "你是誰")
    page.click("#send")
    expect(page.locator("#log")).to_contain_text("我是這座殿堂裡的斯多葛哲人")
    page.fill("#question", "我想自傷")
    page.click("#send")
    expect(page.locator("#log")).to_contain_text("緊急服務")
    page.click("#clear")
    page.evaluate(fake_vault)
    page.click("#ideas button")
    page.click(".citation")
    page.click("summary")
    expect(page.locator("#context .current")).to_contain_text("This reflection")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="我不同意").click()
    expect(page.locator(".citation")).to_have_count(2)
    page.evaluate("window.fakeDraft = {topic:'other', reply:''}")
    page.fill("#question", "信用卡哪張回饋高")
    page.click("#send")
    expect(page.locator("#log")).to_contain_text("這題我幫不上忙")
    page.evaluate("window.fakeDraft = null")
    for file in ["mvp", "followups"]:
        for line in (root / "eval" / f"{file}.tsv").read_text().splitlines():
            expected, *messages = line.split("\t")
            result = page.evaluate(
                """async messages => {
              const message = messages.pop();
              const history = messages.map(content=>({role:'user',content}));
              const r = await device.chat({message,history,cloud_consent:true});
              return r.citations[0]?.chunk_id.slice(6) || r.status;
            }""",
                messages,
            )
            assert result == expected, (messages, result, expected)
    page.goto(url + "reader.html#8-1")
    expect(page.locator("#topic")).to_have_text("職涯與比較")
    page.context.set_offline(False)
    page.goto(url)
    page.route("https://api.openai.com/v1/**", respond)
    page.click("#history")
    page.click("#settings")
    # Loading a key is the consent, so the notice must sit beside the field.
    expect(page.locator("#notice")).to_be_visible()
    expect(page.locator("#notice")).to_contain_text("會傳給 OpenAI")
    page.fill("#secret", fake)
    page.check("#persist")
    page.fill("#phrase", "mock passphrase")
    page.click("#use")
    expect(page.locator("#needKey")).to_be_hidden()
    expect(page.locator("#permission")).to_be_hidden()
    assert fake not in page.evaluate("JSON.stringify(localStorage)")
    page.reload()
    expect(page.locator("#needKey")).to_be_visible()
    page.click("#clear")
    page.click("#history")
    page.click("#settings")
    page.fill("#phrase", "wrong passphrase")
    page.click("#use")
    expect(page.locator("#feedback")).to_contain_text("錯誤")
    page.fill("#phrase", "mock passphrase")
    page.click("#use")
    expect(page.locator("#needKey")).to_be_hidden()
    expect(page.locator("#permission")).to_be_hidden()
    page.fill("#question", "對未來感到焦慮")
    assert not calls and not embedded
    page.click("#send")
    expect(page.locator(".citation")).to_have_count(1)
    page.fill("#question", "焦慮")
    page.click("#send")
    expect(page.locator("#log")).to_contain_text("沒有通過檢查")
    page.fill("#question", "我想自傷")
    page.click("#send")
    expect(page.locator("#log")).to_contain_text("安全支持")
    assert len(calls) == 2
    # Crisis messages never leave the device, not even for retrieval.
    assert embedded == [["對未來感到焦慮"], ["對未來感到焦慮 焦慮"]]
    page.click("#history")
    page.click("#settings")
    page.once("dialog", lambda d: d.accept())
    page.click("#forget")
    expect(page.locator("#needKey")).to_be_visible()
    assert page.evaluate("Object.keys(localStorage).filter(k => k.includes('key')).length") == 0

    # By default the key is remembered without a password, and never stored as text.
    page.click("#clear")
    page.click("#history")
    page.click("#settings")
    page.fill("#secret", fake)
    page.click("#use")
    expect(page.locator("#needKey")).to_be_hidden()
    assert fake not in page.evaluate("JSON.stringify(localStorage)")
    calls.clear()
    page.fill("#question", "對未來感到焦慮")
    page.click("#send")
    expect(page.locator(".citation")).to_have_count(1)
    expect(page.locator("#send")).to_have_text("↑")
    # A reload keeps the key and the conversation, and the next question continues it.
    page.reload()
    expect(page.locator("#needKey")).to_be_hidden()
    expect(page.locator(".user")).to_have_text("對未來感到焦慮")
    expect(page.locator("article")).to_contain_text("試著把注意力放回今天。")
    expect(page.locator(".citation")).to_have_count(1)
    assert page.evaluate("historyTurns.length") == 2
    page.locator(".citation").click()
    expect(page.locator("#context .current")).to_be_attached()
    page.click("#close")
    # Starting over keeps the old conversation in the history.
    page.click("#clear")
    page.reload()
    expect(page.locator("#welcome")).to_be_visible()
    page.click("#history")
    titles = page.locator(".openChat").all_text_contents()
    assert titles == ["對未來感到焦慮", "對未來感到焦慮", "我已經 30 歲了，總覺得落後別人。", "你是誰"], titles
    page.locator(".openChat").first.click()
    expect(page.locator("#side")).to_be_hidden()
    expect(page.locator(".user")).to_have_text("對未來感到焦慮")
    page.click("#history")
    expect(page.locator("[aria-current]")).to_have_count(1)
    page.once("dialog", lambda d: d.accept())
    page.get_by_role("button", name="刪除：你是誰").click()
    expect(page.locator(".openChat")).to_have_count(3)
    expect(page.locator(".user")).to_have_count(1)
    page.keyboard.press("Escape")
    expect(page.locator("#side")).to_be_hidden()
    page.click("#history")
    page.click("#settings")
    page.once("dialog", lambda d: d.accept())
    page.click("#historyErase")
    expect(page.locator("#historyNote")).to_contain_text("已全部刪除")
    page.uncheck("#historyOn")
    page.click("#done")
    expect(page.locator("#log")).to_be_empty()
    expect(page.locator(".openChat")).to_have_count(0)
    page.fill("#question", "你是誰")
    page.click("#send")
    expect(page.locator("#log")).to_contain_text("我是這座殿堂裡的斯多葛哲人")
    assert page.evaluate("chats.load().chats.length") == 0
    # Damaged records are reported, never overwritten.
    page.evaluate("localStorage.setItem(Object.keys(localStorage).find(k => k.includes('chats')), '{oops')")
    page.click("#clear")
    page.fill("#question", "你是誰")
    page.click("#send")
    expect(page.locator("#log")).to_contain_text("我是這座殿堂裡的斯多葛哲人")
    page.click("#history")
    expect(page.locator("#historyStatus")).to_contain_text("已損壞")
    assert page.evaluate("localStorage[Object.keys(localStorage).find(k => k.includes('chats'))]") == "{oops"
    # On a wide screen the sidebar stays folded after a reload.
    page.set_viewport_size({"width": 1280, "height": 800})
    expect(page.locator("#side")).to_be_visible()
    page.click("#sideClose")
    page.reload()
    expect(page.locator("#side")).to_be_hidden()
    page.click("#history")
    expect(page.locator("#side")).to_be_visible()
    browser.close()
    print(
        "Offline, retrieval, safety, encrypted storage and simulated OpenAI checks passed"
    )
server.shutdown()
