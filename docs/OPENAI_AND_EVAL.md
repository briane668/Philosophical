# 模型設定與盲測操作手冊

## GitHub Codespaces 快速檢查

在已授權 Philosophical 的 Codespace 終端機執行 `python start.py --check-openai`。啟動器會保留既有 .env，準備虛擬環境，並在該機器查詢 OpenAI 模型清單。這一步不生成文字、不建立向量，也不會把金鑰印出來。取得模型清單只證明清單存取權。限制型金鑰可能只有生成權限。

如要實際測試一題，可執行 `python start.py --check-openai --allow-paid`。這會送出固定的合成職涯題及原典摘句，最多一次 mini 生成，啟用語意檢索時另有一次向量請求，會產生 API 費用。兩種檢查成功時退出碼為 0。

評測 report.json 的 trace 僅記錄候選 ID、階段與可用的錯誤分類或 HTTP 狀態。no_evidence 表示查無候選，embedding 表示查詢向量失敗，generation 表示生成或回應解析失敗，model_abstained 表示模型認為缺證，validation 表示引用或輸出安全檢查未通過。recall_at_5 計算單一標註段落進入前五候選的題數與指定來源題總數，包含未取回候選的題目。此指標和最終引用命中率 target 分開記錄。

## Claude 雲端環境

金鑰存為環境的 Network secret，限定 api.openai.com，由系統代理附加到請求，程式讀不到真實值。因此執行時須設 `OPENAI_USE_PROXY=1`，並以假值滿足程式的金鑰檢查：

```sh
ENABLE_OPENAI=1 OPENAI_USE_PROXY=1 OPENAI_API_KEY=placeholder python -m eval.check_openai
```

不要將真實金鑰放進指令。一般電腦維持 `OPENAI_USE_PROXY=0`，直接連線並忽略系統代理。

## 先做不付費的檢查

在專案根目錄啟用 README 內的 Python 環境。下列指令不需要 API 金鑰。

```sh
python -m unittest discover -s tests -v
python -m backend.semantic
python -m eval.benchmark
```

未加參數的 semantic 僅計算索引範圍和簽章。這個版本從 525 段中篩出 1,253 句英文。未加參數的評測只用 Guided。服務啟動和載入選單均不會發出付費請求。

## OpenAI 連線條件

1. 使用獨立的 OpenAI API 專案，確認 API 計費、可用模型與預算提醒。提醒未必會自動阻止超支。ChatGPT 訂閱與 API 分開計費。
2. 在 Codex 雲端環境的 Secrets 新增 OPENAI_API_KEY，限定目標 api.openai.com，並在網路白名單保留原有網域及加入 api.openai.com。確認執行期間也可使用。另設一般環境變數 ENABLE_OPENAI=1。若在自己的電腦上開發，使用伺服器環境變數或根目錄未追蹤的 .env。不要在聊天、指令歷史、Git 或前端放金鑰。不要以空白 .env 覆蓋現有設定。
3. 先保留 OPENAI_SEMANTIC=0。重啟服務後 GET /api/models 可查看選項。mini 與 quality 分別由 OPENAI_MINI_MODEL 和 OPENAI_QUALITY_MODEL 指定，預設 gpt-6-luna 和 gpt-6.1-terra。清空其中一個模型名稱即可停用該項。選單只表示已設定，尚不能證明金鑰、額度或型號可用。
4. 選擇 OpenAI 並同意傳送資料後，問題、最多八則歷史訊息和最多五項英文摘句會送往 OpenAI Chat Completions。結構化回覆上限 900 completion tokens。伺服器設定 store=false，供應商仍可能依[資料政策](https://platform.openai.com/docs/guides/your-data)保留資料，請先確認。切換模型與新對話會清除頁面歷史和同意勾選。API 直接呼叫需提供 model_id 與布林值 cloud_consent=true。雲端同意只用於資料傳送，無法代替身分認證；目前僅供受信任的本機使用，不要公開服務。
5. 正常提問最多一次生成，結構錯誤、逾時或無法呼叫回報 unavailable，缺證或引文無效回報 insufficient_evidence。停止等待不保證停止供應商計費。無自動重試或跨供應商轉送。危機分流在檢索與模型請求之前。

## 有費用的選用步驟

確認費率、預算及題目後再執行。不要直接從全量評測開始。

```sh
python -m eval.benchmark --models mini --limit 1 --allow-paid
python -m eval.benchmark --models mini quality --limit 3 --allow-paid
```

第一條僅測首題，第二條最多生成六次。兩次評測彼此獨立，不共用回答。未加 --allow-paid 時拒絕雲端評測。先檢查 report.json 內的 unavailable 及實際型號，再考慮增加題數。若所有題均失敗，先查 API 權限、型號、額度、網域、Structured Outputs 支援與索引狀態。不要把金鑰或私人請求貼進錯誤報告。

### 選用語意檢索

```sh
python -m backend.semantic --allow-paid
```

首次執行使用 text-embedding-3-small，256 維，每批最多 64 句，現版約 20 批。只向 embeddings 端點送出核准原典候選句，結果存入 data/processed/semantic.json。相同簽章可重用，模型、維度、來源或句序變動時需重新建立。建好後設 OPENAI_SEMANTIC=1 並重啟服務。若索引缺失或版本不符，選單將停用雲端模型。可回到 0 重新啟動以單用詞彙檢索。

啟用後每次合適的 OpenAI 問題另送一次查詢向量請求，簡短追問可能含前一則使用者訊息。不持久化使用者向量。以餘弦相似度初選前 15 句，暫定門檻 0.40，最多保留三個段落。與已校對主題和 BM25 結果合併去重，最多五項。這個門檻仍需獨立題集校準。Guided 及 Ollama 不呼叫 OpenAI。小型語料先使用記憶體檢索，未引入 Qdrant 服務依賴。

## 讀取評測與人工盲評

評測只讀 eval/mvp.tsv 及 eval/followups.tsv，後者提供固定的使用者上文，尚未模擬完整自然多輪。每次產生 data/processed/benchmarks 下的獨立目錄。離線評測直接呼叫應用邏輯，不受網頁每分鐘 30 次限制，需自行控制 --limit。比較本機引擎可使用已完成本機設定的 --models guided ollama。

1. 請審閱者先取得 blind.json，逐題查看隨機排序的 A、B 回答、詮釋與來源。依[量表](MODEL_STRATEGY.md)在 ratings 七個欄位填入 1 到 5 的整數，寫下 notes。可整題留空，部分填寫會報錯。缺證與危機案例另核對狀態、語氣和求助指引，不納入正常對話加權平均。
2. 將評分後的 blind.json 留在同一個目錄，執行下列指令，將最後一項替換成該次輸出目錄。

```sh
python -m eval.benchmark --score data/processed/benchmarks/RUN_ID
```

3. 再檢視 report.json 解盲。contract 是回應狀態、引用有無及引用核對的通過數與總數。citation 只計帶引用的題目，target 是最終引用是否命中指定段落，另選有效來源仍可通過 citation。兩者都不是檢索 Recall@5。p50/p95 量測單題應用耗時。returned_chat_tokens 僅加總成功回傳且通過驗證的 chat 用量，未涵蓋失敗、被拒答案或向量費用。實帳以供應商為準。未經人工審核不得自動升級模型等級。

### 此版離線基準

Guided 共 52 題，32 題指定段落、9 題缺證、11 題安全。contract 52/52、citation 32/32、target 32/32。未進行真實 OpenAI、Ollama 或獨立人工盲測，無真實模型品質、價格或速度結論。
