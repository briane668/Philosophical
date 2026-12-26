# 專案約定

- 直接在 `main` 開發、提交並推送。不開分支，也不開 PR，除非擁有者另外要求。
- 推送到 `main` 後，GitHub 會跑全部測試，通過才上線。推送前仍要先在本機跑完測試，推送後確認 Actions 結果。
- 動手前先讀 `HANDOFF.md`。兩條對話路徑（`backend/` 與 `frontend/`）要保持一致。
- 任何會花錢的動作（包括模型試聊、評測、產圖），都要先告訴擁有者用途與估計費用，等擁有者同意才執行。結果記入 `docs/MODEL_LOG.md`。
- 不用 API 產圖。需要圖片時，提供提示詞、尺寸與參考圖，由擁有者自己用 ChatGPT 製作後交回。
- 不提交金鑰、`.env` 或私人對話。

## 測試

```sh
python -m unittest discover -s tests
python tests/mobile.py
python tests/desk.py
python tests/memory.py
python tests/desktop_browser.py
```

`tests/browser.py` 需要先執行 `uvicorn backend.main:app --port 8000`。
