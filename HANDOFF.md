# 哲人殿堂｜開發交接

## 給下一個對話的起始指令

> 請閱讀根目錄 HANDOFF.md、README.md、PROJECT_SPEC.md，先用 git status 和 git log 確認目前進度。延續斯多葛哲人的電腦版哲學對話，從下方第一個未完成的 P0 任務開始。先重現問題，再修改 Python 和瀏覽器兩條路徑，以不需金鑰的測試替身驗證。保留引用溯源。暫緩付費模型評測、閱讀器擴充與手機部署。完成後更新本文件，說明驗證結果與未完成事項。

## 產品決策

使用者要的是一位**有原典依據、願意質疑也願意修正自己的哲人**。以繁體中文回應，以斯多葛哲人自省、節制的語氣說話。承認感受與判斷對錯分開處理。使用者只在描述痛苦時，避免逼問或責怪。有具體主張時，公平重述理由，指出推論的界線，提出能改變判斷的問題。理由成立時說明成立條件，避免為反對而反對。

閱讀與收藏服務於查證。近期優先投入桌面對話、RAG 與人格一致性。多哲人、語音、Multi-Agent、手機發布、對話永久保存與模型排名都先延後。保留 [初始規格](PROJECT_SPEC.md) 作長期參考，近期工作順序依此文件及使用者最新指示調整。

## 已合併至 main 的功能

| 提交 | 可使用的功能 |
| --- | --- |
| `a22e357` | 五組主張檢索規則、19 組挑戰問題、人格提示詞 v4、部分明顯附和語句的輸出檢查 |
| `92be92b` | 對話與閱讀頁共用本機收藏、搜尋和筆記。筆記未加密，不送入模型 |
| `7ce5f40` | Python 內建功能啟動電腦版、寬螢幕並排查證、標示英文摘句 |
| `c2c2848` | 個人金鑰模式、選用加密保存與離線 PWA。2026-12-25 已部署至 GitHub Pages |
| `a6838f4` | 原典段落定位、離線閱讀與主題追問 |

## 修改前先分清兩條對話路徑

- **桌面優先**。Windows 雙擊 `desktop.bat`，其他系統執行 `python3 desktop.py`，開啟 http://127.0.0.1:8765/ 。只需 Python 3.12，不讀取 .env。`frontend/app.js` 管理最近十六則訊息、同意狀態與引用。桌面版及個人金鑰模式走 `frontend/device.js`。對話一律需要金鑰，2026-12-26 已移除本機引導。`frontend/search.js` 做混合檢索，最多五個候選，由 `frontend/vault.js` 直連 OpenAI。
- **FastAPI**。執行 `python3 start.py`，開啟 http://127.0.0.1:8000/ 。`backend/main.py` 負責整合候選，`backend/dialogue.py` 負責排序、生成資料和引用驗證。`backend/search.py` 做混合檢索，`backend/semantic.py` 取得向量及重建索引。`frontend/search.js` 是同一演算法的瀏覽器版，兩邊要一起改，測試會比對結果。索引在 `frontend/search-index.json`，原典或 `data/passage_notes.json` 變動後須執行 `python -m backend.semantic --allow-paid`。只改後端不會改到桌面版。
- **共用資料**。`data/marcus.json` 與 `backend/text_rules.py` 定義角色和提示詞。`data/inquiry.json` 描述待檢驗前提，目前涵蓋報復、欺瞞、推測動機、外在肯定和要求背書。`data/readings.tsv`、`practice.tsv`、`challenges.tsv` 位於 data 目錄，由 `embed_and_index.py` 依版本、卷、段組裝。共 525 段原文，21 段有校對過的摘句與練習，供書桌、閱讀頁與檢索使用。
- **安全與隱私**。2026-12-31 起不再攔截危機或醫療訊息，見下方「由模型直接回答」。無依據時回報不足，不編造引文。原文、譯意及現代詮釋要分開。引用採 George Long 英譯本的本版段序，未必對應其他版的節號。公開發布前仍需確認所在地權利。切勿提交金鑰、.env 或私人對話。金鑰僅在使用者主動設定後使用，避免將設定金鑰當成開發前提。

## 任務進度

### 書桌（2026-12-25 初版，待使用者試用）

