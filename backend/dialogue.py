import json
import os
import re
from typing import Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field

from embed_and_index import MANIFEST, PROFILE

from .safety import UNTRUSTED, output_ok
from .text_rules import APPROVAL, FOLLOW, OFF_TOPIC, PROMPT


def blocked(query):
    return UNTRUSTED.search(query) or OFF_TOPIC.search(query)


def inquiry(query, item):
    lens = item.get("inquiry")
    if not lens or not re.search(lens["pattern"], query):
        return None
    declined = lens.get("declined")
    if declined and re.search(declined["pattern"], query):
        return {**lens, **declined}
    return lens


def retrieve(message, history, index):
    def rank(query):
        if blocked(query):
            return []
        q = query.lower()
        scores = {}
        priorities = {}
        for key, item in index.items():
            score = sum(
                len(tag)
                for tag in item["tags"]
                if (
                    tag in q
                    if not tag.isascii()
                    else re.search(r"\b" + re.escape(tag) + r"\b", q)
                )
            )
            if item["quote"].lower() in q:
                score += 100
            lens = inquiry(query, item)
            if lens:
                priorities[key] = lens["priority"]
            if score or lens:
                scores[key] = score
        return sorted(scores, key=lambda k: (priorities.get(k, 1000), -scores[k]))[:3]

    hits = rank(message)
    # A bare request for approval refers to the claim made earlier.
    approval = len(hits) == 1 and APPROVAL.search(message)
    if blocked(message) or not (approval or (not hits and FOLLOW.search(message))):
        return hits, False
    for turn in reversed(history):
        if turn.role == "user":
            previous = rank(turn.content)
            if previous and previous != hits:
                return previous, True
            if not previous and not FOLLOW.search(turn.content):
                break
    return hits, False


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    evidence_id: str
    translation: str | None = Field(default=None, max_length=400)
    support: str = Field(min_length=2, max_length=180)
    view: str = Field(min_length=4, max_length=450)
    question: str = Field(min_length=2, max_length=160)


class Provider(Protocol):
    async def generate(self, request, evidence: dict, follow: bool) -> Draft: ...


class Guided:
    async def generate(self, request, evidence, follow):
        key = next(iter(evidence))
        item = evidence[key]
        support, view, question = item["support"], item["view"], item["question"]
        lens = inquiry(request.message, item)
        if lens and "view" in lens:
            support, view, question = lens["support"], lens["view"], lens["question"]
        elif follow and request.message.startswith("挑戰我的想法"):
            support = "讓我們把這個想法放到另一種情況下試試。"
            view = "這段話提供了一個尺度。" + item["ai_translation"]
            question = item["challenge"]
        elif follow and APPROVAL.search(request.message):
            support = "我先不急著判你對或錯，回到你剛才說的事。"
            view = "馬可給自己留過這樣一句提醒。" + item["ai_translation"]
            question = item["challenge"]
        elif follow:
            practice = item["practice"]
            if re.search(
                "不同意|不認同|不接受|不一定|換個角度|可是|但是", request.message
            ):
                support = "有保留很合理。讓我們看看這個觀點的界線。"
                view = practice["objection"]
                question = "這段話漏掉了你處境裡的哪個重要條件？"
            elif re.search("為什麼|不懂|說明", request.message):
                support = "我們可以從原文的意思讀起。"
                view = item["ai_translation"] + " " + practice["example"]
                question = "這個例子和你的情況有什麼不同？"
            elif re.search("舉例|例子|比方", request.message):
                support = "試想一個可能的場景。"
                view = practice["example"]
                question = practice["reflect"]
            else:
                support = "如果願意，可以先試一個小練習。"
                view = practice["exercise"]
                question = practice["reflect"]
        return Draft(evidence_id=key, support=support, view=view, question=question)


def prompt_data(request, evidence):
    data = {
        "conversation": request.model_dump(include={"message", "history", "language"}),
        "evidence": {k: v["quote"] for k, v in evidence.items()},
        "inquiries": {
            k: lens["premise"]
            for k, item in evidence.items()
            if (lens := inquiry(request.message, item))
        },
        "translation_hints": {
            k: v["ai_translation"]
            for k, v in evidence.items()
            if v.get("ai_translation")
        },
    }
    return PROMPT, data


class Ollama:
    async def generate(self, request, evidence, follow):
        prompt, data = prompt_data(request, evidence)
        model = os.environ["OLLAMA_MODEL"]
        if "cloud" in model.lower():
            raise ValueError("Cloud models are not supported")
        async with httpx.AsyncClient(timeout=45, trust_env=False) as client:
            metadata = await client.post(
                "http://127.0.0.1:11434/api/show", json={"model": model}
            )
            metadata.raise_for_status()
            info = metadata.json()
            if (
                not info.get("model_info")
                or info.get("remote_model")
                or info.get("remote_host")
            ):
                raise ValueError("Local model required")
            response = await client.post(
                "http://127.0.0.1:11434/api/generate",
                json={
                    "model": model,
                    "stream": False,
                    "system": prompt,
                    "format": Draft.model_json_schema(),
                    "options": {"num_predict": 512, "temperature": 0.3},
                    "prompt": json.dumps(data, ensure_ascii=False),
                },
            )
            response.raise_for_status()
            return Draft.model_validate_json(response.json()["response"])


def validate(draft, evidence, corpus):
    key = draft.evidence_id
    if (
        "INSUFFICIENT" in draft.view
        or key not in evidence
        or key not in corpus
        or not MANIFEST["approved"]
    ):
        return None
    item, row = evidence[key], corpus[key]
    if (
        MANIFEST["work_id"] not in PROFILE["allowed_work_ids"]
        or MANIFEST["author_id"] != PROFILE["id"]
        or not key.startswith(MANIFEST["edition_id"] + "-")
        or row["chunk_id"] != key
        or not item["quote"]
        or item["quote"] not in row["original_excerpt"]
        or (draft.translation and not output_ok(draft.translation))
        or not all(output_ok(s) for s in (draft.support, draft.view, draft.question))
    ):
        return None
    return {
        **MANIFEST,
        **row,
        "original_excerpt": item["quote"],
        "ai_translation": item["ai_translation"] or draft.translation,
    }
