import asyncio
import os
import time
from collections import deque
from typing import Literal
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from embed_and_index import MANIFEST, PROFILE, build
from parse_epub import ROOT

from . import cloud, dialogue, safety, semantic
from .search import Hybrid
from .text_rules import CORE, LISTEN, LISTEN_AGAIN, LISTEN_FIRST

load_dotenv(ROOT / ".env")
app = FastAPI(title="Philosophers’ Agora")
provider = dialogue.Ollama() if os.getenv("OLLAMA_MODEL") else dialogue.Guided()
try:
    corpus, index = build()
except (ValueError, OSError, KeyError):
    corpus, index = {}, {}
search = Hybrid(corpus)
dense_enabled = os.getenv("OPENAI_SEMANTIC") != "0"
try:
    search.load()
except (ValueError, OSError, TypeError, KeyError):
    pass  # Keywords still work without vectors.
requests = deque()
slots = asyncio.Semaphore(2)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Turn(Input):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1200)


class ChatRequest(Input):
    model_id: Literal["guided", "ollama", "mini", "quality"] | None = None
    cloud_consent: bool = Field(default=False, strict=True)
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
        "default-src 'self'; connect-src 'self' https://api.openai.com; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


@app.get("/api/models")
def catalog():
    return [
        {
            "id": key,
            "name": name,
            "cloud": key in cloud.CANDIDATES,
            "status": "baseline" if key == "guided" else "experimental",
            "semantic": key in cloud.CANDIDATES
            and dense_enabled
            and bool(search.vectors),
            "available": True,
        }
        for key, name in cloud.models().items()
    ]


def resolve(req):
    if req.model_id is None:
        return provider
    if req.model_id == "guided":
        return dialogue.Guided()
    options = cloud.models()
    if req.model_id not in options:
        raise HTTPException(404, "模型未啟用")
    if req.model_id == "ollama":
        return dialogue.Ollama()
    if not req.cloud_consent:
        raise HTTPException(403, "請先同意傳送對話至 OpenAI")
    return cloud.OpenAI(options[req.model_id])


async def generate(req, engine, trace):
    trace["stage"] = "retrieval"
    hits, follow = dialogue.retrieve(req.message, req.history, index)
    evidence = {k: index[k] for k in hits}
    if not isinstance(engine, dialogue.Guided) and not dialogue.blocked(req.message):
        query = req.message
        if len(query) <= 25 and dialogue.FOLLOW.search(query):
            previous = next(
                (t.content for t in reversed(req.history) if t.role == "user"), ""
            )
            if previous and not dialogue.blocked(previous):
                query = previous + " " + query
        vector = None
        if isinstance(engine, cloud.OpenAI) and dense_enabled and search.vectors:
            trace["stage"] = "embedding"
            try:
                (vector,) = await asyncio.wait_for(semantic.embed([query]), timeout=10)
            except (httpx.HTTPError, TimeoutError, ValueError, KeyError):
                trace["embedding_error"] = True
        # Keep the best reviewed passage, plus any whose inquiry rule matched.
        pinned = hits[:1] + [
            k for k in hits[1:] if dialogue.inquiry(req.message, index[k])
        ]
        found = search.search(query, vector, hits)
        order = dict.fromkeys([*pinned, *found, *hits])
        evidence = {k: index.get(k) or found[k] for k in list(order)[:5]}
        if not evidence:
            # The model may still abstain when none of these principles apply.
            evidence = {
                k: index[k]
                for k in (MANIFEST["edition_id"] + "-" + c for c in CORE)
                if k in index
            }
    trace.update(stage="no_evidence", candidates=list(evidence))
    if not evidence:
        return None
    trace["stage"] = "generation"
    draft = await engine.generate(req, evidence, follow)
    trace["stage"] = "model_abstained" if "INSUFFICIENT" in draft.view else "validation"
    citation = dialogue.validate(draft, evidence, corpus)
    if not citation:
        return None
    trace["stage"] = "ok"
    return draft, citation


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
    return await run_dialogue(req, limiter=requests)


async def run_dialogue(req: ChatRequest, *, limiter, trace=None):
    # Only evaluation callers retain this request-local metadata.
    if trace is None:
        trace = {}
    trace.update(stage="safety", candidates=[])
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
        if LISTEN.search(req.message.strip()):
            trace["stage"] = "listening"
            earlier = any(t.role == "user" for t in req.history)
            return fallback("listening", LISTEN_AGAIN if earlier else LISTEN_FIRST)
        trace["stage"] = "configuration"
        engine = resolve(req)
        if limiter is not None:
            now = time.monotonic()
            while limiter and now - limiter[0] >= 60:
                limiter.popleft()
            if len(limiter) >= 30:
                raise HTTPException(429, "請稍後再試")
            limiter.append(now)
        if not index:
            return unavailable
        if slots.locked():
            raise HTTPException(429, "服務忙碌中")
        async with slots:
            result = await asyncio.wait_for(generate(req, engine, trace), timeout=95)
        if result is None:
            return missing
        draft, citation = result
        if isinstance(engine, cloud.OpenAI):
            base.update(model=engine.resolved, usage=engine.usage)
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
    except httpx.HTTPStatusError as error:
        trace["http_status"] = error.response.status_code
        return unavailable
    except (TimeoutError, httpx.TimeoutException):
        trace["error"] = "timeout"
        return unavailable
    except httpx.RequestError:
        trace["error"] = "network"
        return unavailable
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - fail closed at the safety boundary
        # Never log the message, provider body or validation input.
        return unavailable


@app.get("/runtime.js")
def runtime():
    return Response(
        "window.staticEdition = false;", media_type="application/javascript"
    )


app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True))
