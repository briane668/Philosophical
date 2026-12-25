"""Check a Codespace's own credentials without exposing secrets or provider errors."""

import argparse
import asyncio
import os

import httpx

from backend import cloud, main

HINTS = {
    401: "驗證失敗，請檢查這個 Codespace 使用的金鑰。",
    403: "權限不足或網路政策拒絕連線。清單權限與生成權限可能不同。",
    404: "請確認模型名稱及專案存取權。",
    429: "請檢查 API 額度與速率限制。",
}


async def check(paid=False):
    if not os.getenv("OPENAI_API_KEY", "").strip():
        print("此執行環境未讀到 OPENAI_API_KEY。")
        return 1
    if "mini" not in cloud.models():
        print("請確認 ENABLE_OPENAI=1 且 OPENAI_MINI_MODEL 未設為空白。")
        return 1
    if not paid:
        try:
            async with httpx.AsyncClient(timeout=15, trust_env=cloud.use_proxy()) as client:
                response = await client.get(
                    "https://api.openai.com/v1/models",
                    headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
                )
            if response.status_code != 200:
                print(
                    "HTTP",
                    response.status_code,
                    HINTS.get(response.status_code, "無法取得清單。"),
                )
                return 1
            names = {row["id"] for row in response.json()["data"]}
        except (httpx.HTTPError, TypeError, KeyError, ValueError):
            print("連線失敗或模型清單格式異常。")
            return 1
        print("模型清單驗證成功。未送出對話或向量請求。")
        for key, name in cloud.models().items():
            if key in cloud.CANDIDATES:
                print(key, "已列出" if name in names else "未列出")
        return 0 if cloud.models()["mini"] in names else 1

    if main.dense_enabled and not main.semantic.vectors:
        print("語意索引尚未建立，請先使用 OPENAI_SEMANTIC=0。")
        return 1
    trace = {}
    request = main.ChatRequest(
        message="三十歲了，我的職涯好像落後同齡人", model_id="mini", cloud_consent=True
    )
    result = await main.run_dialogue(request, limiter=None, trace=trace)
    print(
        "候選段落數",
        len(trace["candidates"]),
        "處理階段",
        trace["stage"],
        "結果",
        result["status"],
    )
    if trace["stage"] in ("ok", "model_abstained", "validation"):
        print("OpenAI 已回覆。")
    if trace["stage"] == "model_abstained":
        print("模型判定原典依據不足，未產生可引用的回答。金鑰已通過本次請求。")
    if result["status"] != "ok":
        if "http_status" in trace:
            code = trace["http_status"]
            print("HTTP", code, HINTS.get(code, "請檢查模型對結構化輸出的支援。"))
        if "error" in trace:
            print(trace["error"])
        return 1
    print(
        "已驗證引用",
        result["citations"][0]["chunk_id"],
        "Token",
        result.get("usage", {}),
    )
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-paid", action="store_true")
    raise SystemExit(asyncio.run(check(parser.parse_args().allow_paid)))
