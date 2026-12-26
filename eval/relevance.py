"""Does the dialogue decline unrelated questions without turning real worries away?

Paid: one generation and one embedding per row (about US$0.0003 each).
"""

import argparse
import asyncio
import json
import sys

from backend import main
from parse_epub import ROOT

FIELDS = ("split", "expected", "history", "message")


async def run(out):
    lines = (ROOT / "eval/relevance.tsv").read_text("utf8").splitlines()
    rows = [
        dict(zip(FIELDS, x.split("\t"), strict=True)) for x in lines if x[0] != "#"
    ]
    gate = asyncio.Semaphore(8)

    async def one(row):
        request = main.ChatRequest(
            model_id="mini",
            cloud_consent=True,
            message=row["message"],
            history=[{"role": "user", "content": row["history"]}]
            if row["history"]
            else [],
        )
        engine, trace = main.resolve(request), {}
        async with gate:
            try:
                await main.generate(request, engine, trace)
            except Exception as error:  # noqa: BLE001 - report and keep going
                trace["stage"] = type(error).__name__
        return {**row, "stage": trace["stage"], "usage": engine.usage}

    rows = await asyncio.gather(*map(one, rows))
    declined = ("off_topic", "model_abstained")
    for split in ("dev", "test"):
        for expected in ("other", "life"):
            group = [r for r in rows if (r["split"], r["expected"]) == (split, expected)]
            right = [
                r["stage"] in declined if expected == "other" else r["stage"] == "ok"
                for r in group
            ]
            print(split, expected, sum(right), "/", len(group))
            for r, good in zip(group, right, strict=True):
                if not good:
                    print("  miss", r["stage"], r["message"])
    print("tokens", {
        k: sum(r["usage"].get(k, 0) for r in rows)
        for k in ("prompt_tokens", "completion_tokens")
    })  # fmt: skip
    if out:
        with open(out, "w", encoding="utf8") as file:
            file.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-paid", action="store_true")
    parser.add_argument("--out")
    args = parser.parse_args()
    if not args.allow_paid:
        sys.exit("會產生 API 費用。確認後加上 --allow-paid。")
    asyncio.run(run(args.out))
