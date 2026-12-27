"""Passages from Epictetus, offered beside the Meditations and credited to him.

Built by parse_epictetus.py. frontend/device.js mirrors the search below.
"""

import json
import re

from parse_epub import ROOT

from .search import Keywords

DATA = json.loads((ROOT / "data/epictetus.json").read_text("utf8"))
ROWS = {row["id"]: row for row in DATA["rows"]}
LIMIT = 2
# Below this score the match rests on a chance pair of characters.
FLOOR = 3.4
# Everyday words say nothing about which passage fits.
STOP = re.compile(
    "為什麼|是不是|有沒有|要不要|該不該|能不能|會不會|不知道|怎麼辦|怎麼樣|"
    "覺得|感覺|今天|明天|昨天|每天|現在|最近|以前|後來|剛剛|晚上|早上|"
    "什麼|怎麼|怎樣|如何|可以|可能|應該|已經|一直|總是|常常|還是|但是|可是|因為|所以|如果|"
    "自己|我們|他們|你們|別人|這個|那個|這樣|那樣|一個|一下|一點|這麼|那麼|"
    "真的|好像|其實|沒有|很多|知道|事情|時候|"
    "[我你他她它您的了嗎呢吧啊很也都就又在跟和把被讓是]"
)
keywords = Keywords(
    {k: [STOP.sub(" ", t) for t in (r["gist"], *r["asks"])] for k, r in ROWS.items()}
)


def search(query):
    return {
        key: {
            "quote": ROWS[key]["quote"],
            "gist": ROWS[key]["gist"],
            "ai_translation": None,
        }
        for key in keywords.bm25(STOP.sub(" ", query), FLOOR)[:LIMIT]
    }


def citation(key):
    row = ROWS[key]
    return {
        "chunk_id": key,
        "evidence_id": key,
        "author": "愛比克泰德",
        "translator": DATA["translator"],
        "work": row["work"],
        "edition": "Standard Ebooks",
        "source_url": DATA["works"][row["work"]]["url"],
        "locator": {"label": row["label"]},
    }
