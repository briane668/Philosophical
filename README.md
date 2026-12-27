# 哲人殿堂 · Philosophers’ Agora

**接續開發請先讀 [開發交接文件](HANDOFF.md)，內含目前進度、下一輪任務與驗收情境。**

以《沉思錄》為依據的繁中反思工具。現階段供本機開發與個人試用，角色與肖像皆為 AI 模擬。詳見 [產品規格](PROJECT_SPEC.md)。

## 核心方向 · 讓哲人檢驗判斷

優先開發以原典為依據的哲學對話。閱讀與收藏只輔助查證。哲人應尊重使用者的處境，保留獨立判斷。使用者只在述說困難時，不預設其想法有錯。請求背書時，先問理由是否充分，也允許使用者提出反例推翻哲人的詮釋。

試著問「他先羞辱我，我羞辱回去有什麼錯？」再按「挑戰我的想法」。第一次檢視追究責任與複製羞辱的差別，第二次交換雙方位置，檢查同樣的原則是否仍然適用。

- 安全分流在檢索之前。以 data/inquiry.json 的五組規則優先找能檢驗當前主張的摘句，其他情形沿用主題詞檢索。短追問可回溯近期使用者訊息。data/challenges.tsv 提供書桌使用的反問。
- 對話需要 OpenAI 金鑰。採混合檢索，向量為主，中文 BM25 與主題詞為輔，最多五個候選。關鍵字命中時，排名第一的已校對段落固定保留一個名額。向量服務失敗時自動改用關鍵字。模型先判斷問題是否與人生處境有關，無關就婉拒。檢索用的中文註解由 AI 撰寫，只用來找段落，不會當成原文顯示。生成時把待檢驗的問題與原文分開傳入，要求以原文為準。
- 核對所選證據 ID、原文摘句及部分明顯附和措辭。這些檢查無法證明每個推論都符合原意，規則也可能誤解否定、反諷或多重意圖。評測方法與結果見[模型紀錄](docs/MODEL_LOG.md)。

## 電腦版快速開始

安裝 Python 3.12，下載並解壓完整專案。Windows 雙擊 `desktop.bat`，macOS 或 Linux 在專案目錄執行 `python3 desktop.py`。程式會自動開啟 http://127.0.0.1:8765/ 。保留終端機視窗，使用完畢關閉分頁並按 Ctrl+C 結束程式。

電腦版只使用 Python 內建功能，在本機供應白名單內的網頁檔案，不安裝套件、不讀取 .env。對話需從「設定」輸入個人 OpenAI 金鑰。讀原典、收藏與書桌不需要金鑰。個人金鑰的儲存與安全限制見下節。若需要 Ollama、語意檢索或伺服器端金鑰，使用下方 FastAPI 版。

試著輸入「我很後悔當初的決定」，點選「查閱原典」，展開前後文查看標示的英文摘句。寬度達 1040 像素時，原文與對話並排，可以接著輸入「能舉例嗎？」。按 Esc 收起原文，Shift + Enter 換行。切換模型或開始新對話會清除本頁對話。

### 收藏原典與反思筆記

在聊天引用卡按「查閱原典」，或在閱讀頁選擇任一段，再按「收藏與筆記」。可留空直接收藏，或寫下最多 4,000 字的反思後儲存。上方「收藏」可搜尋筆記、主題、譯意與英文原文，點選結果即可修改、移除或開啟完整原文。收藏依最近更新排序，同一版本每段一筆。

筆記以明文留在目前瀏覽器的網站儲存空間，僅在主動儲存時寫入，不加入聊天紀錄或模型請求。電腦版和 FastAPI 版使用不同連接埠，各自保存。共用電腦上的其他使用者可能讀到筆記，清除網站資料會刪除收藏。未開啟跨裝置同步。

### 書桌：決定、每日一段與七日練習

從上方「書桌」進入，或在對話回覆下按「記成決定」。全部功能都在瀏覽器執行，不呼叫模型。

