"""Passages from Epictetus and Seneca, offered beside the Meditations.

Built by parse_stoics.py. frontend/device.js mirrors the search below.
"""

import json
import re

from parse_epub import ROOT

from .search import DIM, MODEL, Keywords, fuse, normalize, pack, unpack

DATA = {
    name: json.loads((ROOT / f"data/{name}.json").read_text("utf8"))
    for name in ("epictetus", "seneca")
}
ROWS = {row["id"]: row for data in DATA.values() for row in data["rows"]}
# Each author is searched alone, so none crowds out another.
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
# A passage must be at least this close in meaning. Chosen on the dev split of
# eval/stoics.tsv.
CLOSE = 0.47


class Teachings(Keywords):
    def __init__(self, name):
        self.path = ROOT / f"frontend/{name}-index.json"
        self.passages = [
            [r["id"], [r["gist"], *r["asks"]]] for r in DATA[name]["rows"]
        ]
        super().__init__({k: [STOP.sub(" ", t) for t in n] for k, n in self.passages})
        self.vectors = []

    def units(self):
        """Texts to embed, in the stored vector order."""
        return [text for _, notes in self.passages for text in notes]

    def payload(self, vectors):
        return {
            "model": MODEL,
            "dim": DIM,
            "passages": self.passages,
            "vectors": pack(vectors),
        }

    def load(self):
        data = json.loads(self.path.read_text("utf8"))
        self.vectors = unpack(data, self.passages, len(self.units()))

    def similar(self, vector):
        """Mean of the three closest notes of each passage."""
        vector, stored, scores = normalize(vector), iter(self.vectors), {}
        for key, notes in self.passages:
            top = sorted(
                (sum(map(float.__mul__, vector, next(stored))) for _ in notes),
                reverse=True,
            )[:3]
            scores[key] = sum(top) / len(top)
        return scores

    def rank(self, query, vector=None):
        rankings = {"bm25": self.bm25(STOP.sub(" ", query), FLOOR)}
        if vector is not None and self.vectors:
            scores = self.similar(vector)
            rankings["notes"] = sorted(
                (k for k in scores if scores[k] > CLOSE), key=scores.get, reverse=True
            )
        return fuse(rankings)


teachings = [Teachings(name) for name in DATA]
for author in teachings:
    try:
        author.load()
    except (ValueError, OSError, TypeError, KeyError):
        pass  # Keywords still work without vectors.


def search(query, vector=None):
    return {
        key: {
            "quote": ROWS[key]["quote"],
            "gist": ROWS[key]["gist"],
            "ai_translation": None,
        }
        for author in teachings
        for key in author.rank(query, vector)[:LIMIT]
    }


def citation(key):
    row, data = ROWS[key], DATA[key.split("-")[0]]
    return {
        "chunk_id": key,
        "evidence_id": key,
        "author": data["author"],
        "translator": data["translator"],
        "work": row["work"],
        "edition": "Standard Ebooks",
        "source_url": data["works"][row["work"]]["url"],
        "locator": {"label": row["label"]},
    }
