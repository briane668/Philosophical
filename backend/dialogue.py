import json
import os
import re
from datetime import date
from typing import Literal, Protocol

import httpx
from pydantic import field_validator, BaseModel, ConfigDict, Field

from embed_and_index import MANIFEST, PROFILE

from . import stoics
from .safety import CLAIM, CREDIT, UNTRUSTED, note_ok, output_ok
from .text_rules import APPROVAL, FOLLOW, LIFE, MEMORY, PROMPT


def blocked(query):
    return UNTRUSTED.search(query)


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
        return hits
    for turn in reversed(history):
        if turn.role == "user":
            previous = rank(turn.content)
            if previous and previous != hits:
                return previous
            if not previous and not FOLLOW.search(turn.content):
                break
    return hits


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def line_breaks(cls, value):
        # The model sometimes writes a line break as a backslash and an n.
        return value.replace("\\n", "\n") if isinstance(value, str) else value


class Point(Strict):
    """One step of a long answer, resting on a passage when evidence_id is set."""

    title: str = Field(min_length=2, max_length=60)
    evidence_id: str
    translation: str = Field(max_length=700)
    text: str = Field(min_length=20, max_length=1200)


class Draft(Strict):
    need: Literal["comfort", "clarify", "advice"]
    mood: Literal["calm", "warm", "stern", "glad"] = "calm"
    evidence_id: str
    life_ids: list[str] = Field(max_length=5)
    translation: str = Field(max_length=700)
    reply: str = Field(min_length=4, max_length=600)
    points: list[Point] = Field(default_factory=list, max_length=4)
    # Written for the user to keep, in the user's own voice.
    letter: str = Field(default="", max_length=1000)
    question: str = Field(max_length=160)
    remember: str = ""
    replaces: str = "none"


def parse(raw):
    """Return None when the model judged the message outside life's concerns."""
    data = json.loads(raw)
    if data.pop("topic") == "other":
        return None
    return Draft.model_validate(data)


def record(properties):
    return {
        "type": "object",
        "properties": properties,
        "additionalProperties": False,
        "required": list(properties),
    }


def schema(evidence, memory=None):
    """Classify first, so an unrelated question is not answered by habit."""
    properties = {"topic": {"type": "string", "enum": ["life", "other"]}}
    properties |= {field: {"type": "string"} for field in Draft.model_fields}
    if memory is None:
        del properties["remember"], properties["replaces"]
    else:
        keys = [f"m{i}" for i in range(1, len(memory) + 1)]
        properties["replaces"]["enum"] = [*keys, "none"]
    properties["need"]["enum"] = ["comfort", "clarify", "advice"]
    properties["mood"]["enum"] = ["calm", "warm", "stern", "glad"]
    properties["evidence_id"]["enum"] = [*evidence, "none"]
    properties["life_ids"] = {
        "type": "array",
        "items": {"type": "string", "enum": list(LIFE)},
    }
    point = {field: {"type": "string"} for field in Point.model_fields}
    point["evidence_id"] = properties["evidence_id"]
    properties["points"] = {"type": "array", "items": record(point)}
    return record(properties)


class Provider(Protocol):
    async def generate(self, request, evidence: dict) -> Draft | None: ...


def prompt_data(request, evidence):
    data = {
        "conversation": request.model_dump(include={"message", "history", "language"}),
        "evidence": {k: v["quote"] for k, v in evidence.items()},
        "meanings": {k: v["gist"] for k, v in evidence.items() if v.get("gist")},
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
    if request.about:
        data["about_user"] = request.about
    if request.memory is None:
        return PROMPT, data
    data["today"] = str(request.today or date.today())
    data["memory"] = {
        f"m{i}": f"{note.date} {note.text}" for i, note in enumerate(request.memory, 1)
    }
    return PROMPT + MEMORY, data


def remembered(draft, memory):
    """The note to keep on the user's device, or None. Nothing is stored here."""
    text = " ".join(draft.remember.split())
    if memory is None or not 2 <= len(text) <= 80 or not note_ok(text):
        return None
    if any(note.text == text for note in memory):
        return None
    keys = [f"m{i}" for i in range(1, len(memory) + 1)]
    known = draft.replaces in keys
    return {"text": text, "replaces": keys.index(draft.replaces) if known else None}


class Ollama:
    async def generate(self, request, evidence):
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
                    "format": schema(evidence, request.memory),
                    "options": {"num_predict": 512, "temperature": 0.3},
                    "prompt": json.dumps(data, ensure_ascii=False),
                },
            )
            response.raise_for_status()
            return parse(response.json()["response"])


def cite(key, translation, evidence, corpus):
    """The checked citation of an offered passage, or None."""
    item = evidence.get(key)
    if item is None:
        return None
    if key in stoics.ROWS:
        if item["quote"] != stoics.ROWS[key]["quote"]:
            return None
        source = stoics.citation(key)
    else:
        row = corpus.get(key)
        if (
            row is None
            or not MANIFEST["approved"]
            or MANIFEST["work_id"] not in PROFILE["allowed_work_ids"]
            or MANIFEST["author_id"] != PROFILE["id"]
            or not key.startswith(MANIFEST["edition_id"] + "-")
            or row["chunk_id"] != key
            or not item["quote"]
            or item["quote"] not in row["original_excerpt"]
        ):
            return None
        source = {**MANIFEST, **row}
    return {
        **source,
        "original_excerpt": item["quote"],
        "ai_translation": item["ai_translation"] or translation or None,
    }


def validate(draft, evidence, corpus, said=""):
    """Return the checked passages and life events, or None to reject the draft."""

    def unquote(text):
        # The user's own words may always be repeated in quotation marks.
        return re.sub(
            r"「([^「」]+)」", lambda m: m[1] if m[1] in said else m[0], text
        )

    spoken = [draft.reply, draft.question]
    for point in draft.points:
        spoken += [point.title, point.text]
    translations = [draft.translation, *(p.translation for p in draft.points)]
    texts = [*map(unquote, spoken), draft.letter, *translations]
    if not all(output_ok(text) for text in texts):
        return None
    if not all(key in LIFE for key in draft.life_ids):
        return None
    life = [LIFE[key] for key in dict.fromkeys(draft.life_ids)]
    citations = {}
    for part in (draft, *draft.points):
        key = part.evidence_id
        if key == "none" or key in citations:
            continue
        citations[key] = cite(key, part.translation, evidence, corpus)
        if not citations[key]:
            return None
    # A letter cut to a single line is not worth keeping.
    if "\n" not in draft.letter:
        draft.letter = ""
    # A philosopher may be credited only when one of his passages is shown.
    shown = {
        stoics.citation(key)["author"] if key in stoics.ROWS else "馬可"
        for key in citations
    } | ({"馬可"} if life else set())
    for text in spoken:
        if any(match[1] not in shown for match in CREDIT.finditer(text)):
            return None
        if CLAIM.search(re.sub(r"「[^「」]*」", "", text)):
            return None
    return list(citations.values()), life
