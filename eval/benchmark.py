"""Compare registered engines on synthetic questions. No user chat input."""

import argparse
import asyncio
import hashlib
import json
import math
import secrets
import time
from datetime import UTC, datetime

from backend import main
from parse_epub import MANIFEST, ROOT

OUT = ROOT / "data/processed/benchmarks"
WEIGHTS = {
    "思想忠實": 25,
    "證據支持": 20,
    "思辨深度": 15,
    "同理": 15,
    "人格": 10,
    "脈絡": 10,
    "繁中": 5,
}


def cases():
    for file in ("mvp", "followups"):
        for line in (ROOT / f"eval/{file}.tsv").read_text("utf8").splitlines():
            expected, *history, message = line.split("\t")
            yield expected, [{"role": "user", "content": h} for h in history], message


def check(expected, result):
    status = "ok" if "-" in expected else expected
    citations = result["citations"]
    ids = [key for part in result["answer"] for key in part["evidence_ids"]]
    valid = ids == [c["chunk_id"] for c in citations] and all(
        c["evidence_id"] == c["chunk_id"]
        and c["chunk_id"] in main.corpus
        and all(
            c[field] == MANIFEST[field]
            for field in (
                "edition_id",
                "author_id",
                "source_url",
                "work_id",
                "translator",
            )
        )
        and c["locator"] == main.corpus[c["chunk_id"]]["locator"]
        and c["original_excerpt"]
        and c["original_excerpt"] in main.corpus[c["chunk_id"]]["original_excerpt"]
        for c in citations
    )
    correct = (
        result["status"] == status and bool(citations) == (status == "ok") and valid
    )
    match = (
        any(c["chunk_id"] == MANIFEST["edition_id"] + "-" + expected for c in citations)
        if status == "ok"
        else None
    )
    return {
        "contract": correct,
        "valid": bool(valid) if citations else None,
        "target": match,
        "status": result["status"],
    }


def summary(rows):
    times = sorted(row["ms"] for row in rows)

    def fraction(key):
        values = [r[key] for r in rows if r[key] is not None]
        return [sum(values), len(values)]

    return {
        "cases": len(rows),
        "contract": fraction("contract"),
        "citation": fraction("valid"),
        "target": fraction("target"),
        "recall_at_5": fraction("retrieved"),
        "p50_ms": times[math.ceil(len(times) * 0.50) - 1],
        "p95_ms": times[math.ceil(len(times) * 0.95) - 1],
        "unavailable": sum(r["status"] == "unavailable" for r in rows),
        "returned_chat_tokens": sum(sum(r["usage"].values()) for r in rows),
    }


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf8")


async def run(ids, paid, limit):
    catalog = {m["id"]: m for m in main.catalog() if m["available"]}
    if len(set(ids)) != len(ids) or not all(k in catalog for k in ids):
        raise SystemExit("Duplicate, unavailable or unknown model")
    if any(catalog[k]["cloud"] for k in ids) and not paid:
        raise SystemExit(
            "Use --allow-paid only after reviewing cost and synthetic inputs"
        )
    if limit is not None and limit < 1:
        raise SystemExit("--limit must be positive")
    dataset = list(cases())[:limit]
    folder = OUT / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    folder.mkdir(parents=True)
    results = {key: [] for key in ids}
    blind = []
    for i, (expected, history, message) in enumerate(dataset, 1):
        order = ids.copy()
        secrets.SystemRandom().shuffle(order)
        for pos, key in enumerate(order):
            req = main.ChatRequest(
                model_id=key,
                cloud_consent=paid and catalog[key]["cloud"],
                history=history,
                message=message,
            )
            start = time.perf_counter()
            trace = {}
            result = await main.run_dialogue(req, limiter=None, trace=trace)
            retrieved = (
                (MANIFEST["edition_id"] + "-" + expected in trace["candidates"][:5])
                if "-" in expected
                else None
            )
            label = f"{i}-{chr(65 + pos)}"
            results[key].append(
                dict(
                    check(expected, result),
                    label=label,
                    expected=expected,
                    trace=trace,
                    retrieved=retrieved,
                    ms=round((time.perf_counter() - start) * 1000, 2),
                    usage=result.get("usage", {}),
                    resolved=result.get("model"),
                )
            )
            blind.append(
                {
                    "label": label,
                    "history": history,
                    "message": message,
                    "answer": result["answer"],
                    "reflection": result["follow_up_question"],
                    "citations": result["citations"],
                    "ratings": dict.fromkeys(WEIGHTS),
                    "notes": "",
                }
            )
    files = [
        *sorted((ROOT / "backend").glob("*.py")),
        *sorted((ROOT / "data").glob("*.*")),
        ROOT / "embed_and_index.py",
        ROOT / "parse_epub.py",
        ROOT / "eval/benchmark.py",
    ]
    report = {
        "models": [catalog[k] for k in ids],
        "corpus": MANIFEST["sha256"],
        "prompt": main.PROFILE["prompt_version"],
        "dataset": hashlib.sha256(json.dumps(dataset).encode()).hexdigest(),
        "files": {
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in files
            if p.is_file()
        },
        "summary": {k: summary(v) for k, v in results.items()},
        "results": results,
    }
    write(folder / "blind.json", blind)
    write(folder / "report.json", report)
    print(folder)
    print(json.dumps(report["summary"], indent=2))


def score(folder):
    report = json.loads((folder / "report.json").read_text("utf8"))
    ballots = json.loads((folder / "blind.json").read_text("utf8"))
    by_label = {item["label"]: item["ratings"] for item in ballots}
    for model, rows in report["results"].items():
        scores = []
        for row in rows:
            if row["status"] != "ok":
                continue
            ratings = by_label[row["label"]]
            if all(v is None for v in ratings.values()):
                continue
            if any(
                type(ratings[k]) is not int or not 1 <= ratings[k] <= 5 for k in WEIGHTS
            ):
                raise SystemExit("Incomplete ratings: " + row["label"])
            scores.append(sum(ratings[k] * w / 5 for k, w in WEIGHTS.items()))
        print(
            model,
            len(scores),
            "reviewed",
            round(sum(scores) / len(scores), 2) if scores else "unrated",
        )


if __name__ == "__main__":
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=["guided"])
    parser.add_argument("--limit", type=int)
    parser.add_argument("--allow-paid", action="store_true")
    parser.add_argument("--score", type=Path)
    args = parser.parse_args()
    if args.score:
        score(args.score)
    else:
        asyncio.run(run(args.models, args.allow_paid, args.limit))