- **決定紀錄**：寫下理由，回答一個取自原典的反問，再記錄擔心的事、改變主意的條件與把握程度。可選 7、30 或 90 天後回顧，並下載行事曆檔。行事曆內容不含決定本身。
- **今日一段**：每天一段原典與一個問題。
- **七日練習**：三個主題，每天一個小練習。
- **引文卡片**：從書桌或對話的原典面板產生圖片。

紀錄以明文留在目前瀏覽器，換裝置或清除網站資料就會消失。可匯出 JSON 備份，再到其他裝置匯入。備份不含原典收藏與筆記。

## 手機安裝與個人金鑰（實驗版）

手機版是可安裝的網頁 App（PWA）。只需將 `frontend/` 內的靜態檔案放到自己信任、使用獨立來源的 HTTPS 空間，保留檔名和目錄結構。可以使用有存取限制的靜態代管。請勿上傳整個專案、.env 或任何金鑰。無需維護 Python 服務。GitHub 原始碼頁、直接開檔或區網 HTTP 網址無法完成安裝。

使用 GitHub Pages 時，先到 Settings → Pages 將 Source 設為 GitHub Actions。之後每次推送到 `main`，`.github/workflows/pages.yml` 會先跑全部測試，通過才發布 `frontend/`，也可在 Actions 頁手動執行。發布後的網站是公開的。

1. 用手機開啟網站，iPhone 用 Safari「分享 → 加入主畫面」，Android 用 Chrome 選單「安裝應用程式」或「加到主畫面」。
2. 從主畫面連網開啟一次，在「設定」確認離線就緒。裝置可離線閱讀與使用書桌，對話需連網。清除網站資料或系統回收快取後需重新連網。
3. 要和馬可對話，開啟「設定 → 我的 OpenAI 金鑰」，貼上自己的新金鑰。預設只留在本頁記憶體。可選擇以至少 12 字元的獨立密碼加密保存，重新整理後需解鎖。可在設定鎖定或移除。更換裝置需重新輸入，無同步或密碼復原。變更金鑰會清空本頁對話。
4. 載入金鑰即表示同意傳送資料，之後即可對話。通過安全檢查才會直接呼叫 OpenAI，按個人 API 帳戶計費。此模式也可在 Python 版使用，無須填寫 .env。個人模式不使用伺服器端的限流或模型設定。網路、瀏覽器跨來源限制或模型權限可能造成失敗。

加密採 PBKDF2-SHA256（60 萬次、隨機鹽）與 AES-256-GCM。只保護儲存中的資料。遭竄改的網頁、惡意擴充套件或已解鎖裝置仍可能洩漏金鑰。僅供個人試用，請使用專用低權限金鑰，監控用量。勿將開發者共用金鑰放進網頁。若由營運者付費，應改由受驗證、有限額的後端代理。

開發時可執行 `python -m http.server 8080 --bind 127.0.0.1 --directory frontend`，以同一台電腦開啟 http://localhost:8080/ 。更新靜態檔案時遞增 frontend/sw.js 的 version，關閉舊分頁後重開。安全規則或提示變動後重新執行 `python export_reader.py`。已安裝 Playwright 和 Chromium 時，執行 `python tests/mobile.py` 可離線模擬測試。

## 免安裝閱讀與反思

下載並解壓完整專案，保留 frontend 目錄中的相鄰檔案，使用支援本機 JavaScript 的瀏覽器開啟 `frontend/reader.html`。閱讀頁不需要伺服器或金鑰。可瀏覽 12 卷 525 段、搜尋英文原文或繁中導讀、切換 19 個主題的生活例子、不同觀點與小練習。外部版本連結需網路。此頁不提供自由輸入對話。若瀏覽器限制本機檔案，啟動下方服務後點選「讀原典」。


