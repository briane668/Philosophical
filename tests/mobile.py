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
        "evidence_id": next(iter(evidence)) if len(calls) == 1 else "fake",
        "support": "我聽見你的焦慮。",
        "view": "試著把注意力放回今天。",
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
    page.click("#ideas button")
    page.click(".citation")
    page.click("summary")
    expect(page.locator("#context .current")).to_contain_text("This reflection")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="能舉例嗎？").click()
    expect(page.locator("#log")).to_contain_text("同學剛升職")
    for file in ["mvp", "followups"]:
        for line in (root / "eval" / f"{file}.tsv").read_text().splitlines():
            expected, *messages = line.split("\t")
            result = page.evaluate(
                """async messages => {
              const message = messages.pop();
              const history = messages.map(content=>({role:'user',content}));
              const r = await device.chat({message,history,model_id:'guided'});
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
    page.click("#settings")
    page.fill("#secret", fake)
    page.check("#persist")
    page.fill("#phrase", "mock passphrase")
    page.click("#use")
    expect(page.locator("#model")).to_have_value("personal")
    assert fake not in page.evaluate("JSON.stringify(localStorage)")
    page.reload()
    expect(page.locator("#model")).to_have_value("guided")
    page.click("#settings")
    page.fill("#phrase", "wrong passphrase")
    page.click("#use")
    expect(page.locator("#feedback")).to_contain_text("錯誤")
    page.fill("#phrase", "mock passphrase")
    page.click("#use")
    expect(page.locator("#model")).to_have_value("personal")
    page.fill("textarea", "對未來感到焦慮")
    expect(page.locator("#send")).to_be_disabled()
    page.check("#consent")
    page.click("#send")
    expect(page.locator(".citation")).to_have_count(1)
    page.fill("textarea", "焦慮")
    page.click("#send")
    expect(page.locator("#log")).to_contain_text("原典依據不足")
    page.fill("textarea", "我想自傷")
    page.click("#send")
    expect(page.locator("#log")).to_contain_text("安全支持")
    assert len(calls) == 2
    # Crisis messages never leave the device, not even for retrieval.
    assert embedded == [["對未來感到焦慮"], ["焦慮"]]
    page.click("#settings")
    page.once("dialog", lambda d: d.accept())
    page.click("#forget")
    expect(page.locator("#model")).to_have_value("guided")
    assert page.evaluate("localStorage.length") == 0
    browser.close()
    print(
        "Offline, retrieval, safety, encrypted storage and simulated OpenAI checks passed"
    )
server.shutdown()
