import asyncio
import os
import time
from collections import deque
from datetime import date as Date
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

from . import cloud, dialogue, safety, semantic, stoics
from .search import Hybrid
from .text_rules import (
    CORE,
    FOLLOW,
    IDENTITY,
    IDENTITY_REPLY,
    WHO,
    WHO_REPLY,
    OFF_TOPIC_REPLY,
    UNANSWERED,
)

load_dotenv(ROOT / ".env")
app = FastAPI(title="Philosophers’ Agora")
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
    content: str = Field(min_length=1, max_length=2400)


class Note(Input):
    date: Date
    text: str = Field(min_length=1, max_length=80)


class ChatRequest(Input):
    model_id: Literal["ollama", "mini", "quality"] = "mini"
    cloud_consent: bool = Field(default=False, strict=True)
    philosopher_id: str = PROFILE["id"]
    language: Literal["zh-TW"] = "zh-TW"
    message: str = Field(min_length=1, max_length=1000)
    history: list[Turn] = Field(default_factory=list, max_length=16)
    # Notes kept by the browser. None means the user has not turned memory on.
    memory: list[Note] | None = Field(default=None, max_length=40)
    today: Date | None = None
    # What the user chose to say about themselves. Kept by the browser.
    about: str | None = Field(default=None, max_length=600)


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
            "status": "experimental",
            "semantic": key in cloud.CANDIDATES
            and dense_enabled
            and bool(search.vectors),
            "available": True,
        }
        for key, name in cloud.models().items()
    ]


def resolve(req):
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
    hits = dialogue.retrieve(req.message, req.history, index)
    evidence = {k: index[k] for k in hits}
    if not dialogue.blocked(req.message):
        query = req.message
        if len(query) <= 25:  # Too short to search without its context.
            earlier = [t.content for t in reversed(req.history) if t.role == "user"]
            # Skip bare requests such as "say more" to reach the actual worry.
            previous = next(
                (t for t in earlier if not FOLLOW.search(t)), next(iter(earlier), "")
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
        evidence = {
            k: {**v, "gist": search.gists.get(k)} for k, v in evidence.items()
        } | stoics.search(query, vector)
    trace.update(stage="no_evidence", candidates=list(evidence))
    if not evidence:
        return None
    trace["stage"] = "generation"
    draft = await engine.generate(req, evidence)
    if draft is None:
        trace["stage"] = "off_topic"
        return None
    trace.update(stage="validation", draft=draft.model_dump())
    checked = dialogue.validate(
        draft,
        evidence,
        corpus,
        "\n".join(
            [
                req.message,
                req.about or "",
                *(t.content for t in req.history),
                *(n.text for n in req.memory or ()),
            ]
        ),
    )
    if not checked:
        return None
    trace["stage"] = "ok"
    return draft, *checked


@app.get("/health")
@app.get("/api/health")
def health():
    return {
        "status": "ok" if index else "unavailable",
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
    if key in stoics.ROWS:
        text = stoics.ROWS[key]["text"]
        return {
            **stoics.citation(key),
            "original_excerpt": text,
            "context": [None, None],
        }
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
        UNANSWERED,
    )
    try:
        support = safety.gate(req.message, req.history)
        if support:
            return fallback("safety_support", support)
        if IDENTITY.search(req.message):
            trace["stage"] = "about"
            return fallback("about", IDENTITY_REPLY)
        if WHO.search(req.message):
            trace["stage"] = "about"
            return fallback("about", WHO_REPLY)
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
        if trace["stage"] == "off_topic":
            return fallback("off_topic", OFF_TOPIC_REPLY)
        if result is None:
            return missing
        draft, citations, life = result
        used = {c["chunk_id"] for c in citations}
        if isinstance(engine, cloud.OpenAI):
            base.update(model=engine.resolved, usage=engine.usage)
        return dict(
            **base,
            status="ok",
            mode="philosophical_dialogue",
            need=draft.need,
            mood=draft.mood,
            citations=citations,
            life=life,
            remember=dialogue.remembered(draft, req.memory),
            answer=[
                {
                    "kind": "reply",
                    "text": draft.reply,
                    "evidence_ids": [draft.evidence_id] if draft.evidence_id in used else [],
                },
                *(
                    {
                        "kind": "point",
                        "title": point.title,
                        "text": point.text,
                        "evidence_ids": [point.evidence_id] if point.evidence_id in used else [],
                    }
                    for point in draft.points
                ),
                *(
                    [{"kind": "letter", "text": draft.letter, "evidence_ids": []}]
                    if draft.letter
                    else []
                ),
            ],
            follow_up_question=None
            if draft.reply.endswith(("？", "?"))
            else draft.question or None,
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
