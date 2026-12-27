"""Embeddings for hybrid retrieval. Build only on explicit CLI request.

The index holds public-domain text, machine-written notes and their vectors.
User questions are embedded one at a time and never stored.
"""

import argparse
import asyncio
import json

from dotenv import load_dotenv

from embed_and_index import build
from parse_epub import ROOT

from . import cloud, stoics
from .search import DIM, MODEL, Hybrid


async def embed(texts):
    result = await cloud.post(
        "embeddings", {"model": MODEL, "input": texts, "dimensions": DIM}
    )
    rows = sorted(result["data"], key=lambda row: row["index"])
    if [r["index"] for r in rows] != list(range(len(texts))) or result.get(
        "model"
    ) != MODEL:
        raise ValueError("Embedding batch mismatch")
    return [row["embedding"] for row in rows]


async def build_index(index):
    """Return False when the existing file already matches."""
    try:
        index.load()
        return False
    except (OSError, KeyError, ValueError, TypeError):
        pass
    texts, vectors = list(index.units()), []
    for offset in range(0, len(texts), 256):
        vectors += await embed(texts[offset : offset + 256])
    temp = index.path.with_suffix(".tmp")
    temp.write_text(
        json.dumps(
            index.payload(vectors), ensure_ascii=False, separators=(",", ":")
        ),
        "utf8",
    )
    temp.replace(index.path)
    index.load()
    return True


if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-paid", action="store_true")
    args = parser.parse_args()
    hybrid = Hybrid(build()[0])
    print(len(hybrid.keys), "passages", sum(1 for _ in hybrid.units()), "texts", MODEL)
    for author in stoics.teachings:
        print(len(author.keys), author.path.stem, len(author.units()), "texts")
    if args.allow_paid:
        for index in (hybrid, *stoics.teachings):
            built = asyncio.run(build_index(index))
            print(index.path.name, "built" if built else "already up to date")
