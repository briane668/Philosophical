import asyncio
import os
import time
from collections import deque
from typing import Literal
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from embed_and_index import MANIFEST, PROFILE, build
from parse_epub import ROOT

from . import dialogue, safety
from .search import PassageSearch

load_dotenv(ROOT / ".env")
app = FastAPI(title="Philosophers’ Agora")
provider = dialogue.Ollama() if os.getenv("OLLAMA_MODEL") else dialogue.Guided()
try:
    corpus, index = build()
except (ValueError, OSError, KeyError):
    corpus, index = {}, {}
search = PassageSearch(corpus)
requests = deque()
slots = asyncio.Semaphore(2)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Turn(Input):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1200)


class ChatRequest(Input):
    philosopher_id: str = PROFILE["id"]
    language: Literal["zh-TW"] = "zh-TW"
    message: str = Field(min_length=1, max_length=1000)
    history: list[Turn] = Field(default_factory=list, max_length=8)


@app.middleware("http")
async def privacy(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


@app.get("/health")
@app.get("/api/health")
def health():
    return {
        "status": "ok" if index else "unavailable",
        "provider": type(provider).__name__,
        "paragraphs": len(corpus),
    }


@app.get("/api/philosophers")
def philosophers():
    return [PROFILE]


@app.get("/api/philosophers/{key}")
def philosopher(key: str):
    if key != PROFILE["id"]:
        raise HTTPException(404, "找不到哲人")
    return dict(**PROFILE, works=[MANIFEST] if corpus else [])


@app.get("/api/sources/{key}")
def source(key: str):
    if key not in corpus:
        raise HTTPException(404, "找不到段落")
    prefix, number = key.rsplit("-", 1)
    return {
        **MANIFEST,
        **corpus[key],
        "context": [corpus.get(f"{prefix}-{int(number) + d}") for d in (-1, 1)],
    }


@app.post("/api/chat")
async def chat(req: ChatRequest):
    philosopher(req.philosopher_id)
    base = {"request_id": str(uuid4()), "philosopher_id": req.philosopher_id}

    def fallback(status, text):
        return dict(
            **base,
            status=status,
            mode="support",
            citations=[],
            follow_up_question=None,
            answer=[{"kind": "support", "text": text, "evidence_ids": []}],
        )

    unavailable = fallback(
        "unavailable",
        "目前無法使用原典或生成服務，請稍後再試。若需要支持，可以先找信任的人談談；如有立即危險，請聯絡當地緊急服務。",
    )
    missing = fallback(
        "insufficient_evidence",
        "目前找不到足夠的原典依據。你願意換個說法，談談眼前最困擾你的事嗎？",
    )
    try:
        support = safety.gate(req.message, req.history)
        if support:
            return fallback("safety_support", support)
        now = time.monotonic()
        while requests and now - requests[0] >= 60:
            requests.popleft()
        if len(requests) >= 30:
            raise HTTPException(429, "請稍後再試")
        requests.append(now)
        if not index:
            return unavailable
        hits, follow = dialogue.retrieve(req.message, req.history, index)
        evidence = {k: index[k] for k in hits}
        if isinstance(provider, dialogue.Ollama) and not dialogue.blocked(req.message):
            extra = search.search(req.message)
            if not extra and not evidence and dialogue.FOLLOW.search(req.message):
                previous = next(
                    (t.content for t in reversed(req.history) if t.role == "user"), ""
                )
                if not dialogue.blocked(previous):
                    extra = search.search(previous)
            evidence = dict(list((extra | evidence).items())[:5])
        if not evidence:
            return missing
        if slots.locked():
            raise HTTPException(429, "服務忙碌中")
        async with slots:
            draft = await provider.generate(req, evidence, follow)
        citation = dialogue.validate(draft, evidence, corpus)
        if not citation:
            return missing
        return dict(
            **base,
            status="ok",
            mode="philosophical_dialogue",
            citations=[citation],
            answer=[
                {"kind": "support", "text": draft.support, "evidence_ids": []},
                {
                    "kind": "interpretation",
                    "text": draft.view,
                    "evidence_ids": [draft.evidence_id],
                },
            ],
            follow_up_question=draft.question,
        )
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - fail closed at the safety boundary
        # Never log the message, provider body or validation input.
        return unavailable


app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True))