導讀資料來自 data/readings.tsv 和 data/practice.tsv。來源、翻譯或導讀變動後執行 `python export_reader.py` 重建 frontend/reader-data.js。測試會比對靜態版本。可用 `TEST_FILE_READER=1 python tests/browser.py` 在允許 file:// 的環境額外測試直接開檔。

## FastAPI 版快速啟動

先安裝 Python 3.12。Windows 雙擊 `start.bat`，macOS 或 Linux 在專案目錄執行 `python3 start.py`。第一次會建立本機 `.env` 和 `.venv`，並安裝套件。既有 `.env` 不會被改寫。

- 如需伺服器端金鑰，請自行編輯 `.env` 中的 `OPENAI_API_KEY=`。若服務已啟動，修改後請重新啟動。
- 若沿用舊設定，請確認 `ENABLE_OPENAI=1`。也可以留空，改在網頁「設定」輸入個人金鑰。開啟 http://127.0.0.1:8000/。伺服器模型需勾選同意，個人金鑰以載入表示同意，之後才會傳送問題。請勿將金鑰貼到對話或提交 Git。
- 本機開發可在 VS Code 開啟整個專案資料夾，使用 Codex 擴充套件的本機任務。請它先讀本頁及 docs/MODEL_STRATEGY.md 接續開發。應用程式的 API 金鑰與 Codex 登入分開管理。

## 手動安裝（選用）

使用 Python 3.12，於專案根目錄執行以下命令。

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python embed_and_index.py
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Windows PowerShell 請以 `.venv\Scripts\Activate.ps1` 啟用環境。前後端共用本機 8000 埠，瀏覽器開啟 `http://127.0.0.1:8000/`。健康檢查為 `GET /api/health`，可查看資料筆數與已選模式，未探測模型是否在線。

試問「我已經 30 歲了，總覺得落後別人」，點擊第 8 卷本版第 1 段，對照 George Long 的英文與 AI 譯意。接著問「那具體怎麼做？」。Enter 送出，Shift+Enter 換行，Esc 關閉原典。

### 模型模式與開發決策

- [模型策略、評測規準與版本路線圖](docs/MODEL_STRATEGY.md)
- [OpenAI 設定、語意索引、基準測試及盲評操作](docs/OPENAI_AND_EVAL.md)
- 伺服器模式提供 OpenAI mini 和 quality 兩個實驗性候選，預設停用。需要伺服器設定、使用者同意和可用的 API 額度。模型選單由 GET /api/models 提供。尚無通過正式品質驗收的生成模型。


- 沒有金鑰時無法對話，也沒有預寫回答可替代。安全分流在本機執行，不需金鑰或同意。
- 對話時頭像會沉思、開口與換表情，文字逐字出現並有打字音效（可關閉），點一下可直接看完。系統設定為減少動態效果時，只換表情。
- 中文字體為思源宋體（Noto Serif TC，SIL OFL 1.1），隨網站提供，不連外部字體服務。授權見 `frontend/serif-license.txt`。
- 記憶預設關閉。使用者開啟後，模型每次回答時可附一句重點筆記，不另外呼叫。筆記最多 40 則，只存在瀏覽器的 localStorage，未加密，可修改、刪除、匯出與匯入。提問時筆記會一起傳給 OpenAI。自架伺服器只轉送，不保存。
- 角色以第一人稱說話，設定在 `data/persona.md`。生平在 `data/life.json`，每條附出處，事實整理自《沉思錄》、維基百科英文版（CC BY-SA 4.0，改寫為中文摘要）與他寫給老師弗朗托的書信（Haines 英譯，1919 至 1920 年）。書信只收錄自行改寫的中文摘要與短引文。該譯本在美國因出版年代屬公有領域，美國以外的權利依所在地確認。直接問他是不是真人，程式會回答是 AI。
- 選用 Ollama 時，先在同一台機器安裝支援結構化 JSON 的本地模型，設定 Ollama 服務端 `OLLAMA_NO_CLOUD=1` 並重新啟動該服務。確認模型已在本機且信任該服務後，依 `.env.example` 建立根目錄 `.env`，將 `OLLAMA_MODEL` 設成已安裝的模型名，重啟應用。僅連線到 127.0.0.1 的 11434 埠，先查模型資訊並拒絕遠端模型，再送出問題、最近十六則訊息與最多五項證據。僅作一次生成，逾時設定 45 秒，最多 512 個生成 token。停止等待會中止瀏覽器請求，模型端可能繼續執行。請另外確認本機模型服務的記錄設定。
- Ollama 模式以中文 BM25 搜尋 `data/passage_notes.json`，不使用向量，問題不離開本機。本機模式無需啟動 Qdrant、OpenAI 或向量模型。舊的 `meditations_chunks.json`、`eval/run_eval.py` 與 `eval/results.json` 僅作歷史參考，舊評測會呼叫外部服務，請勿用於私人對話。

