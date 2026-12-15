"""
backend/main.py — Philosophy RAG API
POST /chat  { "question": "..." }  → { "answer": "...", "sources": [...] }
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
import openai

load_dotenv(Path(__file__).parent / ".env")

QDRANT_URL   = os.getenv("QDRANT_URL",   "http://localhost:6333")
COLLECTION   = os.getenv("COLLECTION",   "philosophy")
MODEL_NAME   = os.getenv("EMBED_MODEL",  "paraphrase-multilingual-MiniLM-L12-v2")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
TOP_K        = int(os.getenv("TOP_K", "5"))

SYSTEM_PROMPT = """你是一位哲學對話助手，專門解讀斯多葛哲學。
請根據以下提供的原典段落來回答問題，以流暢的繁體中文回答。
即使段落沒有直接點明該主題，也請從段落中的斯多葛思想推論、歸納出答案；不要放棄推理。
只有當段落內容與問題完全無關時，才說「根據現有的原典段落，我無法回答這個問題」。
回答結尾請附上引用的書卷。"""

# ── 全域資源（lifespan 管理）─────────────────────────
resources: dict = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Loading embedding model ...")
    resources["model"]  = SentenceTransformer(MODEL_NAME)
    resources["qdrant"] = QdrantClient(url=QDRANT_URL)
    resources["openai"] = openai.AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    print("Ready.")
    yield
    resources.clear()

app = FastAPI(title="Philosophy RAG", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Schema ──────────────────────────────────────────
class ChatRequest(BaseModel):
    question: str

class Source(BaseModel):
    book: int | None
    section: int | None
    text: str

class ChatResponse(BaseModel):
    answer: str
    sources: list[Source]

# ── Endpoints ───────────────────────────────────────
@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="question is empty")

    # 1. Embed 問題
    vec = resources["model"].encode(question).tolist()

    # 2. 向量搜尋
    results = resources["qdrant"].query_points(
        collection_name=COLLECTION,
        query=vec,
        limit=TOP_K,
    )
    hits = results.points

    if not hits:
        return ChatResponse(answer="找不到相關的原典段落。", sources=[])

    # 3. 組 context
    context_parts = []
    sources = []
    for h in hits:
        p = h.payload
        book_label = f"Book {p['book']}" if p.get("book") else "Unknown"
        sec_label  = f" §{p['section']}" if p.get("section") else ""
        context_parts.append(f"[{book_label}{sec_label}]\n{p['text']}")
        sources.append(Source(book=p.get("book"), section=p.get("section"), text=p["text"]))

    context = "\n\n".join(context_parts)
    user_message = f"原典段落：\n{context}\n\n問題：{question}"

    # 4. 呼叫 OpenAI
    resp = await resources["openai"].chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": user_message},
        ],
        temperature=0.3,
    )
    answer = resp.choices[0].message.content.strip()

    return ChatResponse(answer=answer, sources=sources)


# ── 靜態前端 ─────────────────────────────────────────
frontend_dir = Path(__file__).parent.parent / "frontend"
if frontend_dir.exists():
    app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")

    @app.get("/")
    def index():
        return FileResponse(str(frontend_dir / "index.html"))



if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)