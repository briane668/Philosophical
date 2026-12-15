"""Build only on explicit CLI request. No user data goes into the cache."""

import argparse
import asyncio
import hashlib
import json
import math
from pathlib import Path

from dotenv import load_dotenv

from embed_and_index import MANIFEST, build
from parse_epub import ROOT

from . import cloud
from .search import PassageSearch

MODEL = "text-embedding-3-small"
DIM = 256
PATH = ROOT / "data/processed/semantic.json"
MIN_SCORE = 0.40


def normalize(vector):
    length = math.hypot(*vector)
    if len(vector) != DIM or not math.isfinite(length) or not length:
        raise ValueError("Invalid embedding")
    return [x / length for x in vector]


async def embed(texts):
    result = await cloud.post(
        "embeddings", {"model": MODEL, "input": texts, "dimensions": DIM}
    )
    rows = sorted(result["data"], key=lambda row: row["index"])
    if [r["index"] for r in rows] != list(range(len(texts))) or result.get(
        "model"
    ) != MODEL:
        raise ValueError("Embedding batch mismatch")
    return [normalize(row["embedding"]) for row in rows]


class Semantic:
    def __init__(self, search, path: Path = PATH):
        self.path = path
        self.rows = search.db.execute(
            "SELECT id, sentence FROM passages ORDER BY rowid"
        ).fetchall()
        version = [MODEL, DIM, MANIFEST["sha256"], MANIFEST["index_version"], self.rows]
        self.signature = hashlib.sha256(json.dumps(version).encode()).hexdigest()
        self.vectors = []

    def load(self):
        data = json.loads(self.path.read_text("utf8"))
        if (
            data["signature"] != self.signature
            or len(data["vectors"]) != len(self.rows)
            or not self.rows
        ):
            raise ValueError("Rebuild semantic index")
        self.vectors = [normalize(v) for v in data["vectors"]]

    async def build(self):
        if self.path.exists():
            try:
                self.load()
                return
            except (KeyError, ValueError, TypeError):
                pass
        vectors = []
        for offset in range(0, len(self.rows), 64):
            vectors.extend(
                await embed([text for _, text in self.rows[offset : offset + 64]])
            )
        self.path.parent.mkdir(exist_ok=True, parents=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(
            json.dumps({"signature": self.signature, "vectors": vectors}), "utf8"
        )
        temp.replace(self.path)
        self.load()

    async def search(self, query):
        if not self.vectors:
            raise ValueError("Index not ready")
        (vector,) = await embed([query])
        scores = [
            sum(a * b for a, b in zip(vector, v, strict=True)) for v in self.vectors
        ]
        found = {}
        for i in sorted(range(len(scores)), key=scores.__getitem__, reverse=True)[:15]:
            if scores[i] < MIN_SCORE:
                break
            key, sentence = self.rows[i]
            found.setdefault(key, {"quote": sentence, "ai_translation": None})
            if len(found) == 3:
                break
        return found


if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-paid", action="store_true")
    args = parser.parse_args()
    index = Semantic(PassageSearch(build()[0]))
    print(len(index.rows), "sentences", MODEL, index.signature[:12])
    if args.allow_paid:
        asyncio.run(index.build())
        print("Index ready")