## Phase 0 · 資料與基礎

1. 保留 FastAPI、靜態網頁與既有 EPUB。核對 [版本](https://standardebooks.org/ebooks/marcus-aurelius/meditations/george-long) 及 `data/source_manifest.json`。取得日期指本次自儲存庫接收的日期。EPUB 內的 dc:rights 聲明來源在美國被認為屬公有領域，編輯貢獻採 CC0。美國以外的權利需依所在地確認。肖像為本專案 AI 生成。
2. `python parse_epub.py` 核對核准旗標、SHA-256 與版本網址，從 12 卷 XHTML 依序抽取 525 個 p 元素，移除註腳索引並正規化空白。以版本、卷、本版段序定位，保留內容雜湊。段序與通行節號可能不同。
3. `python embed_and_index.py` 輸出可重建的 `data/processed/index.json` 供核對。服務啟動時直接從已驗證的 EPUB 重建記憶體索引。新增版本前請重新審查權利與原文、更新版本 ID 及雜湊，並重新對照 `data/readings.tsv` 的段落、譯意、詮釋與測試。
4. 角色設定在 `data/marcus.json`，檢索與生成介面在 `backend/search.py` 和 `backend/dialogue.py`。後續可增加角色設定與供應商，現階段只開放馬可。語音、多哲人思辨、帳號及長期記憶均未實作。

## Phase 1 · 對話與查證

- `GET /api/philosophers` 與 `GET /api/philosophers/marcus_aurelius` 提供人物與作品資料。網頁已選取唯一角色。
- `POST /api/chat` 接受 `{"message":"我對未來很焦慮","history":[]}`。歷史僅接受 user、assistant。安全分流優先，之後檢索、生成、檢查輸出與當次證據 ID。英文摘句須逐字存在於指定段落。版本、作者、網址由後端組裝。無依據或錯誤 ID 回傳 insufficient_evidence，服務故障回傳 unavailable。前端可透過 `GET /api/sources/{chunk_id}` 查看同卷相鄰段落。完整上下文含歷史觀點，可能涉及死亡等敏感敘述。
- 應用不寫入聊天紀錄、不啟用跨域存取。單次最多 1,000 字，單程序每分鐘最多 30 次一般請求，最多兩個生成工作。危機回應不使用角色與引用。安全檢查依賴規則及近期對話，可能漏判或誤判。沒有臨床驗證，不宜公開提供醫療或危機服務。

## 驗證

```sh
python -m unittest discover -s tests -v
python tests/desktop_browser.py  # 需 Playwright 和 Chromium，請先關閉電腦版
# 選用瀏覽器測試，另開終端機，維持伺服器運行
python -m pip install playwright
python -m playwright install chromium
python tests/browser.py
```

自動測試以替身取代 OpenAI，不需金鑰、不花錢，只驗證流程、檢索、引用與安全分流。回答品質另以付費評測檢查，方法見 [操作手冊](docs/OPENAI_AND_EVAL.md)。