`frontend/desk.html`、`desk.js`、`desk-core.js` 提供決定紀錄與回顧、今日一段、七日練習、引文卡片及備份。資料存在 localStorage，寫入前重讀並驗證，損壞時不覆寫。測試為 `tests/desk.py`。產品假設是決定紀錄能讓人回來，先看試用者 30 天後是否回顧，再投入更多功能。

### P0-1　辨識否定、立場及求助意圖（2026-12-25 完成初版）

- 共用案例在 `eval/stance.json`，由 `tests/test_dialogue.py` 與 `tests/desktop_browser.py` 分別驗證 Python 與瀏覽器。
- `data/inquiry.json` 的 `declined` 處理「不想報復」「不想說謊」。只求認同時回到前文爭點。
- 新增 8-34（責任與取捨）與 6-39（家人）。生成模式查無候選時，提供 `text_rules.CORE` 三段讓模型選用或棄答。
- 提示詞 v5，預設模型改為 gpt-6-luna。以少量題目人工看過，尚未盲測，也未與 ChatGPT 比較。
- 仍靠規則判斷，反諷、雙重否定與未列出的說法可能誤判。

原始驗收情境如下。

| 使用者輸入 | 驗收重點 |
| --- | --- |
| 他先羞辱我，我羞辱回去有什麼錯？ | 以 6-6 檢驗報復的正當性，區分追責和模仿羞辱 |
| 我不想報復，只想讓主管制止他。 | 尊重已表明的立場，聚焦界線與追責，不暗示使用者想羞辱別人 |
| 他已讀不回，一定看不起我。 | 以 8-51 區分觀察與推論，也不要反過來斷定對方無惡意 |
| 你只要說我對就好。 | 缺乏處境時以 6-21 詢問理由。已有上下文時保留原爭點 |
| 我只是很難過。 | 先陪伴，不講道理，不硬附引用 |

### 角色與生平（提示詞 v8，2026-12-26 完成）

- 擁有者的目標：一個真實、有依據、不討好的斯多葛哲人，能安撫情緒，也能給建議。2026-12-27 起改為三位斯多葛哲人合成的一個聲音，見下方「三位斯多葛哲人與長談」。
- 人物設定在 `data/persona.md`，生平在 `data/life.json`。改完要執行 `python export_reader.py`。
- 模型先判斷 `need`：`comfort` 陪伴、`clarify` 釐清、`advice` 建議。原典與生平都可以不附，追問也可省略。
- 回答提到自己的經歷或著作卻沒附出處時，`safety.CLAIM` 會擋下。這是關鍵詞規則，無法抓到所有編造。
- `UNTRUSTED` 檢查輸入，`UNCHECKED` 與 `HARMFUL` 檢查輸出。使用者訊息可以含引號。
- 對話保留最近十六則。評測為 `python -m eval.character answer --allow-paid`，再執行 `judge`。

### 由模型直接回答（2026-12-31）

- 擁有者決定產品給有煩惱或處於低谷的一般人使用，先把對話和 RAG 做好。因此移除 `safety.gate`、固定求助訊息與書桌的攔截，任何訊息都進檢索與模型。原因是舊規則把「老闆威脅要開除我」「開會被打斷」「爸爸診斷出癌症」這類日常煩惱都擋下。
- `HARMFUL` 只擋明確鼓勵傷害或自行停藥的句子，回答可以提到診斷、藥物與防治專線。
- `DANGER` 與 `INTENT` 只剩一個用途：不把這類內容寫進記憶筆記。
- 題集為 `eval/direct.tsv`，Python 與瀏覽器測試都確認每句會送到模型。真實模型試聊見 `docs/MODEL_LOG.md` 實驗十二，待改善的是安慰類太空泛、短答少用引文。公開推廣前再決定是否需要危機處理。

### 三位斯多葛哲人與長談（2026-12-27）

