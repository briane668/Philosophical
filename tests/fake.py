"""A stand-in for OpenAI. It cites the first passage offered and never leaves the machine."""

import json
import os
from hashlib import shake_256
from unittest.mock import patch

from backend import cloud, main
from backend.search import DIM, MODEL

DRAFT = {
    "topic": "life",
    "need": "advice",
    "life_ids": [],
    "translation": "先看清楚這件事。",
    "reply": "先做眼前這一步，其他的明天再說。",
    "question": "你想從哪裡開始？",
}


def vectors(texts):
    """Deterministic, text-dependent vectors."""
    return [[x - 127.5 for x in shake_256(t.encode()).digest(DIM)] for t in texts]


class OpenAI:
    def __init__(self, **changes):
        self.changes = changes
        self.chats = []
        self.embedded = []

    async def __call__(self, endpoint, body):
        if endpoint == "embeddings":
            self.embedded += body["input"]
            rows = enumerate(vectors(body["input"]))
            return {
                "model": MODEL,
                "data": [{"index": i, "embedding": v} for i, v in rows],
            }
        data = json.loads(body["messages"][1]["content"])
        self.chats.append(data)
        draft = DRAFT | {"evidence_id": next(iter(data["evidence"]))} | self.changes
        content = json.dumps(draft, ensure_ascii=False)
        return {
            "model": body["model"],
            "usage": {"prompt_tokens": 12, "completion_tokens": 3},
            "choices": [{"finish_reason": "stop", "message": {"content": content}}],
        }


def install(case, **changes):
    """Route every OpenAI call of one test to a fresh stand-in."""
    main.requests.clear()
    fake = OpenAI(**changes)
    for change in (
        patch.dict(os.environ, ENABLE_OPENAI="1", OPENAI_API_KEY="placeholder"),
        patch.object(main, "dense_enabled", True),
        patch.object(cloud, "post", fake),
    ):
        change.start()
        case.addCleanup(change.stop)
    return fake
