"""Hybrid retrieval over approved passages: vectors lead, keywords assist.

Chinese notes (data/passage_notes.json) are used only to find passages. Quotes
always come from the approved English text. frontend/search.js mirrors this file.
"""

import base64
import json
import math
import re
from array import array
from collections import Counter

from parse_epub import MANIFEST, ROOT

PATH = ROOT / "frontend/search-index.json"
NOTES = ROOT / "data/passage_notes.json"
MODEL = "text-embedding-3-small"
DIM = 256
# Reciprocal rank fusion. Chosen on the dev split of eval/retrieval.tsv.
WEIGHTS = {"notes": 1.0, "english": 0.5, "bm25": 0.3, "tags": 0.3}
RRF_K = 60
DEPTH = 50
K1, B = 1.2, 0.75
EXCLUDED = re.compile(
    r"death|\bdie[sd]?\b|dead|dying|kill|suicid|depart|quit|life is not|leave life|destroy|violence|slay|wound|sword|poison|hang thyself",
    re.IGNORECASE,
)
# The output check rejects answers naming other philosophers, so quotes that
# name them could never be used.
OTHERS = re.compile(r"Socrates|Epictetus|Seneca|Nietzsche")


def terms(text):
    """Chinese character bigrams plus Latin words."""
    result = []
    for run in re.findall(r"[\u4e00-\u9fff]+|[a-z0-9]+", text.lower()):
        if run.isascii():
            result.append(run)
        else:
            result.extend(run[i : i + 2] for i in range(len(run) - 1))
    return result


def pack(vectors):
    """Quantize to int8. One string per vector: a long run can resemble a key."""
    peak = max(abs(x) for v in vectors for x in v)
    return [
        base64.b64encode(
            array("b", (round(x * 127 / peak) for x in v)).tobytes()
        ).decode()
        for v in vectors
    ]


def unpack(data, passages, count):
    """Vectors of an index file, or ValueError when it is out of date."""
    raw = array("b", b"".join(map(base64.b64decode, data["vectors"])))
    if (
        [data["model"], data["dim"]] != [MODEL, DIM]
        or data["passages"] != passages
        or len(raw) != DIM * count
    ):
        raise ValueError("Rebuild search index")
    return [normalize(raw[i : i + DIM]) for i in range(0, len(raw), DIM)]


def normalize(vector):
    length = math.hypot(*vector)
    if len(vector) != DIM or not math.isfinite(length) or not length:
        raise ValueError("Invalid embedding")
    return [x / length for x in vector]


def fuse(rankings):
    scores = {}
    for name, ranking in rankings.items():
        for i, key in enumerate(ranking[:DEPTH]):
            scores[key] = scores.get(key, 0) + WEIGHTS[name] / (RRF_K + i + 1)
    return sorted(scores, key=scores.get, reverse=True)


class Keywords:
    """BM25 over the Chinese notes of a set of passages."""

    def __init__(self, notes):
        self.keys = list(notes)
        self.documents = [Counter(terms(" ".join(texts))) for texts in notes.values()]
        self.lengths = [d.total() for d in self.documents]
        self.average = sum(self.lengths) / max(1, len(self.lengths))
        self.frequency = Counter(t for d in self.documents for t in d)

    def bm25(self, query, floor=0):
        wanted, total, scores = set(terms(query)), len(self.keys), {}
        for key, document, length in zip(
            self.keys, self.documents, self.lengths, strict=True
        ):
            score = 0
            for term in wanted & document.keys():
                n, count = self.frequency[term], document[term]
                idf = math.log(1 + (total - n + 0.5) / (n + 0.5))
                norm = K1 * (1 - B + B * length / self.average)
                score += idf * count * (K1 + 1) / (count + norm)
            if score > floor:
                scores[key] = score
        return sorted(scores, key=scores.get, reverse=True)


class Hybrid(Keywords):
    def __init__(self, corpus, path=PATH):
        prefix = MANIFEST["edition_id"] + "-"
        notes = json.loads(NOTES.read_text("utf8"))
        # Each row: passage number, Chinese notes, eligible sentence offsets.
        self.passages = []
        self.quotes = {}
        for key, row in corpus.items():
            short, text = key.removeprefix(prefix), row["original_excerpt"]
            note = notes.get(short, {})
            spans = [
                [m.start(), m.end()]
                for m in re.finditer(r"\S.*?(?:[.!?](?=\s|$)|$)", text, re.DOTALL)
                if 40 <= m.end() - m.start() <= 600 and not (EXCLUDED.search(m[0]) or OTHERS.search(m[0]))
            ]
            if note.get("asks") and spans:
                self.passages.append([short, [note["gist"], *note["asks"]], spans])
                self.quotes[key] = [text[a:b] for a, b in spans]
        super().__init__(dict(zip(self.quotes, (p[1] for p in self.passages), strict=True)))
        self.gists = {key: p[1][0] for key, p in zip(self.keys, self.passages, strict=True)}
        self.path = path
        self.vectors = []

    def units(self):
        """Texts to embed, in the stored vector order."""
        for (_, notes, _), quotes in zip(
            self.passages, self.quotes.values(), strict=True
        ):
            yield from notes
            yield from quotes

    def payload(self, vectors):
        return {
            "model": MODEL,
            "dim": DIM,
            "passages": self.passages,
            "vectors": pack(vectors),
        }

    def load(self):
        data = json.loads(self.path.read_text("utf8"))
        self.vectors = unpack(data, self.passages, sum(1 for _ in self.units()))

    def dense(self, vector):
        """Rank by Chinese notes and by English sentences. Also pick quotes."""
        vector, by_note, by_quote, best = normalize(vector), {}, {}, {}
        scores = iter(
            [sum(map(float.__mul__, vector, stored)) for stored in self.vectors]
        )
        for key, (_, notes, spans) in zip(self.keys, self.passages, strict=True):
            top = sorted((next(scores) for _ in notes), reverse=True)[:3]
            by_note[key] = sum(top) / len(top)
            quoted = [next(scores) for _ in spans]
            by_quote[key] = max(quoted)
            best[key] = quoted.index(max(quoted))
        return (
            sorted(by_note, key=by_note.get, reverse=True),
            sorted(by_quote, key=by_quote.get, reverse=True),
            best,
        )

    def search(self, query, vector=None, tags=(), limit=5):
        rankings, best = {"tags": list(tags), "bm25": self.bm25(query)}, {}
        if vector is not None and self.vectors:
            notes, english, best = self.dense(vector)
            rankings = {"notes": notes, "english": english, **rankings}
        found = [key for key in fuse(rankings) if key in self.quotes][:limit]
        return {
            key: {"quote": self.quotes[key][best.get(key, 0)], "ai_translation": None}
            for key in found
        }