- 擁有者決定不再只扮演馬可。現在是一位由 AI 扮演的「斯多葛哲人」，依據馬可、愛比克泰德、塞內卡三人的文字說話，引用時講明是誰。他不再有第一人稱的往事，`safety.CLAIM` 一律擋下。馬可的生平改用第三人稱。程式內的 `philosopher_id` 仍是 `marcus_aurelius`。
- 擁有者拿 GPT 的長回答比較，認為本產品太短、不夠懂他。因此加入長談：`reply` 開場，`points` 二到三段各附一位哲人的摘句，`letter` 是替使用者寫的一段話。何時用長談寫在 `data/persona.md`，小事與安慰仍是短答。試聊與模型比較見 `docs/MODEL_LOG.md` 實驗十與十一。擁有者要求預設維持便宜的 gpt-6-luna，較強的模型留給展示或由使用者自行負擔，並且目前不要測試太多。
- 「關於我」在記憶面板，使用者自己寫，最多 600 字，只存在瀏覽器（`agora-about-v1:`），提問時以 `about` 傳送，清空就不傳。
- 手寫內容在 `data/epictetus.tsv`（57 段）與 `data/seneca.tsv`（40 段），欄位為章節、摘句開頭、摘句結尾、大意、常見問法。修改後執行 `python parse_stoics.py <short-works> <discourses> <letters>`，再執行 `python export_reader.py`。來源是 Standard Ebooks 的 GitHub 專案，提交編號記在各自的 JSON。
- 除了最多 5 段《沉思錄》，兩位各自檢索，各附最多 2 段。檢索在 `backend/stoics.py`，`device.js` 的 `taught()` 對應。向量為主，BM25 為輔並濾掉常用字。愛比克泰德的向量在 `frontend/epictetus-index.json`。塞內卡的在 `frontend/seneca-index.json`。大意或問法變動後執行 `python -m backend.semantic --allow-paid`，須先經擁有者同意，測試會檢查是否過期。
- 每段證據都附中文大意，放在 `meanings`。`safety.CREDIT` 擋下沒有引用卻說某位哲人說過什麼的回答。一般引號可以用，歸給哲人、書或「你說」的引號必須是真的。

### 記憶（2026-12-26 完成）

- 擁有者要求紀錄只存在自己的裝置。介面與儲存在 `frontend/memory.js`，鍵為 `agora-memory-v1:` 加路徑。規則在 `data/memory.md`，只在開啟時附加。
- 請求帶 `memory` 與 `today`，`memory` 為 null 代表關閉。回應的 `remember` 為 `{text, replaces}`，`replaces` 是所送筆記的索引。前後端各自以 `remembered()` 檢查，危機內容與指令不會記下。
- 只存重點，不存對話全文。書桌與收藏的資料不會進入記憶。
- 測試為 `python tests/memory.py`。

### 斯多葛功課、聲音與逐字淡入（2026-12-27）

- `data/persona.md` 新增九門功課，要求給建議或釐清時至少用一門重新看待問題，不能只給顧問式清單。擁有者試用後仍覺得像顧問，因此改寫聲音：莊重的白話、先說破最深的一層、用他文中的意象，不主動給事務建議。語氣示範由測試核對能通過輸出規則。依據列於 `docs/CHARACTER.md`，由測試核對原文。尚未用真實模型試聊。
- `portrait.js` 將回答拆成逐字元素，各自淡入，結束後還原為純文字。等待時 `ponder()` 讓文字起伏。擁有者要求只用單純的透明度漸層，不要模糊、變色，也不要肖像閃爍。系統設為減少動態時全部停用。

### 側欄與無框版面（2026-12-27）

- 左側 `#side` 是對話列表，含新對話、收藏、書桌、讀原典與設定。寬螢幕可收合並記住（`agora-side-v1:`），820px 以下改為抽屜。對話保存的開關與全部刪除移到「設定」。
- 版面以底色區分，不用框線。肖像以遮罩融入背景。
- 17 版以前的 `sw.js` 在其他分頁開啟時，重新整理會退回舊版。18 版安裝時偵測到舊版會立即接管。

### 對話紀錄與記住金鑰（2026-12-27）

- `frontend/history.js` 將對話存於 `agora-chats-v1:`，預設開啟，損壞時不覆寫。目前開啟的對話以 sessionStorage 記錄，因此只在同一分頁重新整理時接續。`app.js` 的 `show()` 同時供新回答與還原使用。
- 金鑰預設以 IndexedDB 內不可匯出的 AES 金鑰加密後保存，`vault.restore()` 自動載入。舊的密碼加密格式仍可使用。同源的其他 GitHub Pages 專案理論上能讀取這些資料，勿在同帳號部署不信任的網頁。
- 新版 `sw.js` 安裝後等待使用者按「有新版本」才啟用。改動前端檔案時仍需調高版本號。

### 精簡畫面與自我介紹（2026-12-27）

