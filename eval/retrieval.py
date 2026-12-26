"""Score retrieval on eval/retrieval.tsv. Vector rows need a key (< US$0.001)."""

import argparse
import asyncio

from backend import dialogue, search, semantic
from embed_and_index import MANIFEST, build
from parse_epub import ROOT

PREFIX = MANIFEST["edition_id"] + "-"


def load():
    lines = (ROOT / "eval/retrieval.tsv").read_text("utf8").splitlines()
    for line in lines:
        if not line.startswith("#"):
            split, relevant, query = line.split("\t")
            yield split, {PREFIX + p for p in relevant.split(",")}, query


def report(name, cases, rankings):
    for split in ("dev", "test"):
        ranks = [
            next((i for i, key in enumerate(found[:10], 1) if key in relevant), None)
            for (s, relevant, _), found in zip(cases, rankings, strict=True)
            if s == split
        ]
        hits = [sum(r is not None and r <= k for r in ranks) for k in (1, 3, 5)]
        mrr = sum(1 / r for r in ranks if r) / len(ranks)
        print(f"{name:8} {split:4} hit@1/3/5 {hits} / {len(ranks)}  MRR@10 {mrr:.3f}")


async def main(paid):
    corpus, index = build()
    hybrid, cases = search.Hybrid(corpus), list(load())
    queries = [q for *_, q in cases]
    tags = [dialogue.retrieve(q, [], index)[0] for q in queries]
    report("tags", cases, tags)
    report("bm25", cases, [hybrid.bm25(q) for q in queries])
    if paid:
        hybrid.load()
        vectors = await semantic.embed(queries)
        report("vector", cases, [
            search.fuse(dict(zip(("notes", "english"), hybrid.dense(v), strict=False)))
            for v in vectors
        ])  # fmt: skip
        report("hybrid", cases, [
            list(hybrid.search(q, v, t, 10))
            for q, v, t in zip(queries, vectors, tags, strict=True)
        ])  # fmt: skip


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-paid", action="store_true")
    asyncio.run(main(parser.parse_args().allow_paid))