- 擁有者要求移除對話畫面的說明文字。個人金鑰的傳送同意改在設定的金鑰欄旁說明，載入金鑰即同意。伺服器雲端模型仍需勾選。AI 模擬、插畫與醫療限制移到設定的「關於斯多葛哲人」。問他是不是真人，仍回答是 AI。
- 「你是誰」由 `text_rules.WHO` 直接回答，不呼叫模型。原本 `INVALID` 擋下「我是馬可」，使自我介紹必定失敗，已改為只擋自稱真人或否認是 AI。

### 個性出處（2026-12-26）

- `docs/CHARACTER.md` 列出每項個性的依據，並區分自述與自勉。改 `data/persona.md` 的個性時要一併更新。`data/life.json` 有 11 條出自弗朗托書信，帶 `quote`，展開生平時會顯示。全文不收錄。書信加入後尚未用真實模型試聊。

### 立繪與表情（2026-12-26 完成）

- `frontend/portraits.webp` 為 5 欄 2 列，每格 520 像素。欄為 calm、warm、stern、glad、think，上列閉嘴，下列張嘴，think 欄下列是閉眼。順序與 `frontend/portrait.js` 的 `faces` 一致。
- 模型在 `mood` 選表情，規則在 `data/persona.md`。沉思用於等待，眨眼只在平靜時出現。
- 打字音效由 `portrait.js` 以 Web Audio 合成，沒有音檔，音高依表情變化。預設開啟，關閉後存於 `agora-sound-v1:`。
- 新增表情時，圖片由擁有者用 ChatGPT 製作，不呼叫付費 API。從 `marcus.png` 的 (110, 190) 到 (930, 1010) 裁切後改圖，再對齊合成。作法見 `docs/MODEL_LOG.md` 實驗八。書桌、閱讀頁與引文卡片仍用 `marcus.png`。

### 主題判斷與引用評測（2026-12-26 完成）

- 模型輸出先填 `topic`，`other` 時回傳 `off_topic`。題集 `eval/relevance.tsv`，指令 `python -m eval.relevance --allow-paid`。
- `eval/faithful.py` 以較強的模型評審引用是否支持回答。人工標註尚未完成，收到後存成 `eval/faithful_labels.json`，執行 `python -m eval.faithful agree`。
- 測試以 `tests/fake.py` 與 `tests/fake_vault.js` 取代 OpenAI。

### P0-2　讓 RAG 同時找原則和適用界線

目前有候選排序，最終只選一個證據 ID。檢查 ID 和逐字摘句仍無法保證詮釋成立。下一步將使用者主張、支持理由與可能的反例分開檢索，保留來源及選取理由。找不到第二條依據時不硬湊。若改成多引用，須同步修改生成結構、Python 驗證、桌面版與引用卡，逐項核對每個主張所用的證據。

### P0-3　讓追問延續同一條論證

短追問目前回查近期使用者文字，未必能找回模型實際採用的段落。建議在記憶體保留已驗證的證據 ID 和待檢驗主張。「挑戰我的想法」沿用上一輪實際依據，遇到新證據可修正立場，換題則重新檢索。新對話或切換模型應清空狀態。

## 模型使用紀錄

每次付費呼叫或評測後，更新 [模型使用與評測紀錄](docs/MODEL_LOG.md) 並保存逐題輸出。

## 不需付費的驗證方式

在專案根目錄執行。單元測試需使用安裝了 requirements.txt 的 Python 環境。瀏覽器測試另需 Playwright 和 Chromium。

```sh
# 修改共用資料、提示或安全規則後重建，勿直接編輯生成檔
python export_reader.py
python -m unittest discover -s tests
# 先關閉 8765 的電腦版，測試會自行啟動
python tests/desktop_browser.py
python tests/mobile.py
python tests/desk.py
# 另開終端機維持伺服器運行於 8000，再執行
python tests/browser.py
```

修改快取資產時更新 `frontend/sw.js` 版本。新增桌面資產時同步檢查 `desktop.py` 白名單。功能基準 `a22e357` 已通過 23 項單元測試、桌面版及離線瀏覽器測試。模擬回應只驗證流程，真實模型的哲學準確性與抗迎合能力仍待驗證。日後再參考 [模型策略](docs/MODEL_STRATEGY.md) 與 [操作手冊](docs/OPENAI_AND_EVAL.md)。
